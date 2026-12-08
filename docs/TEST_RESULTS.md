# Test Results

Date: 2026-12-07 · Python 3.12.10 · pytest 9.2.0 · Playwright 1.65.2 (Chromium) · Windows 11
Full logs: `docs/test-logs/pytest_unit_api.txt` and `docs/test-logs/pytest_e2e_browser.txt`.

| Suite | Command | Result |
|---|---|---|
| Unit + API | `.\.venv\Scripts\python.exe -m pytest -q` | **320 passed**, 0 failed (6.3 s) |
| Real-browser end-to-end | `.\.venv\Scripts\python.exe -m pytest -m e2e -q` | **13 passed**, 0 failed (10.1 s) |
| Experiment self-checks | `experiments/run_experiments.py` | **0 consistency problems** in 15,600 runs |

## 1. Algorithm correctness (`tests/test_search.py`)

| Requirement | Test | Evidence |
|---|---|---|
| UCS and admissible A* return the optimal cost | `test_ucs_and_admissible_astar_are_optimal_on_all_pairs_sample` (72 maps: sizes 12/30/60 × 3 densities × 4 cost distributions × 2 seeds; 2,304 start-goal pairs) | UCS and A* (normal, weakened, zero) costs equal an **independent Floyd–Warshall** all-pairs result |
| Every path step is a real edge; reported cost equals the sum of edges; no node repeated | `check_path` inside the test above (UCS, A*×3 and Greedy: 11,520 path checks) | passes |
| Greedy is never better than optimal | same test | Greedy cost ≥ Floyd–Warshall cost |
| Greedy's speed-versus-quality trade-off appears | `test_greedy_trades_quality_for_speed_on_aggregate` (20 maps × 100 nodes) | explored: Greedy < A* < UCS, and Greedy is suboptimal on at least 1 map |
| Known hand-computed answer | `test_known_small_graph_answers` (4-node trap graph) | UCS/A* take the detour 0-2-3 (2·√(50²+60²)/90 min); Greedy takes the lure 0-1-3 and pays more |
| Start equals goal | `test_start_equals_goal` | all three: success, path [s], cost 0, 1 node explored |
| Unreachable goal | `test_unreachable_goal_reports_failure_after_exhausting_component`, `test_split_barrier_map_is_unsolvable_for_all_algorithms` | failure, empty path, cost None; explores exactly the reachable component |
| Consistent h ⇒ each node expanded once, A* ≤ UCS | `test_explored_count_matches_order_and_ucs_expands_each_node_once`, `test_astar_explores_no_more_than_ucs_with_consistent_heuristic` (15 maps) | passes |
| A* with h = 0 is UCS | `test_zero_heuristic_astar_equals_ucs_exactly` | identical expansion order and path |
| Scaling h does not change Greedy | `test_weakened_heuristic_does_not_change_greedy` | identical expansion order and path |
| An inadmissible h can lose optimality | `test_inflated_heuristic_can_lose_optimality` (30 maps) | at least 1 suboptimal |
| Determinism and repeated timing | `test_search_is_deterministic_and_timed_search_repeats` | identical repeats; 5 timings recorded |
| Bad arguments rejected | `test_invalid_arguments_rejected` | ValueError |

## 2. Map generation and heuristic (`tests/test_generator_heuristic.py`)

