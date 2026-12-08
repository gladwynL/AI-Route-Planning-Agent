"""Seeded random campus-map generator.

Every map is a pure function of its parameters: the same (size, density,
cost_dist, variation, seed, barrier) always produces the identical graph, so
all algorithms can be compared on exactly the same instance and any result can
be reproduced later.

Construction:
1. Place ``size`` nodes uniformly in a square campus whose side grows with
   sqrt(size) (so node spacing is about 50 m at every size), with a minimum
   separation enforced by rejection sampling.
2. Connect every node to its k nearest neighbours (k set by ``density``).
3. Optional barrier (a river/construction wall at x = side/2): ``wall`` keeps
   only crossings inside a narrow gap at the top of the map (a "difficult"
   detour case); ``split`` removes every crossing (a disconnected case).
4. Connectivity repair: repeatedly join the smallest component to its nearest
   node outside it (never through a barrier), so maps are connected unless
   ``barrier='split'``.
5. Edge cost (minutes) = length / V_MAX * factor with factor >= 1 drawn from
   the chosen cost distribution. factor >= 1 guarantees admissibility.
"""
from __future__ import annotations

import heapq
import math
import random

from .graph import V_MAX, CampusGraph, Node

DENSITY_K = {"low": 2, "medium": 4, "high": 7}
COST_DISTS = ("constant", "uniform", "skewed", "bimodal")
BARRIERS = ("none", "wall", "split")
DISTANCE_BANDS = {  # percentile band of all pairwise straight-line distances
    "short": (0.05, 0.25),
    "medium": (0.40, 0.60),
    "long": (0.85, 1.00),
}
NODE_SPACING_M = 50.0
WALL_GAP_FRACTION = 0.12  # gap occupies the top 12% of the wall

BUILDING_NAMES = [
    "Library", "Engineering Building", "Science Hall", "Student Centre", "Gym",
    "Business School", "Residence", "Cafeteria", "Health Centre", "Arts Hall",
    "Lecture Theatre", "Research Lab", "Admin Building", "Parking Garage",
    "Bookstore", "Music Hall", "Innovation Hub", "Athletics Field",
]


def campus_side(size: int) -> float:
    return NODE_SPACING_M * math.sqrt(size) * 2.0


def cost_factor(rng: random.Random, dist: str, variation: float) -> float:
    """Multiplier >= 1 applied to the free-flow (max-speed) walking time."""
    v = max(0.0, float(variation))
    if dist == "constant":
        return 1.0
    if dist == "uniform":
        return 1.0 + rng.uniform(0.0, v)
    if dist == "skewed":  # most walkways near free-flow, a long tail of slow ones
        return 1.0 + min(v * rng.expovariate(2.0), 3.0 * v)
    if dist == "bimodal":  # 20% congested walkways (stairs, crowds), rest fast
        if rng.random() < 0.2:
            return 1.0 + v + rng.uniform(0.0, v)
        return 1.0 + rng.uniform(0.0, 0.2 * v)
    raise ValueError(f"unknown cost distribution {dist!r}")


def _validate(size, density, cost_dist, variation, barrier):
    if not isinstance(size, int) or not (2 <= size <= 2000):
        raise ValueError("size must be an integer between 2 and 2000")
    if density not in DENSITY_K:
        raise ValueError(f"density must be one of {sorted(DENSITY_K)}")
    if cost_dist not in COST_DISTS:
        raise ValueError(f"cost_dist must be one of {COST_DISTS}")
    if not (0.0 <= float(variation) <= 5.0):
        raise ValueError("variation must be between 0 and 5")
    if barrier not in BARRIERS:
        raise ValueError(f"barrier must be one of {BARRIERS}")


