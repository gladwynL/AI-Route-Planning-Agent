# AI Route-Planning Agent

**Uniform Cost Search vs. Greedy Best-First vs. A\* on simulated campus maps, implemented from
scratch in Python, with an offline interactive dashboard and a 15,600-run controlled experiment.**

> Course project for **SOFE 3720U – Introduction to Artificial Intelligence**, Ontario Tech University
> (Fall 2026). Option 1: Intelligent Route-Planning Agent.

**Team:** Gladwyn Lau · Ahmed Khattab · Omar Alhasanat · Mohammed Almajdalawi

![Side-by-side comparison of UCS, Greedy Best-First and A* on the same 100-node campus map](docs/screenshots/03_compare_all_seed4_100.png)

*On the same 100-node map, UCS and A\* both find the optimal 16.209-minute route. A\* explores 43
nodes and UCS explores 91. Greedy explores only 13 nodes, but its route takes 20.444 min (+26.1%).*

---

## Highlights

- **Three search algorithms from scratch** on one best-first graph-search engine (`heapq`, lazy deletion,
  deterministic tie-breaking). There is no NetworkX, OSRM or external routing; the core package uses
  the Python standard library only.
- **Admissible and consistent heuristic**, with a proof and an automated check on 96 maps.
- **Seeded, reproducible environment generator** with controls for map size, walkway density, travel-time
  distribution, cost variation and obstacles (a wall with a gap, or a fully disconnecting wall).
- **Offline web dashboard** that generates maps, picks start and goal by click or by distance, runs a
  search with animated exploration and compares all three algorithms side by side on the identical
  instance.
- **Controlled experiment:** 1,950 instances × 8 configurations = 15,600 runs, with raw CSV,
  aggregated tables and charts, all reproducible from fixed seeds.
- **333 automated tests:** 320 unit/API tests, including an independent Floyd–Warshall optimality
  oracle, and 13 real-browser end-to-end tests (Playwright + Chromium).

## Key findings

| | UCS | Greedy Best-First | A\* |
|---|---|---|---|
| Optimal route | always | 33.8% of instances | **always (1,900 / 1,900)** |
| Mean route penalty vs. optimal | 0% | **+12.0%** (worst +146%) | 0% |
| Mean reduction in nodes explored vs. UCS | n/a | **−73.6%** | **−51.6%** |
| Mean runtime ratio vs. UCS | 1.00 | 0.43 | 0.71 |

Results from the 1,800-instance factorial experiment (A\* optimality counted over all 1,900 solvable
instances):

1. **A\* gets UCS's optimal answers with about half the search.** It explored fewer nodes than UCS in
   1,780 of 1,800 instances, an equal number in 20, and never more.
2. **Greedy is fastest but unreliable.** 66.2% of its routes were suboptimal. The penalty grows with map
   density (+3.1% → +19.1%), with congested (bimodal) walkways (+17.5%) and behind walls (+21.7%).
3. **Heuristic quality is the lever.** A\* saves 0% of nodes with h = 0, 28.0% with 0.5·h and 51.6%
   with h. As travel-time variation rises, the heuristic's accuracy falls from 0.82 to 0.32 of the true
   cost and A\*'s saving shrinks from 63.9% to 20.9%.
4. **Admissibility is the price of optimality.** An inflated 2·h heuristic pruned more (−67.9% nodes)
   but returned suboptimal routes in 41% of instances.
5. **Fewer nodes does not always mean less time.** When geometry misleads the heuristic (a wall with
   one gap), A\* saves only 12.2% of nodes and runs 1.13× slower than UCS because of per-node
   heuristic overhead.
6. **Failure handling is correct.** All 50 disconnected instances were reported as "no route" by every
   configuration (400 / 400 runs).

Full tables and discussion: [docs/EXPERIMENTAL_RESULTS.md](docs/EXPERIMENTAL_RESULTS.md).

## Problem formulation

| Element | Definition |
|---|---|
| State | the agent's current node (a building or walkway intersection) |
| Initial state / goal test | the chosen start node / current node = destination |
| Actions | walk along a walkway (edge) to an adjacent node |
| Transition model | deterministic: traversing edge (u, v) moves the agent to v |
| Action cost | travel time in minutes = walkway length ÷ walking speed on that walkway (always > 0) |
| Environment | fully observable, deterministic, static, discrete, single agent, known map |

## Algorithms

All three share one best-first graph-search engine in [`route_agent/search.py`](route_agent/search.py)
and differ only in the evaluation function used to order the frontier:

