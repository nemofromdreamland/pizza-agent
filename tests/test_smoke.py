import json
from pathlib import Path


def test_package_imports():
    import pizza_agent.__main__  # noqa: F401


def test_pizza_fixture_shape():
    data = json.loads((Path(__file__).parent / "fixtures" / "pizza.json").read_text())
    assert {"pizza", "calories", "vegetarian"} <= data.keys()
    assert {"id", "name", "dough", "ingredients", "tool"} <= data["pizza"].keys()
