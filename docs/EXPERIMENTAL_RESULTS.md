# Experimental Results

Source data: `results/raw_results.csv` (15,600 rows = 1,950 instances × 8 configurations). Aggregates are in
`results/aggregated/*.csv`, headline numbers in `results/aggregated/key_findings.csv`, and charts in `results/charts/`.
Run: 2026-12-07, 180 s total, Python 3.12.10, Windows 11, AMD64 (12 logical CPUs). The built-in
consistency checks reported **0 problems** (`results/run_metadata.txt`). Every number below was copied
from those files. "Explored" means nodes removed from the frontier and goal-tested (see the methodology).

## 1. Headline results

| Finding | Value | Evidence |
|---|---|---|
| Admissible A* (normal h) matched UCS's optimal cost | **1,900 / 1,900** solvable instances (100%) | key_findings: astar_normal_matches_ucs_cost |
| A* with weakened (0.5h) and zero h also optimal | 1,900 / 1,900 each | key_findings |
| Every reported path valid (real edges, cost = sum of edges) | **15,600 / 15,600** runs | all_reported_paths_valid = 1 |
| All 50 disconnected instances reported as failure by every configuration | 50 / 50 (400 / 400 runs) | unsolvable_all_configs_report_failure = 1 |
| A* (normal) mean reduction in nodes explored vs UCS (main factorial, 1,800 instances) | **51.6%** (median 53.3%, range 0–94.2%) | factorial_astar-normal_* |
| A* explored fewer nodes than UCS | 1,780 / 1,800; equal in the other 20; **never more** | explored_fewer / explored_more |
| A* (normal) mean runtime relative to UCS | 0.71× (≈29% less time) | mean_runtime_ratio_vs_ucs |
| Greedy mean reduction in nodes explored vs UCS | **73.6%** (median 78.3%) | factorial_greedy-normal_* |
| Greedy mean route-cost penalty vs optimal | **+12.0%** (median +4.3%, 90th pct +34.8%, max +146.0%) | factorial_greedy-normal_*_cost_penalty |
| Greedy route was suboptimal | 1,192 / 1,800 instances (66.2%) | suboptimal_instances |
| Greedy mean runtime relative to UCS | 0.43× | agg_by_experiment_config |
| Inflated (2h, inadmissible) A*: optimal in | 1,116 / 1,900 solvable (58.7%); mean penalty +2.3%, max +58.2%; 67.9% fewer nodes than UCS | key_findings |
| Greedy with weakened h is identical to Greedy with normal h | 1,950 / 1,950 instances (same nodes and same path) | greedy_weakened_identical_to_greedy_normal |

## 2. Effect of map size (main factorial, 360 instances per size)

| Size | UCS explored | A* explored | A* reduction | Greedy explored | Greedy reduction | Greedy penalty | Greedy optimal | UCS / A* / Greedy runtime (ms) |
|---|---|---|---|---|---|---|---|---|
| 25 | 13.8 | 7.2 | 46.9% | 4.7 | 61.6% | +8.8% | 56.9% | 0.026 / 0.020 / 0.014 |
| 50 | 26.9 | 13.7 | 49.7% | 7.6 | 68.7% | +10.8% | 43.9% | 0.047 / 0.033 / 0.020 |
| 100 | 52.8 | 27.2 | 51.2% | 12.8 | 73.6% | +12.6% | 35.3% | 0.093 / 0.063 / 0.030 |
| 250 | 129.7 | 62.9 | 55.2% | 23.4 | 80.8% | +12.9% | 21.9% | 0.249 / 0.149 / 0.056 |
| 500 | 261.8 | 128.7 | 55.3% | 43.6 | 83.3% | +15.1% | 10.8% | 0.546 / 0.309 / 0.087 |

Trend: UCS's effort grows roughly linearly with map size (it explores about half of any map on average).
A* stays at about half of UCS. Greedy grows much more slowly, so its relative saving rises from 62% to
83%. Its route quality falls as maps grow: the share of optimal routes drops from 57% to 11%. On larger
maps there are more chances for the straight-line heuristic to lead Greedy onto a slow walkway. A*'s
time advantage also grows with size (runtime ratio 0.83 at 25 nodes, 0.59 at 500 nodes), because fixed
per-search overhead matters less.

## 3. Effect of walkway density (600 instances each)

| Density (k) | Avg degree* | UCS explored | A* reduction | A* runtime ratio | Greedy reduction | Greedy penalty | Greedy optimal |
|---|---|---|---|---|---|---|---|
| low (2) | 2.67 | 98.0 | 30.8% | 0.98 | 56.6% | +3.1% | 52.0% |
| medium (4) | 4.88 | 95.1 | 56.1% | 0.65 | 79.3% | +13.9% | 28.2% |
| high (7) | 8.34 | 97.9 | 67.9% | 0.50 | 84.8% | +19.1% | 21.2% |

\*Mean of the per-instance `avg_degree` column over all sizes. Each node links to its k nearest neighbours and links are undirected, so the
average degree is a little above k.

