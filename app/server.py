"""Offline dashboard server for the route-planning agent (standard library only).

Run:  python -m app.server --port 3720     then open http://127.0.0.1:3720/

The server is stateless: every request carries the map parameters and the map
is regenerated deterministically from its seed (with a small LRU cache), so
every algorithm always runs on exactly the same graph, costs, start and goal.
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import sys
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from route_agent import (ALGORITHM_LABELS, ALGORITHMS, BARRIERS, COST_DISTS,  # noqa: E402
                         DENSITY_K, DISTANCE_BANDS, V_MAX, choose_endpoints,
                         generate_campus, timed_search)

STATIC = Path(__file__).resolve().parent / "static"
APP_HEURISTICS = ("normal", "weakened", "zero")
MAX_SIZE = 1000
_cache: "OrderedDict[tuple, object]" = OrderedDict()


class BadRequest(ValueError):
    pass


def map_params(body: dict) -> dict:
    try:
        p = {
            "size": int(body.get("size", 50)),
            "density": str(body.get("density", "medium")),
            "cost_dist": str(body.get("cost_dist", "uniform")),
            "variation": float(body.get("variation", 1.0)),
            "seed": int(body.get("seed", 42)),
            "barrier": str(body.get("barrier", "none")),
        }
    except (TypeError, ValueError) as exc:
        raise BadRequest(f"invalid map parameter: {exc}") from exc
    if not 5 <= p["size"] <= MAX_SIZE:
        raise BadRequest(f"size must be between 5 and {MAX_SIZE}")
    if p["density"] not in DENSITY_K:
        raise BadRequest(f"density must be one of {sorted(DENSITY_K)}")
    if p["cost_dist"] not in COST_DISTS:
        raise BadRequest(f"cost_dist must be one of {list(COST_DISTS)}")
    if not 0 <= p["variation"] <= 5:
        raise BadRequest("variation must be between 0 and 5")
    if p["barrier"] not in BARRIERS:
        raise BadRequest(f"barrier must be one of {list(BARRIERS)}")
    return p


def get_graph(p: dict):
    key = tuple(sorted(p.items()))
    if key in _cache:
        _cache.move_to_end(key)
        return _cache[key]
    g = generate_campus(**p)
    _cache[key] = g
    if len(_cache) > 16:
        _cache.popitem(last=False)
    return g


def endpoints(body: dict, g):
    try:
        s, t = int(body["start"]), int(body["goal"])
    except (KeyError, TypeError, ValueError) as exc:
        raise BadRequest("start and goal node ids are required") from exc
    if not (0 <= s < g.num_nodes and 0 <= t < g.num_nodes):
        raise BadRequest("start/goal out of range for this map")
    return s, t


def heuristic_of(body: dict) -> str:
    h = str(body.get("heuristic", "normal"))
    if h not in APP_HEURISTICS:
        raise BadRequest(f"heuristic must be one of {list(APP_HEURISTICS)}")
    return h


def repeats_of(body: dict) -> int:
    try:
        r = int(body.get("repeats", 7))
    except (TypeError, ValueError) as exc:
        raise BadRequest("repeats must be an integer") from exc
    return max(1, min(r, 50))


def validate_path(g, res) -> bool:
    if not res.success:
        return True
    if res.path[0] != res.start or res.path[-1] != res.goal:
        return False
    try:
        return abs(g.path_cost(res.path) - res.cost) < 1e-9
    except ValueError:
        return False


def run_one(g, s, t, algorithm, heuristic, repeats):
    res = timed_search(g, s, t, algorithm, heuristic, repeats=repeats)
    d = res.to_dict()
    d["path_valid"] = validate_path(g, res)
    d["path_names"] = [g.nodes[i].name for i in res.path]
    return d


# ------------------------------------------------------------------ handlers
def api_options(_body):
    return {
        "algorithms": [{"id": a, "label": ALGORITHM_LABELS[a]} for a in ALGORITHMS],
        "heuristics": list(APP_HEURISTICS),
        "densities": list(DENSITY_K),
        "cost_dists": list(COST_DISTS),
        "barriers": list(BARRIERS),
        "distances": list(DISTANCE_BANDS),
        "v_max_m_per_min": V_MAX,
        "max_size": MAX_SIZE,
    }


def api_generate(body):
    p = map_params(body)
    g = get_graph(p)
    distance = str(body.get("distance", "long"))
    if distance not in DISTANCE_BANDS:
        raise BadRequest(f"distance must be one of {list(DISTANCE_BANDS)}")
    s, t = choose_endpoints(g, distance, int(body.get("query_seed", 0)))
    out = g.to_dict()
    out["suggested"] = {"start": s, "goal": t, "distance": distance}
    return out


def api_endpoints(body):
    p = map_params(body)
    g = get_graph(p)
    distance = str(body.get("distance", "long"))
    if distance not in DISTANCE_BANDS:
        raise BadRequest(f"distance must be one of {list(DISTANCE_BANDS)}")
    s, t = choose_endpoints(g, distance, int(body.get("query_seed", 0)))
    return {"start": s, "goal": t, "distance": distance}


def api_search(body):
    p = map_params(body)
    g = get_graph(p)
    s, t = endpoints(body, g)
    algorithm = str(body.get("algorithm", "astar"))
    if algorithm not in ALGORITHMS:
        raise BadRequest(f"algorithm must be one of {list(ALGORITHMS)}")
    res = run_one(g, s, t, algorithm, heuristic_of(body), repeats_of(body))
    res["fingerprint"] = g.fingerprint()
    return res


def api_compare(body):
    p = map_params(body)
    g = get_graph(p)
    s, t = endpoints(body, g)
    h = heuristic_of(body)
    reps = repeats_of(body)
    results = {a: run_one(g, s, t, a, h, reps) for a in ALGORITHMS}
    ucs = results["ucs"]
    summary = {"fingerprint": g.fingerprint(), "heuristic": h}
    if ucs["success"]:
        a, gr = results["astar"], results["greedy"]
        summary["astar_matches_ucs"] = abs(a["cost"] - ucs["cost"]) < 1e-9
        summary["astar_expansion_reduction_pct"] = round(
            100 * (1 - a["nodes_explored"] / ucs["nodes_explored"]), 2)
        summary["greedy_expansion_reduction_pct"] = round(
            100 * (1 - gr["nodes_explored"] / ucs["nodes_explored"]), 2)
        summary["greedy_cost_penalty_pct"] = round(100 * (gr["cost"] / ucs["cost"] - 1), 2) \
            if ucs["cost"] > 0 else 0.0
    return {"results": results, "summary": summary}


ROUTES = {
    "/api/options": api_options,
    "/api/generate": api_generate,
    "/api/endpoints": api_endpoints,
    "/api/search": api_search,
    "/api/compare": api_compare,
}


class Handler(BaseHTTPRequestHandler):
    server_version = "RouteAgent/1.0"

    def log_message(self, fmt, *args):  # keep the console quiet
        if getattr(self.server, "verbose", False):
            super().log_message(fmt, *args)

    def _send(self, code, payload, ctype="application/json"):
        data = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _api(self, path, body):
        try:
            self._send(200, ROUTES[path](body))
        except BadRequest as exc:
            self._send(400, {"error": str(exc)})
        except Exception as exc:  # pragma: no cover - surfaced to the UI
            self._send(500, {"error": f"{type(exc).__name__}: {exc}"})

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path in ROUTES:
            return self._api(path, {})
        if path == "/":
            path = "/index.html"
        target = (STATIC / path.lstrip("/")).resolve()
        if STATIC not in target.parents or not target.is_file():
            return self._send(404, {"error": "not found"})
        ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        self._send(200, target.read_bytes(), ctype)

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        if path not in ROUTES:
            return self._send(404, {"error": "not found"})
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(body, dict):
                raise ValueError("body must be a JSON object")
        except ValueError as exc:
            return self._send(400, {"error": f"invalid JSON: {exc}"})
        self._api(path, body)


class _Server(ThreadingHTTPServer):
    # On Windows SO_REUSEADDR lets two processes share a port silently; refuse instead.
    allow_reuse_address = False
    daemon_threads = True


def make_server(host="127.0.0.1", port=3720, verbose=False):
    srv = _Server((host, port), Handler)
    srv.verbose = verbose
    return srv


def main(argv=None):
    ap = argparse.ArgumentParser(description="Route-planning agent dashboard")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=3720)
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args(argv)
    srv = make_server(args.host, args.port, args.verbose)
    print(f"Route-planning agent dashboard running at http://{args.host}:{args.port}/  (Ctrl+C to stop)",
          flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