| Algorithm | f(n) | Optimal? | Behaviour |
|---|---|---|---|
| Uniform Cost Search | g(n) | yes (positive costs) | expands outward evenly in cost; no guidance toward the goal |
| Greedy Best-First | h(n) | no | always expands the node that *looks* closest; ignores the cost already paid |
| A\* | g(n) + h(n) | yes, with an admissible and consistent h | cost so far plus an optimistic estimate of the cost to go |

Shared implementation details: goal test on removal from the frontier (required for optimality); a
best-g `reached` table; stale-entry skipping (lazy deletion); FIFO tie-breaking so results are
deterministic; parent pointers for path reconstruction. UCS and A\* re-open a node only when a strictly
cheaper path is found. Greedy never re-opens nodes.

### Heuristic

**h(n) = straight-line distance(n, goal) ÷ V_MAX**, where V_MAX = 90 m/min is the fastest walking
speed on any walkway.

- **Admissible:** every walkway takes at least `length / V_MAX` minutes (its slowdown factor is ≥ 1),
  and no route is shorter than the straight line, so h never overestimates.
- **Consistent:** h(u) ≤ c(u, v) + h(v) for every edge, by the triangle inequality, so graph-search A\*
  never needs to re-expand a node.
- The dashboard offers **normal** (h), **weakened** (0.5·h) and **zero** (h = 0, so A\* behaves like
  UCS). The experiments also test an **inflated** 2·h heuristic to show what breaks when admissibility
  is lost.

<table>
<tr>
<td><img src="docs/screenshots/04_heuristic_normal_seed11_250.png" alt="A* with the normal heuristic"></td>
<td><img src="docs/screenshots/04_heuristic_weakened_seed11_250.png" alt="A* with the weakened heuristic"></td>
<td><img src="docs/screenshots/04_heuristic_zero_seed11_250.png" alt="A* with the zero heuristic"></td>
</tr>
<tr>
<td align="center">A*, normal h: 123 explored</td>
<td align="center">A*, 0.5·h: 184 explored</td>
<td align="center">A*, h = 0: 230 explored (same as UCS)</td>
</tr>
</table>

*Same 250-node map and same optimal 32.33-minute route. Only the heuristic changes.*

## Environment generator

[`route_agent/generator.py`](route_agent/generator.py) builds a campus map as a pure function of its
parameters. The same seed always gives the same map, which the dashboard shows as a "map id"
fingerprint.

- **Nodes:** placed uniformly in a square of side 100·√n metres with a minimum separation; about 35%
  are named buildings.
- **Walkways:** each node connects to its k nearest neighbours (k = 2 / 4 / 7 for low / medium / high
  density). A repair step then joins components until the map is connected.
- **Travel time:** `length / 90 m/min × factor`, with factor ≥ 1 drawn from one of four distributions:
  constant, uniform, skewed (a long tail of slow walkways) or bimodal (20% congested walkways). A
  variation parameter controls the spread.
- **Obstacles:** a wall with a single gap (a difficult detour) or with no gap (a disconnected map with
  no route).

| Difficult case: a wall with one gap | Disconnected map: no route exists |
|---|---|
| ![Wall with one gap](docs/screenshots/05_wall_difficult_case.png) | ![Disconnected map](docs/screenshots/06_disconnected_failure.png) |

## Architecture

```
 Browser dashboard (HTML + SVG + vanilla JS; no external assets, works offline)
        │  JSON over HTTP (127.0.0.1:3720)
 app/server.py ─ Python standard-library HTTP server; stateless; validates all input
        │
 route_agent/
   ├── graph.py      weighted campus graph, path validation, map fingerprint
   ├── generator.py  seeded map generator and start/goal picker
   └── search.py     UCS / Greedy / A*, heuristics, repeated-run timing
        │
 experiments/run_experiments.py → results/raw_results.csv
 experiments/analyze.py         → results/aggregated/*.csv, results/charts/*.png
```

The server regenerates the map from its parameters on every request, so every algorithm in a
comparison runs on exactly the same map, costs, start and goal.

| Path | Contents |
|---|---|
| `route_agent/` | core library: graph, generator, search |
| `app/` | dashboard server (`server.py`) and front end (`static/`) |
| `experiments/` | experiment runner and analysis / chart scripts |
| `tests/` | pytest suite: unit, API and Playwright end-to-end tests |
| `results/` | raw results, aggregated CSVs, charts and run metadata |
| `docs/` | methodology, results, test report, screenshots |

## Experimental results

**Design:** 1,950 instances, and every configuration runs on the identical instance.

- **Main factorial (1,800 instances):** size {25, 50, 100, 250, 500} × density {low, medium, high} ×
  cost distribution {constant, uniform, skewed, bimodal} × start–goal distance {short, medium, long} ×
  10 seeds.
- **Cost-variation sweep (50 instances):** variation 0 / 0.5 / 1 / 2 / 4 on 250-node maps.
- **Difficult wall-with-gap cases (50)** and **disconnected cases (50)** at all five sizes.