| Requirement | Test | Evidence |
|---|---|---|
| Reproducible map generation | `test_same_seed_same_map_different_seed_different_map`, `test_endpoint_choice_is_reproducible` | same seed gives an identical fingerprint and graph; a different seed gives a different graph |
| Configurable size, all connected | `test_requested_size_and_connectivity` (25/50/100/250/500) | exact node count; connected |
| Density controls connectivity | `test_density_increases_average_degree` | degree low < medium < high |
| Cost variation controls spread | `test_cost_variation_controls_spread` | v = 0 gives factor exactly 1; v = 2 gives factor > 2 |
| Edge cost > 0 and ≥ distance / V_MAX | `test_edge_costs_positive_and_at_least_free_flow_time` (96 maps incl. all cost distributions and obstacles) | passes |
| **Heuristic admissible and consistent** | `test_normal_heuristic_admissible_and_consistent` (96 maps × 3 goals) | h(u) ≤ c(u,v) + h(v) on every edge in both directions; h(goal) = 0; h(n) ≤ true UCS cost-to-goal |
| Weakened = 0.5·h, zero = 0 | `test_weakened_and_zero_bounded_by_normal` | passes |
| Obstacles | `test_wall_barrier_only_crossable_through_gap`, `test_split_barrier_disconnects`, `test_wall_maps_always_connected_regression` (90 maps) | wall maps are connected only through the gap; split maps are disconnected |
| Distance bands | `test_distance_bands_order_by_straight_line` | short < medium < long |
| Invalid parameters rejected | `test_invalid_generator_parameters` (5 cases) | ValueError |

## 3. Every control works through the API (`tests/test_api.py`, 23 tests)

* The page contains every control (size, density, cost distribution, variation, seed, obstacle, start,
  goal, algorithm, heuristic, Generate / Run / Compare).
* Changing each map control (size, density, cost distribution, variation, seed, obstacle) changes the map
  fingerprint, and the same parameters reproduce the same fingerprint.
* All 9 algorithm × heuristic combinations return valid paths, with explored count = length of the
  explored order and 7 timed repeats.
* Start/goal selection changes the route. Compare runs all three on the identical instance: A* matches UCS
  and Greedy ≥ UCS.
* The distance-band picker works, and unreachable goals are reported as failure.
* 8 kinds of invalid input are rejected with HTTP 400 and an error message.

## 4. Real-browser end-to-end (`tests/test_e2e.py`, Playwright + Chromium, 1600×1000)

| Test | What it does in the real browser |
|---|---|
| `test_initial_load_shows_map` | the page loads offline and draws the 50-node default map |
| `test_run_each_algorithm` ×3 | generates a 100-node map, picks a long pair, runs UCS / Greedy / A*; checks the success card, explored count > 0, path valid, route polyline drawn, explored nodes highlighted |
| `test_single_runs_screenshot` | screenshots of each algorithm on the demo map (seed 4) |
| `test_compare_all_algorithms` | Compare on seed 4: three mini-maps with routes and three table rows; UCS and A* "optimal"; summary sentence |
| `test_heuristic_settings_change_astar_effort` | 250 nodes, seed 11: A* explored normal ≤ weakened ≤ zero, always optimal |
| `test_difficult_wall_case` | wall drawn; A* still optimal |
| `test_disconnected_case_reports_failure` | three "No path" cells and the "No route exists" summary |
| `test_map_click_sets_start_and_goal_and_seed_reproducible` | clicking nodes sets start/goal; regenerating seed 42 gives the identical map id |
| `test_other_controls_and_animation` | high density, bimodal, variation 2, short pair, animation on |
| `test_invalid_input_shows_error` | size 3 shows a validation error in the UI |
| `test_no_browser_errors` | no JavaScript errors in the console (apart from the deliberate 400) |

Screenshots: `docs/screenshots/01_initial_map.png` … `07_high_density_bimodal_short.png` (11 files).
The dashboard was also exercised manually in a browser: Generate → Compare worked on
the default map and showed the result cards and comparison.

## 5. Defects found during testing and fixed

1. Port collision: Windows `SO_REUSEADDR` let the dashboard silently bind to port 8765, which another
   local application already used, so requests went to the wrong process. The server now sets
   `allow_reuse_address = False` and the default port is 3720.
2. Wall maps with no crossing: found by the first full experiment run (2 of 50 wall instances
   disconnected). Fixed with bridge nodes; regression test `test_wall_maps_always_connected_regression`;
   sweep re-run.
3. Two E2E test-side issues (waiting on the wrong text, and a selector that also matched the mini-maps),
   fixed in the tests. No application change was needed.

## 6. Not covered

* Browsers other than Chromium were not tested.
* No load or concurrency testing (single-user local app).
* Timing values are not asserted (they are machine-dependent); only their presence and positivity are.
