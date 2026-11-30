# Lesson 1 — Your first agent trace (Structure)

> **Signal:** Structure. Classic service: HTTP and DB spans. LLM/agent system: **+ `invoke_agent`, `chat`, `execute_tool` spans.**

Before you start: follow the [Quickstart in the README](../README.md#quickstart) so that `docker compose up -d` is running and `uv run pizza-agent "Vegetarian pizza, max 600 kcal per slice"` prints an answer.

## The concept in plain language

Think of one pizza order. Its **tracking history** tells you the whole story: order received, in the oven, out for delivery, delivered. In observability that story is a **trace**, and each step ("in the oven: 12 min") is a **span**. Spans nest: a parent span contains child spans.

An AI agent is an LLM running in a loop: *think → call a tool → read the result → repeat until it can answer*. Without telemetry this loop is a black box: if the answer is slow or wrong, you cannot tell which step caused it. A trace opens the box.

The OpenTelemetry **GenAI semantic conventions** give these steps standard names, so every tool (Grafana, other vendors, your colleagues) reads them the same way:

| Span | What it is | Who creates it here |
|---|---|---|
| `invoke_agent pizza-agent` | The whole request, from question to answer | Our code (manual) |
| `chat openai/gpt-oss-120b` | One LLM call | `opentelemetry-instrumentation-openai-v2` (automatic) |
| `execute_tool recommend_pizza` | One tool call the LLM asked for | Our code (manual) |
| `POST` | The HTTP request to QuickPizza | `opentelemetry-instrumentation-httpx` (automatic) |
| `POST /api/pizza` (service `quickpizza`) | QuickPizza handling that request | QuickPizza itself |

## How the code implements it

**Setup** — [`src/pizza_agent/telemetry.py`](../src/pizza_agent/telemetry.py) creates a `TracerProvider` that sends spans over **OTLP** (the OpenTelemetry protocol) to `http://localhost:4318`, the Collector inside the `otel-lgtm` container. It also turns on the two automatic instrumentors:

```python
OpenAIInstrumentor().instrument()   # every LLM call -> a `chat <model>` span
HTTPXClientInstrumentor().instrument()  # every QuickPizza call -> a `POST`/`GET` span
```

**Manual spans** — [`src/pizza_agent/agent.py`](../src/pizza_agent/agent.py) wraps the whole run and each tool call:

```python
with self.tracer.start_as_current_span(
    "invoke_agent pizza-agent", kind=SpanKind.INTERNAL,
    attributes={"gen_ai.operation.name": "invoke_agent", "gen_ai.agent.name": "pizza-agent", ...},
):
    result = self._loop(request)
```

Because the automatic `chat` and `POST` spans start *while* our span is active, OpenTelemetry makes them children of it. No extra wiring.

**Across services** — the httpx instrumentor adds a `traceparent` header to every request. QuickPizza runs with `QUICKPIZZA_TRUST_CLIENT_TRACEID=true` (see [`docker-compose.yaml`](../docker-compose.yaml)), so it continues *our* trace instead of starting its own. This is called **trace context propagation**.

**One fix worth knowing** — the OpenAI instrumentor sees the OpenAI SDK and labels the provider `openai`, but we point that SDK at Groq. `ProviderNameSpanProcessor` in `telemetry.py` rewrites `gen_ai.provider.name` to `groq` as each span starts. Semantic conventions only help if the values are true.

## Where to see it in Grafana

1. Open <http://localhost:3000> (login `admin` / `admin` if asked).
2. Menu (☰, top left) → **Explore**.
3. In the data source picker at the top, choose **Tempo**.
4. Pick the **TraceQL** query type and type:
   ```traceql
   {resource.service.name="pizza-agent" && name="invoke_agent pizza-agent"}
   ```
5. Click **Run query**, then click a **Trace ID** in the results table.
6. In the waterfall, click the last `chat openai/gpt-oss-120b` row to open its attributes.

![Agent trace in Tempo: invoke_agent → chat → execute_tool → POST → QuickPizza → chat, with the chat span expanded](../screenshots/01-agent-trace.png)

Read it top to bottom: the agent asked the LLM (`chat`, 925 ms), the LLM asked for `recommend_pizza`, the tool called QuickPizza (`POST`, whose child lives in the *other* service), then a second `chat` turned the tool result into the final answer. The expanded `chat` span shows `gen_ai.operation.name=chat`, `gen_ai.provider.name=groq` and the token counts (used in [Lesson 4](04-cost.md)).

> **Why is the `quickpizza` bar ~2 s to the right of its parent `POST`?** A trace stitches together timestamps taken by **different clocks**: the agent's spans use your computer's clock, QuickPizza's spans use the Docker container's clock. In this capture the Windows clock was ~2 s behind real time, so QuickPizza's spans look like they happened *after* the call that caused them. This is called **clock skew**, and it is common in distributed tracing. The parent/child links are still right (they come from the `traceparent` header, not from time); only the bar positions are off. Keeping every machine synced with NTP (Windows: Settings → Time & language → Date & time → **Sync now**) fixes it.

> Prompts and answers are **not** stored in the spans: `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=NO_CONTENT` in `.env`. Message content can hold private data, so it is off by default.

## Exercise

1. Run `uv run pizza-agent "What toppings do you have? Then pick something nice with them"`.
2. Find its trace in Tempo. How many `chat` spans does it have, and which tools ran? Compare it with the happy-path trace above.
3. Bonus: expand the `quickpizza` span. Which internal operations does QuickPizza do to build a pizza?

Next: [Lesson 2 — Latency](02-latency.md)
