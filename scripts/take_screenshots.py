"""Capture the two images of SPEC 7.2 with headless Chromium (T17, FR-09).

Usage:
    uv sync --extra screenshots && uv run playwright install chromium
    uv run python scripts/take_screenshots.py --trace <trace_id> [--from now-1h]

Logs in to the local Grafana (admin/admin, never a secret from .env) and saves:
    screenshots/01-agent-trace.png  Tempo trace, `chat` span expanded
    screenshots/02-dashboard.png    the full pizza-agent dashboard
"""
import argparse
import json
import urllib.parse
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

GRAFANA = "http://localhost:3000"
OUT = Path(__file__).resolve().parent.parent / "screenshots"
# 1600x900 viewport, rendered at 2x so text stays readable on a phone (SPEC 7.2).
VIEWPORT = {"width": 1600, "height": 1000}


def login(page: Page) -> None:
    # otel-lgtm may allow anonymous access; log in only if a login form shows up.
    page.goto(f"{GRAFANA}/login")
    page.wait_for_load_state("networkidle")
    if page.locator("input[name=user]").count():
        page.fill("input[name=user]", "admin")
        page.fill("input[name=password]", "admin")
        page.click("button[type=submit]")
        page.wait_for_load_state("networkidle")
        skip = page.get_by_role("button", name="Skip")  # "change your password" prompt
        if skip.count():
            skip.click()


def trace_shot(page: Page, trace_id: str) -> None:
    tempo = {"type": "tempo", "uid": "tempo"}
    panes = {"t": {"datasource": "tempo", "range": {"from": "now-24h", "to": "now"},
                   "queries": [{"refId": "A", "datasource": tempo, "queryType": "traceql", "query": trace_id}]}}
    page.goto(f"{GRAFANA}/explore?kiosk&schemaVersion=1&panes=" + urllib.parse.quote(json.dumps(panes)))
    page.locator("[data-testid='span-view']").first.wait_for(timeout=30_000)
    # Hide UI around the trace so the waterfall gets the space.
    page.get_by_role("button", name="Collapse query row").click()
    page.get_by_role("button", name="Collapse outline").click()
    page.get_by_text("Overview", exact=True).click()
    # Collapse QuickPizza's ~50 internal spans (click the chevron left of the row name);
    # the httpx POST stays visible to show the trace continues into the server.
    name = page.get_by_text("quickpizza/quickpizza", exact=True).first
    box = name.bounding_box()
    page.mouse.click(box["x"] - 10, box["y"] + box["height"] / 2)
    # Expand the LAST `chat` span: its details open below it, so the whole
    # invoke_agent -> chat -> execute_tool -> chat tree stays visible above.
    page.get_by_text("chat openai/gpt-oss-120b").last.click()
    page.wait_for_timeout(1000)
    # Scroll the waterfall header to the top of the viewport.
    page.get_by_text("Service & Operation", exact=True).evaluate("e => e.scrollIntoView({block: 'start'})")
    page.wait_for_timeout(1000)
    page.screenshot(path=OUT / "01-agent-trace.png")


def dashboard_shot(page: Page, time_from: str) -> None:
    # Tall viewport so all 5 rows render at once (Grafana lazy-loads off-screen panels).
    page.set_viewport_size({"width": 1600, "height": 1800})
    page.goto(f"{GRAFANA}/d/pizza-agent?orgId=1&kiosk&theme=dark&from={time_from}&to=now")
    page.get_by_text("cost: R$ 0").wait_for(timeout=30_000)  # text panel = panels are drawing
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(8000)  # let queries return and charts paint
    page.screenshot(path=OUT / "02-dashboard.png")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--trace", required=True, help="trace id for image 1 (happy path)")
    parser.add_argument("--from", dest="time_from", default="now-1h", help="dashboard time range start")
    parser.add_argument("--only", choices=["trace", "dashboard"], help="capture just one image")
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport=VIEWPORT, device_scale_factor=2, color_scheme="dark")
        login(page)
        if args.only != "dashboard":
            trace_shot(page, args.trace)
        if args.only != "trace":
            dashboard_shot(page, args.time_from)
        browser.close()
    print("saved to", OUT)


if __name__ == "__main__":
    main()
