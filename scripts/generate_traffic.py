"""Traffic generator (FR-07): run the scenarios in prompts.yaml to fill the dashboard.

    uv run python scripts/generate_traffic.py --count 3            # short check
    uv run python scripts/generate_traffic.py --count 30           # T16 volume
    uv run python scripts/generate_traffic.py --burst              # 429 scenario only

Groq Free Plan: 8000 tokens/minute and 1000 requests/day. One agent run is
~1-2k tokens, so the paced mode waits --interval seconds (default 20 s, i.e.
<= 3 runs/min, ~6k TPM) between runs. The burst scenario deliberately ignores
that to trigger 429s; it is opt-in so a normal run never hits the limit.
"""

from __future__ import annotations

import argparse
import itertools
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

import openai
import yaml

from pizza_agent.agent import build_agent
from pizza_agent.config import load_settings
from pizza_agent.telemetry import setup_telemetry, shutdown_telemetry

ROOT = Path(__file__).resolve().parent.parent
INVALID_TOKEN = "bad-token"  # wrong length -> QuickPizza answers 401


def load_scenarios(path: Path) -> list[dict]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))["scenarios"]


def paced_plan(scenarios: list[dict], count: int) -> list[tuple[dict, str]]:
    """Round-robin over scenarios (one prompt each turn) until `count` runs."""
    iters = [(s, itertools.cycle(s["prompts"])) for s in scenarios if not s.get("burst")]
    turns = itertools.cycle(iters)
    return [(s, next(prompts)) for s, prompts in itertools.islice(turns, count)]


def run_one(agents: dict, scenario: dict, prompt: str) -> str:
    """Run one request; never raise, so one failure does not stop the batch."""
    agent = agents["invalid" if scenario.get("token") == "invalid" else "valid"]
    start = time.perf_counter()
    try:
        result = agent.run(prompt)
        tools = ",".join(r.name + ("!" if r.error else "") for r in result.tool_calls) or "-"
        evals = ",".join(f"{c.name}={c.label}" for c in result.evaluations) or "-"
        status = f"iter={result.iterations} tools={tools} eval={evals}"
    except openai.APIError as exc:  # e.g. RateLimitError after all retries
        status = f"LLM error: {type(exc).__name__}"  # never print headers (API key)
    return f"[{scenario['name']}] {time.perf_counter() - start:5.1f}s {status} :: {prompt}"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--count", type=int, default=6, help="paced runs (default 6)")
    parser.add_argument("--interval", type=float, default=20.0, help="seconds between paced runs")
    parser.add_argument("--burst", action="store_true", help="run only the burst (429) scenario")
    parser.add_argument("--file", type=Path, default=ROOT / "prompts.yaml")
    args = parser.parse_args()

    scenarios = load_scenarios(args.file)
    settings = load_settings(str(ROOT / ".env"))
    setup_telemetry()  # once for the whole batch; before agents are built
    agents = {
        "valid": build_agent(settings),
        "invalid": build_agent(replace(settings, quickpizza_token=INVALID_TOKEN)),
    }
    try:
        if args.burst:
            burst = [(s, p) for s in scenarios if s.get("burst") for p in s["prompts"]]
            print(f"burst: {len(burst)} runs at once")
            with ThreadPoolExecutor(max_workers=len(burst) or 1) as pool:
                for line in pool.map(lambda sp: run_one(agents, *sp), burst):
                    print(line, flush=True)
        else:
            plan = paced_plan(scenarios, args.count)
            print(f"paced: {len(plan)} runs, {args.interval:.0f}s apart (~{len(plan) * args.interval / 60:.1f} min)")
            for i, (scenario, prompt) in enumerate(plan):
                if i:
                    time.sleep(args.interval)
                print(f"{i + 1:3}/{len(plan)} " + run_one(agents, scenario, prompt), flush=True)
    finally:
        for agent in agents.values():
            agent.pizza.close()
        shutdown_telemetry()


if __name__ == "__main__":
    main()
