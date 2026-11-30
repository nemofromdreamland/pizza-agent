"""Tests for the QuickPizza client. respx fakes the server, so Docker is not needed."""

import json
from pathlib import Path

import httpx
import pytest
import respx

from pizza_agent.quickpizza import QuickPizzaClient, QuickPizzaError

BASE = "http://qp.test"
TOKEN = "abcdef0123456789"
PIZZA = json.loads((Path(__file__).parent / "fixtures" / "pizza.json").read_text())


@pytest.fixture
def client():
    c = QuickPizzaClient(BASE, TOKEN)
    yield c
    c.close()


@respx.mock
def test_recommend_pizza_sends_token_and_restrictions(client):
    route = respx.post(f"{BASE}/api/pizza").mock(return_value=httpx.Response(200, json=PIZZA))

    result = client.recommend_pizza(mustBeVegetarian=True, maxCaloriesPerSlice=700, bogus=1, customName=None)

    assert result["pizza"]["name"] == "An Early Fungi e Olive"
    sent = route.calls.last.request
    assert sent.headers["Authorization"] == f"Token {TOKEN}"
    # unknown keys and None values are dropped
    assert json.loads(sent.content) == {"mustBeVegetarian": True, "maxCaloriesPerSlice": 700}


@respx.mock
def test_rate_pizza(client):
    route = respx.post(f"{BASE}/api/ratings").mock(
        return_value=httpx.Response(201, json={"id": 4, "stars": 5, "pizza_id": 8})
    )
    assert client.rate_pizza(pizza_id=8, stars=5)["stars"] == 5
    assert json.loads(route.calls.last.request.content) == {"pizza_id": 8, "stars": 5}


@respx.mock
def test_list_ingredients(client):
    respx.get(f"{BASE}/api/ingredients/topping").mock(
        return_value=httpx.Response(200, json={"ingredients": [{"ID": 10, "name": "Mushrooms", "caloriesPerSlice": 50, "vegetarian": True}]})
    )
    assert client.list_ingredients("topping")[0]["name"] == "Mushrooms"


def test_list_ingredients_rejects_unknown_type(client):
    with pytest.raises(ValueError):
        client.list_ingredients("bogus")


@respx.mock
def test_unauthorized_raises_with_status(client):
    respx.post(f"{BASE}/api/pizza").mock(return_value=httpx.Response(401, text="unauthorized\n"))
    with pytest.raises(QuickPizzaError) as exc:
        client.recommend_pizza()
    assert exc.value.status == 401


@respx.mock
def test_json_error_message_is_extracted(client):
    respx.post(f"{BASE}/api/ratings").mock(
        return_value=httpx.Response(400, json={"error": "number of stars must be between 1 and 5 (inclusive)"})
    )
    with pytest.raises(QuickPizzaError) as exc:
        client.rate_pizza(pizza_id=8, stars=9)
    assert exc.value.status == 400 and "between 1 and 5" in exc.value.message


@respx.mock
def test_connection_error_becomes_quickpizza_error(client):
    respx.post(f"{BASE}/api/pizza").mock(side_effect=httpx.ConnectError("refused"))
    with pytest.raises(QuickPizzaError) as exc:
        client.recommend_pizza()
    assert exc.value.status == 0 and "ConnectError" in exc.value.message


@respx.mock
def test_non_dict_json_error_body(client):
    respx.post(f"{BASE}/api/pizza").mock(return_value=httpx.Response(500, json=["boom"]))
    with pytest.raises(QuickPizzaError) as exc:
        client.recommend_pizza()
    assert exc.value.status == 500 and "boom" in exc.value.message