Trend: more walkways give the heuristic more choices to prune, so A* gains more. On sparse maps the route
is forced (few alternatives), so A* saves only ~31% of node expansions and almost no time, since
heuristic overhead offsets it. Sparse maps also leave Greedy little room to go wrong (+3.1%). Dense maps
give Greedy many tempting but slow shortcuts (+19.1%).

## 4. Effect of edge-cost distribution (450 instances each)

| Cost distribution | A* reduction | Greedy penalty | Greedy optimal |
|---|---|---|---|
| constant (factor 1, time ∝ distance) | **62.6%** | +4.9% | 44.4% |
| uniform U[1,2] | 45.6% | +11.3% | 30.0% |
| skewed (long tail) | 46.5% | +14.3% | 30.9% |
| bimodal (20% congested) | 51.9% | +17.5% | 29.8% |

Trend: when time is proportional to distance (constant), straight-line distance is the most informative
heuristic, so A* prunes the most and Greedy errs the least. Random slow-downs (uniform, skewed) make
h less accurate. Bimodal congestion is the worst for Greedy: a straight walkway that happens to be
congested looks attractive to h but is slow in reality.

## 5. Effect of start–goal distance (600 instances each)

| Distance band | UCS explored | A* explored | A* reduction | Greedy penalty | Greedy optimal |
|---|---|---|---|---|---|
| short (5–25th pct) | 40.3 | 19.2 | 54.7% | +8.7% | 55.0% |
| medium (40–60th) | 98.0 | 42.6 | 55.1% | +12.1% | 30.5% |
| long (85–100th) | 152.7 | 82.1 | 45.0% | +15.3% | 15.8% |

Longer trips cost more effort for every algorithm, and Greedy makes more mistakes over long trips. A
less obvious finding (investigated): A*'s *relative* saving is smaller for long trips. It is not caused
by worse heuristic quality, since the mean h(start)/h* is 0.648 / 0.630 / 0.650 for short / medium /
long. The cause is the map boundary. For long trips UCS already explores 83% of the map on average
(versus 23% for short trips) because its search circle is cut off by the campus edge. A*'s ellipse
between start and goal also covers much of the map, so there is less left to prune.

## 6. Heuristic quality (all 1,800 factorial instances)

| Configuration | Mean nodes explored | Reduction vs UCS | Runtime ratio vs UCS | Optimal routes | Mean cost penalty |
|---|---|---|---|---|---|
| UCS | 97.0 | n/a | 1.00 | 100% | 0 |
| A*, h = 0 | 97.0 | 0.0% | 1.07 | 100% | 0 |
| A*, 0.5h (weakened) | 73.0 | 28.0% | 0.97 | 100% | 0 |
| A*, h (normal) | 48.0 | 51.6% | 0.71 | 100% | 0 |
| A*, 2h (inflated, inadmissible) | 26.6 | 67.9% | 0.52 | 59.1% | +2.3% |
| Greedy, h = 0 | 97.3 | −2.3% | 0.88 | 34.4% | +10.9% |
| Greedy, h (normal or 0.5h) | 18.4 | 73.6% | 0.43 | 33.8% | +12.0% |

* **A* with h = 0 is exactly UCS.** It has the same expansion order (also asserted in the tests), and
  is slightly slower because of the extra heuristic call.
* A **stronger admissible heuristic means fewer expansions, with no loss of optimality**: 0 → 28 → 52%.
  The weakened heuristic saves nodes but not time (runtime ratio 0.97): its pruning is roughly cancelled
  by the per-node heuristic overhead.
* **Inadmissible h (2h)** prunes even more but loses optimality in 41% of instances. This shows why
  admissibility is the condition for A*'s guarantee.
* Greedy ignores the scale of h. Its ordering depends only on the ranking of h values, so 0.5h and h
  behave identically in all 1,950 instances. With h = 0, every f is tied and the FIFO tie-break turns it
  into breadth-first search: as much effort as UCS, but minimising hop count instead of time, so its
  routes are 10.9% slower.

## 7. Cost-variation sweep (250 nodes, medium, uniform, long; 10 seeds each)

| Variation v (factor U[1, 1+v]) | Mean h(start)/h* | A* explored (UCS ≈ 207–227) | A* reduction | A* runtime ratio | Greedy penalty |
|---|---|---|---|---|---|
| 0 | 0.82 | 81.1 | 63.9% | 0.50 | +13.0% |
| 0.5 | 0.70 | 102.6 | 54.4% | 0.66 | +13.8% |
| 1 | 0.58 | 133.4 | 41.9% | 0.77 | +18.7% |
| 2 | 0.47 | 144.2 | 30.6% | 0.93 | +19.2% |
| 4 | 0.32 | 170.9 | 20.9% | 1.02 | +32.5% |

