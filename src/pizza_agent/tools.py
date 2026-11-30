"""Tools the LLM can call (FR-02, FR-03, FR-04).

Two parts:
1. TOOL_SCHEMAS — JSON Schema descriptions sent to the LLM in the `tools`
   parameter (OpenAI-compatible format, which Groq accepts). The LLM never runs
   code: it only reads these and replies with "call <name> with <arguments>".
2. run_tool() — the dispatcher. It takes that reply and calls the real
   QuickPizzaClient method.

Errors (unknown tool, bad arguments, QuickPizza HTTP errors) are raised, not
swallowed: the agent loop (T07) turns them into a message for the LLM, and the
`execute_tool` span (T09) records them as `error.type`.
"""

from __future__ import annotations

import json
from typing import Any, Callable

from pizza_agent.quickpizza import INGREDIENT_TYPES, QuickPizzaClient


class ToolError(Exception):
    """The LLM asked for a tool that does not exist or sent invalid arguments."""


def _function(name: str, description: str, properties: dict, required: list[str] | None = None) -> dict:
    """Wrap one tool in the `{"type": "function", "function": {...}}` envelope."""
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required or [],
                "additionalProperties": False,
            },
        },
    }


def _nullable(properties: dict) -> dict:
    """Also accept JSON `null` for each optional property.

    Some models (e.g. gpt-oss on Groq) send `null` for every optional field they
    do not use, and Groq validates tool calls against this schema *before* we see
    them (HTTP 400). QuickPizzaClient drops the `None` values afterwards.
    """
    return {k: {**v, "type": [v["type"], "null"]} for k, v in properties.items()}


TOOL_SCHEMAS: list[dict] = [
    _function(
        "recommend_pizza",
        "Get a pizza recommendation from QuickPizza. All restrictions are optional; "
        "only send the ones the user asked for. Returns the pizza (id, name, dough, "
        "ingredients, tool), calories per slice and a vegetarian flag.",
        _nullable({
            "maxCaloriesPerSlice": {"type": "integer", "minimum": 1, "description": "Maximum calories per slice."},
            "mustBeVegetarian": {"type": "boolean", "description": "Only vegetarian ingredients."},
            "excludedIngredients": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Ingredient names to avoid, e.g. ['Pepperoni'].",
            },
            "excludedTools": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Cutting tools to avoid, e.g. ['Scissors'].",
            },
            "minNumberOfToppings": {"type": "integer", "minimum": 1, "description": "Minimum number of toppings."},
            "maxNumberOfToppings": {"type": "integer", "minimum": 1, "description": "Maximum number of toppings."},
            "customName": {"type": "string", "description": "Custom name for the pizza."},
        }),
    ),
    _function(
        "rate_pizza",
        "Rate a pizza previously returned by recommend_pizza, from 1 to 5 stars.",
        {
            "pizza_id": {"type": "integer", "description": "The `id` of the pizza returned by recommend_pizza."},
            "stars": {"type": "integer", "minimum": 1, "maximum": 5, "description": "Rating from 1 to 5."},
        },
        required=["pizza_id", "stars"],
    ),
    _function(
        "list_ingredients",
        "List the ingredients of one type (name, calories per slice, vegetarian flag).",
        {"type": {"type": "string", "enum": list(INGREDIENT_TYPES), "description": "Ingredient type."}},
        required=["type"],
    ),
]

TOOL_NAMES = frozenset(s["function"]["name"] for s in TOOL_SCHEMAS)


# --- The functions behind each schema -------------------------------------


def recommend_pizza(client: QuickPizzaClient, **restrictions: Any) -> dict:
    return client.recommend_pizza(**restrictions)


def rate_pizza(client: QuickPizzaClient, pizza_id: int, stars: int) -> dict:
    # The schema says 1-5, but LLMs sometimes ignore schemas; check again here.
    # bool is a subclass of int in Python, so `true` would pass as 1 without the first test.
    if isinstance(stars, bool) or not isinstance(stars, int) or not 1 <= stars <= 5:
        raise ToolError("stars must be an integer from 1 to 5")
    return client.rate_pizza(pizza_id=pizza_id, stars=stars)


def list_ingredients(client: QuickPizzaClient, type: str) -> dict:  # noqa: A002 - name matches the schema
    if type not in INGREDIENT_TYPES:
        raise ToolError(f"type must be one of {list(INGREDIENT_TYPES)}")
    # Wrap the list in an object so every tool returns a JSON object.
    return {"type": type, "ingredients": client.list_ingredients(type)}


_FUNCTIONS: dict[str, Callable[..., dict]] = {
    "recommend_pizza": recommend_pizza,
    "rate_pizza": rate_pizza,
    "list_ingredients": list_ingredients,
}


def parse_arguments(arguments: str | dict | None) -> dict:
    """The LLM sends arguments as a JSON *string*; turn it into a dict."""
    if arguments is None or arguments == "":
        return {}
    if isinstance(arguments, dict):
        return arguments
    try:
        parsed = json.loads(arguments)
    except json.JSONDecodeError as exc:
        raise ToolError(f"arguments are not valid JSON: {exc.msg}") from exc
    if not isinstance(parsed, dict):
        raise ToolError("arguments must be a JSON object")
    return parsed


def run_tool(client: QuickPizzaClient, name: str, arguments: str | dict | None) -> dict:
    """Execute the tool the LLM asked for and return its JSON-serializable result."""
    func = _FUNCTIONS.get(name)
    if func is None:
        raise ToolError(f"unknown tool: {name}")
    args = parse_arguments(arguments)
    try:
        return func(client, **args)
    except TypeError as exc:  # missing or unexpected argument names
        raise ToolError(f"bad arguments for {name}: {exc}") from exc
