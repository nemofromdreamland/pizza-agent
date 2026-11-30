# Lesson 3 — Errors: failing tools and rate limits

> **Signal:** Errors. Classic service: 5xx and exceptions. LLM/agent system: **+ failing tool calls**; wrong answer with status 200 (that one is [Lesson 5](05-quality.md)).

## The concept in plain language

In a classic service an error usually crashes the request: you see a 500 and an exception. An agent is different. When a tool fails, the agent **does not crash**: it sends the error back to the LLM, which may retry, try another tool, or apologize. The user may get a polite answer and never know that three tool calls failed underneath. Errors become **quiet**, so you have to count them on purpose.

There is also a new kind of error: **rate limits**. LLM providers limit requests and tokens per minute. Groq's free plan answers `429 Too Many Requests` when you go over, and a good client waits and retries.

## How the code implements it

**Tool errors** — in [`src/pizza_agent/agent.py`](../src/pizza_agent/agent.py) the tool error is returned to the LLM instead of raised, so we mark the span **by hand** and count it:

```python
outcome = "ok" if record.error is None else "error"
self.tool_calls.add(1, {"gen_ai.tool.name": name, "outcome": outcome})
if record.error is not None:
    span.set_attribute("error.type", record.error_type or "ToolError")  # e.g. QuickPizzaError
    span.set_status(Status(StatusCode.ERROR, record.error))
```

`pizza_agent.tool.calls` is a **counter** (a metric that only goes up). `error.type` is the semantic-convention attribute for "what kind of error".

**429 retries** — `_chat()` catches `openai.RateLimitError`, counts it in `pizza_agent.llm.rate_limited`, waits (honoring Groq's `retry-after` header, else 1 s, 2 s, 4 s) and tries again. The OpenAI client is built with `max_retries=0`, so the SDK does not retry silently: every attempt is its own `chat` span, and the failed ones are red in the trace.

**Starting counters at 0** — the agent calls `.add(0, ...)` for every tool × outcome when it starts. This makes every series visible in the dashboard (as 0) even before the first error happens.

## Where to see it in Grafana

**Dashboard:** Menu (☰) → **Dashboards** → **Pizza Agent — observability** → row **2 · Errors**.

![Pizza Agent dashboard; row 2 shows tool errors per tool, LLM 429s and tool error rate](../screenshots/02-dashboard.png)

In this capture one run used a wrong `QUICKPIZZA_TOKEN` (QuickPizza answers `401`): `recommend_pizza` failed 3 times, so 3 of the 8 tool calls failed (**38%** tool error rate). No `429` happened. Yet every run "succeeded" from the outside: the CLI exited normally each time. The error rate query:

```promql
sum(max_over_time(pizza_agent_tool_calls_total{outcome="error"}[$__range]))
  / sum(max_over_time(pizza_agent_tool_calls_total[$__range]))
```

`$__range` is a Grafana variable: "the time range selected at the top of the dashboard". `max_over_time` instead of `increase` is explained in [Lesson 2](02-latency.md).

**Find the failing traces:** Menu → **Explore** → **Tempo** → **TraceQL**:

```traceql
{resource.service.name="pizza-agent" && name=~"execute_tool.*" && status=error}
```

Open one: the red `execute_tool recommend_pizza` span has `error.type=QuickPizzaError`, and below it the `POST` span shows the HTTP status code `401` in its attributes. For rate limits, search `{span.error.type = "openai.RateLimitError"}`: on a failed `chat` span, `error.type` is the fully qualified exception name, as the GenAI semantic conventions ask. (The openai-v2 instrumentor has a bug that would store `<class 'openai.RateLimitError'>`; `fix_genai_error_type()` in `telemetry.py` corrects it.)

## Exercise

1. Run the agent with a wrong QuickPizza token, without editing `.env`:
   - bash: `QUICKPIZZA_TOKEN=short uv run pizza-agent "Vegetarian pizza"`
   - PowerShell: `$env:QUICKPIZZA_TOKEN="short"; uv run pizza-agent "Vegetarian pizza"; Remove-Item Env:QUICKPIZZA_TOKEN`

   What did the agent answer? How many `execute_tool` spans does the trace have, and who decided to stop: the LLM giving up, or the `MAX_ITERATIONS` limit in `agent.py`? (Hint: in the capture above the LLM gave up after 3 failed calls; a stubborn model would hit the limit, and `invoke_agent` would get `pizza_agent.max_iterations_reached=true`.)
2. Did the CLI exit with an error? What does that tell you about watching only exit codes or HTTP status?
3. Bonus: find a trace with a `429`. How long did the agent wait before the retry succeeded?

Previous: [Lesson 2](02-latency.md) · Next: [Lesson 4 — Cost](04-cost.md)