def generate_campus(size: int = 50, density: str = "medium", cost_dist: str = "uniform",
                    variation: float = 1.0, seed: int = 42, barrier: str = "none") -> CampusGraph:
    _validate(size, density, cost_dist, variation, barrier)
    rng = random.Random(f"campus|{size}|{density}|{cost_dist}|{variation}|{seed}|{barrier}")
    side = campus_side(size)
    wall_x = side / 2.0
    gap_lo = side * (1.0 - WALL_GAP_FRACTION)
    min_sep = NODE_SPACING_M * 0.45

    # 1. node placement ---------------------------------------------------
    pts: list[tuple[float, float]] = []
    if barrier == "wall":
        # Two "bridge" nodes facing each other across the gap guarantee that at
        # least one walkway can cross it (otherwise small maps could end up
        # with no crossing at all and silently become disconnected).
        gap_mid = (gap_lo + side) / 2.0
        pts += [(wall_x - 0.6 * NODE_SPACING_M, gap_mid), (wall_x + 0.6 * NODE_SPACING_M, gap_mid)]
    for _ in range(size - len(pts)):
        best = None
        for _attempt in range(40):
            x, y = rng.uniform(0, side), rng.uniform(0, side)
            if barrier != "none" and abs(x - wall_x) < min_sep / 2:
                continue  # keep nodes off the wall itself
            if all((x - px) ** 2 + (y - py) ** 2 >= min_sep ** 2 for px, py in pts):
                best = (x, y)
                break
            best = best or (x, y)
        if best is None:  # every attempt hit the wall band; nudge off it
            x, y = rng.uniform(0, side), rng.uniform(0, side)
            best = (x if abs(x - wall_x) >= min_sep / 2 else wall_x + min_sep, y)
        pts.append(best)

    nodes = []
    name_count: dict[str, int] = {}
    for i, (x, y) in enumerate(pts):
        if rng.random() < 0.35:
            base = BUILDING_NAMES[rng.randrange(len(BUILDING_NAMES))]
            name_count[base] = name_count.get(base, 0) + 1
            name = base if name_count[base] == 1 else f"{base} {name_count[base]}"
            nodes.append(Node(i, x, y, "building", name))
        else:
            nodes.append(Node(i, x, y, "intersection", f"Junction {i}"))

    params = {"size": size, "density": density, "cost_dist": cost_dist,
              "variation": float(variation), "seed": seed, "barrier": barrier,
              "side_m": round(side, 2), "v_max_m_per_min": V_MAX,
              "wall_x": round(wall_x, 2) if barrier != "none" else None,
              "gap_from_y": round(gap_lo, 2) if barrier == "wall" else None}
    g = CampusGraph(nodes=nodes, params=params)

    def allowed(a: int, b: int) -> bool:
        if barrier == "none":
            return True
        (ax, ay), (bx, by) = pts[a], pts[b]
        if (ax - wall_x) * (bx - wall_x) >= 0:
            return True  # same side
        if barrier == "split":
            return False
        cy = ay + (wall_x - ax) * (by - ay) / (bx - ax)
        return cy >= gap_lo

    def connect(a: int, b: int) -> None:
        if a != b and not g.has_edge(a, b):
            g.add_edge(a, b, g.distance(a, b) / V_MAX * cost_factor(rng, cost_dist, variation))

    # 2./3. k-nearest-neighbour walkways respecting the barrier ------------
    k = min(DENSITY_K[density], size - 1)
    for a in range(size):
        cands = [(g.distance(a, b), b) for b in range(size) if b != a and allowed(a, b)]
        for _d, b in heapq.nsmallest(k, cands):
            connect(a, b)

    # 4. connectivity repair (never through the barrier) --------------------
    while True:
        comps = g.components()
        if len(comps) == 1:
            break
        comps.sort(key=len)
        merged = False
        for comp in comps:
            best = None
            for a in comp:
                for b in range(size):
                    if b in comp or not allowed(a, b):
                        continue
                    d = g.distance(a, b)
                    if best is None or d < best[0]:
                        best = (d, a, b)
            if best is not None:
                connect(best[1], best[2])
                merged = True
                break
        if not merged:
            break  # only possible with barrier='split'
    return g


def choose_endpoints(g: CampusGraph, distance: str = "long", seed: int = 0,
                     across_barrier: bool | None = None) -> tuple[int, int]:
    """Pick a reproducible (start, goal) pair.

    ``distance`` selects a percentile band of all pairwise straight-line
    distances (short/medium/long). On barrier maps (or when
    ``across_barrier`` is true) start and goal are placed on opposite sides of
    the wall, near mid-height, so the straight line to the goal points straight
    at the wall: the hardest case for the heuristic.
    """
    if distance not in DISTANCE_BANDS:
        raise ValueError(f"distance must be one of {sorted(DISTANCE_BANDS)}")
    rng = random.Random(f"endpoints|{g.fingerprint()}|{distance}|{seed}")
    n = g.num_nodes
    if n < 2:
        return 0, 0
    if across_barrier is None:
        across_barrier = g.params.get("barrier", "none") != "none"
    side = g.params.get("side_m") or max(max(nd.x, nd.y) for nd in g.nodes)
    if across_barrier:
        wall_x = side / 2.0
        left = [nd.id for nd in g.nodes if nd.x < wall_x and 0.3 * side <= nd.y <= 0.6 * side]
        right = [nd.id for nd in g.nodes if nd.x > wall_x and 0.3 * side <= nd.y <= 0.6 * side]
        if left and right:
            left.sort(key=lambda i: abs(g.nodes[i].x - 0.15 * side))
            right.sort(key=lambda i: abs(g.nodes[i].x - 0.85 * side))
            return left[rng.randrange(min(3, len(left)))], right[rng.randrange(min(3, len(right)))]
    comp_of = {}
    for ci, comp in enumerate(g.components()):
        for v in comp:
            comp_of[v] = ci
    pairs = [(g.distance(a, b), a, b) for a in range(n) for b in range(a + 1, n)
             if comp_of[a] == comp_of[b]]
    if not pairs:
        return 0, 1
    pairs.sort()
    lo, hi = DISTANCE_BANDS[distance]
    i0 = min(int(lo * len(pairs)), len(pairs) - 1)
    i1 = max(i0 + 1, min(int(hi * len(pairs)), len(pairs)))
    _d, a, b = pairs[rng.randrange(i0, i1)]
    return (a, b) if rng.random() < 0.5 else (b, a)
