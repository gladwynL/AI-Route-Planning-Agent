# Experimental Methodology

Code: `experiments/run_experiments.py` (runner) and `experiments/analyze.py` (aggregation and charts).
Raw data: `results/raw_results.csv` (one row per instance × configuration).

## 1. Questions

1. How much search effort does A* save compared with UCS, and does it always keep the optimal cost?
2. How much faster is Greedy Best-First, and how much route quality does it give up?
3. How do heuristic quality (normal, weakened, zero, and an inadmissible "inflated" probe) and the
   environment (size, walkway density, edge-cost distribution and variation, start-goal distance,
   obstacles) change these trade-offs?
4. How do the algorithms behave on difficult (detour) and impossible (disconnected) instances?

## 2. Environment and problem instance

* **State space:** campus graph. Nodes are buildings (~35%) and walkway intersections placed in a square
  campus with side 100·√n m (so spacing stays near 50 m at every size). Edges are undirected
  walkways joining each node to its k nearest neighbours (k = 2 / 4 / 7 for low / medium / high density),
  followed by connectivity repair: the smallest component is joined to its nearest outside node until the
  map is connected.
* **Edge cost (travel time, minutes):** `length / V_MAX × factor`, V_MAX = 90 m/min (1.5 m/s),
  factor ≥ 1 drawn from the cost distribution with variation v (default 1.0):
  * constant: factor = 1
  * uniform: factor ~ U[1, 1+v]
  * skewed: factor = 1 + min(v·Exp(rate 2), 3v), so most walkways are fast and a few are slow (long tail)
  * bimodal: 20% congested walkways with factor U[1+v, 1+2v]; the rest U[1, 1+0.2v]
* **Obstacles:** `wall` places a barrier at x = side/2 that walkways may only cross through a gap in its
  top 12%. Start and goal sit on opposite sides at mid-height, so the straight-line heuristic points
  straight at the wall (the difficult case). `split` has no gap, so the map is disconnected (no route
  exists).
* **Instance:** (graph, start, goal). Start and goal come from a straight-line-distance percentile band
  of all same-component node pairs: short = 5–25th, medium = 40–60th, long = 85–100th percentile.
  Barrier instances use the across-the-wall placement described above.
* **Reproducibility:** every map is a pure function of (size, density, cost_dist, variation, seed,
  barrier), and the endpoints are a pure function of (map fingerprint, distance band, query seed). Each
  instance row stores a SHA-256-based map fingerprint.

## 3. Configurations (all run on the identical instance)

| Config | f(n) | Heuristic weight w (h = w·d/V_MAX) | Admissible? |
|---|---|---|---|
| ucs | g | (h unused) | n/a |
| astar-normal | g + h | 1.0 | yes, and consistent |
| astar-weakened | g + h | 0.5 | yes, and consistent |
| astar-zero | g + h | 0 | yes (A* becomes UCS) |
| astar-inflated | g + h | 2.0 | **no**: extra probe to show what happens when admissibility fails |
| greedy-normal | h | 1.0 | n/a (Greedy is not optimal for any h) |
| greedy-weakened | h | 0.5 | n/a |
| greedy-zero | h | 0 | n/a (all ties, so FIFO order, i.e. breadth-first) |

The dashboard exposes the three required heuristic settings (normal, weakened, zero). The inflated
setting is only used in the experiments.

## 4. Experimental design

| Experiment | Factors | Instances |
|---|---|---|
| A: main factorial | size {25, 50, 100, 250, 500} × density {low, medium, high} × cost distribution {constant, uniform, skewed, bimodal} × distance {short, medium, long} × seeds 1–10 (variation 1.0, no obstacle) | 1,800 |
| C: cost-variation sweep | variation {0, 0.5, 1, 2, 4} × seeds 1–10 (250 nodes, medium, uniform, long) | 50 |
| D: difficult (wall) | size {25…500} × seeds 1–10 (medium, uniform, long, across the wall) | 50 |
| D: disconnected (split) | size {25…500} × seeds 1–10 | 50 |
| **Total** | | **1,950 instances × 8 configurations = 15,600 runs** |

Heuristic quality (experiment B) is crossed with every instance through the configurations above.
All seeds are fixed and listed, and every instance is reported. Nothing is filtered or cherry-picked.

## 5. Metrics and exact measurement definitions

* **Success:** the search returned a path (goal popped from the frontier). Failure means the frontier
  was exhausted.
* **Path cost:** sum of edge travel times along the returned path (minutes). Re-validated
  independently: every consecutive pair must be an edge and the recomputed sum must equal the reported
  cost (`path_valid`).
* **Nodes explored (the "expanded" metric):** the number of nodes **removed from the frontier and
  goal-tested**. The goal counts when it is popped. Stale duplicate queue entries (a node already
  reached more cheaply) are skipped and **not** counted. Also recorded: nodes generated (frontier
  insertions) and maximum frontier size.
* **Runtime:** wall-clock time of one `search()` call measured with `time.perf_counter_ns`, including
  heuristic evaluation and path reconstruction and excluding map generation. Each configuration is run
  repeatedly on the same instance (at least 5 times, then more until at least 2 ms in total has been
  timed, up to 200 runs). Python garbage collection is paused during timing, and the **median** is
  reported (mean and min are also in the raw CSV). Configurations run back-to-back on the same instance
  in a single process, so all algorithms see the same machine state.
* **Optimal cost:** the UCS cost on the same instance. UCS is optimal for positive edge costs, and the
  tests independently check it against a Floyd–Warshall all-pairs computation.
* **Derived per-instance comparisons (paired with UCS on the same instance):**
  * A* expansion reduction = 1 − explored(A*) / explored(UCS)
  * cost penalty = cost(config) / cost(UCS) − 1 (Greedy, inflated A*)
  * optimality agreement = |cost(A*) − cost(UCS)| ≤ 1e-9 · max(1, cost)
  * runtime ratio = runtime(config) / runtime(UCS)
  * heuristic quality at the start = h(start) / optimal cost (1 = perfect, 0 = no information)
* **Aggregation:** means and medians over instances (paired per instance first), success rates, and
  % optimal. Aggregated CSVs are in `results/aggregated/`.

## 6. Built-in consistency checks (run during every experiment)

For every row the runner flags: an invalid path; success that differs from UCS (all algorithms must
agree on whether a route exists); and admissible A* (normal, weakened or zero) not matching the UCS
cost. The final run reported **0 problems** (`results/run_metadata.txt`).

## 7. Validity notes and limitations

* Timings are machine-dependent (Windows 11, AMD Ryzen, 12 logical CPUs, Python 3.12.10, one process,
  with other desktop applications running). For small maps they are tens of microseconds, so node counts
  are the more stable efficiency signal. Timing is reported but conclusions rely mainly on nodes explored.
* One query per (map, distance band). Variety comes from 10 seeds × many map configurations, not from
  repeated queries on one map.
* Python's heap-based implementation means runtime includes interpreter overhead. Relative comparisons
  are meaningful, but absolute times are not comparable with compiled implementations.
* An earlier full run surfaced a generator defect: 2 small wall maps (25 nodes, seeds 3 and 7) had no
  walkway crossing the gap, so they were disconnected. The generator now places two "bridge" nodes facing
  each other across the gap. A regression test covers this, and the full sweep was re-run. The pre-fix raw
  data is kept in `results/superseded/` for traceability.
