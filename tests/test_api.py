"""HTTP API tests: every dashboard control maps to a working, validated parameter."""
import json
import threading
import urllib.error
import urllib.request

import pytest

from app.server import make_server


@pytest.fixture(scope="module")
def base():
    srv = make_server(port=0)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


def post(base, path, body):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


MAP = dict(size=60, density="medium", cost_dist="uniform", variation=1.0, seed=42, barrier="none")


def test_static_page_and_options(base):
    with urllib.request.urlopen(base + "/") as r:
        html = r.read().decode()
    for testid in ("generate", "run", "compare", "algorithm", "heuristic", "size", "density", "cost_dist",
                   "variation", "seed", "start", "goal", "barrier"):
        assert f'data-testid="{testid}"' in html
    with urllib.request.urlopen(base + "/api/options") as r:
        opts = json.loads(r.read())
    assert [a["id"] for a in opts["algorithms"]] == ["ucs", "greedy", "astar"]
    assert opts["heuristics"] == ["normal", "weakened", "zero"]


def test_generate_respects_every_map_control(base):
    code, g = post(base, "/api/generate", MAP)
    assert code == 200 and g["stats"]["num_nodes"] == 60 and g["stats"]["components"] == 1
    fp = g["stats"]["fingerprint"]
    assert post(base, "/api/generate", MAP)[1]["stats"]["fingerprint"] == fp  # reproducible
    for change in (dict(size=80), dict(density="high"), dict(cost_dist="bimodal"), dict(variation=2.5),
                   dict(seed=43), dict(barrier="wall")):
        code, g2 = post(base, "/api/generate", {**MAP, **change})
        assert code == 200 and g2["stats"]["fingerprint"] != fp, change
    assert post(base, "/api/generate", {**MAP, "density": "high"})[1]["stats"]["average_degree"] > \
        post(base, "/api/generate", {**MAP, "density": "low"})[1]["stats"]["average_degree"]
    assert post(base, "/api/generate", {**MAP, "barrier": "split"})[1]["stats"]["components"] >= 2


@pytest.mark.parametrize("algorithm", ["ucs", "greedy", "astar"])
@pytest.mark.parametrize("heuristic", ["normal", "weakened", "zero"])
def test_search_every_algorithm_and_heuristic(base, algorithm, heuristic):
    code, r = post(base, "/api/search", {**MAP, "start": 3, "goal": 50, "algorithm": algorithm,
                                         "heuristic": heuristic})
    assert code == 200
    assert r["algorithm"] == algorithm and r["success"] and r["path_valid"]
    assert r["path"][0] == 3 and r["path"][-1] == 50
    assert r["nodes_explored"] == len(r["explored_order"]) > 0
    assert r["runtime_ms"] > 0 and r["runtime_repeats"] == 7
    assert r["heuristic"] == ("zero" if algorithm == "ucs" else heuristic)


def test_start_goal_selection_changes_route(base):
    _, a = post(base, "/api/search", {**MAP, "start": 3, "goal": 50, "algorithm": "astar"})
    _, b = post(base, "/api/search", {**MAP, "start": 10, "goal": 20, "algorithm": "astar"})
    assert a["path"] != b["path"] and b["path"][0] == 10 and b["path"][-1] == 20


def test_compare_runs_all_three_on_identical_instance(base):
    code, c = post(base, "/api/compare", {**MAP, "start": 3, "goal": 50, "heuristic": "normal"})
    assert code == 200 and set(c["results"]) == {"ucs", "greedy", "astar"}
    u, a, g = c["results"]["ucs"], c["results"]["astar"], c["results"]["greedy"]
    assert c["summary"]["astar_matches_ucs"] and a["cost"] == pytest.approx(u["cost"])
    assert g["cost"] >= u["cost"] - 1e-9
    assert a["nodes_explored"] <= u["nodes_explored"]


def test_endpoints_by_distance(base):
    code, e = post(base, "/api/endpoints", {**MAP, "distance": "short", "query_seed": 1})
    assert code == 200 and 0 <= e["start"] < 60 and 0 <= e["goal"] < 60


def test_unreachable_reported_as_failure(base):
    _, g = post(base, "/api/generate", {**MAP, "barrier": "split"})
    s, t = g["suggested"]["start"], g["suggested"]["goal"]
    _, c = post(base, "/api/compare", {**MAP, "barrier": "split", "start": s, "goal": t})
    assert all(not r["success"] and r["cost"] is None for r in c["results"].values())


@pytest.mark.parametrize("path,body", [
    ("/api/generate", {**MAP, "size": 3}),
    ("/api/generate", {**MAP, "density": "dense"}),
    ("/api/generate", {**MAP, "variation": 9}),
    ("/api/generate", {**MAP, "seed": "abc"}),
    ("/api/search", {**MAP, "start": 0, "goal": 999}),
    ("/api/search", {**MAP, "start": 0, "goal": 1, "algorithm": "bfs"}),
    ("/api/search", {**MAP, "start": 0, "goal": 1, "heuristic": "inflated"}),
    ("/api/compare", {**MAP}),
])
def test_invalid_input_returns_400(base, path, body):
    code, r = post(base, path, body)
    assert code == 400 and "error" in r
