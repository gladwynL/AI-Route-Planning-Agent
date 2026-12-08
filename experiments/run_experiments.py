"""Controlled experiment runner.

Every algorithm/heuristic configuration is run on exactly the same generated
graph, edge costs, start and goal (one "instance"). Results are written to a
raw CSV with one row per (instance, configuration).

Experiments
  A  main factorial: size x density x cost distribution x start-goal distance x seed
     (variation 1.0, no obstacle)
  B  heuristic quality: included in every instance via the configurations
     (A* and Greedy with normal / weakened / zero heuristics, plus an
     inadmissible "inflated" A* as an extra failure-case probe)
  C  cost-variation sweep: variation 0..4 (size 250, medium, uniform, long)
  D  difficult and disconnected cases: wall with a single gap / wall with no gap

Usage:  python experiments/run_experiments.py [--quick] [--out results]
"""
from __future__ import annotations

import argparse
import csv
import os
import platform
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from route_agent import (choose_endpoints, generate_campus, straight_line_time,  # noqa: E402
                         timed_search)

CONFIGS = [  # (config id, algorithm, heuristic)
    ("ucs", "ucs", "zero"),
    ("astar-normal", "astar", "normal"),
    ("astar-weakened", "astar", "weakened"),
    ("astar-zero", "astar", "zero"),
    ("astar-inflated", "astar", "inflated"),
    ("greedy-normal", "greedy", "normal"),
    ("greedy-weakened", "greedy", "weakened"),
    ("greedy-zero", "greedy", "zero"),
]
SIZES = [25, 50, 100, 250, 500]
DENSITIES = ["low", "medium", "high"]
COST_DISTS = ["constant", "uniform", "skewed", "bimodal"]
DISTANCES = ["short", "medium", "long"]
SEEDS = list(range(1, 11))
VARIATIONS = [0.0, 0.5, 1.0, 2.0, 4.0]
REPEATS = 5            # minimum timed repeats per run
MIN_TOTAL_MS = 2.0     # add repeats (max 200) until at least 2 ms has been timed

FIELDS = ["experiment", "instance_id", "size", "density", "cost_dist", "variation", "barrier",
          "distance", "seed", "fingerprint", "num_nodes", "num_edges", "avg_degree", "start", "goal",
          "straight_line_min", "config", "algorithm", "heuristic", "success", "cost", "path_edges",
          "nodes_explored", "nodes_generated", "max_frontier", "runtime_ms_median", "runtime_ms_mean",
          "runtime_ms_min", "runtime_repeats", "path_valid", "optimal_cost", "cost_ratio", "is_optimal",
          "h_start_over_optimal"]


def instances(quick: bool):
    sizes, seeds = (SIZES[:3], SEEDS[:2]) if quick else (SIZES, SEEDS)
    for size in sizes:
        for density in DENSITIES:
            for cd in COST_DISTS:
                for seed in seeds:
                    yield "A_factorial", dict(size=size, density=density, cost_dist=cd, variation=1.0,
                                              seed=seed, barrier="none"), DISTANCES
    for v in VARIATIONS:
        for seed in seeds:
            yield "C_variation", dict(size=100 if quick else 250, density="medium", cost_dist="uniform",
                                      variation=v, seed=seed, barrier="none"), ["long"]
    for barrier in ["wall", "split"]:
        for size in sizes:
            for seed in seeds:
                yield "D_" + barrier, dict(size=size, density="medium", cost_dist="uniform", variation=1.0,
                                           seed=seed, barrier=barrier), ["long"]


