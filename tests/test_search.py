"""Correctness tests for UCS, Greedy Best-First and A*."""
import itertools
import math

import pytest

from route_agent import (ALGORITHMS, V_MAX, CampusGraph, Node, choose_endpoints, generate_campus,
                         search, timed_search)

ADMISSIBLE = ("normal", "weakened", "zero")


def floyd_warshall(g):
    """Independent all-pairs shortest path (no shared code with the searches)."""
    n = g.num_nodes
    d = [[math.inf] * n for _ in range(n)]
    for i in range(n):
        d[i][i] = 0.0
    for a, b, c in g.edges():
        d[a][b] = d[b][a] = min(d[a][b], c)
    for k in range(n):
        dk = d[k]
        for i in range(n):
            dik = d[i][k]
            if dik == math.inf:
                continue
            di = d[i]
            for j in range(n):
                if dik + dk[j] < di[j]:
                    di[j] = dik + dk[j]
    return d


def check_path(g, r, start, goal):
    assert r.path[0] == start and r.path[-1] == goal
    for a, b in zip(r.path, r.path[1:]):
        assert g.has_edge(a, b), f"{a}->{b} is not a real walkway"
    assert len(set(r.path)) == len(r.path), "path revisits a node"
    assert r.cost == pytest.approx(sum(g.adj[a][b] for a, b in zip(r.path, r.path[1:])), abs=1e-9)


GRAPH_CASES = [(size, dens, cd, seed)
               for size, dens, cd, seed in itertools.product([12, 30, 60], ["low", "medium", "high"],
                                                              ["constant", "uniform", "skewed", "bimodal"], [1, 2])]


