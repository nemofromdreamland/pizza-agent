"""Tests for tools.py: schemas + dispatcher. respx fakes QuickPizza (no Docker needed)."""

import json
from pathlib import Path

import httpx
import pytest
import respx

from pizza_agent.quickpizza import QuickPizzaClient, QuickPizzaError
from pizza_agent.tools import TOOL_NAMES, TOOL_SCHEMAS, ToolError, run_tool

BASE = "http://qp.test"
PIZZA = json.loads((Path(__file__).parent / "fixtures" / "pizza.json").read_text())


@pytest.fixture
def client():
    c = QuickPizzaClient(BASE, "abcdef0123456789")
    yield c
    c.close()


def test_schemas_have_the_three_tools_in_openai_format():
    assert TOOL_NAMES == {"recommend_pizza", "rate_pizza", "list_ingredients"}
    for schema in TOOL_SCHEMAS:
        assert schema["type"] == "function"
        params = schema["function"]["parameters"]
        assert params["type"] == "object"
        assert set(params["required"]) <= set(params["properties"])
        json.dumps(schema)  # must be serializable to send to the LLM


def test_recommend_pizza_schema_matches_client_restrictions():
    from pizza_agent.quickpizza import PIZZA_RESTRICTIONS

    props = TOOL_SCHEMAS[0]["function"]["parameters"]["properties"]
    assert set(props) == set(PIZZA_RESTRICTIONS)


@respx.mock
def test_run_recommend_pizza_with_json_string_arguments(client):
    route = respx.post(f"{BASE}/api/pizza").mock(return_value=httpx.Response(200, json=PIZZA))

    result = run_tool(client, "recommend_pizza", '{"mustBeVegetarian": true, "maxCaloriesPerSlice": 700}')

    assert result["pizza"]["name"] == "An Early Fungi e Olive"
    assert json.loads(route.calls[0].request.content) == {"mustBeVegetarian": True, "maxCaloriesPerSlice": 700}


@respx.mock
def test_run_recommend_pizza_with_empty_arguments(client):
    route = respx.post(f"{BASE}/api/pizza").mock(return_value=httpx.Response(200, json=PIZZA))
    run_tool(client, "recommend_pizza", "")
    assert json.loads(route.calls[0].request.content) == {}


@respx.mock
def test_recommend_pizza_accepts_null_optional_fields(client):
    # gpt-oss on Groq sends null for unused fields; Groq rejects the call (400)
    # unless the schema allows null, and QuickPizza must not receive the nulls.
    props = TOOL_SCHEMAS[0]["function"]["parameters"]["properties"]
    assert all("null" in p["type"] for p in props.values())

    route = respx.post(f"{BASE}/api/pizza").mock(return_value=httpx.Response(200, json=PIZZA))
    run_tool(client, "recommend_pizza", '{"mustBeVegetarian": null, "maxCaloriesPerSlice": 700, "customName": null}')
    assert json.loads(route.calls[0].request.content) == {"maxCaloriesPerSlice": 700}


@respx.mock
def test_run_rate_pizza(client):
    route = respx.post(f"{BASE}/api/ratings").mock(
        return_value=httpx.Response(201, json={"id": 1, "stars": 5, "pizza_id": 8})
    )
    assert run_tool(client, "rate_pizza", {"pizza_id": 8, "stars": 5})["stars"] == 5
    assert json.loads(route.calls[0].request.content) == {"pizza_id": 8, "stars": 5}


@respx.mock
def test_run_list_ingredients(client):
    items = [{"ID": 1, "name": "Pepperoni", "caloriesPerSlice": 100, "vegetarian": False}]
    respx.get(f"{BASE}/api/ingredients/topping").mock(return_value=httpx.Response(200, json={"ingredients": items}))
    assert run_tool(client, "list_ingredients", '{"type": "topping"}') == {"type": "topping", "ingredients": items}


@pytest.mark.parametrize(
    ("name", "arguments", "message"),
    [
        ("order_beer", "{}", "unknown tool"),
        ("rate_pizza", "{not json", "not valid JSON"),
        ("rate_pizza", "[1, 2]", "JSON object"),
        ("rate_pizza", '{"pizza_id": 8}', "bad arguments"),
        ("rate_pizza", '{"pizza_id": 8, "stars": 9}', "1 to 5"),
        ("rate_pizza", '{"pizza_id": 8, "stars": true}', "1 to 5"),
        ("list_ingredients", '{"type": "pineapple"}', "type must be one of"),
    ],
)
def test_invalid_calls_raise_tool_error(client, name, arguments, message):
    with pytest.raises(ToolError, match=message):
        run_tool(client, name, arguments)


@respx.mock
def test_quickpizza_errors_propagate(client):
    respx.post(f"{BASE}/api/pizza").mock(return_value=httpx.Response(401, json={"error": "invalid token"}))
    with pytest.raises(QuickPizzaError) as exc:
        run_tool(client, "recommend_pizza", "{}")
    assert exc.value.status == 401
