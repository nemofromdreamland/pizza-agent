# Lesson 4 — Cost: counting tokens

> **Signal:** Cost. Classic service: CPU and memory. LLM/agent system: **+ input and output tokens per call.**

## The concept in plain language

A pizzeria pays for flour and cheese per pizza. An LLM provider charges per **token**: the unit an LLM reads and writes, roughly a piece of a word. There are two kinds:

- **Input tokens** — everything you send: system prompt, user question, tool definitions, and the whole conversation so far.
- **Output tokens** — what the model writes back. Usually more expensive per token.

Agents are hungry: every loop iteration sends the **entire history again**. The second `chat` call of a run carries the first question, the tool request and the tool result. That is why input tokens grow much faster than output tokens.

This project costs **R$ 0** (Groq's free plan), but we still measure tokens: the token count is exactly what production would bill, and the free plan's limits are also measured in tokens per minute.

## How the code implements it

Nothing to write: the OpenAI instrumentor reads the `usage` field of every LLM response and records it twice:

- on the `chat` span as `gen_ai.usage.input_tokens` and `gen_ai.usage.output_tokens` (one request);
- in the histogram metric `gen_ai.client.token.usage`, with the attribute `gen_ai.token.type=input|output` (many requests).

The only setting involved is in [`src/pizza_agent/telemetry.py`](../src/pizza_agent/telemetry.py): `OpenAIInstrumentor().instrument()`, called **before** the OpenAI client is created so the client gets patched.

## Where to see it in Grafana

**One call (trace):** open any agent trace as in [Lesson 1](01-first-trace.md) and click a `chat` span.

![chat span with gen_ai.usage.input_tokens 869 and gen_ai.usage.output_tokens 174](../screenshots/01-agent-trace.png)

This second `chat` call read **869** tokens and wrote **174**: the model re-read the whole conversation to write a short answer.

**Many calls (dashboard):** Menu (☰) → **Dashboards** → **Pizza Agent — observability** → row **3 · Cost**.

![Pizza Agent dashboard; row 3 shows tokens per minute and tokens per LLM call](../screenshots/02-dashboard.png)

- **Tokens per minute (input vs output)** — input (green) climbs far above output (yellow). Careful: each point is the sum of every process's token *total* seen in that minute. For one-shot `uv run pizza-agent` runs that is the tokens of the runs in that minute; for a long-running process like `generate_traffic.py` it is its running total, so the line only grows. It is not a true per-minute rate (see "Why `max_over_time`" in [Lesson 2](02-latency.md)).
- **Tokens per LLM call** — ~796 input vs ~150 output on average.
- **Cost** — a text panel: R$ 0 today, but the panels next to it are what you would pay.

The "per LLM call" query divides the histogram's total by its count:

```promql
sum by (gen_ai_token_type) (max_over_time(gen_ai_client_token_usage_sum[$__range]))
  / sum by (gen_ai_token_type) (max_over_time(gen_ai_client_token_usage_count[$__range]))
```

## Exercise

1. Pick a paid model's public price per million input and output tokens. Using the "Tokens per LLM call" panel, estimate the cost of 10,000 agent requests (each request makes ~2 `chat` calls).
2. Shorten `SYSTEM_PROMPT` in `agent.py`, run the agent a few times, and compare `gen_ai.usage.input_tokens` in Tempo before and after.
3. Bonus: Groq's free plan allows 8,000 tokens per minute for this model. How many agent requests per minute fit in that limit? Is that consistent with the 429 you saw in [Lesson 3](03-errors.md)?

Previous: [Lesson 3](03-errors.md) · Next: [Lesson 5 — Quality](05-quality.md)
