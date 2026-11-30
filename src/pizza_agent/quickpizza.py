"""Thin HTTP client for the QuickPizza API (FR-02, FR-03, FR-04).

Every call sends `Authorization: Token <16 chars>` (any 16-char value works, see
SPEC.md section 9). Non-2xx answers raise QuickPizzaError so the tool layer can
turn them into a failing `execute_tool` span with `error.type` later (T09).
"""

from __future__ import annotations

from typing import Any

import httpx

INGREDIENT_TYPES = ("olive_oil", "tomato", "mozzarella", "topping")

# Request fields accepted by POST /api/pizza (FR-02). Anything else is dropped.
PIZZA_RESTRICTIONS = (
    "maxCaloriesPerSlice",
    "mustBeVegetarian",
    "excludedIngredients",
    "excludedTools",
    "minNumberOfToppings",
    "maxNumberOfToppings",
    "customName",
)


class QuickPizzaError(Exception):
    """A QuickPizza call failed. `status` is the HTTP code (e.g. 401, 400)."""

    def __init__(self, status: int, message: str):
        super().__init__(f"QuickPizza HTTP {status}: {message}")
        self.status = status
        self.message = message


class QuickPizzaClient:
    def __init__(self, base_url: str, token: str, timeout: float = 10.0):
        # One shared httpx.Client = connection reuse. In T08 the httpx
        # instrumentor will create a CLIENT span for every request it sends.
        self._http = httpx.Client(
            base_url=base_url,
            headers={"Authorization": f"Token {token}"},
            timeout=timeout,
        )

    def recommend_pizza(self, **restrictions: Any) -> dict:
        """POST /api/pizza -> {"pizza": {...}, "calories": int, "vegetarian": bool}."""
        body = {k: v for k, v in restrictions.items() if k in PIZZA_RESTRICTIONS and v is not None}
        return self._request("POST", "/api/pizza", json=body)

    def rate_pizza(self, pizza_id: int, stars: int) -> dict:
        """POST /api/ratings -> {"id": int, "stars": int, "pizza_id": int}."""
        return self._request("POST", "/api/ratings", json={"pizza_id": pizza_id, "stars": stars})

    def list_ingredients(self, ingredient_type: str) -> list[dict]:
        """GET /api/ingredients/{type} -> list of {"ID", "name", "caloriesPerSlice", "vegetarian"}."""
        if ingredient_type not in INGREDIENT_TYPES:
            raise ValueError(f"ingredient_type must be one of {INGREDIENT_TYPES}")
        return self._request("GET", f"/api/ingredients/{ingredient_type}")["ingredients"]

    def close(self) -> None:
        self._http.close()

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        try:
            resp = self._http.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            # Server down or timeout: no HTTP answer at all, so status 0. Raising
            # QuickPizzaError lets the agent tell the LLM instead of crashing the CLI.
            raise QuickPizzaError(0, f"request failed: {type(exc).__name__}") from exc
        if resp.is_error:
            # QuickPizza returns {"error": "..."} or plain text; keep whichever exists.
            try:
                body = resp.json()
            except ValueError:
                body = None
            message = body.get("error", resp.text) if isinstance(body, dict) else resp.text
            raise QuickPizzaError(resp.status_code, str(message).strip())
        return resp.json()