@pytest.mark.parametrize("size,density,cost_dist,seed", GRAPH_CASES)
def test_ucs_and_admissible_astar_are_optimal_on_all_pairs_sample(size, density, cost_dist, seed):
    g = generate_campus(size, density, cost_dist, 1.0, seed)
    d = floyd_warshall(g)
    pairs = [(s, t) for s in range(0, size, max(1, size // 6)) for t in range(size - 1, -1, -max(1, size // 5))]
    for s, t in pairs:
        ucs = search(g, s, t, "ucs")
        assert ucs.success
        assert ucs.cost == pytest.approx(d[s][t], abs=1e-9)
        check_path(g, ucs, s, t)
        for h in ADMISSIBLE:
            a = search(g, s, t, "astar", h)
            assert a.success and a.cost == pytest.approx(d[s][t], abs=1e-9), (s, t, h)
            check_path(g, a, s, t)
        gr = search(g, s, t, "greedy")
        assert gr.success
        check_path(g, gr, s, t)
        assert gr.cost >= d[s][t] - 1e-9  # Greedy can never beat the optimum


def test_greedy_trades_quality_for_speed_on_aggregate():
    explored = {a: 0 for a in ALGORITHMS}
    worse = 0
    n = 0
    for seed in range(1, 21):
        g = generate_campus(100, "medium", "uniform", 1.0, seed)
        s, t = choose_endpoints(g, "long", 0)
        rs = {a: search(g, s, t, a) for a in ALGORITHMS}
        for a in ALGORITHMS:
            explored[a] += rs[a].nodes_explored
        worse += rs["greedy"].cost > rs["ucs"].cost + 1e-9
        n += 1
    assert explored["greedy"] < explored["astar"] < explored["ucs"]
    assert worse >= 1, "Greedy should be suboptimal on at least one instance"


def tiny_trap_graph():
    """Greedy follows the straight-line lure (0-1-3) and pays more than 0-2-3."""
    nodes = [Node(0, 0, 0, "building", "S"), Node(1, 50, 0, "intersection", "lure"),
             Node(2, 50, 60, "intersection", "detour"), Node(3, 100, 0, "building", "G")]
    g = CampusGraph(nodes)
    g.add_edge(0, 1, g.distance(0, 1) / V_MAX * 1.0)
    g.add_edge(1, 3, g.distance(1, 3) / V_MAX * 6.0)   # slow walkway (e.g. stairs)
    g.add_edge(0, 2, g.distance(0, 2) / V_MAX * 1.0)
    g.add_edge(2, 3, g.distance(2, 3) / V_MAX * 1.0)
    return g


def test_known_small_graph_answers():
    g = tiny_trap_graph()
    ucs, ast, gr = (search(g, 0, 3, a) for a in ("ucs", "astar", "greedy"))
    assert ucs.path == [0, 2, 3] and ast.path == [0, 2, 3]
    assert gr.path == [0, 1, 3]
    assert gr.cost > ucs.cost
    assert ucs.cost == pytest.approx(2 * math.hypot(50, 60) / V_MAX)


def test_start_equals_goal():
    g = generate_campus(30, "medium", "uniform", 1.0, 5)
    for a in ALGORITHMS:
        r = search(g, 7, 7, a)
        assert r.success and r.path == [7] and r.cost == 0.0 and r.nodes_explored == 1


def test_unreachable_goal_reports_failure_after_exhausting_component():
    nodes = [Node(i, 60.0 * i, 0, "intersection", f"J{i}") for i in range(5)]
    g = CampusGraph(nodes)
    g.add_edge(0, 1, 1.0)
    g.add_edge(1, 2, 1.0)
    g.add_edge(3, 4, 1.0)  # 3-4 island
    for a in ALGORITHMS:
        r = search(g, 0, 4, a)
        assert not r.success and r.path == [] and r.cost is None
        assert r.nodes_explored == 3  # the whole reachable component, each node once


def test_split_barrier_map_is_unsolvable_for_all_algorithms():
    g = generate_campus(100, "medium", "uniform", 1.0, 3, barrier="split")
    s, t = choose_endpoints(g, "long", 0)
    comp = next(c for c in g.components() if s in c)
    assert t not in comp
    for a in ALGORITHMS:
        r = search(g, s, t, a)
        assert not r.success
        assert len(set(r.explored_order)) == len(comp)


def test_explored_count_matches_order_and_ucs_expands_each_node_once():
    g = generate_campus(80, "high", "skewed", 2.0, 9)
    s, t = choose_endpoints(g, "long", 1)
    for a in ALGORITHMS:
        r = search(g, s, t, a)
        assert r.nodes_explored == len(r.explored_order)
        assert len(set(r.explored_order)) == len(r.explored_order)  # consistent h => no re-expansion
        assert r.explored_order[-1] == t


def test_astar_explores_no_more_than_ucs_with_consistent_heuristic():
    for seed in range(1, 16):
        g = generate_campus(150, "medium", "uniform", 1.0, seed)
        s, t = choose_endpoints(g, "long", 0)
        assert search(g, s, t, "astar").nodes_explored <= search(g, s, t, "ucs").nodes_explored


def test_zero_heuristic_astar_equals_ucs_exactly():
    g = generate_campus(120, "medium", "bimodal", 1.0, 4)
    s, t = choose_endpoints(g, "medium", 0)
    a, u = search(g, s, t, "astar", "zero"), search(g, s, t, "ucs")
    assert a.explored_order == u.explored_order and a.path == u.path


def test_weakened_heuristic_does_not_change_greedy():
    g = generate_campus(120, "medium", "uniform", 1.0, 8)
    s, t = choose_endpoints(g, "long", 0)
    a, b = search(g, s, t, "greedy", "normal"), search(g, s, t, "greedy", "weakened")
    assert a.explored_order == b.explored_order and a.path == b.path


def test_inflated_heuristic_can_lose_optimality():
    lost = 0
    for seed in range(1, 31):
        g = generate_campus(100, "medium", "bimodal", 2.0, seed)
        s, t = choose_endpoints(g, "long", 0)
        lost += search(g, s, t, "astar", "inflated").cost > search(g, s, t, "ucs").cost + 1e-9
    assert lost >= 1


def test_search_is_deterministic_and_timed_search_repeats():
    g = generate_campus(60, "medium", "uniform", 1.0, 2)
    r1 = search(g, 0, 59, "astar")
    r2 = search(g, 0, 59, "astar")
    assert r1.path == r2.path and r1.explored_order == r2.explored_order
    t = timed_search(g, 0, 59, "astar", repeats=5)
    assert len(t.runtime_ms_runs) == 5 and t.runtime_ms > 0 and t.path == r1.path


def test_invalid_arguments_rejected():
    g = generate_campus(20, "medium", "uniform", 1.0, 1)
    with pytest.raises(ValueError):
        search(g, 0, 1, "dijkstra")
    with pytest.raises(ValueError):
        search(g, 0, 1, "astar", "magic")
    with pytest.raises(ValueError):
        search(g, 0, 99, "ucs")
