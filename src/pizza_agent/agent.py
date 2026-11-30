"""Hand-written tool-calling loop (FR-01, FR-05, NFR-04, NFR-05).

How one request flows:
  1. Send [system prompt, user request] + TOOL_SCHEMAS to the LLM.
  2. If the LLM answers with `tool_calls`, run each tool, append the results as
     `role="tool"` messages, and ask the LLM again.
  3. If the LLM answers with plain text, that is the final answer.
  4. Stop after MAX_ITERATIONS LLM calls, so a confused model cannot loop forever.

Spans (SPEC 5.3, NFR-02): run() opens an `invoke_agent pizza-agent` span and
each tool call opens a child `execute_tool <name>` span, both by hand. The
`chat` spans (openai-v2 instrumentor) and `POST` spans (httpx instrumentor)
become their children automatically because they start while ours are active.
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable

import openai
from opentelemetry import metrics, trace
from opentelemetry.trace import SpanKind, Status, StatusCode

from pizza_agent.evaluator import CHECK_NAMES, CheckResult, evaluate
from pizza_agent.quickpizza import QuickPizzaClient, QuickPizzaError
from pizza_agent.tools import TOOL_SCHEMAS, ToolError, run_tool

MAX_ITERATIONS = 5  # FR-05
MAX_RETRIES = 3  # extra attempts after a 429 (NFR-04)
TOOL_DURATION_BUCKETS = [0.05, 0.1, 0.25, 0.5, 1, 2, 3, 5, 10, 20, 30]  # seconds
AGENT_NAME = "pizza-agent"
PROVIDER_NAME = "groq"  # the instrumentor says "openai" (it sees the OpenAI SDK)

SYSTEM_PROMPT = (
    "You are pizza-agent, a helpful pizza assistant backed by the QuickPizza API. "
    "To recommend a pizza, call recommend_pizza with ONLY the restrictions the user asked for. "
    "QuickPizza already applies the restrictions, so accept the pizza it returns; call "
    "recommend_pizza again only if the tool returned an error. Its `ingredients` list also "
    "holds the base (dough, tomato, mozzarella, olive oil): toppings are only the rest. "
    "Never invent a pizza: use the exact name the tool returned. "
    "Answer briefly with the pizza name, its main ingredients, calories per slice, "
    "and why it fits the request. Rate a pizza only if the user asks you to."
)


@dataclass
class ToolCallRecord:
    """What happened in one tool call (the evaluator in T11 reads these)."""

    name: str
    arguments: dict
    result: Any = None
    error: str | None = None
    error_type: str | None = None  # exception class name, used as `error.type`


@dataclass
class AgentResult:
    answer: str
    iterations: int
    tool_calls: list[ToolCallRecord] = field(default_factory=list)
    evaluations: list[CheckResult] = field(default_factory=list)
    finished: bool = True  # False = stopped by MAX_ITERATIONS, no real answer


class PizzaAgent:
    def __init__(
        self,
        llm: openai.OpenAI,
        model: str,
        pizza: QuickPizzaClient,
        sleep: Callable[[float], None] = time.sleep,  # injectable so tests don't wait
        tracer: trace.Tracer | None = None,  # injectable so tests can capture spans
        meter: metrics.Meter | None = None,  # injectable so tests can capture metrics
    ):
        self.llm = llm
        self.model = model
        self.pizza = pizza
        self.sleep = sleep
        self.tracer = tracer or trace.get_tracer("pizza_agent")
        self._toppings: set[str] | None = None  # cache for the evaluator
        # Manual metrics (SPEC 5.4). Spans tell the story of ONE request;
        # metrics are numbers aggregated over MANY requests (rates, p95...).
        meter = meter or metrics.get_meter("pizza_agent")
        # Counter = only goes up. Prometheus name: pizza_agent_tool_calls_total.
        self.tool_calls = meter.create_counter(
            "pizza_agent.tool.calls", unit="{call}", description="Tool calls by tool and outcome"
        )
        # Histogram = distribution of durations, so Grafana can compute p95.
        # Prometheus name: pizza_agent_tool_duration_seconds_bucket/_sum/_count.
        self.tool_duration = meter.create_histogram(
            "pizza_agent.tool.duration", unit="s", description="Tool execution time",
            # OTel's default buckets (0, 5, 10, 25... s) are too coarse for sub-second tools:
            # every call lands in 0-5 s and p95 always reads ~4.75 s.
            explicit_bucket_boundaries_advisory=TOOL_DURATION_BUCKETS,
        )
        # Recorded by _evaluate() (T13). Name: pizza_agent_evaluation_total.
        self.evaluations = meter.create_counter(
            "pizza_agent.evaluation", unit="{check}", description="Evaluator checks by name and result"
        )
        # Every 429 Groq returns (retried or not). Name: pizza_agent_llm_rate_limited_total.
        # Our own counter (not the instrumentor's histogram) so it can start at 0:
        # a burst happens in the first seconds of a process and would otherwise be lost.
        self.rate_limited = meter.create_counter(
            "pizza_agent.llm.rate_limited", unit="{response}", description="HTTP 429 responses from the LLM"
        )
        self.rate_limited.add(0)
        # Start every known series at 0, so the dashboard shows "0 errors"
        # instead of "No data" before the first error. (It also helps
        # increase()/rate(), which count a series first seen at 3 as +0.)
        for tool in (t["function"]["name"] for t in TOOL_SCHEMAS):
            for outcome in ("ok", "error"):
                self.tool_calls.add(0, {"gen_ai.tool.name": tool, "outcome": outcome})
        for check in CHECK_NAMES:
            for label in ("pass", "fail"):
                self.evaluations.add(0, {"evaluation.name": check, "result": label})

    def run(self, request: str) -> AgentResult:
        """Run one request inside a parent `invoke_agent` span (SPEC 5.3)."""
        attributes = {
            "gen_ai.operation.name": "invoke_agent",
            "gen_ai.agent.name": AGENT_NAME,
            "gen_ai.provider.name": PROVIDER_NAME,
            "gen_ai.request.model": self.model,
            # One CLI request = one conversation; a fresh id groups its spans.
            "gen_ai.conversation.id": str(uuid.uuid4()),
        }
        with self.tracer.start_as_current_span(
            f"invoke_agent {AGENT_NAME}", kind=SpanKind.INTERNAL, attributes=attributes
        ) as span:
            try:
                result = self._loop(request)
            except Exception as exc:
                # The SDK records the exception and ERROR status; error.type is the semconv label.
                span.set_attribute("error.type", type(exc).__qualname__)
                raise
            result.evaluations = self._evaluate(result, span)
            return result

    def _evaluate(self, result: AgentResult, span: trace.Span) -> list[CheckResult]:
        """Quality checks on the last successful recommendation (FR-06).

        Each check becomes a `gen_ai.evaluation.result` event on the
        invoke_agent span (it needs the final answer, which only exists here)
        and one increment of the pizza_agent.evaluation counter.
        """
        last = next(
            (r for r in reversed(result.tool_calls) if r.name == "recommend_pizza" and r.error is None),
            None,
        )
        if last is None:  # nothing was recommended, nothing to judge
            return []
        if not result.finished:
            # The answer is our "Sorry..." text, not the LLM's: judging it would log a
            # fake `faithfulness` failure (hallucination) for what is really a loop.
            span.set_attribute("pizza_agent.max_iterations_reached", True)
            return []
        checks = evaluate(last.arguments, last.result, result.answer, self._topping_names(last.arguments))
        for check in checks:
            span.add_event("gen_ai.evaluation.result", {
                "gen_ai.evaluation.name": check.name,
                "gen_ai.evaluation.score.label": check.label,
                "gen_ai.evaluation.score.value": 1.0 if check.passed else 0.0,
                "gen_ai.evaluation.explanation": check.explanation,
            })
            self.evaluations.add(1, {"evaluation.name": check.name, "result": check.label})
        return checks

    def _topping_names(self, restrictions: dict) -> set[str] | None:
        """Topping names, fetched only when a toppings check will run (cached)."""
        if restrictions.get("minNumberOfToppings") is None and restrictions.get("maxNumberOfToppings") is None:
            return None
        if self._toppings is None:
            try:
                self._toppings = {i["name"] for i in self.pizza.list_ingredients("topping")}
            except QuickPizzaError:
                return None  # unknown -> skip the check rather than fail it unfairly
        return self._toppings

    def _loop(self, request: str) -> AgentResult:
        messages: list[dict] = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": request},
        ]
        records: list[ToolCallRecord] = []

        for iteration in range(1, MAX_ITERATIONS + 1):
            message = self._chat(messages)

            if not message.tool_calls:  # plain text = final answer
                return AgentResult(message.content or "", iteration, records)

            # Keep the assistant's tool request in the history; the LLM needs it
            # to match each tool result (by tool_call_id) on the next call.
            messages.append(
                {
                    "role": "assistant",
                    "content": message.content,
                    "tool_calls": [
                        {"id": tc.id, "type": "function",
                         "function": {"name": tc.function.name, "arguments": tc.function.arguments}}
                        for tc in message.tool_calls
                    ],
                }
            )
            for tc in message.tool_calls:
                record = self._execute_tool(tc.function.name, tc.function.arguments, tc.id)
                records.append(record)
                content = record.result if record.error is None else {"error": record.error}
                messages.append({"role": "tool", "tool_call_id": tc.id, "content": json.dumps(content)})

        return AgentResult(
            f"Sorry, I could not finish within {MAX_ITERATIONS} steps.", MAX_ITERATIONS, records,
            finished=False,
        )

    def _execute_tool(self, name: str, arguments: str, call_id: str = "") -> ToolCallRecord:
        attributes = {
            "gen_ai.operation.name": "execute_tool",
            "gen_ai.tool.name": name,
            "gen_ai.tool.call.id": call_id,
            "gen_ai.tool.type": "function",
        }
        with self.tracer.start_as_current_span(
            f"execute_tool {name}", kind=SpanKind.INTERNAL, attributes=attributes
        ) as span:
            start = time.perf_counter()
            record = self._run_tool(name, arguments)
            elapsed = time.perf_counter() - start
            outcome = "ok" if record.error is None else "error"
            self.tool_calls.add(1, {"gen_ai.tool.name": name, "outcome": outcome})
            self.tool_duration.record(elapsed, {"gen_ai.tool.name": name})
            if record.error is not None:
                # The error goes back to the LLM instead of being raised, so mark the span by hand.
                span.set_attribute("error.type", record.error_type or "ToolError")
                span.set_status(Status(StatusCode.ERROR, record.error))
            return record

    def _run_tool(self, name: str, arguments: str) -> ToolCallRecord:
        try:
            parsed = json.loads(arguments) if arguments else {}
        except json.JSONDecodeError:
            parsed = {"_raw": arguments}
        record = ToolCallRecord(name=name, arguments=parsed if isinstance(parsed, dict) else {})
        try:
            record.result = run_tool(self.pizza, name, arguments)
        except (ToolError, QuickPizzaError) as exc:
            # Tell the LLM what went wrong so it can fix the call or explain it.
            record.error = str(exc)
            record.error_type = type(exc).__qualname__
        return record

    def _chat(self, messages: list[dict]) -> Any:
        """One LLM call, retrying on 429 with exponential backoff (NFR-04)."""
        for attempt in range(MAX_RETRIES + 1):
            try:
                response = self.llm.chat.completions.create(
                    model=self.model, messages=messages, tools=TOOL_SCHEMAS, tool_choice="auto"
                )
                return response.choices[0].message
            except openai.RateLimitError as exc:
                self.rate_limited.add(1)
                if attempt == MAX_RETRIES:
                    raise
                self.sleep(_backoff_seconds(exc, attempt))
        raise AssertionError("unreachable")


def _backoff_seconds(exc: openai.RateLimitError, attempt: int) -> float:
    """Honor Groq's `retry-after` header if present, else 1s, 2s, 4s... (max 30s)."""
    try:
        return min(float(exc.response.headers.get("retry-after", "")), 30.0)
    except (TypeError, ValueError):
        return min(2.0**attempt, 30.0)


def build_agent(settings) -> PizzaAgent:
    # max_retries=0: the SDK would otherwise retry 429s silently. We retry by
    # hand so every attempt becomes its own visible `chat` span (NFR-04).
    llm = openai.OpenAI(api_key=settings.groq_api_key, base_url=settings.groq_base_url, max_retries=0)
    pizza = QuickPizzaClient(settings.quickpizza_url, settings.quickpizza_token)
    return PizzaAgent(llm, settings.groq_model, pizza)
