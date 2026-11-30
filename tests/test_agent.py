"""Tests for the agent loop. A fake LLM replays scripted replies; respx fakes QuickPizza."""

import json
from pathlib import Path
from types import SimpleNamespace as NS

import httpx
import openai
import pytest
import respx

from pizza_agent.agent import MAX_ITERATIONS, MAX_RETRIES, TOOL_DURATION_BUCKETS, PizzaAgent
from pizza_agent.quickpizza import QuickPizzaClient

BASE = "http://qp.test"
PIZZA = json.loads((Path(__file__).parent / "fixtures" / "pizza.json").read_text())


def text(content):
    return NS(content=content, tool_calls=None)


def call(name, args, id="call_1"):
    tc = NS(id=id, function=NS(name=name, arguments=json.dumps(args)))
    return NS(content=None, tool_calls=[tc])


def rate_limited(retry_after=None):
    headers = {"retry-after": retry_after} if retry_after else {}
    resp = httpx.Response(429, headers=headers, request=httpx.Request("POST", "http://llm.test"))
    return openai.RateLimitError("rate limited", response=resp, body=None)


class FakeLLM:
    """Mimics llm.chat.completions.create(); each item is a message or an exception."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.requests = []
        self.chat = NS(completions=NS(create=self._create))

    def _create(self, **kwargs):
        self.requests.append(json.loads(json.dumps(kwargs["messages"])))  # snapshot
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return NS(choices=[NS(message=reply)])


@pytest.fixture
def pizza():
    c = QuickPizzaClient(BASE, "abcdef0123456789")
    yield c
    c.close()


def make_agent(llm, pizza, sleeps):
    return PizzaAgent(llm, "test-model", pizza, sleep=sleeps.append)


@respx.mock
def test_tool_call_then_final_answer(pizza):
    respx.post(f"{BASE}/api/pizza").mock(return_value=httpx.Response(200, json=PIZZA))
    llm = FakeLLM([call("recommend_pizza", {"mustBeVegetarian": True}), text("Try An Early Fungi e Olive!")])

    result = make_agent(llm, pizza, []).run("vegetarian pizza")

    assert result.answer == "Try An Early Fungi e Olive!"
    assert result.iterations == 2
    assert result.tool_calls[0].arguments == {"mustBeVegetarian": True}
    assert result.tool_calls[0].result["pizza"]["id"] == 8
    # Second LLM request carries the assistant tool request + the tool result.
    second = llm.requests[1]
    assert second[2]["tool_calls"][0]["id"] == "call_1"
    assert second[3]["role"] == "tool" and second[3]["tool_call_id"] == "call_1"
    assert json.loads(second[3]["content"])["pizza"]["name"] == "An Early Fungi e Olive"


def test_tool_error_is_sent_back_to_llm(pizza):
    llm = FakeLLM([call("order_beer", {}), text("I can only help with pizza.")])

    result = make_agent(llm, pizza, []).run("beer please")

    assert result.tool_calls[0].error == "unknown tool: order_beer"
    assert json.loads(llm.requests[1][3]["content"]) == {"error": "unknown tool: order_beer"}


@respx.mock
def test_stops_after_max_iterations(pizza):
    respx.get(f"{BASE}/api/ingredients/topping").mock(return_value=httpx.Response(200, json={"ingredients": []}))
    llm = FakeLLM([call("list_ingredients", {"type": "topping"})] * 10)

    result = make_agent(llm, pizza, []).run("loop forever")

    assert result.iterations == MAX_ITERATIONS
    assert len(llm.requests) == MAX_ITERATIONS
    assert "could not finish" in result.answer


def test_retries_429_with_backoff(pizza):
    sleeps = []
    llm = FakeLLM([rate_limited(), rate_limited(retry_after="3"), text("Here is your pizza.")])

    result = make_agent(llm, pizza, sleeps).run("pizza")

    assert result.answer == "Here is your pizza."
    assert sleeps == [1.0, 3.0]  # exponential fallback, then Groq's retry-after


def test_gives_up_after_max_retries(pizza):
    sleeps = []
    llm = FakeLLM([rate_limited()] * (MAX_RETRIES + 1))

    with pytest.raises(openai.RateLimitError):
        make_agent(llm, pizza, sleeps).run("pizza")
    assert sleeps == [1.0, 2.0, 4.0]


# --- Spans (T09, SPEC 5.3) -------------------------------------------------

from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode


@pytest.fixture
def spans():
    """A private TracerProvider that keeps finished spans in memory."""
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    return exporter, provider.get_tracer("test")


def traced_agent(llm, pizza, tracer):
    return PizzaAgent(llm, "test-model", pizza, sleep=lambda s: None, tracer=tracer)


@respx.mock
def test_invoke_agent_and_execute_tool_spans(pizza, spans):
    exporter, tracer = spans
    respx.post(f"{BASE}/api/pizza").mock(return_value=httpx.Response(200, json=PIZZA))
    llm = FakeLLM([call("recommend_pizza", {"mustBeVegetarian": True}, id="call_42"), text("ok")])

    traced_agent(llm, pizza, tracer).run("vegetarian pizza")

    by_name = {s.name: s for s in exporter.get_finished_spans()}
    agent, tool = by_name["invoke_agent pizza-agent"], by_name["execute_tool recommend_pizza"]
    assert agent.parent is None
    assert tool.parent.span_id == agent.context.span_id  # tool is a child of the agent
    assert agent.attributes["gen_ai.operation.name"] == "invoke_agent"
    assert agent.attributes["gen_ai.agent.name"] == "pizza-agent"
    assert agent.attributes["gen_ai.provider.name"] == "groq"
    assert agent.attributes["gen_ai.request.model"] == "test-model"
    assert agent.attributes["gen_ai.conversation.id"]
    assert dict(tool.attributes) == {
        "gen_ai.operation.name": "execute_tool",
        "gen_ai.tool.name": "recommend_pizza",
        "gen_ai.tool.call.id": "call_42",
        "gen_ai.tool.type": "function",
    }
    assert tool.status.status_code != StatusCode.ERROR


def test_failed_tool_sets_error_type(pizza, spans):
    exporter, tracer = spans
    llm = FakeLLM([call("order_beer", {}), text("only pizza")])

    traced_agent(llm, pizza, tracer).run("beer")

    tool = next(s for s in exporter.get_finished_spans() if s.name == "execute_tool order_beer")
    assert tool.attributes["error.type"] == "ToolError"
    assert tool.status.status_code == StatusCode.ERROR


@respx.mock
def test_quickpizza_failure_sets_error_type(pizza, spans):
    exporter, tracer = spans
    respx.post(f"{BASE}/api/pizza").mock(return_value=httpx.Response(401, json={"error": "no"}))
    llm = FakeLLM([call("recommend_pizza", {}), text("sorry")])

    traced_agent(llm, pizza, tracer).run("pizza")

    tool = next(s for s in exporter.get_finished_spans() if s.name.startswith("execute_tool"))
    assert tool.attributes["error.type"] == "QuickPizzaError"
    assert tool.status.status_code == StatusCode.ERROR


def test_agent_exception_sets_error_type(pizza, spans):
    exporter, tracer = spans
    llm = FakeLLM([rate_limited()] * (MAX_RETRIES + 1))

    with pytest.raises(openai.RateLimitError):
        traced_agent(llm, pizza, tracer).run("pizza")

    (agent,) = exporter.get_finished_spans()
    assert agent.attributes["error.type"] == "RateLimitError"
    assert agent.status.status_code == StatusCode.ERROR


# --- Metrics (T12, SPEC 5.4) -----------------------------------------------

from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader


@pytest.fixture
def meter_reader():
    """A private MeterProvider whose data we can read back in the test."""
    reader = InMemoryMetricReader()
    provider = MeterProvider(metric_readers=[reader])
    return reader, provider.get_meter("test")


def collect(reader):
    """{metric name: [data points]} from one collection."""
    out = {}
    for rm in reader.get_metrics_data().resource_metrics:
        for sm in rm.scope_metrics:
            for m in sm.metrics:
                out[m.name] = list(m.data.data_points)
    return out


@respx.mock
def test_tool_metrics_ok_and_error(pizza, meter_reader):
    reader, meter = meter_reader
    respx.post(f"{BASE}/api/pizza").mock(return_value=httpx.Response(200, json=PIZZA))
    llm = FakeLLM([
        call("recommend_pizza", {}, id="a"),
        call("order_beer", {}, id="b"),
        text("done"),
    ])

    PizzaAgent(llm, "m", pizza, sleep=lambda s: None, meter=meter).run("pizza")

    data = collect(reader)
    calls = {(dict(p.attributes)["gen_ai.tool.name"], dict(p.attributes)["outcome"]): p.value
             for p in data["pizza_agent.tool.calls"] if p.value}
    assert calls == {("recommend_pizza", "ok"): 1, ("order_beer", "error"): 1}
    durations = {dict(p.attributes)["gen_ai.tool.name"]: p.count for p in data["pizza_agent.tool.duration"]}
    assert durations == {"recommend_pizza": 1, "order_beer": 1}
    # Fine-grained buckets so sub-second p95 is meaningful (not OTel's 0/5/10 s default).
    assert list(data["pizza_agent.tool.duration"][0].explicit_bounds) == TOOL_DURATION_BUCKETS


# --- Evaluation telemetry (T13, FR-06) -------------------------------------

@respx.mock
def test_evaluation_events_and_metric(pizza, spans, meter_reader):
    exporter, tracer = spans
    reader, meter = meter_reader
    respx.post(f"{BASE}/api/pizza").mock(return_value=httpx.Response(200, json=PIZZA))
    # The LLM names a different pizza than the API returned: 200 OK, wrong answer.
    llm = FakeLLM([call("recommend_pizza", {"mustBeVegetarian": True}), text("Try the Pepperoni Deluxe!")])

    result = PizzaAgent(llm, "m", pizza, sleep=lambda s: None, tracer=tracer, meter=meter).run("veg")

    assert {c.name: c.label for c in result.evaluations} == {"vegetarian": "pass", "faithfulness": "fail"}
    agent = next(s for s in exporter.get_finished_spans() if s.name.startswith("invoke_agent"))
    events = {e.attributes["gen_ai.evaluation.name"]: e for e in agent.events if e.name == "gen_ai.evaluation.result"}
    assert events["faithfulness"].attributes["gen_ai.evaluation.score.label"] == "fail"
    assert events["faithfulness"].attributes["gen_ai.evaluation.score.value"] == 0.0
    assert events["vegetarian"].attributes["gen_ai.evaluation.score.label"] == "pass"
    counts = {(dict(p.attributes)["evaluation.name"], dict(p.attributes)["result"]): p.value
              for p in collect(reader)["pizza_agent.evaluation"] if p.value}
    assert counts == {("vegetarian", "pass"): 1, ("faithfulness", "fail"): 1}


def test_no_evaluation_without_recommendation(pizza):
    result = make_agent(FakeLLM([text("hi")]), pizza, []).run("hello")
    assert result.evaluations == []


def test_rate_limited_counter(pizza, meter_reader):
    """Every 429 is counted, and the series exists at 0 before the first one."""
    reader, meter = meter_reader
    agent = PizzaAgent(FakeLLM([rate_limited(), rate_limited(), text("ok")]), "m", pizza,
                       sleep=lambda s: None, meter=meter)
    assert [p.value for p in collect(reader)["pizza_agent.llm.rate_limited"]] == [0]
    agent.run("pizza")
    assert [p.value for p in collect(reader)["pizza_agent.llm.rate_limited"]] == [2]


def test_counters_start_at_zero(pizza, meter_reader):
    """Known series exist at 0 before any call, so Prometheus increase() sees the first one."""
    reader, meter = meter_reader
    PizzaAgent(FakeLLM([]), "m", pizza, meter=meter)
    data = collect(reader)
    zeros = {(dict(p.attributes)["gen_ai.tool.name"], dict(p.attributes)["outcome"])
             for p in data["pizza_agent.tool.calls"] if p.value == 0}
    assert ("rate_pizza", "error") in zeros and len(zeros) == 6
    assert len(data["pizza_agent.evaluation"]) == 10


@respx.mock
def test_no_evaluation_when_max_iterations_reached(pizza, spans):
    """A loop that never ends has no real answer: no fake faithfulness failure (T27)."""
    exporter, tracer = spans
    respx.post(f"{BASE}/api/pizza").mock(return_value=httpx.Response(200, json=PIZZA))
    llm = FakeLLM([call("recommend_pizza", {"maxNumberOfToppings": 4})] * MAX_ITERATIONS)

    result = PizzaAgent(llm, "m", pizza, sleep=lambda s: None, tracer=tracer).run("loop")

    assert result.finished is False and result.evaluations == []
    agent = next(s for s in exporter.get_finished_spans() if s.name.startswith("invoke_agent"))
    assert agent.attributes["pizza_agent.max_iterations_reached"] is True
    assert not [e for e in agent.events if e.name == "gen_ai.evaluation.result"]


def test_system_prompt_explains_toppings_vs_base():
    """Without this the LLM counted dough/tomato/cheese as toppings and looped (T27)."""
    from pizza_agent.agent import SYSTEM_PROMPT

    assert "toppings are only the rest" in SYSTEM_PROMPT
    assert "accept the pizza it returns" in SYSTEM_PROMPT


@respx.mock
def test_quickpizza_down_is_sent_back_to_llm(pizza):
    respx.post(f"{BASE}/api/pizza").mock(side_effect=httpx.ConnectError("refused"))
    llm = FakeLLM([call("recommend_pizza", {}), text("QuickPizza is unavailable.")])

    result = make_agent(llm, pizza, []).run("pizza")

    assert result.tool_calls[0].error_type == "QuickPizzaError"
    assert "ConnectError" in llm.requests[1][-1]["content"]
