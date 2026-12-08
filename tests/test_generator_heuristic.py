"""Map generator reproducibility/structure and heuristic admissibility/consistency."""
import itertools
import math

import pytest

from route_agent import (BARRIERS, COST_DISTS, V_MAX, choose_endpoints, generate_campus, make_heuristic,
                         search)


def test_same_seed_same_map_different_seed_different_map():
    a = generate_campus(100, "medium", "skewed", 1.5, 7)
    b = generate_campus(100, "medium", "skewed", 1.5, 7)
    c = generate_campus(100, "medium", "skewed", 1.5, 8)
    assert a.fingerprint() == b.fingerprint()
    assert a.to_dict() == b.to_dict()
    assert a.fingerprint() != c.fingerprint()


def test_endpoint_choice_is_reproducible():
    g = generate_campus(100, "medium", "uniform", 1.0, 3)
    assert choose_endpoints(g, "long", 5) == choose_endpoints(g, "long", 5)


@pytest.mark.parametrize("size", [25, 50, 100, 250, 500])
def test_requested_size_and_connectivity(size):
    g = generate_campus(size, "low", "uniform", 1.0, 1)
    assert g.num_nodes == size
    assert g.is_connected()


def test_density_increases_average_degree():
    degs = [generate_campus(200, d, "uniform", 1.0, 2).average_degree() for d in ("low", "medium", "high")]
    assert degs[0] < degs[1] < degs[2]


def test_cost_variation_controls_spread():
    def factors(v):
        g = generate_campus(150, "medium", "uniform", v, 4)
        return [c / (g.distance(a, b) / V_MAX) for a, b, c in g.edges()]
    f0, f2 = factors(0.0), factors(2.0)
    assert max(f0) == pytest.approx(1.0) and min(f0) == pytest.approx(1.0)
    assert max(f2) > 2.0 and min(f2) >= 1.0


ALL = list(itertools.product([30, 80], ["low", "high"], COST_DISTS, BARRIERS, [1, 2]))


@pytest.mark.parametrize("size,density,cd,barrier,seed", ALL)
def test_edge_costs_positive_and_at_least_free_flow_time(size, density, cd, barrier, seed):
    g = generate_campus(size, density, cd, 1.5, seed, barrier)
    for a, b, c in g.edges():
        assert c > 0
        assert c >= g.distance(a, b) / V_MAX - 1e-12


@pytest.mark.parametrize("size,density,cd,barrier,seed", ALL)
def test_normal_heuristic_admissible_and_consistent(size, density, cd, barrier, seed):
    g = generate_campus(size, density, cd, 1.5, seed, barrier)
    for goal in (0, size // 2, size - 1):
        h = make_heuristic(g, goal, "normal")
        # consistency: h(n) <= c(n, m) + h(m) for every walkway, both directions
        for a, b, c in g.edges():
            assert h(a) <= c + h(b) + 1e-9
            assert h(b) <= c + h(a) + 1e-9
        assert h(goal) == 0.0
        # admissibility: h(n) <= true optimal cost to goal (UCS from every node)
        for n in range(0, size, 7):
            r = search(g, n, goal, "ucs", record_order=False)
            if r.success:
                assert h(n) <= r.cost + 1e-9


def test_weakened_and_zero_bounded_by_normal():
    g = generate_campus(60, "medium", "uniform", 1.0, 1)
    hn, hw, hz = (make_heuristic(g, 5, k) for k in ("normal", "weakened", "zero"))
    for n in range(60):
        assert hz(n) == 0.0
        assert hw(n) == pytest.approx(0.5 * hn(n))
        assert hn(n) == pytest.approx(g.distance(n, 5) / V_MAX)


def test_wall_barrier_only_crossable_through_gap():
    g = generate_campus(150, "medium", "uniform", 1.0, 5, barrier="wall")
    assert g.is_connected()
    wx, gap = g.params["wall_x"], g.params["gap_from_y"]
    crossings = 0
    for a, b, _c in g.edges():
        na, nb = g.nodes[a], g.nodes[b]
        if (na.x - wx) * (nb.x - wx) < 0:
            crossings += 1
            cy = na.y + (wx - na.x) * (nb.y - na.y) / (nb.x - na.x)
            assert cy >= gap - 1e-6
    assert crossings >= 1


@pytest.mark.parametrize("size", [25, 30, 50])
def test_wall_maps_always_connected_regression(size):
    # Regression: small wall maps (25 nodes, seeds 3 and 7) had no walkway through the gap.
    for seed in range(1, 31):
        assert generate_campus(size, "medium", "uniform", 1.0, seed, barrier="wall").is_connected(), seed


def test_split_barrier_disconnects():
    g = generate_campus(150, "medium", "uniform", 1.0, 5, barrier="split")
    assert len(g.components()) >= 2


@pytest.mark.parametrize("kwargs", [dict(size=1), dict(density="dense"), dict(cost_dist="normal"),
                                    dict(variation=-1), dict(barrier="river")])
def test_invalid_generator_parameters(kwargs):
    with pytest.raises(ValueError):
        generate_campus(**{**dict(size=20), **kwargs})


def test_distance_bands_order_by_straight_line():
    g = generate_campus(200, "medium", "uniform", 1.0, 6)
    d = {}
    for band in ("short", "medium", "long"):
        vals = [g.distance(*choose_endpoints(g, band, k)) for k in range(10)]
        d[band] = sum(vals) / len(vals)
    assert d["short"] < d["medium"] < d["long"]
    assert math.isfinite(d["long"])
