<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/spanzo-dark.svg">
    <img src="docs/assets/spanzo-light.svg" alt="Spanzo, a round orange lizard with head spikes and one tooth sticking out" width="160">
  </picture>
</p>

<h1 align="center">pizza-agent</h1>
<p align="center"><b>First steps in AI observability with Grafana</b><br>
Meet Spanzo, the lizard who reads every span.</p>

A tiny Python AI agent that recommends pizzas, instrumented with **OpenTelemetry** and watched in a local **Grafana**. It asks an LLM what to do, calls the [QuickPizza](https://github.com/grafana/quickpizza) API as a tool, and sends traces and metrics that follow the **OpenTelemetry GenAI semantic conventions**. Everything runs on your machine with one `docker compose up`, and it costs **zero**: the LLM is Groq's free plan. If you write Python but have never touched OpenTelemetry or Grafana, this repo is for you: five short lessons, one per signal, each with "click here in Grafana" steps and an exercise.

![Agent trace in Grafana Tempo: invoke_agent → chat → execute_tool → chat](screenshots/01-agent-trace.png)

## What changes when you observe an agent

| Signal | Classic service | LLM or agent system | Lesson |
|---|---|---|---|
| Structure | HTTP and DB spans | + `invoke_agent`, `chat`, `execute_tool` spans | [1 · First trace](docs/01-first-trace.md) |
| Latency | Request p95 | + duration of each step | [2 · Latency](docs/02-latency.md) |
| Errors | 5xx and exceptions | + failing tool calls, rate limits (429) | [3 · Errors](docs/03-errors.md) |
| Cost | CPU and memory | + input and output tokens per call | [4 · Cost](docs/04-cost.md) |
| Quality | — | + evaluation scores (`gen_ai.evaluation.result`): a 200 OK can still be wrong | [5 · Quality](docs/05-quality.md) |

All five signals live in one auto-provisioned dashboard:

![Pizza Agent dashboard with latency, errors, cost, structure and quality rows](screenshots/02-dashboard.png)

## Architecture

```text
┌──────────────┐  chat (OpenAI SDK)   ┌──────────────┐
│ pizza-agent  │ ───────────────────► │  Groq API    │
│  (Python,    │ ◄─────────────────── │  (free plan) │
│   on host)   │                      └──────────────┘
│              │
│  tools ──────┼── HTTP + traceparent ──► quickpizza :3333   (container)
│              │                              │ OTLP
│  OTel SDK ───┼── OTLP HTTP :4318 ──►  lgtm  ◄┘             (container)
└──────────────┘                     (Collector → Tempo / Prometheus / Loki)
                                              │
                                       Grafana :3000
```

- **pizza-agent** — a hand-written tool-calling loop (no agent framework, ~300 lines in [`src/pizza_agent/`](src/pizza_agent/)), so every span is explicit.
- **QuickPizza** — Grafana Labs' demo pizza API, run from its published image. It continues the agent's trace.
- **otel-lgtm** — one container with the OpenTelemetry Collector, Tempo (traces), Prometheus (metrics), Loki (logs) and Grafana.

## Quickstart

You need [Docker](https://docs.docker.com/get-docker/) (with Compose), [uv](https://docs.astral.sh/uv/getting-started/installation/) and a free [Groq](https://console.groq.com/) account (no credit card).

**1. Clone**

```bash
git clone https://github.com/nemofromdreamland/pizza-agent.git
cd pizza-agent
```

**2. Create your `.env`**

```bash
cp .env.example .env
```

Open `.env` and fill in two values:

- `GROQ_API_KEY` — create one at <https://console.groq.com/keys>.
- `QUICKPIZZA_TOKEN` — **any** 16 characters, e.g. `abcdefgh12345678`. QuickPizza accepts any token of that length.

`.env` is in `.gitignore`. Never commit it and never paste it in screenshots.

**3. Start the backend**

```bash
docker compose up -d
```

This starts Grafana on <http://localhost:3000> (login `admin` / `admin`) and QuickPizza on <http://localhost:3333>. The **Pizza Agent — observability** dashboard is provisioned automatically. Image versions are pinned in [`docker-compose.yaml`](docker-compose.yaml).

> The `otel-lgtm` container has no volume: `docker compose down` deletes all traces and metrics. That is fine for learning; just run the agent again.

**4. Ask for a pizza**

```bash
uv sync
uv run pizza-agent "Vegetarian pizza, max 600 kcal per slice"
```

You get the recommended pizza and why it fits, plus a summary line like `[iterations: 2 | tools: recommend_pizza | eval: vegetarian=pass, calories=pass, faithfulness=pass]`.

**5. See it in Grafana**

Open <http://localhost:3000> → Menu (☰) → **Explore** → data source **Tempo** → **TraceQL**, and run `{resource.service.name="pizza-agent"}`. Click a trace ID. Then start [Lesson 1](docs/01-first-trace.md).

### Fill the dashboard (optional)

One request draws a trace; a dashboard needs many. The traffic generator runs the scenarios in [`prompts.yaml`](prompts.yaml) (happy path, rating, impossible restrictions, invalid token, ambiguous requests):

```bash
uv run python scripts/generate_traffic.py --count 15 --interval 20  # 15 agent runs, one every 20 s, cycling the scenarios
uv run python scripts/generate_traffic.py --burst                   # parallel requests to trigger Groq 429s
```

Each agent run makes a few LLM calls and uses your Groq free-plan quota (per-minute and per-day limits). The 20-second interval keeps a normal run under the per-minute token limit.

### Run the tests

```bash
uv run pytest
```

Tests mock every HTTP call: no Docker, no Groq key needed.

## Project layout

```text
src/pizza_agent/      agent loop, tools, QuickPizza client, evaluator, telemetry setup
docs/                 the five lessons
dashboards/           the Grafana dashboard JSON (auto-provisioned)
grafana/provisioning/ tells Grafana where to find the dashboard
scripts/              traffic generator, optional screenshot script (Playwright)
tests/                pytest suite
SPEC.md               the specification this project was built from
```

## Built with Spec-Driven Development

This repo was built with [Claude Code](https://claude.com/claude-code) following a spec. [`SPEC.md`](SPEC.md) holds the requirements, the design, the task list (ticked as each task was done) and a decision log with every surprise found along the way: instrumentor bugs, histogram buckets that lied, a Groq quirk with `null` tool arguments. [`CLAUDE.md`](CLAUDE.md) points the AI assistant to it. Read the decision log if you want to see what real instrumentation work looks like.

## Future lessons

- Expose the tools as an **MCP** server and observe MCP client/server spans.
- **Streaming**, to measure time-to-first-chunk.
- Load test the agent with **k6**.

## Credits

- Inspired by the talk **"Do dashboard ao agente — AI in observability, practical and down to earth"** by **Tiago (Grafana Labs)** at [Grafana & Friends São Paulo](https://www.meetup.com/pt-br/grafana-and-friends-sao-paulo/events/317174867/), 2026-11-28. The five-signal table above comes from that talk.
- [QuickPizza](https://github.com/grafana/quickpizza) and [`grafana/otel-lgtm`](https://github.com/grafana/docker-otel-lgtm) by Grafana Labs.
- [OpenTelemetry](https://opentelemetry.io/) and its [GenAI semantic conventions](https://github.com/open-telemetry/semantic-conventions-genai).
- LLM served by [Groq](https://groq.com/) (free plan).
- Spanzo is an original character made for this project.

This is a community learning project, not an official Grafana Labs project.

## License

[MIT](LICENSE)