This is the clearest heuristic-quality result. As walkway speeds vary more, the straight-line estimate
captures a smaller fraction of the true cost (h/h* falls from 0.82 to 0.32). A*'s pruning drops from 64%
to 21%, and by v = 4 A* is no faster than UCS in wall-clock time. Greedy, which trusts h completely, pays
more and more (+13% → +33%), and it found the optimal route in 0 of the 50 sweep instances. Even at
v = 0 (time ∝ distance) Greedy is not optimal, because the graph is not a straight line: the walkway
network still forces detours.

## 8. Difficult case: wall with one gap (50 instances, start and goal on opposite sides)

| Size | UCS explored | A* explored (reduction) | Greedy explored | Greedy penalty | Greedy optimal |
|---|---|---|---|---|---|
| 25 | 20.3 | 17.8 (12.9%) | 9.6 | +9.6% | 20% |
| 50 | 40.5 | 34.1 (15.6%) | 21.2 | +12.6% | 0% |
| 100 | 69.8 | 63.8 (8.7%) | 23.8 | +21.1% | 0% |
| 250 | 190.0 | 171.1 (9.9%) | 66.6 | +31.3% | 0% |
| 500 | 395.2 | 338.9 (14.2%) | 114.5 | +33.9% | 0% |
| **All** | 143.2 | 125.1 (**12.2%**) | 47.1 | **+21.7%** | **4%** |

Success was 100% for all algorithms and A* stayed optimal in 50/50. When the straight line to the
goal runs into a wall, h underestimates heavily (the real route detours through the gap). A*'s saving
falls from ~45–55% to ~12%, and in wall-clock time A* is *slower* than UCS here (runtime ratio 1.13):
little pruning plus per-node heuristic overhead. Greedy charges straight into the wall, then has to back
out along whatever it has already discovered. It found the optimal route in only 2 of 50 instances,
with penalties up to +74%.

## 9. Disconnected case: wall without a gap (50 instances)

All 8 configurations returned **failure in 50/50 instances (0% success)**. Each exhausted exactly the
start's connected component (mean 92.1 nodes, i.e. about half the map) before stopping. UCS, A* and
Greedy explored the same number of nodes, because a failed search must eventually expand everything
reachable no matter the order. A* was slower in time (ratio 1.34) because it computes h for nothing.
The inadmissible 2h A* explored *more* (102.4, −9.1%) because the inconsistent heuristic causes node
re-openings. This shows that consistency, not just admissibility, is what guarantees that each node is
expanded only once.

## 10. Timing notes

Per-run median runtimes range from about 0.01 ms (25 nodes) to a maximum of 2.0 ms (single slowest run;
group means peak at 0.84 ms for A* on 500-node wall maps). At this scale the
fixed per-call cost and heuristic evaluation (one `hypot` per generated node) are visible, so runtime
gains are smaller than node-count gains (A*: 52% fewer nodes, 29% less time). Conclusions are therefore
based on node counts, with runtime reported as a secondary, machine-dependent metric (see
`results/charts/05_runtime_vs_size.png`).

## 11. Anything unexpected, and how it was resolved

1. **Disconnected "wall" maps (fixed):** the first full run found 2 wall instances (25 nodes, seeds 3
   and 7) where no walkway could cross the gap. The generator was fixed (bridge nodes), a regression test
   was added, and the whole sweep was re-run. The superseded data is kept in `results/superseded/`.
2. **A* = UCS in 20 instances:** all on small sparse maps or very short trips (for example 25 nodes,
   low density) where the optimal route uses most of the explored nodes. There is nothing left to prune.
   This is expected, not an error.
3. **Greedy max penalty +146% (50 nodes, high density, bimodal, short, seed 7):** start and goal are
   joined by a direct but congested walkway (3.55 min). The optimal route is a 2-walkway detour (1.44
   min). Greedy (and breadth-first Greedy h = 0) takes the direct edge. This is a textbook Greedy failure.
4. **Smaller A* reduction for long trips:** explained by the map-boundary effect (Section 5).
5. **Inflated A* exploring more than UCS on disconnected maps:** explained by re-openings under an
   inconsistent heuristic (Section 9).

## Charts

| File | Shows |
|---|---|
| `results/charts/01_nodes_explored_vs_size.png` | mean nodes explored vs size for UCS / Greedy / A* |
| `results/charts/02_astar_reduction_by_size_distance.png` | A* reduction vs UCS by size × distance band |
| `results/charts/03_greedy_penalty_by_density.png` | distribution of Greedy's cost penalty by density |
| `results/charts/04_heuristic_quality.png` | nodes saved vs extra cost for A* h=0/0.5h/h/2h and Greedy |
| `results/charts/05_runtime_vs_size.png` | median runtime vs size |
| `results/charts/06_cost_variation_effect.png` | A* reduction (with h/h*) and Greedy penalty vs cost variation |
| `results/charts/07_difficult_and_disconnected.png` | wall (difficult) and no-gap (disconnected) cases |
| `results/charts/08_cost_distribution_effect.png` | A* reduction and Greedy penalty by cost distribution |
