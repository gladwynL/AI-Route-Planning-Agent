"""Real-browser end-to-end test of the dashboard (Playwright + Chromium).

Run:  python -m pytest -m e2e -q
Screenshots are written to docs/screenshots/.
"""
import threading
from pathlib import Path

import pytest

from app.server import make_server

pytestmark = pytest.mark.e2e
SHOTS = Path(__file__).resolve().parent.parent / "docs" / "screenshots"


@pytest.fixture(scope="module")
def page():
    from playwright.sync_api import sync_playwright
    srv = make_server(port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    SHOTS.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        pg = browser.new_page(viewport={"width": 1600, "height": 1000})
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        pg.goto(url)
        pg.wait_for_selector("[data-testid=map] circle")
        pg.errors = errors
        yield pg
        browser.close()
    srv.shutdown()
    srv.server_close()


def tid(name):
    return f"[data-testid={name}]"


def set_map(pg, size="50", density="medium", cost="uniform", variation="1", seed="42", barrier="none"):
    pg.fill(tid("size"), size)
    pg.select_option(tid("density"), density)
    pg.select_option(tid("cost_dist"), cost)
    pg.fill(tid("variation"), variation)
    pg.fill(tid("seed"), seed)
    pg.select_option(tid("barrier"), barrier)
    pg.click(tid("generate"))
    pg.wait_for_function(
        f"document.querySelector('#mapTitle').textContent.includes('seed {seed}, {density} density, {cost} costs')"
        f" && document.querySelector('[data-testid=map-stats]').textContent.startsWith('{size} nodes')")


def card(pg, key):
    return pg.locator(".card", has_text=key).locator(".v").inner_text()


def test_initial_load_shows_map(page):
    assert page.locator(tid("map") + " line").count() > 50
    assert "50 nodes" in page.inner_text(tid("map-stats"))
    page.screenshot(path=str(SHOTS / "01_initial_map.png"), full_page=True)


@pytest.mark.parametrize("alg,label", [("ucs", "Uniform Cost Search"), ("greedy", "Greedy Best-First"),
                                       ("astar", "A* Search")])
def test_run_each_algorithm(page, alg, label):
    set_map(page, size="100", seed="7")
    page.select_option(tid("distance"), "long")
    page.click(tid("pick-pair"))
    page.select_option(tid("algorithm"), alg)
    page.select_option(tid("heuristic"), "normal")
    page.click(tid("run"))
    page.wait_for_selector(".card:has-text('Status') .v.ok")
    assert label in page.inner_text(tid("result"))
    assert int(card(page, "Nodes explored")) > 0
    assert card(page, "Path valid") == "yes"
    assert page.locator("polyline.pathline").count() == 1
    assert page.locator("[data-testid=map] .node.explored").count() > 0


def test_single_runs_screenshot(page):
    set_map(page, size="100", seed="4")
    page.select_option(tid("heuristic"), "normal")
    for alg in ("ucs", "greedy", "astar"):
        page.select_option(tid("algorithm"), alg)
        page.click(tid("run"))
        page.wait_for_selector(f".card:has-text('{ {'ucs': 'Uniform', 'greedy': 'Greedy', 'astar': 'A*'}[alg] }')")
        page.screenshot(path=str(SHOTS / f"02_single_run_{alg}.png"), full_page=True)


def test_compare_all_algorithms(page):
    set_map(page, size="100", seed="4")
    page.select_option(tid("heuristic"), "normal")
    page.click(tid("compare"))
    page.wait_for_selector(tid("compare-table") + " tbody tr")
    rows = page.locator(tid("compare-table") + " tbody tr")
    assert rows.count() == 3
    txt = page.inner_text(tid("compare-table"))
    assert "Uniform Cost Search" in txt and "Greedy Best-First" in txt and "A* Search" in txt
    assert rows.nth(0).locator("td").nth(4).inner_text() == "optimal"
    assert rows.nth(2).locator("td").nth(4).inner_text() == "optimal"
    summary = page.inner_text(tid("compare-summary"))
    assert "A* matched the optimal UCS cost" in summary
    assert page.locator(".mini svg polyline.pathline").count() == 3
    page.screenshot(path=str(SHOTS / "03_compare_all_seed4_100.png"), full_page=True)


def test_heuristic_settings_change_astar_effort(page):
    set_map(page, size="250", seed="11")
    explored = {}
    for h in ("normal", "weakened", "zero"):
        page.select_option(tid("algorithm"), "astar")
        page.select_option(tid("heuristic"), h)
        page.click(tid("compare"))
        page.wait_for_function(f"document.querySelector('[data-testid=compare-summary]').textContent.includes('Heuristic: {h}')")
        explored[h] = int(page.locator(tid("compare-table") + " tbody tr").nth(2).locator("td").nth(5).inner_text())
        assert "A* matched the optimal UCS cost" in page.inner_text(tid("compare-summary"))
        page.screenshot(path=str(SHOTS / f"04_heuristic_{h}_seed11_250.png"), full_page=True)
    assert explored["normal"] <= explored["weakened"] <= explored["zero"]


def test_difficult_wall_case(page):
    set_map(page, size="250", seed="4", barrier="wall")
    page.select_option(tid("heuristic"), "normal")
    page.click(tid("compare"))
    page.wait_for_selector(tid("compare-table") + " tbody tr")
    assert "A* matched the optimal UCS cost" in page.inner_text(tid("compare-summary"))
    assert page.locator(tid("map") + " line.wall").count() == 1
    assert page.locator("line.wall").count() == 4  # main map + three comparison panels
    page.screenshot(path=str(SHOTS / "05_wall_difficult_case.png"), full_page=True)


def test_disconnected_case_reports_failure(page):
    set_map(page, size="100", seed="3", barrier="split")
    page.click(tid("compare"))
    page.wait_for_selector(tid("compare-table") + " tbody tr")
    assert page.locator(tid("compare-table") + " td.bad").count() == 3
    assert "No route exists" in page.inner_text(tid("compare-summary"))
    page.screenshot(path=str(SHOTS / "06_disconnected_failure.png"), full_page=True)


def test_map_click_sets_start_and_goal_and_seed_reproducible(page):
    set_map(page, size="50", seed="42")
    stats1 = page.inner_text(tid("map-stats"))
    page.locator(tid("map") + " circle.hit").nth(5).click()
    assert page.input_value(tid("start")) == "5"
    page.locator(tid("map") + " circle.hit").nth(9).click()
    assert page.input_value(tid("goal")) == "9"
    set_map(page, size="50", seed="43")
    set_map(page, size="50", seed="42")
    assert page.inner_text(tid("map-stats")) == stats1  # same seed -> same map id


def test_other_controls_and_animation(page):
    set_map(page, size="80", density="high", cost="bimodal", variation="2", seed="5")
    assert "high density, bimodal costs" in page.inner_text("#mapTitle")
    page.select_option(tid("distance"), "short")
    page.click(tid("pick-pair"))
    page.check(tid("animate"))
    page.select_option(tid("algorithm"), "ucs")
    page.click(tid("run"))
    page.wait_for_selector("polyline.pathline", timeout=10000)
    page.uncheck(tid("animate"))
    page.screenshot(path=str(SHOTS / "07_high_density_bimodal_short.png"), full_page=True)


def test_invalid_input_shows_error(page):
    page.fill(tid("size"), "3")
    page.click(tid("generate"))
    page.wait_for_function("document.querySelector('[data-testid=error]').textContent.length > 0")
    assert "size must be between" in page.inner_text(tid("error"))
    page.fill(tid("size"), "50")


def test_no_browser_errors(page):
    real = [e for e in page.errors if "400" not in e]  # the deliberate invalid-size request logs a 400
    assert real == []