def run(out_dir: Path, quick: bool) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = out_dir / ("raw_results_quick.csv" if quick else "raw_results.csv")
    t_start = time.time()
    n_inst = n_rows = 0
    problems = []
    with raw.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        for exp, mp, distances in instances(quick):
            g = generate_campus(**mp)
            fp = g.fingerprint()
            for dist in distances:
                s, t = choose_endpoints(g, dist, seed=0)
                n_inst += 1
                iid = f"{exp}|{mp['size']}|{mp['density']}|{mp['cost_dist']}|{mp['variation']}|{mp['barrier']}|{dist}|{mp['seed']}"
                results = {}
                for cid, alg, h in CONFIGS:
                    results[cid] = timed_search(g, s, t, alg, h, repeats=REPEATS, min_total_ms=MIN_TOTAL_MS,
                                                record_order=False)
                opt = results["ucs"].cost if results["ucs"].success else None
                h0 = straight_line_time(g, s, t)
                for cid, alg, h in CONFIGS:
                    r = results[cid]
                    valid = True
                    if r.success:
                        try:
                            valid = (r.path[0] == s and r.path[-1] == t
                                     and abs(g.path_cost(r.path) - r.cost) < 1e-9)
                        except ValueError:
                            valid = False
                    if r.success != results["ucs"].success:
                        problems.append(f"{iid} {cid}: success differs from UCS")
                    if not valid:
                        problems.append(f"{iid} {cid}: invalid path")
                    ratio = (r.cost / opt if opt else 1.0) if (r.success and opt is not None) else None
                    is_opt = (abs(r.cost - opt) <= 1e-9 * max(1.0, opt)) if ratio is not None else None
                    if h in ("normal", "weakened", "zero") and alg == "astar" and is_opt is False:
                        problems.append(f"{iid} {cid}: admissible A* not optimal")
                    runs = r.runtime_ms_runs
                    w.writerow({
                        "experiment": exp, "instance_id": iid, "size": mp["size"], "density": mp["density"],
                        "cost_dist": mp["cost_dist"], "variation": mp["variation"], "barrier": mp["barrier"],
                        "distance": dist, "seed": mp["seed"], "fingerprint": fp, "num_nodes": g.num_nodes,
                        "num_edges": g.num_edges, "avg_degree": round(g.average_degree(), 4), "start": s,
                        "goal": t, "straight_line_min": round(h0, 6), "config": cid, "algorithm": alg,
                        "heuristic": r.heuristic, "success": int(r.success),
                        "cost": "" if r.cost is None else round(r.cost, 9),
                        "path_edges": max(0, len(r.path) - 1), "nodes_explored": r.nodes_explored,
                        "nodes_generated": r.nodes_generated, "max_frontier": r.max_frontier,
                        "runtime_ms_median": round(r.runtime_ms, 6),
                        "runtime_ms_mean": round(sum(runs) / len(runs), 6), "runtime_ms_min": round(min(runs), 6),
                        "runtime_repeats": len(runs), "path_valid": int(valid),
                        "optimal_cost": "" if opt is None else round(opt, 9),
                        "cost_ratio": "" if ratio is None else round(ratio, 9),
                        "is_optimal": "" if is_opt is None else int(is_opt),
                        "h_start_over_optimal": "" if not opt else round(h0 / opt, 6),
                    })
                    n_rows += 1
            print(f"  {exp:<12} size={mp['size']:<4} {mp['density']:<6} {mp['cost_dist']:<8} v={mp['variation']} "
                  f"seed={mp['seed']:<2} done ({n_inst} instances, {time.time() - t_start:.0f}s)", flush=True)
    meta = out_dir / ("run_metadata_quick.txt" if quick else "run_metadata.txt")
    meta.write_text(
        f"instances={n_inst}\nrows={n_rows}\nconfigs={[c[0] for c in CONFIGS]}\n"
        f"repeats_min={REPEATS}\nmin_total_ms={MIN_TOTAL_MS}\nelapsed_s={time.time() - t_start:.1f}\n"
        f"python={sys.version.split()[0]}\nplatform={platform.platform()}\nprocessor={platform.processor()}\n"
        f"cpu_count={os.cpu_count()}\nconsistency_problems={len(problems)}\n" + "\n".join(problems[:200]) + "\n",
        encoding="utf-8")
    print(f"wrote {raw} ({n_rows} rows, {n_inst} instances); consistency problems: {len(problems)}")
    for p in problems[:20]:
        print("  PROBLEM:", p)
    return raw


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="small smoke-test sweep")
    ap.add_argument("--out", default=str(ROOT / "results"))
    a = ap.parse_args()
    run(Path(a.out), a.quick)
