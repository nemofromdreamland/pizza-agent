# Lesson 2 — Latency per step

> **Signal:** Latency. Classic service: request p95. LLM/agent system: **+ duration of each step** (and time-to-first-chunk).

## The concept in plain language

"The pizza took 50 minutes" is useful. "It sat 35 minutes waiting for a driver" is what lets you fix it. An agent request is several steps (LLM calls, tool calls), so the total time alone does not tell you *where* the time went.

Two tools answer two different questions:

- A **trace** (Lesson 1) shows the steps of **one** request with timing bars.
- A **metric** is a number aggregated over **many** requests. To measure durations we use a **histogram**: it counts how many calls fell into each time "bucket" (0–50 ms, 50–100 ms, …), so Grafana can compute a **percentile**.

**p95** means "95% of calls were faster than this". It shows the slow tail that an average hides: if 1 in 20 users waits 10 seconds, the average may still look fine, the p95 will not.

> **Time-to-first-chunk** (how long until the first streamed word appears) is the other latency signal from the talk. This agent does not stream yet; it is a planned future lesson.

## How the code implements it

**LLM calls** — the OpenAI instrumentor records `gen_ai.client.operation.duration` (a histogram) for every `chat` call. Nothing to write.

**Tool calls** — [`src/pizza_agent/agent.py`](../src/pizza_agent/agent.py) records our own histogram around each tool:

```python
self.tool_duration = meter.create_histogram(
    "pizza_agent.tool.duration", unit="s",
    explicit_bucket_boundaries_advisory=[0.05, 0.1, 0.25, 0.5, 1, 2, 3, 5, 10, 20, 30],
)
...
start = time.perf_counter()
record = self._run_tool(name, arguments)
self.tool_duration.record(time.perf_counter() - start, {"gen_ai.tool.name": name})
```

**Why explicit buckets?** OpenTelemetry's default buckets start at 0, 5, 10, 25… seconds. Every sub-second tool call landed in the 0–5 s bucket, and p95 always read ~4.75 s: a believable but **wrong** number. A histogram is only as precise as its buckets.

In **Prometheus** (the metrics store) names become `snake_case` with suffixes: `pizza_agent_tool_duration_seconds_bucket`, `_sum` and `_count`.

## Where to see it in Grafana

**Dashboard:** Menu (☰) → **Dashboards** → **Pizza Agent — observability** → row **1 · Latency**.

![Pizza Agent dashboard; row 1 shows p95 chat and p95 per tool](../screenshots/02-dashboard.png)

- **p95 chat (LLM call)** — between ~1.2 s and ~2.3 s here. The LLM is the slow step.
- **p95 per tool** — `recommend_pizza` between ~200 ms and ~850 ms. With only a handful of runs, one slow call moves the p95 a lot: percentiles need many samples to be stable.

**Explore the query yourself:** Menu → **Explore** → data source **Prometheus** → switch the editor to **Code** and paste:

```promql
histogram_quantile(0.95,
  sum by (le, gen_ai_tool_name) (max_over_time(pizza_agent_tool_duration_seconds_bucket[5m])))
```

Read it inside out: `max_over_time(...[5m])` = the highest value each bucket reached in the last 5 minutes; `sum by (le, gen_ai_tool_name)` = combine all agent runs, keep the bucket boundary (`le`, "less or equal") and the tool name; `histogram_quantile(0.95, ...)` = estimate the p95 from the buckets.

**Why `max_over_time` and not `rate`?** Every `uv run pizza-agent` is a new, short-lived process: its counters start at 0 and it sends **one** sample before exiting. `rate()` and `increase()` compare two samples of the same series, so with one sample they return nothing ("No data"). Because each process starts at 0, its highest value *is* what it counted, and summing those gives the total. Trade-off: a long-running process (like `generate_traffic.py`) that started before the selected range is counted in full. In production you would use one long-running process and `rate()`/`increase()`. The same pattern is used in every panel of the dashboard.

**One request, step by step:** open any trace from Lesson 1. The timing bars are the same story for a single request.

## Exercise

1. Change `0.95` to `0.5` in the query above (the median). How far is the median from the p95 for `recommend_pizza`?
2. Which step would you optimize first to make the agent faster: the tools or the LLM calls? Use the dashboard to justify it.
3. Bonus: in Tempo, find the slowest agent run with `{name="invoke_agent pizza-agent" && duration > 5s}`. What made it slow?

Previous: [Lesson 1](01-first-trace.md) · Next: [Lesson 3 — Errors](03-errors.md)
