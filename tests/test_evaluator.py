"""Tests for the deterministic evaluator (FR-06, NFR-07)."""

import copy
import json
from pathlib import Path

from pizza_agent.evaluator import evaluate

PIZZA = json.loads((Path(__file__).parent / "fixtures" / "pizza.json").read_text())
# Toppings in the fixture: Roasted red peppers, Extra cheese, Jalapenos, Ricotta cheese, Garlic.
TOPPINGS = {"Roasted red peppers", "Extra cheese", "Jalapenos", "Ricotta cheese", "Garlic", "Bacon"}
GOOD_ANSWER = "Try An Early Fungi e Olive, 575 kcal per slice."


def results(restrictions, response=PIZZA, answer=GOOD_ANSWER, toppings=TOPPINGS):
    return {c.name: c for c in evaluate(restrictions, response, answer, toppings)}


def with_bacon():
    r = copy.deepcopy(PIZZA)
    r["pizza"]["ingredients"].append({"ID": 30, "name": "Bacon", "caloriesPerSlice": 120, "vegetarian": False})
    return r


def test_only_faithfulness_without_restrictions():
    assert list(results({})) == ["faithfulness"]


def test_all_checks_pass():
    r = results({"mustBeVegetarian": True, "maxCaloriesPerSlice": 600,
                 "minNumberOfToppings": 2, "maxNumberOfToppings": 5,
                 "excludedIngredients": ["pepperoni"]})
    assert set(r) == {"vegetarian", "calories", "toppings", "excluded", "faithfulness"}
    assert all(c.passed for c in r.values()), {n: c.explanation for n, c in r.items()}


def test_vegetarian_fails_on_meat_even_if_server_says_vegetarian():
    response = with_bacon()  # top-level "vegetarian": true is still there
    check = results({"mustBeVegetarian": True}, response)["vegetarian"]
    assert not check.passed and "Bacon" in check.explanation
    assert check.label == "fail"


def test_calories_uses_top_level_value():
    assert results({"maxCaloriesPerSlice": 575})["calories"].passed
    assert not results({"maxCaloriesPerSlice": 574})["calories"].passed


def test_toppings_counts_only_known_toppings():
    assert results({"maxNumberOfToppings": 5})["toppings"].passed  # 5 toppings, base not counted
    assert not results({"maxNumberOfToppings": 4})["toppings"].passed
    assert not results({"minNumberOfToppings": 6})["toppings"].passed


def test_toppings_skipped_when_topping_list_unknown():
    assert "toppings" not in results({"maxNumberOfToppings": 1}, toppings=None)


def test_excluded_is_case_insensitive():
    check = results({"excludedIngredients": ["garlic"]})["excluded"]
    assert not check.passed and "garlic" in check.explanation


def test_faithfulness_catches_hallucinated_pizza():
    check = results({}, answer="I recommend the Margherita Supreme!")["faithfulness"]
    assert not check.passed
    assert results({}, answer="an early fungi e olive is great")["faithfulness"].passed


def test_faithfulness_ignores_unicode_spaces_and_markdown():
    answer = "**An Early Fungi  e Olive** – 575 kcal"
    assert results({}, answer=answer)["faithfulness"].passed