The 8 configurations are UCS; A\* with h, 0.5·h, 0 and 2·h; and Greedy with h, 0.5·h and 0. Every
run is checked automatically for path validity, agreement on solvability, and admissible A\* cost =
UCS cost. The check found **0 problems**. Methodology:
[docs/EXPERIMENTAL_METHODOLOGY.md](docs/EXPERIMENTAL_METHODOLOGY.md).

| Nodes explored vs. map size | A\* saving by size and trip distance |
|---|---|
| ![Nodes explored vs size](results/charts/01_nodes_explored_vs_size.png) | ![A* reduction by size and distance](results/charts/02_astar_reduction_by_size_distance.png) |
| **Heuristic quality** | **Effect of travel-time variation** |
| ![Heuristic quality](results/charts/04_heuristic_quality.png) | ![Cost variation effect](results/charts/06_cost_variation_effect.png) |
| **Greedy route penalty by density** | **Difficult and disconnected cases** |
| ![Greedy penalty by density](results/charts/03_greedy_penalty_by_density.png) | ![Difficult and disconnected](results/charts/07_difficult_and_disconnected.png) |

| Map size | UCS explored | A\* explored | A\* saving | Greedy explored | Greedy penalty | Greedy optimal |
|---|---|---|---|---|---|---|
| 25 | 13.8 | 7.2 | 46.9% | 4.7 | +8.8% | 56.9% |
| 50 | 26.9 | 13.7 | 49.7% | 7.6 | +10.8% | 43.9% |
| 100 | 52.8 | 27.2 | 51.2% | 12.8 | +12.6% | 35.3% |
| 250 | 129.7 | 62.9 | 55.2% | 23.4 | +12.9% | 21.9% |
| 500 | 261.8 | 128.7 | 55.3% | 43.6 | +15.1% | 10.8% |

*"Explored" = nodes removed from the frontier and goal-tested (the goal is included; stale duplicates
are not). Runtimes are medians of repeated runs, timed with `time.perf_counter_ns` with the garbage
collector paused. At 500 nodes the mean runtimes are UCS 0.546 ms, A\* 0.309 ms and Greedy
0.087 ms.*

## Getting started

Requires **Python 3.12** (the version the project was developed and tested on). The app and core
library have **no third-party dependencies**.

```bash
git clone https://github.com/gladwynL/AI-Route-Planning-Agent.git
cd AI-Route-Planning-Agent
python -m app.server --port 3720
```

Open <http://127.0.0.1:3720/>, then click **Generate Map**, pick a start and destination (or click
the map) and choose **Run Search** or **Compare All Algorithms**.

### Tests and experiments

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
python -m playwright install chromium        # only needed for the browser tests

python -m pytest -q                          # 320 unit + API tests
python -m pytest -m e2e -q                   # 13 end-to-end browser tests (saves screenshots)
python experiments/run_experiments.py        # full 15,600-run sweep (~3 min); overwrites results/
python experiments/analyze.py                # aggregated CSVs + charts
```

## Testing

| Suite | Tests | Result |
|---|---|---|
| Unit + API (`pytest -q`) | 320 | ✅ all pass |
| End-to-end browser (`pytest -m e2e -q`) | 13 | ✅ all pass |

What is covered:
- **Optimality.** UCS and admissible A\* costs equal an independent Floyd–Warshall oracle on
  2,304 start–goal pairs.
- **Heuristic properties.** Admissibility and consistency are checked on every edge of 96 maps.
- **Exact equivalence.** A\* with h = 0 reproduces UCS's expansion order exactly.
- **Correct failure reporting** on unreachable goals.
- **Input validation** (HTTP 400 for bad input).
- **Seed reproducibility.**
- **The full dashboard workflow in a real browser,** with no console errors.

Details: [docs/TEST_RESULTS.md](docs/TEST_RESULTS.md).

## Limitations

- The maps are synthetic 2-D graphs, with no one-way paths, elevation or time-varying congestion.
- A\*'s guarantee depends on V_MAX being a true upper bound on speed. Faster modes (bike, shuttle)
  would need a new bound.
- Runtimes are sub-millisecond Python timings on one machine, so node counts are the primary effort
  metric.

## Acknowledgements and academic integrity

Developed by **Gladwyn Lau, Ahmed Khattab, Omar Alhasanat and Mohammed Almajdalawi** for SOFE 3720U
at Ontario Tech University. The algorithms follow the standard formulations in Russell & Norvig,
*Artificial Intelligence: A Modern Approach* (4th ed.). This repository is shared as a portfolio
piece. If you are taking this course, follow your instructor's academic integrity policy and do not
submit this work as your own.
