# Lesson 5 — Quality: a 200 OK can still be wrong

> **Signal:** Quality. Classic service: —. LLM/agent system: **+ evaluation scores (`gen_ai.evaluation.result`).**

## The concept in plain language

You order a vegetarian pizza. It arrives hot, on time, the receipt says "delivered". It has pepperoni. Every classic signal is green (fast, no error, status 200), and the order is still **wrong**.

LLMs fail like this all the time: they ignore a restriction, or describe a pizza that is not the one the tool returned (a **hallucination**). Latency, errors and cost cannot see it. You need an **evaluation**: a check of whether the answer is actually correct.

Evaluations range from simple code checks to "LLM-as-judge". This project uses the simplest and cheapest kind: **deterministic checks**, plain Python comparing the request with the result.

## How the code implements it

[`src/pizza_agent/evaluator.py`](../src/pizza_agent/evaluator.py) runs up to five checks on the **last successful** `recommend_pizza` call:

| Check | Passes when | Runs when |
|---|---|---|
| `vegetarian` | every ingredient has `vegetarian: true` | the LLM asked for `mustBeVegetarian` |
| `calories` | calories per slice ≤ `maxCaloriesPerSlice` | a calorie limit was asked |
| `toppings` | topping count is between min and max | a topping limit was asked |
| `excluded` | no excluded ingredient is present | exclusions were asked |
| `faithfulness` | the final answer names the pizza the API returned | always (unless the agent hit `MAX_ITERATIONS`: then there is no real answer to judge, and `invoke_agent` gets `pizza_agent.max_iterations_reached=true` instead) |

[`src/pizza_agent/agent.py`](../src/pizza_agent/agent.py) records each result twice:

```python
span.add_event("gen_ai.evaluation.result", {           # on the invoke_agent span (one request)
    "gen_ai.evaluation.name": check.name,
    "gen_ai.evaluation.score.label": check.label,      # "pass" or "fail"
    "gen_ai.evaluation.score.value": 1.0 if check.passed else 0.0,
    "gen_ai.evaluation.explanation": check.explanation,
})
self.evaluations.add(1, {"evaluation.name": check.name, "result": check.label})  # many requests
```

A **span event** is a timestamped note attached to a span. The events go on `invoke_agent` because the final answer (needed for `faithfulness`) only exists there.

A detail that matters: the model sometimes writes names with special characters (a narrow no-break space, a non-breaking hyphen). A plain string comparison flagged correct answers as hallucinations. The evaluator normalizes text first. **Evaluators have bugs too: test them** ([`tests/test_evaluator.py`](../tests/test_evaluator.py)).

## Where to see it in Grafana

**Dashboard:** Menu (☰) → **Dashboards** → **Pizza Agent — observability** → row **5 · Quality**.

![Pizza Agent dashboard; row 5 shows a 71% pass rate, and calories and faithfulness failures](../screenshots/02-dashboard.png)

In this capture **71%** of checks passed (5 of 7). `toppings` and `excluded` show no bar because no run asked for those restrictions. `calories` failed when someone asked for "max 10 kcal per slice": QuickPizza could not satisfy it but still returned a pizza with **200 OK**. `faithfulness` failed too: the final answer did not name the pizza the API returned. (We cannot read what the LLM wrote instead: message content is not stored.) Nothing in rows 1–3 shows these failures.

**Find the "wrong answer with status 200" traces:** Menu → **Explore** → **Tempo** → **TraceQL**:

```traceql
{ event:name = "gen_ai.evaluation.result" && event.gen_ai.evaluation.score.label = "fail" }
```

Open a result, click the `invoke_agent pizza-agent` span and scroll to **Events**: you will see each check with its explanation. Then look at the `POST /api/pizza` span in the same trace: status `200`.

## Exercise

1. Run `uv run pizza-agent "A pizza with max 10 kcal per slice"`. The CLI prints the evaluation on its last line. Which checks failed? Find the same trace in Tempo.
2. In the dashboard, compare **Tool error rate** (row 2) with **Evaluation pass rate** (row 5). Which one would you put on an alert, and why?
3. Bonus: add a sixth check to `evaluator.py` (for example, "the answer mentions the calories"), add a test, and watch it appear in **Pass rate per check**.

Previous: [Lesson 4](04-cost.md) · Back to the [README](../README.md)
