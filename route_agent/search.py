"""Uniform Cost Search, Greedy Best-First Search and A* (implemented from scratch).

All three share one best-first graph-search engine (AIMA 4th ed. BEST-FIRST-SEARCH)
and differ only in the evaluation function used to order the frontier:

    UCS     f(n) = g(n)
    Greedy  f(n) = h(n)
    A*      f(n) = g(n) + h(n)

Measurement definitions (used by the app, the tests and the experiments):

* nodes_explored -- number of nodes removed from the frontier and goal-tested
  (stale duplicate entries are skipped and NOT counted). The goal node counts
  when it is popped. This is the "nodes expanded" metric in the report.
* nodes_generated -- number of frontier insertions (child nodes generated with
  a new best g).
* max_frontier -- largest frontier (priority queue) size during the search.
* runtime -- wall-clock time of ``search()`` measured with time.perf_counter_ns
  by the caller (see ``timed_search``); heuristic evaluation is included.

UCS and A* re-open a node when a strictly cheaper g is found (AIMA "reached"
table); with the consistent heuristics used here this never re-expands a node.
Greedy keeps the first path that discovers each node and never re-opens it.
Ties in f are broken first-in-first-out by an insertion counter, which makes
every run fully deterministic.
"""
from __future__ import annotations

import gc
import heapq
import math
import statistics
import time
from dataclasses import dataclass, field
from itertools import count

from .graph import V_MAX, CampusGraph

ALGORITHMS = ("ucs", "greedy", "astar")
ALGORITHM_LABELS = {"ucs": "Uniform Cost Search", "greedy": "Greedy Best-First", "astar": "A* Search"}
# heuristic name -> weight applied to straight-line time
HEURISTICS = {"normal": 1.0, "weakened": 0.5, "zero": 0.0, "inflated": 2.0}


def straight_line_time(g: CampusGraph, n: int, goal: int) -> float:
    """Straight-line distance to the goal divided by the maximum walking speed."""
    return g.distance(n, goal) / V_MAX


def make_heuristic(g: CampusGraph, goal: int, kind: str = "normal"):
    if kind not in HEURISTICS:
        raise ValueError(f"heuristic must be one of {sorted(HEURISTICS)}")
    w = HEURISTICS[kind]
    if w == 0.0:
        return lambda n: 0.0
    gx, gy = g.nodes[goal].x, g.nodes[goal].y
    nodes = g.nodes

    def h(n: int) -> float:
        nd = nodes[n]
        return w * math.hypot(nd.x - gx, nd.y - gy) / V_MAX

    return h


@dataclass
class SearchResult:
    algorithm: str
    heuristic: str
    start: int
    goal: int
    success: bool
    path: list[int]
    cost: float | None
    nodes_explored: int
    nodes_generated: int
    max_frontier: int
    explored_order: list[int] = field(default_factory=list)
    runtime_ms: float | None = None
    runtime_ms_runs: list[float] = field(default_factory=list)

    def to_dict(self, include_order: bool = True) -> dict:
        d = {
            "algorithm": self.algorithm,
            "algorithm_label": ALGORITHM_LABELS[self.algorithm],
            "heuristic": self.heuristic,
            "heuristic_weight": HEURISTICS[self.heuristic],
            "start": self.start,
            "goal": self.goal,
            "success": self.success,
            "path": self.path,
            "path_edges": max(0, len(self.path) - 1),
            "cost": None if self.cost is None else round(self.cost, 6),
            "nodes_explored": self.nodes_explored,
            "nodes_generated": self.nodes_generated,
            "max_frontier": self.max_frontier,
            "runtime_ms": None if self.runtime_ms is None else round(self.runtime_ms, 4),
            "runtime_repeats": len(self.runtime_ms_runs),
        }
        if include_order:
            d["explored_order"] = self.explored_order
        return d


def search(g: CampusGraph, start: int, goal: int, algorithm: str = "astar",
           heuristic: str = "normal", record_order: bool = True) -> SearchResult:
    if algorithm not in ALGORITHMS:
        raise ValueError(f"algorithm must be one of {ALGORITHMS}")
    n = g.num_nodes
    if not (0 <= start < n and 0 <= goal < n):
        raise ValueError("start and goal must be valid node ids")
    # UCS ignores the heuristic entirely (reported as 'zero').
    hname = "zero" if algorithm == "ucs" else heuristic
    h = make_heuristic(g, goal, hname)
    adj = g.adj
    greedy = algorithm == "greedy"

    if algorithm == "ucs":
        def f(gv, node): return gv
    elif algorithm == "greedy":
        def f(gv, node): return h(node)
    else:
        def f(gv, node): return gv + h(node)

    tie = count()
    frontier = [(f(0.0, start), next(tie), 0.0, start)]
    reached = {start: 0.0}       # best g found so far for each node
    parent = {start: None}
    explored = 0
    generated = 1
    max_frontier = 1
    order = [] if record_order else None

    while frontier:
        _f, _t, gv, node = heapq.heappop(frontier)
        if gv > reached[node]:
            continue  # stale entry: a cheaper path to node was found later
        explored += 1
        if record_order:
            order.append(node)
        if node == goal:
            path = []
            cur = node
            while cur is not None:
                path.append(cur)
                cur = parent[cur]
            path.reverse()
            return SearchResult(algorithm, hname, start, goal, True, path, gv, explored,
                                generated, max_frontier, order or [])
        for child, c in adj[node].items():
            g2 = gv + c
            # Greedy never revisits a discovered node (classic graph search):
            # its f ignores g, so re-opening for a cheaper g would only add work.
            if child not in reached or (not greedy and g2 < reached[child]):
                reached[child] = g2
                parent[child] = node
                heapq.heappush(frontier, (f(g2, child), next(tie), g2, child))
                generated += 1
        if len(frontier) > max_frontier:
            max_frontier = len(frontier)

    return SearchResult(algorithm, hname, start, goal, False, [], None, explored,
                        generated, max_frontier, order or [])


def timed_search(g: CampusGraph, start: int, goal: int, algorithm: str = "astar",
                 heuristic: str = "normal", repeats: int = 5, min_total_ms: float = 0.0,
                 record_order: bool = True) -> SearchResult:
    """Run ``search`` repeatedly and report the median wall-clock time.

    The search is deterministic, so every repeat returns the identical result;
    only the timing varies. Garbage collection is paused during timing.
    ``min_total_ms`` adds extra repeats (up to 200) for very fast searches so
    that sub-millisecond timings are not dominated by timer noise.
    """
    runs: list[float] = []
    result = None
    gc_was = gc.isenabled()
    gc.disable()
    try:
        i = 0
        while i < max(1, repeats) or (sum(runs) < min_total_ms and i < 200):
            t0 = time.perf_counter_ns()
            r = search(g, start, goal, algorithm, heuristic, record_order=record_order)
            t1 = time.perf_counter_ns()
            runs.append((t1 - t0) / 1e6)
            result = result or r
            i += 1
    finally:
        if gc_was:
            gc.enable()
    result.runtime_ms_runs = runs
    result.runtime_ms = statistics.median(runs)
    return result
