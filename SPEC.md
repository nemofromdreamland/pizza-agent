# Pizza Agent — Specification (SDD)

> Educational project inspired by the talk **"Do dashboard ao agente — AI in observability, practical and down to earth"** (Tiago, Grafana Labs) at **Grafana & Friends São Paulo — 2026-11-28**.
>
> Goal: a simple Python agent that uses the **QuickPizza** API as a tool, instrumented with the **OpenTelemetry GenAI semantic conventions**, with traces and metrics visualized in a local **Grafana**. Total cost: **R$ 0**.
>
> **Final deliverable: a public, educational GitHub repository** — *first steps in AI observability with Grafana* — for Python developers who have never used OpenTelemetry or Grafana. It contains the working agent, numbered lessons (one per signal in section 1), a README with the mascot **Spanzo**, and this spec as an example of Spec-Driven Development. All public content is in **English**.

---

## 0. How Claude Code must use this document

This project follows **Spec-Driven Development (SDD)**. This file is the source of truth.

**Mandatory flow**

1. **Spec** (sections 1–4) → the *what* and *why*. Do not change without the user's approval.
2. **Design** (sections 5–7) → the *how*. You may propose changes, but ask before applying them.
3. **Tasks** (section 8) → execute **one task at a time**, in order.
4. **Implementation** → only code that serves an existing task.

**Rules**

- Before starting a task, read the requirements (`FR-xx` / `NFR-xx`) it references.
- When done, tick the checkbox `[x]`, run the tests, and show how to verify the done criterion.
- If something in the spec is ambiguous or wrong, **stop and ask**; do not invent requirements.
- Items marked ⚠️ **VALIDATE** are assumptions: confirm them at the source (running containers, API responses, OTel docs) before depending on them, then update this file with what you found.
- **Zero cost (NFR-01) is non-negotiable:** no paid dependency, service or API. When in doubt, ask.
- **Git and GitHub:** the project uses a local git repository. `.env` must be in `.gitignore` and never committed. Creating the public GitHub repository (via `gh`) and pushing happen **only** in the dedicated final task (section 8), after the security checklist passes. Never push before that task.
- **Keep secrets out of the repository and images:** API keys and tokens live only in `.env` and must never appear in terminal output, logs, screenshots, commits or lessons.
- Record relevant decisions in section 10 (Decision log).

**Teaching mode (mandatory)**

Assume the person working with Claude Code (the author or anyone who clones the repository) is seeing **observability and Grafana for the first time**. This project is about learning. For every task:

1. **Before** starting, explain in 2–4 sentences what you are about to do and **why** it matters, in plain language. Link it to a concept from the glossary (section 13) and, when possible, to a row of the table in section 1.
2. **During** the task, keep code small and commented where a beginner would get lost (especially in `telemetry.py` and `agent.py`).
3. **After** finishing, give a short "What just happened" summary:
   - what was built or changed;
   - the concept it demonstrates;
   - **where to see it in Grafana** (exact clicks: menu → Explore → data source → what to type/filter);
   - one question the user can try to answer by looking at the data.
4. Never assume prior knowledge of OpenTelemetry, Prometheus, Tempo, Loki, PromQL, TraceQL or Docker. Define any new term the first time it appears.
5. Prefer analogies over jargon, then show the real term.
6. If the user asks "why?", stop and explain before moving on.

Explanations go to the user **in the language they write in** (the author uses Brazilian Portuguese); code, comments, file names, lessons, README and this spec stay in English.

---

## 1. Context

The talk showed that observing an LLM/agent system changes the classic signals:

| Signal | Classic service | LLM or agent system |
|---|---|---|
| Latency | Request p95 | + duration of each step (and time-to-first-chunk) |
| Errors | 5xx and exceptions | + failing tool calls; wrong answer with status 200 |
| Cost | CPU and memory | + input and output tokens per call |
| Structure | HTTP and DB spans | + `invoke_agent`, `chat`, `execute_tool` and MCP spans |
| Quality | — | + evaluation scores (`gen_ai.evaluation.result`) |

This project implements **every row of that table** in a small, reproducible example, and teaches each row in its own lesson.

---

## 2. Zero-cost constraint

| Component | Choice | Cost |
|---|---|---|
| LLM | **Groq** Free Plan (OpenAI-compatible API, no credit card) | R$ 0 |
| Target app | **QuickPizza** via the published image `ghcr.io/grafana/quickpizza-local` | R$ 0 |
| Observability | **`grafana/otel-lgtm`** image (OTel Collector, Prometheus, Tempo, Loki, Grafana) | R$ 0 |
| Language/tools | Python 3.11+, `uv`, Docker | R$ 0 |
| Instrumentation | OpenTelemetry SDK + `opentelemetry-instrumentation-openai-v2` | R$ 0 |

**Do not use:** Grafana Cloud, paid OpenAI/Anthropic APIs, LangSmith, or any billed SaaS.

---

## 3. Requirements

### 3.1 Functional

