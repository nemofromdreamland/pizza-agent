"""CLI entry point: pizza-agent "<request>"."""

import sys

import openai

from pizza_agent.agent import build_agent
from pizza_agent.config import load_settings
from pizza_agent.telemetry import setup_telemetry, shutdown_telemetry


def main() -> None:
    # Windows consoles default to cp1252; LLM answers often contain "—" or emoji.
    sys.stdout.reconfigure(encoding="utf-8")
    request = " ".join(sys.argv[1:]).strip()
    if not request:
        sys.exit('usage: pizza-agent "<request>"')

    settings = load_settings()  # loads .env, including the OTEL_* variables
    setup_telemetry()  # before build_agent: instrumentors must patch the clients first
    agent = build_agent(settings)
    try:
        result = agent.run(request)
    except openai.APIError as exc:
        # Short message only: never dump request headers (they carry the API key).
        sys.exit(f"LLM error: {type(exc).__name__}")
    finally:
        agent.pizza.close()
        shutdown_telemetry()  # flush spans/metrics/logs before the process exits

    print(result.answer)
    tools = ", ".join(r.name + (" (error)" if r.error else "") for r in result.tool_calls) or "none"
    evals = ", ".join(f"{c.name}={c.label}" for c in result.evaluations) or "none"
    print(f"\n[iterations: {result.iterations} | tools: {tools} | eval: {evals}]", file=sys.stderr)


if __name__ == "__main__":
    main()
