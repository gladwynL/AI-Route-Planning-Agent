"""Intelligent Route-Planning Agent (SOFE 3720 Option 1).

Seeded campus-graph generator plus from-scratch UCS, Greedy Best-First and A*.
Standard library only; no external routing or graph-search libraries.
"""
from .graph import V_MAX, CampusGraph, Node
from .generator import (BARRIERS, COST_DISTS, DENSITY_K, DISTANCE_BANDS, choose_endpoints,
                        generate_campus)
from .search import (ALGORITHM_LABELS, ALGORITHMS, HEURISTICS, SearchResult, make_heuristic,
                     search, straight_line_time, timed_search)

__all__ = [
    "V_MAX", "CampusGraph", "Node", "BARRIERS", "COST_DISTS", "DENSITY_K", "DISTANCE_BANDS",
    "choose_endpoints", "generate_campus", "ALGORITHM_LABELS", "ALGORITHMS", "HEURISTICS",
    "SearchResult", "make_heuristic", "search", "straight_line_time", "timed_search",
]