- **FR-01 — Natural-language request.** The user runs `pizza-agent "<request>"` and gets an answer with the recommended pizza and the reason.
- **FR-02 — Tool `recommend_pizza`.** Calls `POST /api/pizza` with optional restrictions: `maxCaloriesPerSlice`, `mustBeVegetarian`, `excludedIngredients`, `excludedTools`, `minNumberOfToppings`, `maxNumberOfToppings`, `customName`.
- **FR-03 — Tool `rate_pizza`.** Calls `POST /api/ratings` with `stars` (1–5) and `pizza_id`.
- **FR-04 — Tool `list_ingredients`.** Calls `GET /api/ingredients/{type}` (`olive_oil`, `tomato`, `mozzarella`, `topping`).
- **FR-05 — Agent loop.** The LLM decides which tools to call (tool calling). Limit of **5 iterations** per request to avoid infinite loops.
- **FR-06 — Quality evaluation.** After each recommendation, check **deterministically** whether the pizza respects the requested restrictions (vegetarian, calories, number of toppings, excluded ingredients) and record the result in telemetry.
- **FR-07 — Traffic generator.** Script that runs N requests from a `prompts.yaml` file, including error scenarios, to populate the dashboard.
- **FR-08 — Dashboard.** Grafana dashboard with panels for the 5 rows of the table in section 1.
- **FR-09 — Screenshots.** PNG images in `screenshots/` that illustrate the README and the lessons (section 7.2). No fixed number; `scripts/take_screenshots.py` (optional) can regenerate them.
- **FR-10 — Lessons.** Numbered Markdown lessons in `docs/` (e.g. `docs/01-first-trace.md` … `docs/05-quality.md`), one per signal row of section 1. Each lesson has: the concept in plain language, how the code implements it, **where to click in Grafana**, at least one screenshot, and an exercise.
- **FR-11 — README and mascot.** `README.md` with the mascot **Spanzo** at the top, a one-paragraph pitch, the 5-signal table, architecture diagram, quickstart, links to the lessons, and credits (talk speaker + talk + event link, no photos; QuickPizza and `otel-lgtm` by Grafana Labs). Spanzo is an **original** round, matte lizard-ball in warm orange/yellow (same style as the author's MIA mascot) with spikes on its head and one little tooth sticking out of its mouth, hand-made as SVG with light and dark variants (`<picture>` + `prefers-color-scheme`). It must not copy any company's mascot or logo.
- **FR-12 — Repository hygiene.** MIT `LICENSE`, `.gitignore` (at least `.env`, `.venv/`, `.pytest_cache/`, `__pycache__/`), and a public GitHub repository created in the final task.

### 3.2 Non-functional

- **NFR-01 — Zero cost** (section 2).
- **NFR-02 — Standard telemetry.** Use span names and attributes from the OTel GenAI semantic conventions. Since the spec is in **Development** status, pin versions in `pyproject.toml`/`uv.lock`.
- **NFR-03 — Privacy.** Do not capture message content by default (`OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=NO_CONTENT`). It may be turned on only for a demo screenshot, with harmless prompts.
- **NFR-04 — Rate-limit resilience.** Handle Groq `429 Too Many Requests` with retry and backoff. The error must be visible in the trace.
- **NFR-05 — Simplicity.** No agent framework (no LangChain/CrewAI). The loop is hand-written so the spans are explicit and didactic. Target: ~300 lines in `src/`.
- **NFR-06 — Fast setup.** From an empty folder to the first trace in Grafana in ≤ 15 minutes, with a single `docker compose up`.
- **NFR-07 — Testable.** Unit tests for the tools (mocked HTTP) and for the evaluator.
- **NFR-08 — Screenshot-ready.** Readable names (`pizza-agent`, `recommend_pizza`), Grafana dark theme, no secrets, no unrelated noise on screen.
- **NFR-09 — Reproducible for learners.** Docker images pinned to exact version tags (no `:latest`), and the dashboard **auto-provisioned** by `docker compose up` (Grafana provisioning), so a learner never imports anything by hand.

### 3.3 Acceptance criteria (global)

- [x] One request produces, in Tempo, a trace with the tree in section 5.3.
- [x] The agent trace **continues** into QuickPizza's spans (W3C Trace Context propagation). ⚠️ **VALIDATE** (nice to have; not a blocker)
- [x] The dashboard shows per-step latency, failing tool calls, input/output tokens, and evaluation pass rate.
- [x] At least one "wrong answer with status 200" case is caught by the evaluator.
- [x] Both images in section 7.2 exist in `screenshots/` and contain no keys or tokens.
- [x] A fresh clone + `.env` + `docker compose up` shows the dashboard without manual import (NFR-09).
- [x] Every lesson in `docs/` exists and is linked from the README (FR-10, FR-11).
- [x] No secret in the git history (`.env` never committed) before the first push (FR-12).

---

## 4. Out of scope

- CI (GitHub Actions), CONTRIBUTING guide, issue templates.
- Translations of the public content (English only).
- Web UI or interactive chat (CLI only).
- Memory across runs, RAG, multi-agent.
- MCP server, streaming and load testing in the first release (future lessons, section 8).
- Cloud deployment.
- LLM-as-judge evaluation (future idea; uses tokens).

---

## 5. Technical design

### 5.1 Architecture

```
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

- A local `docker-compose.yaml` (written by Claude Code, ~20 lines) runs two published images: `grafana/otel-lgtm` and `ghcr.io/grafana/quickpizza-local`. No repository is cloned.
- `otel-lgtm` exposes `3000` (Grafana), `4317` (OTLP gRPC) and `4318` (OTLP HTTP). Grafana login: `admin` / `admin`.
- QuickPizza sends its own telemetry to `http://lgtm:4318` through `QUICKPIZZA_OTLP_ENDPOINT`. ✅ **Validated 2026-11-30:** traces with `service.name=quickpizza` appear in Tempo.
- The agent runs **on the host** and sends OTLP to `http://localhost:4318`.

Reference `docker-compose.yaml` (original sketch; the real file pins exact tags (T20), mounts the dashboard (T21) and sets `QUICKPIZZA_TRUST_CLIENT_TRACEID` (T10)):

```yaml
services:
  lgtm:
    image: grafana/otel-lgtm:0.41.2
    ports: ["3000:3000", "4317:4317", "4318:4318"]
  quickpizza:
    image: ghcr.io/grafana/quickpizza-local:0.15.32
    ports: ["3333:3333"]
    environment:
      QUICKPIZZA_OTLP_ENDPOINT: http://lgtm:4318
    depends_on: [lgtm]
```

### 5.2 Local folder layout

```
pizza-agent/
├── SPEC.md                  # this file
├── CLAUDE.md                # points to SPEC.md (section 0)
├── docker-compose.yaml
├── pyproject.toml           # uv; pinned versions
├── .env.example
├── .env                     # never shown in screenshots
├── prompts.yaml             # traffic generator scenarios
├── src/pizza_agent/
│   ├── __main__.py          # CLI: pizza-agent "<request>"
│   ├── config.py            # reads .env
│   ├── telemetry.py         # OTel setup (traces, metrics, logs) + instrumentors
│   ├── agent.py             # tool-calling loop + invoke_agent span
│   ├── tools.py             # recommend_pizza, rate_pizza, list_ingredients
│   ├── quickpizza.py        # QuickPizza HTTP client (httpx)
│   └── evaluator.py         # deterministic checks (FR-06)
├── scripts/
│   ├── generate_traffic.py  # FR-07
│   └── take_screenshots.py  # optional, FR-09 (Playwright)
├── dashboards/
│   └── pizza-agent.json     # FR-08, auto-provisioned into Grafana (T21)
├── grafana/provisioning/dashboards/
│   └── pizza-agent.yaml     # Grafana provisioning provider (T21)
├── screenshots/             # FR-09 final deliverable
└── tests/
    ├── fixtures/pizza.json
    ├── test_agent.py
    ├── test_evaluator.py
    ├── test_quickpizza.py
    ├── test_smoke.py
    ├── test_telemetry.py
    ├── test_tools.py
    └── test_traffic.py
```

### 5.3 Span model

```
invoke_agent pizza-agent                 (INTERNAL, manual)
├── chat <model>                         (CLIENT, openai-v2 instrumentor)
├── execute_tool recommend_pizza         (INTERNAL, manual)
│   └── POST                             (CLIENT, httpx instrumentor)
│       └── [QuickPizza spans]           (SERVER, if propagation works)
├── chat <model>
└── (event) gen_ai.evaluation.result     (on invoke_agent or execute_tool)
```

**Minimum attributes** (check current names in `open-telemetry/semantic-conventions-genai` ⚠️ **VALIDATE**):

| Span | Attributes |
|---|---|
| `invoke_agent` | `gen_ai.operation.name=invoke_agent`, `gen_ai.agent.name=pizza-agent`, `gen_ai.provider.name=groq`, `gen_ai.request.model`, `gen_ai.conversation.id` |
| `chat` | set by the instrumentor: `gen_ai.operation.name`, `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.response.finish_reasons` |
| `execute_tool` | `gen_ai.operation.name=execute_tool`, `gen_ai.tool.name`, `gen_ai.tool.call.id`, `gen_ai.tool.type=function`, `error.type` (on failure) |

⚠️ **VALIDATE:** since the client is the OpenAI SDK pointed at Groq, the instrumentor may record the provider as `openai`. If so, log it in section 10 and make sure `gen_ai.provider.name=groq` is set at least on the `invoke_agent` span.

### 5.4 Metrics

| Metric | Source | Dashboard use |
|---|---|---|
| `gen_ai.client.token.usage` (histogram) | instrumentor | Cost: input/output tokens per model |
| `gen_ai.client.operation.duration` (histogram) | instrumentor | `chat` latency |
| `pizza_agent.tool.calls` (counter; attrs `gen_ai.tool.name`, `outcome=ok\|error`) | manual | Tool errors |
| `pizza_agent.tool.duration` (histogram; attr `gen_ai.tool.name`) | manual | Per-step latency |
| `pizza_agent.evaluation` (counter; attrs `evaluation.name`, `result=pass\|fail`) | manual | Quality |
| `pizza_agent.llm.rate_limited` (counter, no attrs; Prometheus `pizza_agent_llm_rate_limited_total`) | manual (T15) | Errors: count of 429s |

In Prometheus, names become `snake_case` with suffixes. ✅ **Validated 2026-11-30 (T12):** `pizza_agent_tool_calls_total`, `pizza_agent_tool_duration_seconds_{bucket,sum,count}`, `gen_ai_client_token_usage_{bucket,sum,count}`, `gen_ai_client_operation_duration_seconds_{bucket,sum,count}`; `pizza_agent_evaluation_total` appears once the evaluator records (T13). Labels use `_` (e.g. `gen_ai_tool_name`, `outcome`). Every CLI run is a new `service_instance_id`, so queries must aggregate: `sum by (...) (increase(...[$__range]))`.

### 5.5 Evaluator (FR-06)

Input: restrictions the LLM sent in the tool call + the `POST /api/pizza` response.
Checks (each one produces `pass/fail`):

1. `vegetarian` — if `mustBeVegetarian=true`, every ingredient is vegetarian.
2. `calories` — calories per slice ≤ `maxCaloriesPerSlice`.
3. `toppings` — topping count between `min` and `max`.
4. `excluded` — no item from `excludedIngredients` is present.
5. `faithfulness` — the LLM's final answer names the **same pizza** the API returned (catches hallucination = "wrong answer with status 200").

✅ **Validated 2026-11-30** (sample in `tests/fixtures/pizza.json`). Response shape:

```json
{
  "pizza": {
    "id": 8,
    "name": "An Early Fungi e Olive",
    "dough": {"ID": 3, "name": "Stuffed", "caloriesPerSlice": 300},
    "ingredients": [{"ID": 21, "name": "Roasted red peppers", "caloriesPerSlice": 50, "vegetarian": true}, "..."],
    "tool": "Scissors"
  },
  "calories": 575,
  "vegetarian": true
}
```

Notes for the evaluator:
- `ingredients` mixes the base (olive oil, tomato, mozzarella) with the toppings, and has **no type field**. To count toppings, match names against `GET /api/ingredients/topping`.
- Top-level `calories` is the sum of the ingredients' `caloriesPerSlice` **without the dough** (575 here; with dough it would be 875). The `calories` check compares this field with `maxCaloriesPerSlice`, as the server does.
- `vegetarian` (top level) and `ingredients[].vegetarian` both exist; the `vegetarian` check uses the per-ingredient flags (independent from the server's own summary).
- `pizza.name` is the value the `faithfulness` check looks for in the LLM's final answer.
- Request body fields used: `maxCaloriesPerSlice`, `mustBeVegetarian`, `excludedIngredients`, `excludedTools`, `maxNumberOfToppings`, `minNumberOfToppings`, `customName`. An empty body `{}` also works.

### 5.6 Configuration (`.env.example`)

```env
GROQ_API_KEY=
GROQ_BASE_URL=https://api.groq.com/openai/v1
GROQ_MODEL=                     # pick a model with good tool calling in the Groq console
QUICKPIZZA_URL=http://localhost:3333
QUICKPIZZA_TOKEN=               # 16 characters; see section 9
OTEL_SERVICE_NAME=pizza-agent
OTEL_RESOURCE_ATTRIBUTES=service.namespace=pizza-agent
OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318
OTEL_EXPORTER_OTLP_PROTOCOL=http/protobuf
OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=NO_CONTENT
OTEL_SEMCONV_STABILITY_OPT_IN=gen_ai_latest_experimental
```

### 5.7 Dependencies (Python)

`openai`, `httpx`, `python-dotenv`, `pyyaml`, `opentelemetry-sdk`, `opentelemetry-exporter-otlp-proto-http`, `opentelemetry-instrumentation-openai-v2`, `opentelemetry-instrumentation-httpx`, `pytest`, `respx` (httpx mocking). Optional: `playwright` (screenshots). All free and open source.

---

## 6. Traffic generator scenarios (`prompts.yaml`)

| Scenario | Example | Expected signal |
|---|---|---|
| Happy path | "Vegetarian pizza, max 600 kcal per slice" | full trace, eval pass |
| With rating | "...and give it 5 stars" | `execute_tool rate_pizza` |
| Impossible restriction | "max 10 kcal per slice" | tool error or eval fail |
| Invalid token | run with a wrong `QUICKPIZZA_TOKEN` | `execute_tool` with `error.type` (401) |
| Rate limit | run in a burst | `429` + retries visible in the trace |
| Ambiguous | "surprise me" | more loop iterations |

Prompts may be in Portuguese or English; pick one language and keep it consistent across screenshots.

---

## 7. Dashboard and screenshots

### 7.1 Dashboard

One row per signal from section 1:

1. **Latency** — p95 of `chat` and p95 of each tool (time series).
2. **Errors** — tool calls with `outcome=error` per tool; count of 429s.
3. **Cost** — input vs. output tokens per minute; tokens per request. Show "cost: R$ 0 (Groq free)" as a text panel, but keep the token panels (that is what production would cost).
4. **Structure** — Tempo traces panel filtered by `resource.service.name="pizza-agent"`.
5. **Quality** — pass rate per evaluator check (stat + bar gauge).

Built in the Grafana UI; JSON export kept in `dashboards/` only as a backup. *(T15: created through the Grafana HTTP API `POST /api/dashboards/db` instead, with user approval; `dashboards/pizza-agent.json` is the exact JSON that was posted, uid `pizza-agent`. It can still be edited in the UI.)* *(T21: the file is now auto-provisioned on `docker compose up`; it is the source of truth, UI edits are lost on restart unless exported back to the file.)*

### 7.2 Shot list (FR-09)

The two base images below are used in the README. Lessons may add more images (one or more per lesson), following the same guidelines.

| # | File | What it shows | Matches talk slide |
|---|---|---|---|
| 1 | `01-agent-trace.png` | Tempo trace view: the tree `invoke_agent → chat → execute_tool → chat` with timing bars, and the `chat` span expanded showing `gen_ai.operation.name`, `gen_ai.usage.input_tokens` and `gen_ai.usage.output_tokens` | "Um trace de agente com GenAI semconv" (structure + cost) |
| 2 | `02-dashboard.png` | Full dashboard with the 5 rows: latency, errors, cost, structure, quality. The errors and quality panels must show at least one failure (tool error / evaluation fail) so the "wrong answer with status 200" story is visible | "Observando o próprio agente: o que muda" table |

Guidelines: Grafana dark theme, browser at 1600×900 or similar, zoom so text is readable on a phone, crop the browser chrome, no `.env` content anywhere. For image 1, pick a trace from the happy-path scenario so the tree is clean.

---

## 8. Tasks

### Phase 0 — Setup
> **What this teaches:** what an observability backend is (Collector, Tempo, Prometheus, Loki, Grafana), and that a real app (QuickPizza) already emits telemetry you can explore. First look at Grafana Explore.

- [x] **T01** Write `docker-compose.yaml` (section 5.1) and run `docker compose up -d`. *Done:* `localhost:3333` (QuickPizza) and `localhost:3000` (Grafana) respond; QuickPizza traces appear in Tempo. ⚠️ **VALIDATE** `QUICKPIZZA_OTLP_ENDPOINT`.
- [x] **T02** Find out how to get a valid `QUICKPIZZA_TOKEN` and the `POST /api/pizza` response format; save fixture in `tests/fixtures/pizza.json`. Update sections 5.5 and 9. *(FR-02, FR-06)*
- [x] **T03** Create a Groq account (Free Plan), pick a model with tool calling, fill in `.env`. Record the model in section 10.
- [x] **T04** Scaffold the project with `uv` (layout 5.2, `pyproject.toml`, `.env.example`, `CLAUDE.md`). *(NFR-05)*

### Phase 1 — Agent without telemetry
> **What this teaches:** what an "agent" really is (an LLM in a loop that can call functions), and why it is a black box when nothing is instrumented: if it is slow or wrong, you cannot tell why.

- [x] **T05** `quickpizza.py`: httpx client with the 3 calls + tests with `respx`. *(FR-02, FR-03, FR-04, NFR-07)*
- [x] **T06** `tools.py`: JSON schemas for tool calling + functions. *(FR-02–04)*
- [x] **T07** `agent.py` + `__main__.py`: loop with 5-iteration limit and 429 retry. *Done:* `uv run pizza-agent "vegetarian pizza"` answers. *(FR-01, FR-05, NFR-04)*

### Phase 2 — Traces
> **What this teaches:** traces and spans; automatic vs. manual instrumentation; semantic conventions (why everyone uses the same attribute names); reading a trace waterfall in Tempo. This phase produces image 1.

- [x] **T08** `telemetry.py`: TracerProvider + MeterProvider + LoggerProvider with OTLP HTTP; enable openai-v2 and httpx instrumentors. *Done:* `chat` span shows up in Tempo.
- [x] **T09** Manual `invoke_agent` and `execute_tool` spans with the attributes in 5.3. *Done:* tree from 5.3 visible in Tempo. *(NFR-02)*
- [x] **T10** *(nice-to-have, not shown in the images)* Check context propagation into QuickPizza spans. Record the result in section 10. ⚠️ **VALIDATE**
- [x] **T11** Check and, if needed, fix `gen_ai.provider.name=groq`. *(section 5.3)*

### Phase 3 — Metrics, quality and dashboard
> **What this teaches:** metrics (counter vs. histogram), percentiles like p95, basic PromQL, why a 200 OK can still be a failure (evaluation), and building dashboard panels. This phase produces image 2.

- [x] **T12** Manual metrics from 5.4. *Done:* series appear in Prometheus (Explore).
- [x] **T13** `evaluator.py` with the 5 checks + tests + `gen_ai.evaluation.result` event/attribute. *(FR-06, NFR-07)*
- [x] **T14** `scripts/generate_traffic.py` + `prompts.yaml` with the scenarios in section 6. *(FR-07)*
- [x] **T15** Build the dashboard in Grafana; export JSON to `dashboards/`. *(FR-08)*

### Phase 4 — Images
> **What this teaches:** generating realistic traffic, and telling a story with telemetry.

- [x] **T16** Run the traffic generator so every panel and scenario has data.
- [x] **T17** Capture the two images in 7.2 into `screenshots/` (manually, or with `scripts/take_screenshots.py` using Playwright headless against `localhost:3000`). *(FR-09, NFR-08)*
- [x] **T18** Review both images: no secrets, matches section 7.2. Tick the acceptance criteria in 3.3. *(Done, see section 10.)*

### Phase 5 — Public educational repository
> **What this teaches:** making an observability setup reproducible for others (pinned versions, provisioning as code), and keeping secrets out of git.

- [x] **T19** Create `.gitignore` (FR-12), run `git init`, and confirm with `git status` that `.env` is ignored. No commit with secrets, no remote yet.
- [x] **T20** Pin the Docker images in `docker-compose.yaml` to the exact versions currently running (⚠️ **VALIDATE** the tags against the running containers / registries). *(NFR-09)*
- [x] **T21** Auto-provision the Grafana dashboard: mount `dashboards/pizza-agent.json` + a provisioning YAML into `otel-lgtm` (⚠️ **VALIDATE** the provisioning paths inside the image and the data source UIDs). *Done:* `docker compose down && docker compose up -d` shows the dashboard without manual import. *(NFR-09)*
- [x] **T22** Draw Spanzo (SVG, light + dark) in `docs/assets/`. Show the user a preview before finalizing. *(FR-11)*
- [x] **T23** Write the lessons in `docs/` (FR-10), one per signal, reusing/adding screenshots.
- [x] **T24** Write `README.md` and `LICENSE` (MIT). *(FR-11, FR-12)*
- [x] **T25** Security checklist: `.env` never in history (`git log --all -- .env` empty), secret scan of tracked files and images, `.env.example` has no values. *(FR-12)*
- [x] **T26** With the user's go-ahead, create the public GitHub repository with `gh` and push. *(FR-12)*

### Phase 6 — Maintenance
- [x] **T27** Fix the bugs found in the post-release review: toppings loop (prompt), `error.type` as a class from the openai-v2 instrumentor, QuickPizza connection errors, evaluation after an unfinished loop, non-dict error bodies, `stars=true`. *(FR-01, FR-05, FR-06, NFR-02)*
- [x] **T28** Run 10 new test requests (one per situation, English prompts, each run once) and recapture `screenshots/01-agent-trace.png` and `02-dashboard.png`; sync README/lessons, security check as in T25. *(FR-09, NFR-08, FR-12)*

- [x] **T29** Fix second-review findings: lesson 05 `faithfulness` explanation, "Tokens per minute" panel/lesson 04 caveat, wrong figures in the T28 log, misleading "Pass rate" panel description and bar gauge colors, stale SPEC 5.1/5.2 and `agent.py` comment; recapture both images so image 2 shows tool errors (7.2) and explain clock skew in lesson 01. *(FR-08, FR-09, FR-10)*

### Future lessons (to implement after the first release)
- [ ] **B01** Expose the tools as an MCP server and observe MCP client/server spans.
- [ ] **B02** Streaming to measure time-to-first-chunk.
- [ ] **B03** Load test the agent with k6.

---

## 9. Open questions

- ~~QuickPizza token.~~ Header `Authorization: Token <16 characters>`. **Any** 16-character value works for `POST /api/pizza` and `POST /api/ratings`; no registration needed. Missing token or wrong length → `401`. Registering (`POST /api/users` + `POST /api/users/token/login`) also returns a 16-character token, but it is not required. *(T02)*
- ~~`POST /api/pizza` response format.~~ See section 5.5. *(T02)*
- ~~Whether `QUICKPIZZA_OTLP_ENDPOINT` works with the `quickpizza-local` image.~~ Yes (T01).
- Current names of the `gen_ai.*` attributes and of the evaluation event (spec in Development).
- ~~Whether QuickPizza accepts an incoming `traceparent` and continues the trace.~~ Yes, with `QUICKPIZZA_TRUST_CLIENT_TRACEID=true` (T10, see section 10).
- ~~Current Free Plan limits on Groq.~~ Response headers for `openai/gpt-oss-120b`: **1000 requests/day** and **8000 tokens/minute**. One agent request is ~250–1000 tokens, so the token-per-minute limit is the one that will produce `429` in a burst (useful for NFR-04 and the rate-limit scenario). *(T03)*

---

## 10. Decision log

| Date | Decision | Reason |
|---|---|---|
| 2026-11-28 | Groq Free Plan as the LLM | Zero cost, OpenAI-compatible API, fast |
| 2026-11-28 | No agent framework | Explicit, didactic spans (NFR-05) |
| 2026-11-30 | `otel-lgtm` + `quickpizza-local` images instead of cloning QuickPizza | Zero cost, no GitHub repository, one `docker compose up` |
| 2026-11-30 | ~~No GitHub repository for this project~~ (superseded below) | Final deliverable was images for a LinkedIn post |
| 2026-11-30 | Spec written in English | User preference |
| 2026-11-30 | `QUICKPIZZA_OTLP_ENDPOINT=http://lgtm:4318` confirmed working; compose from 5.1 used as-is | Validated in T01: QuickPizza traces visible in Tempo |
| 2026-11-30 | `QUICKPIZZA_TOKEN` = random 16-character string, kept only in `.env`; no user registration | Validated in T02: any 16-char token gets `200`/`201`; other lengths get `401` (useful for the "invalid token" scenario in section 6) |
| 2026-11-30 | Evaluator uses top-level `calories` and topping names from `GET /api/ingredients/topping` | Validated in T02: `calories` excludes dough; `ingredients` has no type field |
| 2026-11-30 | LLM model: `openai/gpt-oss-120b` on Groq | Tested in T03 with a `recommend_pizza` tool: `gpt-oss-120b`, `gpt-oss-20b` and `qwen/qwen3.8-27b` all returned correct tool calls in ~0.5 s with the same limits; picked the largest model for more reliable loops. `gpt-oss-20b` is the fallback |
| 2026-11-30 | Exact pins (`==`) in `pyproject.toml` + `uv.lock`; Python 3.13 locally (`requires-python >=3.11`); hatchling build | NFR-02; versions locked in T04: `opentelemetry-sdk 1.45.2`, `opentelemetry-instrumentation-openai-v2 2.4b0`, `opentelemetry-instrumentation-httpx 0.66b2`, `openai 3.60.0` |
| 2026-11-30 | `tools.py`: OpenAI-format schemas (`additionalProperties: false`) + `run_tool(client, name, arguments)` dispatcher; invalid calls raise `ToolError`, HTTP failures raise `QuickPizzaError`; `list_ingredients` returns `{type, ingredients}` | T06: every tool returns a JSON object; errors stay visible for the agent loop (T07) and `error.type` on `execute_tool` (T09) |
| 2026-11-30 | Agent loop: OpenAI SDK with `max_retries=0` + hand-written 429 retry (3 retries; honors `retry-after`, else 1/2/4 s, max 30 s); tool errors are sent back to the LLM as `{"error": ...}` instead of crashing | T07: each retry will be its own visible `chat` span (NFR-04); the LLM can recover or explain failures |
| 2026-11-30 | Pin `opentelemetry-util-genai==1.1b0` | T08: `openai-v2 2.4b0` (latest) requires `util-genai>=0.4b0` with no upper bound, but `util-genai>=1.2b0` removed `opentelemetry.util.genai.instruments` -> `ImportError`. 1.1b0 is the last release that still has it |
| 2026-11-30 | `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=NO_CONTENT` (was `false`) | T08: `util-genai` now accepts only `NO_CONTENT`, `SPAN_ONLY`, `EVENT_ONLY`, `SPAN_AND_EVENT`; `false` logged a warning and fell back to `NO_CONTENT`. Same privacy behavior (NFR-03). Updated `.env`, `.env.example`, section 5.6; NFR-03 text updated after user approval (T09 session) |
| 2026-11-30 | Metric export interval 5 s; providers flushed via `shutdown_telemetry()` at CLI exit | T08: short CLI runs would otherwise exit before data is sent |
| 2026-11-30 | Validated: `chat openai/gpt-oss-120b` span (CLIENT) has `gen_ai.operation.name`, `gen_ai.request.model`, `gen_ai.usage.input_tokens`/`output_tokens`, `gen_ai.response.finish_reasons`; no message content. **`gen_ai.provider.name=openai`** (as predicted in 5.3, handled in T11). Each `chat`/`POST` is still its own root trace until `invoke_agent` exists (T09) | T08 |
| 2026-11-30 | Manual spans in `agent.py`: `invoke_agent pizza-agent` (INTERNAL, wraps `run()`) and `execute_tool <name>` (INTERNAL, per tool call). `gen_ai.provider.name=groq` set on `invoke_agent`; `gen_ai.conversation.id` = new UUID4 per run; `error.type` = exception class name (`ToolError`, `QuickPizzaError`, `RateLimitError`…) + span status ERROR. Tracer is injectable for tests (`InMemorySpanExporter`) | T09 / NFR-02. Validated in Tempo: `chat`, `execute_tool` → `POST` are children of `invoke_agent` in one trace. QuickPizza SERVER spans not yet linked (T10) |
| 2026-11-30 | Propagation works: added `QUICKPIZZA_TRUST_CLIENT_TRACEID: "true"` to `docker-compose.yaml` (QuickPizza already exported via `QUICKPIZZA_OTLP_ENDPOINT`) | T10. Without it QuickPizza ignored `traceparent` and started its own root trace. With it, Tempo shows one trace: `invoke_agent` → `execute_tool recommend_pizza` → `POST` (httpx) → `POST /api/pizza` (quickpizza SERVER) → internal HTTP + SQL spans. No agent code change needed (httpx instrumentor injects `traceparent`) |
| 2026-11-30 | `gen_ai.provider.name=groq` on `chat` spans via `ProviderNameSpanProcessor` (`telemetry.py`): rewrites `openai` → `groq` in `on_start`. `invoke_agent` already sets `groq` (T09). Instrumentor metrics (`gen_ai.client.*`) still carry `openai` | T11. openai-v2 2.4b0 hard-codes `openai` and sets it only at span start (`util-genai` `_get_start_attributes`), so an `on_start` override sticks. Metric labels can't be fixed without patching the library; our own T12 metrics will use `groq`. Validated in Tempo: `{name=~"chat.*" && span.gen_ai.provider.name="groq"}` matches the new run |
| 2026-11-30 | T12 metrics in `agent.py` (`PizzaAgent(meter=...)`, injectable like the tracer): `pizza_agent.tool.calls` counter (`gen_ai.tool.name`, `outcome=ok\|error`), `pizza_agent.tool.duration` histogram (unit `s`, `gen_ai.tool.name`); `pizza_agent.evaluation` counter created now, recorded in T13. No `gen_ai.provider.name` label on tool metrics (tools are not LLM calls; 5.4 lists no provider attr) | T12. Validated in Prometheus after one real run; test uses `InMemoryMetricReader` |
| 2026-11-30 | Evaluator (T13): `evaluate(restrictions, response, answer, topping_names)` in `evaluator.py`. A check runs only when its restriction was requested; `faithfulness` always runs. Judged on the **last successful** `recommend_pizza` call; no recommendation → no evaluation. Topping names fetched from `GET /api/ingredients/topping` only when min/max toppings were requested (cached per agent); if that fetch fails the `toppings` check is skipped, not failed. Name matching: NFKC + unified dashes + collapsed whitespace + casefold, substring for faithfulness, equality for excluded | T13. Validated in a real run: the model writes U+202F/U+2011 inside names, so plain `casefold()` would give false faithfulness fails. One earlier real run did fail faithfulness (before the fix); it can't be told apart from a typography false negative because answers are not stored (NFR-03) |
| 2026-11-30 | Evaluation telemetry: one `gen_ai.evaluation.result` **span event** per check on `invoke_agent` (the final answer only exists there), attributes `gen_ai.evaluation.name`, `gen_ai.evaluation.score.label` (`pass`/`fail`), `gen_ai.evaluation.score.value` (1.0/0.0), `gen_ai.evaluation.explanation`; plus `pizza_agent.evaluation` counter (`evaluation.name`, `result`) | T13 / FR-06. Attribute names confirmed in the installed `opentelemetry-semconv` (`gen_ai_attributes.py`, now marked as moved to the GenAI semconv repo). Validated: Tempo TraceQL `{ event:name = "gen_ai.evaluation.result" }` finds the run; Prometheus has `pizza_agent_evaluation_total` |
| 2026-11-30 | Traffic generator (T14): `prompts.yaml` (English) with the 6 scenarios of section 6; `scripts/generate_traffic.py --count N --interval S` runs paced round-robin (one prompt per scenario per turn) in **one process** with one telemetry setup; default interval 20 s (≤ 3 runs/min ≈ 6k TPM, under Groq's 8000). `invalid_token` uses a second agent with a 9-char token (→ 401). `rate_limit` is opt-in (`--burst`: its 6 prompts at once in threads), so a normal run never hits 429 | FR-07. Validated with `--count 4`: happy (all pass), rating (`rate_pizza`), impossible (QuickPizza still returned a pizza for "max 10 kcal" → `calories=fail` with 200 OK, plus `faithfulness=fail`), invalid token (5× `recommend_pizza` error, loop hit MAX_ITERATIONS). `--burst` and `ambiguous` not run yet (saved for T16) |
| 2026-11-30 | Counters pre-initialized at 0 for every known series (3 tools × ok/error, 5 checks × pass/fail) when `PizzaAgent` is built | T14 validation: a series first scraped at N counts as +0 in `increase()`/`rate()`, so the `outcome=error` series was invisible. Remaining gap: increments before the first 5 s export of a process are still lost (minor in a long generator run; T15 should use `increase(...[$__range])`-style windows). Histograms not pre-initialized (recording 0 would add a fake observation) |
| 2026-11-30 | New counter `pizza_agent.llm.rate_limited` (no attrs, pre-initialized at 0), +1 on every `openai.RateLimitError` in `_chat()` (retried or not) | T15, user-approved. The instrumentor already sets `error.type` on failed `chat` spans and on `gen_ai.client.operation.duration`, but that histogram does not start at 0, so a `--burst` process (all 429s in its first seconds) would show 0 in `increase()` |
| 2026-11-30 | Dashboard (T15) created via Grafana HTTP API (user-approved), uid `pizza-agent`, org theme set to dark. Panels: p95 chat + p95 per tool (`histogram_quantile` over `rate(...[5m])`); tool errors per tool, 429 stat, tool error rate; tokens/min by `gen_ai_token_type`, tokens **per LLM call** (`_sum/_count`, user choice), text panel "cost: R$ 0"; Tempo table `{resource.service.name="pizza-agent" && name="invoke_agent pizza-agent"}`; overall pass-rate stat, pass rate per check, failed checks. Counters use `sum by (...) (increase(...[$__range]))`; 429 stat adds `or vector(0)` | T15. Every query validated against Prometheus/Tempo with data from earlier runs. Checks never requested (`toppings`, `excluded`) show no pass rate (0/0) until traffic exercises them |
| 2026-11-30 | T16 traffic: `--count 25 --interval 20` + one `--burst` + `--count 10` (after the bucket fix), ~150 Groq requests total (user-approved) | Every panel and scenario has data. Burst produced 2 x 429 (`pizza_agent_llm_rate_limited_total`); trace `9a0678c8538c64bf6124bda8ad604163` shows `chat` 429 at 6.9 s, `retry-after` wait, 429 at 14.9 s, successful `chat` at 16.4 s (NFR-04 validated) |
| 2026-11-30 | `pizza_agent.tool.duration` uses explicit buckets `[0.05 ... 30]` s (`explicit_bucket_boundaries_advisory`) | T16 found OTel's default buckets (0, 5, 10, 25... s) put every tool call in 0-5 s, so p95 per tool always read 4.75 s. User-approved fix + test |
| 2026-11-30 | Finding (kept, no fix, user decision): "Surprise me" and sometimes "Recommend a pizza and rate it 3 stars" fail with Groq **400 `tool_use_failed`**: gpt-oss sends `null` for every `recommend_pizza` parameter and Groq validates tool arguments server-side against our schema, so the run ends with `BadRequestError` | T16. Visible as `chat` span status ERROR. Good post material: a failure that only telemetry exposes. The `ambiguous` scenario still has data from its other prompt (`list_ingredients` -> `recommend_pizza`, 3 iterations) |
| 2026-11-30 | Known instrumentor bug: on failed `chat` spans `error.type` is the stringified class (`"<class 'openai.RateLimitError'>"`, with an SDK "Invalid type" warning on stderr), not the class name. TraceQL must use `span.error.type =~ ".*RateLimitError.*"`. Our own `error.type` on `invoke_agent`/`execute_tool` is correct | T16, observed in `openai-v2 2.4b0` + `util-genai 1.1b0`; not patched (library code). The 429 stat uses our own counter, so it is unaffected |
| 2026-11-30 | Screenshots (T17) with Playwright (user-approved): optional extra `screenshots` (`playwright==1.65.2`, `uv sync --extra screenshots` + `uv run playwright install chromium`), `scripts/take_screenshots.py --trace <id> --from now-1h`. Grafana in otel-lgtm allows anonymous access (script logs in only if a form appears); Explore URL uses `panes=` (not `left=`). Image 1: happy-path trace `a33ecf66ffdae8e2434e5977bedcca52` (no errors, all checks pass), query row/outline/overview collapsed, QuickPizza internals collapsed under `POST`, **last** `chat` span expanded so the full tree stays visible above its attributes (`gen_ai.operation.name`, `input_tokens` 829, `output_tokens` 72). Viewport 1600x1000 at 2x. Image 2: kiosk dashboard, viewport 1600x1900 at 2x (no `full_page`: it overlays the footer). No secrets visible in either image | T17 / FR-09. Known caveat for T18: `p95 per tool` still shows the old ~4.75 s line before the bucket fix (~13:40); the dashboard image has empty space at the bottom that can be cropped. "Tokens per LLM call" stat set to fixed blue (default threshold made it red) |
| 2026-11-30 | Dashboard image recaptured on a fresh dataset: `--count 15` + `--burst` run after the bucket fix (~75 more Groq requests, ~225 today), screenshot with absolute `--from <epoch ms>` = start of that run; capture viewport 1600x1800 | Fixes the two T17 caveats: no pre-fix ~4.75 s line in `p95 per tool` (now ~250-850 ms), no empty space at the bottom. This window has 1 x 429, 12 tool errors, pass rate 61% |
| 2026-11-30 | Acceptance criteria 3.3 all ticked with evidence (T18): `pytest` 48 passed; Tempo trace `a33ecf66ffdae8e2434e5977bedcca52` = `invoke_agent` → `chat`, `execute_tool recommend_pizza` → `POST` → `POST /api/pizza` [quickpizza], `chat`, plus 3 `gen_ai.evaluation.result` events; Prometheus (24 h) has `gen_ai_client_operation_duration`, `pizza_agent_tool_duration` for all 3 tools, ~38 `recommend_pizza` errors, ~64k input / ~12k output tokens, pass/fail for all 5 checks; TraceQL finds 8 traces with `calories=fail`, e.g. `e57e75b24a4e000ea53319d18e6caded` where `POST /api/pizza` returned `200`. Secret scan: every visible ID/string in both images compared with `.env` values (without printing them); only public values match (`GROQ_MODEL`, `OTEL_SERVICE_NAME`, `OTEL_RESOURCE_ATTRIBUTES`) | T18. Image review: both dark theme, no browser chrome, errors/quality panels show failures. Phone readability: big stats and the trace tree read in the feed; small text (axis labels, span attributes) needs tap-to-zoom at 3200 px wide. Cropping image 1 by width would cut the timing bars, so the proposal is a narrower viewport, pending user decision |
| 2026-11-30 | Only two screenshots (trace + dashboard) | Keep the post focused on the essentials; end-to-end propagation (T10) becomes nice-to-have |
| 2026-11-30 | **Goal changed** (user-approved after interview): the project becomes a public educational GitHub repository, "first steps in AI observability with Grafana". Audience: Python devs new to observability. English only. Numbered lessons in `docs/`. MIT license. SPEC.md + CLAUDE.md stay public as an SDD example. Teaching mode answers in the user's language. Credits: speaker + talk + event link, no photos. In scope: pinned images + auto-provisioned dashboard. Out of scope: CI, CONTRIBUTING, translations. LinkedIn post removed from the spec (old section 11). Mascot Spanzo: original pixel-art lizard, warm orange/yellow, tooth sticking out, SVG light/dark. B01–B03 become future lessons. Claude may create the GitHub repo with `gh` in T26 after the security checklist | Make the learning reusable by others; the post becomes promotion outside the spec |
| 2026-11-30 | `.gitignore` (T19): `.env` and `.env.*` ignored with `!.env.example` re-included; plus `.venv/`, `__pycache__/`, `*.py[cod]`, `.pytest_cache/`, build artifacts, editor/OS files. `git init -b main`, no commit, no remote | FR-12. Verified: `git status` does not list `.env`; `git check-ignore -v .env` → `.gitignore:2`; `.env.example` stays trackable |
| 2026-11-30 | Images pinned (T20): `grafana/otel-lgtm:0.41.2`, `ghcr.io/grafana/quickpizza-local:0.15.32` (tag only; digest in a comment) | NFR-09. Validated: running image labels (`org.opencontainers.image.version=0.41.2` for otel-lgtm; quickpizza has none), registry digests of the pinned tags equal the running `:latest` digests (`sha256:79dbbe04…2541e`, `sha256:43c33138…70244`) and `docker compose up -d` recreated containers with the same image IDs. Note: otel-lgtm stores data inside the container (no volume), so recreating it wiped the earlier traces/metrics and the API-created dashboard; T21 brings the dashboard back via provisioning |
| 2026-11-30 | Dashboard auto-provisioned (T21): `grafana/provisioning/dashboards/pizza-agent.yaml` (file provider, `disableDeletion: true`, `allowUiUpdates: true`, `updateIntervalSeconds: 30`, path `/otel-lgtm/pizza-agent-dashboards`) bind-mounted as a single file into `/otel-lgtm/grafana/conf/provisioning/dashboards/` (keeps the image's own RED/JVM providers), and `./dashboards` mounted read-only at `/otel-lgtm/pizza-agent-dashboards`. JSON unchanged | NFR-09. Validated in otel-lgtm 0.41.2: provisioning dir is `/otel-lgtm/grafana/conf/provisioning` (image's `grafana-dashboards.yaml` lives there); data source UIDs `prometheus`, `tempo`, `loki`, `pyroscope` match the JSON (20× prometheus, 2× tempo, 1× null = text panel). After `docker compose down && docker compose up -d`: `GET /api/dashboards/uid/pizza-agent` returns 17 panels, `provisionedExternalId=pizza-agent.json`, no provisioning errors in logs, `/api/ds/query` via uid `prometheus` → 200. `meta.provisioned=false` is expected with `allowUiUpdates: true`. SPEC 5.2 and 7.1 updated |
| 2026-11-30 | Spanzo (T22): `docs/assets/spanzo-light.svg` + `spanzo-dark.svg`, 32x14 pixel grid, one `<rect>` per pixel, `shape-rendering="crispEdges"`, side view facing right, orange body `#f28c28`, darker spots, yellow belly, one white tooth over the lower jaw. Light = dark-brown outline; dark = cream outline so it reads on dark backgrounds. Original drawing, no reference mascot | FR-11. Generated from a text grid with a throwaway script (not committed). Preview shown to the user with the T24 summary (user asked to see it at the end, not before) |
| 2026-11-30 | Lessons (T23): `docs/01-first-trace.md` (Structure), `02-latency.md`, `03-errors.md`, `04-cost.md`, `05-quality.md`. Structure comes first (not in table order) because the first trace is what every other lesson builds on; this also matches the FR-10 example names. Each lesson: concept + analogy, code excerpts, exact Grafana clicks with PromQL/TraceQL, at least one screenshot, exercise, prev/next links. Only the two existing screenshots are reused (cropping/new captures left as a suggestion to the user) | FR-10. Facts checked against code and dashboard JSON (queries copied verbatim); no traffic run, no new captures (user instruction: Groq quota). The exact HTTP status attribute name was not asserted (depends on the httpx semconv opt-in mode) |
| 2026-11-30 | README + LICENSE (T24): Spanzo via `<picture>` + `prefers-color-scheme`, pitch, 5-signal table (with a Lesson column, Structure first to match lesson order), both screenshots, architecture diagram from 5.1, quickstart clone → `.env` → `docker compose up -d` → `uv run pizza-agent`, optional traffic generator with a Groq-quota warning, SDD section, future lessons, credits (Tiago / Grafana Labs, talk title, meetup link, QuickPizza + otel-lgtm, OTel, Groq, "not an official Grafana Labs project"). MIT `LICENSE`, copyright holder = git user `nemofromdreamland` | FR-11, FR-12. Clone URL left as `<this-repo-url>` until the repo exists (T26). Acceptance criterion "every lesson linked from the README" ticked; "fresh clone shows dashboard" stays open until T25/T26 (needs a real clone) |
| 2026-11-30 | Spanzo redrawn (T22, user feedback: the pixel-art version looked bad): same visual language as the author's MIA mascot (`nemofromdreamland/mia`, `docs/assets/mia.svg`): matte sphere with radial gradient lit from the top left, two vertical pill eyes, soft contact shadow. Spanzo's own traits: warm orange/yellow, three head spikes, small smile with one white tooth. Light variant has a dark contact shadow; dark variant a warm glow (a black shadow vanishes on dark backgrounds). FR-11 updated (no longer pixel-art) | The user asked for it to look like OpenAI's Dots mascot; not copied, since FR-11 forbids copying a company's mascot. Kept a similar friendly minimal blob style, based on the user's own MIA |
| 2026-11-30 | Spanzo tweak (T22, user feedback): tooth ~40% smaller; spikes became a dinosaur ridge of 7 spikes placed along the body outline (from the forehead, over the head, down the back), shrinking and darkening toward the back, tips leaning backward; each spike has a lit face and a shaded face for a 3D look | Spikes computed from angle/height on the circle, so the ridge follows the body exactly |
| 2026-11-30 | Spanzo final (T22, user feedback): only 3 spikes on the head/back, rounded (thick round stroke in the fill color), one flat color each, darker toward the back; no two-face shading. Open T24 items settled with Claude's recommendation (user delegated): clone URL stays `<this-repo-url>` until T26; LICENSE holder stays `nemofromdreamland`; no new screenshots for now (lessons work with the two images; per-row crops are a possible later improvement); code fences labeled (`text`, `traceql`) while the HTML in the README stays (needed for `<picture>`) | User request |
| 2026-11-30 | Security checklist passed (T25): `git check-ignore` confirms `.env`, `.venv/`, `__pycache__/`, `.pytest_cache/`; `git add --dry-run .` = 42 files, none ignored-by-intent; every `.env` value compared byte-wise (UTF-8 and UTF-16) against those files incl. PNGs without printing values: `GROQ_API_KEY` and `QUICKPIZZA_TOKEN` not found, only public values (`GROQ_MODEL`, `GROQ_BASE_URL`, `QUICKPIZZA_URL`, `OTEL_*`) appear; generic scans (`gsk_`, `api_key=`, `token=`, `sk-`, `ghp_`, bearer, e-mail) only hit empty assignments, env reads and fake test tokens; both screenshots reviewed visually (only trace/span/instance IDs, model names, metrics); Spanzo SVGs have no text/metadata; `.env.example` secrets empty. First local commit made, no remote; `git log --all -- .env` empty | FR-12 |
| 2026-11-30 | Published (T26, user-approved name and description): public repo `nemofromdreamland/pizza-agent` created with `gh repo create --public`, README clone URL replaced, pushed `main`. Criterion "fresh clone shows dashboard" validated: fresh `git clone` in a temp folder + copied `.env`, original stack `docker compose down`, clone `docker compose up -d` → `GET /api/dashboards/uid/pizza-agent` = "Pizza Agent — observability", 17 panels, `provisionedExternalId=pizza-agent.json`, mounts from the clone folder; then clone stack down and original back up. GitHub rendering checked via the rendered README HTML (`gh api .../readme`, html media type): `<picture>` keeps the dark `<source>` + light `<img>` fallback, both screenshots and 5 lesson links present; all 45 relative links/images in README and lessons resolve in `origin/main`; all external links return 200 | FR-11, FR-12, NFR-09. Light/dark switch itself not eyeballed in a browser (checked through the rendered HTML) |
| 2026-11-30 | Post-release review fixes (T27): (1) system prompt says QuickPizza already applies restrictions and that `ingredients` includes the base, so the LLM stops rejecting valid pizzas (it counted 6-7 ingredients against `maxNumberOfToppings=4` and looped to `MAX_ITERATIONS`); (2) `fix_genai_error_type()` in `telemetry.py` wraps `GenAIInvocation._apply_error_attributes` to turn the exception class into `module.Class` (openai-v2 2.4b0 passes `type(error)`, util-genai expects a string); lesson 03 TraceQL now `{span.error.type = "openai.RateLimitError"}`; (3) `httpx.HTTPError` becomes `QuickPizzaError(0, ...)` so the LLM gets it instead of a CLI traceback; (4) no evaluation when the loop hits `MAX_ITERATIONS` (`AgentResult.finished=False`, span attribute `pizza_agent.max_iterations_reached=true`), lesson 05 updated; (5) non-dict JSON error bodies handled; (6) `stars=true` rejected. Not done: renaming metric label `evaluation.name` to `gen_ai.evaluation.name` (would change dashboard + lesson 05 queries) and stricter `TypeError` handling in `run_tool` | Review findings. Validated: no util-genai release up to 1.3b0 or openai-v2 after 2.4b0 fixes the class bug (shim to remove once upstream fixes it); 55 tests pass (7 new); one Groq run of the looping request now takes 2 iterations with toppings/excluded/faithfulness=pass |
| 2026-11-30 | Test run + new screenshots (T28). 10 English requests, each run once from 18:41:34Z (after a fix), plus 1 extra: (1) no restrictions `244f9af0c791e0767c3348608c9e790c`; (2) vegetarian `cc509ab8169a5c1f6501195d42b00e06`; (3) <=700 kcal `87296e4df1707a581e244d19e341d2c0`; (4) 3-5 toppings `58ad18898bce3b5e0e5f974cdfbc40ae`; (5) excluded `0e6191505e0880496f5adfd6bebc1031` (Tempo search drops the leading zero and shows 31 characters); (6) combined, 5/5 checks pass `ea3398f8b71394598901a3a538033c2b`; (7) 5 stars `d124bd30b264415019bb473af0f8baf3`; (8) 9 stars `444966cb1b13fa0a22f6b7d22826bfc3`: LLM refused before calling `rate_pizza`, so no tool error; (9) list ingredients, 4 calls `f47be086d8eea7c0875e47b3e8673667`; (10) off-topic, no pizza invented `f1ac6ee8cbd922cbb3b62094f0266752`; extra `max 10 kcal` → calories+faithfulness fail `6f4221a5af6821e1f7c27ba9ea503ad0` (so image 2 shows a failure, per 7.2). No 429. Bugs found: (a) gpt-oss sent `null` for unused optional fields and Groq rejected the tool call with 400 before our code ran → `recommend_pizza` optional properties now accept `null` (`_nullable()` in `tools.py`, client already drops `None`), +1 test; (b) dashboard showed "No data" for one-shot CLI runs: each process is a new `service.instance.id` that exports one cumulative sample, and `rate()`/`increase()` need two → all 10 Prometheus panel queries now `max_over_time(...)` (sum of each fresh process's final value); lesson 02 explains it and the trade-off (a long-running process that started before the range is counted in full). Images: `01-agent-trace.png` = trace (6), chat span 869 in / 174 out; `02-dashboard.png` with `--from` 18:39:50Z (88% pass, calories 67%, faithfulness 88%, 0 tool errors, 796/150 tokens per call), via `scripts/take_screenshots.py`, @2x, dark (viewport 1600x1000 for image 1, 1600x1800 for image 2). Lessons 01-05 numbers/queries updated, README unchanged. Security: 2 non-public `.env` values compared byte-wise (UTF-8, UTF-16 LE/BE) against both PNGs and the diff: 0 hits; images checked by eye | FR-02, FR-07, FR-09, NFR-08, FR-12. Future idea: a metric for LLM errors (the 400 shows only in traces); 56 tests pass |
| 2026-11-30 | Second review fixes (T29): lesson 05 now says `faithfulness` failed because the answer did not name the returned pizza (the check only matches the name; answers are not stored); "Tokens per minute" panel kept its title (matches the screenshot) but its description and lesson 04 explain it sums each process's token total per minute, not a true rate; pass-rate panel description no longer claims every request returned 200; T28 log corrected (trace (5) has a leading zero that Tempo hides, 10 not 14 queries, real viewports); SPEC 5.1 sketch shows pinned tags, 5.2 lists all test files; `agent.py` comment on zero-initialized counters updated | User-requested (review items 2, 3, 7, 8, 10). Item 9 done afterwards: "Tool errors per tool" and "Failed checks" use thresholds (green at 0, red from 1) instead of fixed red; "Pass rate per check" uses `basic` instead of `gradient`, so a bar has one color (red < 80% ≤ orange < 95% ≤ green). `02-dashboard.png` still shows the old colors until it is recaptured. Items 1 and 4 done afterwards (user-approved small run, ~10 Groq calls, from 19:07:30Z): happy path `ae46e0a7009052b8a947e78649a165b1` (image 1, chat 864 in / 99 out), invalid token `13005dc910546fb7d209cec44863b1ca` (3 `recommend_pizza` errors; the LLM gave up after 4 iterations, below `MAX_ITERATIONS`, so the lesson 03 hint changed), `max 10 kcal` `838afb2555e5f104ce0e9531ce5e2e7b` (calories+faithfulness fail), rating `1e51c61c19dac726164bc0b5e0d8c165`. Image 2 now shows 3 tool errors (38%), 0 x 429, 751/155 tokens per call, 71% pass rate and the new colors, so it matches 7.2. Clock skew root cause: the Windows host clock was ~2.1 s behind NTP (measured against `time.cloudflare.com`; `time.windows.com` sync failing for a month), the Docker VM was correct. User chose not to change Windows time settings: the skew stays visible in image 1 and lesson 01 explains it as a teaching point. Lessons 01-05 numbers synced. Not done (user decision): author e-mail in history (item 6) |

---

## 11. (Removed)

The LinkedIn post outline was removed when the goal changed (section 10). Section numbers below are kept stable.

---

## 12. References

- QuickPizza: https://github.com/grafana/quickpizza (reference only, not cloned; see `quickpizza-openapi.yaml`)
- `grafana/otel-lgtm`: https://hub.docker.com/r/grafana/otel-lgtm
- OTel GenAI semantic conventions: https://github.com/open-telemetry/semantic-conventions-genai
- OTel OpenAI instrumentation (Python): https://pypi.org/project/opentelemetry-instrumentation-openai-v2
- Groq rate limits: https://console.groq.com/docs/rate-limits
- Meetup: https://www.meetup.com/pt-br/grafana-and-friends-sao-paulo/events/317174867/

---

## 13. Beginner glossary

Use these definitions (and analogies) when explaining. Analogy throughout: **a pizza delivery order**.

| Term | Plain-language meaning |
|---|---|
| **Observability** | Being able to understand what is happening inside a system just by looking at the data it emits, without adding new code every time a question comes up. |
| **Telemetry** | The data a system emits about itself. The three classic types are traces, metrics and logs. |
| **Trace** | The full story of **one** request, from start to finish. Like the tracking history of one pizza order: received, in the oven, out for delivery, delivered. |
| **Span** | One step inside a trace, with a start time, a duration and details. "In the oven: 12 min" is a span. Spans nest: a parent span contains child spans. |
| **Attribute** | A key/value detail attached to a span or metric, e.g. `gen_ai.usage.input_tokens=512`. |
| **Metric** | A number measured over time, aggregated across many requests. "Orders per minute" or "average delivery time". |
| **Counter** | A metric that only goes up (e.g. total tool calls). |
| **Histogram** | A metric that records a distribution of values (e.g. durations), so you can compute percentiles. |
| **p95** | 95% of requests were faster than this value. Shows the "slow tail" that an average hides. |
| **Log** | A timestamped text line describing an event. |
| **OpenTelemetry (OTel)** | The open, vendor-neutral standard and set of libraries for producing telemetry. |
| **Instrumentation** | Code that produces telemetry. *Automatic* = a library does it for you (e.g. `openai-v2` instrumentor); *manual* = you create spans yourself. |
| **Semantic conventions** | Agreed names for spans and attributes (e.g. `gen_ai.usage.input_tokens`) so every tool understands the data the same way. The GenAI ones are still in **Development**. |
| **OTLP** | The protocol OTel uses to send telemetry (ports 4317 gRPC / 4318 HTTP). |
| **Collector** | A service that receives telemetry and routes it to the right storage. Like a sorting center. |
| **Tempo** | Stores traces. Query language: **TraceQL**. |
| **Prometheus** | Stores metrics. Query language: **PromQL**. |
| **Loki** | Stores logs. Query language: **LogQL**. |
| **Grafana** | The UI that queries Tempo, Prometheus and Loki and shows the data in **Explore** (ad-hoc queries) and **dashboards** (saved panels). |
| **Data source** | A connection in Grafana to one storage backend (Tempo, Prometheus, Loki). |
| **LGTM** | Loki, Grafana, Tempo, Mimir/Prometheus: the Grafana open source stack. `otel-lgtm` packs it into one Docker image. |
| **LLM** | Large Language Model, the AI model (here served by Groq). |
| **Token** | The unit an LLM reads and writes (roughly a piece of a word). In production, cost is billed per token. |
| **Tool calling** | The LLM asks your code to run a function (e.g. `recommend_pizza`) and uses the result in its answer. |
| **Agent** | An LLM running in a loop: think → call a tool → read the result → repeat until it can answer. |
| **Evaluation** | Checking if the answer is actually correct, not just whether the request succeeded. A 200 OK with the wrong pizza is a quality failure. |
| **Trace context propagation** | Passing the trace ID along with an HTTP call (`traceparent` header) so the next service's spans join the same trace. |
| **Docker / Compose** | Docker runs apps in isolated containers from ready-made images; Compose starts several containers together from one YAML file. |
