"""Weighted campus graph model.

Nodes are buildings and walkway intersections placed on a 2-D plane
(coordinates in metres). Edges are undirected walkways whose positive cost is
the travel time in minutes. Every edge cost is at least the straight-line
length of the walkway divided by the maximum walking speed ``V_MAX``; this is
the property that makes the straight-line heuristic admissible and consistent.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field

# Maximum walking speed in metres per minute (1.5 m/s, a brisk walk).
V_MAX = 90.0


@dataclass
class Node:
    id: int
    x: float
    y: float
    kind: str  # "building" or "intersection"
    name: str


@dataclass
class CampusGraph:
    nodes: list[Node]
    adj: dict[int, dict[int, float]] = field(default_factory=dict)
    params: dict = field(default_factory=dict)

    def __post_init__(self):
        for n in self.nodes:
            self.adj.setdefault(n.id, {})

    # ------------------------------------------------------------------ edges
    def add_edge(self, a: int, b: int, cost: float) -> None:
        if a == b:
            raise ValueError("self-loops are not allowed")
        if not (cost > 0 and math.isfinite(cost)):
            raise ValueError("edge costs must be positive and finite")
        self.adj[a][b] = cost
        self.adj[b][a] = cost

    def remove_edge(self, a: int, b: int) -> None:
        self.adj[a].pop(b, None)
        self.adj[b].pop(a, None)

    def has_edge(self, a: int, b: int) -> bool:
        return b in self.adj.get(a, {})

    def neighbors(self, n: int):
        return self.adj[n].items()

    def edges(self):
        for a, nbrs in self.adj.items():
            for b, c in nbrs.items():
                if a < b:
                    yield a, b, c

    # --------------------------------------------------------------- geometry
    def distance(self, a: int, b: int) -> float:
        na, nb = self.nodes[a], self.nodes[b]
        return math.hypot(na.x - nb.x, na.y - nb.y)

    # ------------------------------------------------------------ properties
    @property
    def num_nodes(self) -> int:
        return len(self.nodes)

    @property
    def num_edges(self) -> int:
        return sum(len(v) for v in self.adj.values()) // 2

    def average_degree(self) -> float:
        return 2 * self.num_edges / max(1, self.num_nodes)

    def components(self) -> list[set[int]]:
        seen: set[int] = set()
        comps = []
        for s in range(self.num_nodes):
            if s in seen:
                continue
            comp = {s}
            stack = [s]
            seen.add(s)
            while stack:
                u = stack.pop()
                for v in self.adj[u]:
                    if v not in seen:
                        seen.add(v)
                        comp.add(v)
                        stack.append(v)
            comps.append(comp)
        return comps

    def is_connected(self) -> bool:
        return len(self.components()) == 1

    def path_cost(self, path: list[int]) -> float:
        """Sum of edge costs along ``path``; raises if a step is not an edge."""
        total = 0.0
        for a, b in zip(path, path[1:]):
            if not self.has_edge(a, b):
                raise ValueError(f"{a}->{b} is not an edge")
            total += self.adj[a][b]
        return total

    def fingerprint(self) -> str:
        """Stable hash of nodes and weighted edges (used for reproducibility)."""
        payload = {
            "nodes": [(n.id, round(n.x, 6), round(n.y, 6), n.kind) for n in self.nodes],
            "edges": sorted((a, b, round(c, 9)) for a, b, c in self.edges()),
        }
        return hashlib.sha256(json.dumps(payload).encode()).hexdigest()[:16]

    def to_dict(self) -> dict:
        return {
            "nodes": [
                {"id": n.id, "x": round(n.x, 2), "y": round(n.y, 2), "kind": n.kind, "name": n.name}
                for n in self.nodes
            ],
            "edges": [
                {"a": a, "b": b, "cost": round(c, 4), "length": round(self.distance(a, b), 2)}
                for a, b, c in self.edges()
            ],
            "params": self.params,
            "stats": {
                "num_nodes": self.num_nodes,
                "num_edges": self.num_edges,
                "average_degree": round(self.average_degree(), 3),
                "components": len(self.components()),
                "fingerprint": self.fingerprint(),
            },
        }
