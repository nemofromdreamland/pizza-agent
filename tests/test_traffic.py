"""Tests for the traffic generator plan (FR-07). No LLM or network calls."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("generate_traffic", ROOT / "scripts" / "generate_traffic.py")
gt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gt)


def test_prompts_yaml_covers_section_6():
    names = {s["name"] for s in gt.load_scenarios(ROOT / "prompts.yaml")}
    assert names == {"happy_path", "with_rating", "impossible_restriction",
                     "invalid_token", "ambiguous", "rate_limit"}


def test_paced_plan_round_robin_skips_burst():
    scenarios = [
        {"name": "a", "prompts": ["a1", "a2"]},
        {"name": "b", "prompts": ["b1"]},
        {"name": "burst", "burst": True, "prompts": ["x"]},
    ]
    plan = [(s["name"], p) for s, p in gt.paced_plan(scenarios, 5)]
    assert plan == [("a", "a1"), ("b", "b1"), ("a", "a2"), ("b", "b1"), ("a", "a1")]
