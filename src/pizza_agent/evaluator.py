"""Deterministic quality checks (FR-06, SPEC 5.5).

A 200 OK only says the API answered. These checks ask a different question:
"is the answer actually RIGHT?" They compare what the LLM asked for (the
restrictions it sent to recommend_pizza) with what QuickPizza returned, and the
LLM's final text with the pizza name. No LLM is used here: same input, same
verdict, zero tokens.

A check only runs when its restriction was requested (e.g. no
`maxCaloriesPerSlice` -> no `calories` check). `faithfulness` always runs.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass


CHECK_NAMES = ("vegetarian", "calories", "toppings", "excluded", "faithfulness")


@dataclass(frozen=True)
class CheckResult:
    name: str  # vegetarian | calories | toppings | excluded | faithfulness
    passed: bool
    explanation: str

    @property
    def label(self) -> str:
        return "pass" if self.passed else "fail"


_DASHES = dict.fromkeys(map(ord, "‐‑‒–—−"), "-")


def _norm(text: str) -> str:
    """Compare text the way a human would read it.

    LLMs often write non-breaking spaces (U+00A0, U+202F) and Unicode hyphens
    (U+2011); NFKC turns odd spaces into plain ones, the table fixes dashes, and
    split/join collapses runs of whitespace. Then ignore case.
    """
    text = unicodedata.normalize("NFKC", text).translate(_DASHES)
    return " ".join(text.split()).casefold()


def evaluate(
    restrictions: dict, response: dict, answer: str, topping_names: set[str] | None
) -> list[CheckResult]:
    """Run the 5 checks.

    restrictions  - arguments the LLM sent to recommend_pizza
    response      - the POST /api/pizza JSON ({"pizza": {...}, "calories": ...})
    answer        - the LLM's final text
    topping_names - names from GET /api/ingredients/topping (the response has no
                    type field, so this is how toppings are told apart from the base);
                    None = unknown, so the toppings check is skipped
    """
    pizza = response.get("pizza", {})
    ingredients = pizza.get("ingredients", [])
    results: list[CheckResult] = []

    # 1. vegetarian: use per-ingredient flags, not the server's own summary.
    if restrictions.get("mustBeVegetarian") is True:
        meat = [i["name"] for i in ingredients if not i.get("vegetarian", False)]
        results.append(CheckResult(
            "vegetarian", not meat,
            f"non-vegetarian: {', '.join(meat)}" if meat else "all ingredients vegetarian",
        ))

    # 2. calories: top-level `calories` (without dough), like the server compares.
    limit = restrictions.get("maxCaloriesPerSlice")
    if limit is not None:
        calories = response.get("calories", 0)
        results.append(CheckResult("calories", calories <= limit, f"{calories} kcal vs max {limit}"))

    # 3. toppings: count ingredients whose name is a known topping.
    low, high = restrictions.get("minNumberOfToppings"), restrictions.get("maxNumberOfToppings")
    if (low is not None or high is not None) and topping_names is not None:
        known = {_norm(n) for n in topping_names}
        count = sum(1 for i in ingredients if _norm(i["name"]) in known)
        ok = (low is None or count >= low) and (high is None or count <= high)
        results.append(CheckResult("toppings", ok, f"{count} toppings vs range [{low}, {high}]"))

    # 4. excluded: none of the excluded ingredients may be present.
    excluded = restrictions.get("excludedIngredients") or []
    if excluded:
        present = {_norm(i["name"]) for i in ingredients}
        found = [e for e in excluded if _norm(e) in present]
        results.append(CheckResult(
            "excluded", not found,
            f"excluded but present: {', '.join(found)}" if found else "no excluded ingredient present",
        ))

    # 5. faithfulness: the answer must name the pizza the API returned.
    # Catches the "wrong answer with status 200" case (hallucinated pizza).
    name = pizza.get("name", "")
    faithful = bool(name) and _norm(name) in _norm(answer)
    results.append(CheckResult(
        "faithfulness", faithful,
        f"answer names '{name}'" if faithful else f"answer does not name '{name}'",
    ))
    return results
