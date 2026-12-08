"""Aggregate raw experiment results into summary CSVs and presentation charts.

Usage:  python experiments/analyze.py [--raw results/raw_results.csv] [--out results]

Per-instance comparisons (A* expansion reduction, Greedy cost penalty, optimality
agreement) are computed by pairing every configuration with the UCS run on the
SAME instance (identical graph, costs, start and goal), then averaged.
"""
from __future__ import annotations

import argparse
import csv
import statistics as st
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
COLORS = {"ucs": "#6a51a3", "greedy-normal": "#e6550d", "astar-normal": "#1f5fbf"}
LABELS = {"ucs": "UCS", "greedy-normal": "Greedy (normal h)", "astar-normal": "A* (normal h)",
          "astar-weakened": "A* (weakened h)", "astar-zero": "A* (zero h)", "astar-inflated": "A* (inflated h, 2x)",
          "greedy-weakened": "Greedy (weakened h)", "greedy-zero": "Greedy (zero h)"}
MAIN3 = ["ucs", "greedy-normal", "astar-normal"]
MARKERS = {"ucs": "s", "greedy-normal": "^", "astar-normal": "o"}
ORDER = {"size": [25, 50, 100, 250, 500], "density": ["low", "medium", "high"],
         "cost_dist": ["constant", "uniform", "skewed", "bimodal"], "distance": ["short", "medium", "long"],
         "variation": [0.0, 0.5, 1.0, 2.0, 4.0]}
INK, MUTED, GRID = "#1d2430", "#5d6878", "#e3e7ec"


def load(raw: Path):
    rows = list(csv.DictReader(raw.open(encoding="utf-8")))
    for r in rows:
        for k in ("size", "seed", "success", "nodes_explored", "nodes_generated", "path_edges", "max_frontier",
                  "runtime_repeats", "path_valid"):
            r[k] = int(r[k])
        for k in ("variation", "runtime_ms_median", "runtime_ms_mean", "straight_line_min", "avg_degree"):
            r[k] = float(r[k])
        for k in ("cost", "optimal_cost", "cost_ratio", "h_start_over_optimal"):
            r[k] = float(r[k]) if r[k] != "" else None
        r["is_optimal"] = None if r["is_optimal"] == "" else int(r["is_optimal"])
    by_inst = defaultdict(dict)
    for r in rows:
        by_inst[r["instance_id"]][r["config"]] = r
    for inst in by_inst.values():
        u = inst["ucs"]
        for r in inst.values():
            r["reduction_vs_ucs"] = 1 - r["nodes_explored"] / u["nodes_explored"] if u["nodes_explored"] else 0.0
            r["runtime_ratio_vs_ucs"] = (r["runtime_ms_median"] / u["runtime_ms_median"]
                                         if u["runtime_ms_median"] > 0 else None)
            r["penalty_pct"] = (100 * (r["cost_ratio"] - 1)) if r["cost_ratio"] is not None else None
    return rows, by_inst


def mean(xs):
    xs = [x for x in xs if x is not None]
    return st.mean(xs) if xs else None


def median(xs):
    xs = [x for x in xs if x is not None]
    return st.median(xs) if xs else None


def pct(xs):
    xs = [x for x in xs if x is not None]
    return 100 * sum(xs) / len(xs) if xs else None


def fmt(x, nd=4):
    return "" if x is None else round(x, nd)


def group_stats(rows):
    if not rows:
        return None
    succ = [r for r in rows if r["success"]]
    return {
        "runs": len(rows),
        "success_rate_pct": fmt(pct([r["success"] for r in rows]), 2),
        "mean_nodes_explored": fmt(mean([r["nodes_explored"] for r in rows]), 2),
        "median_nodes_explored": fmt(median([r["nodes_explored"] for r in rows]), 2),
        "mean_nodes_generated": fmt(mean([r["nodes_generated"] for r in rows]), 2),
        "mean_reduction_vs_ucs_pct": fmt(100 * mean([r["reduction_vs_ucs"] for r in rows]), 2),
        "median_reduction_vs_ucs_pct": fmt(100 * median([r["reduction_vs_ucs"] for r in rows]), 2),
        "mean_runtime_ms": fmt(mean([r["runtime_ms_median"] for r in rows]), 5),
        "median_runtime_ms": fmt(median([r["runtime_ms_median"] for r in rows]), 5),
        "mean_runtime_ratio_vs_ucs": fmt(mean([r["runtime_ratio_vs_ucs"] for r in rows]), 4),
        "mean_cost_penalty_pct": fmt(mean([r["penalty_pct"] for r in succ]), 3),
        "median_cost_penalty_pct": fmt(median([r["penalty_pct"] for r in succ]), 3),
        "max_cost_penalty_pct": fmt(max([r["penalty_pct"] for r in succ if r["penalty_pct"] is not None],
                                        default=None), 3),
        "optimal_pct": fmt(pct([r["is_optimal"] for r in succ]), 2),
        "all_paths_valid": int(all(r["path_valid"] for r in rows)),
    }


def write_csv(path: Path, rows: list[dict]):
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def aggregate(rows, out: Path):
    out.mkdir(parents=True, exist_ok=True)
    configs = list(dict.fromkeys(r["config"] for r in rows))
    # by experiment x config
    agg = []
    for exp in sorted({r["experiment"] for r in rows}):
        for c in configs:
            sel = [r for r in rows if r["experiment"] == exp and r["config"] == c]
            if sel:
                agg.append({"experiment": exp, "config": c, **group_stats(sel)})
    write_csv(out / "agg_by_experiment_config.csv", agg)
    fact = [r for r in rows if r["experiment"] == "A_factorial"]
    for factor in ("size", "density", "cost_dist", "distance"):
        recs = []
        for v in ORDER[factor]:
            for c in configs:
                sel = [r for r in fact if r[factor] == v and r["config"] == c]
                if sel:
                    recs.append({factor: v, "config": c, **group_stats(sel)})
        write_csv(out / f"agg_factorial_by_{factor}.csv", recs)
    recs = []
    for s in ORDER["size"]:
        for d in ORDER["distance"]:
            for c in configs:
                sel = [r for r in fact if r["size"] == s and r["distance"] == d and r["config"] == c]
                if sel:
                    recs.append({"size": s, "distance": d, "config": c, **group_stats(sel)})
    write_csv(out / "agg_factorial_by_size_distance.csv", recs)
    var = [r for r in rows if r["experiment"] == "C_variation"]
    recs = []
    for v in ORDER["variation"]:
        for c in configs:
            sel = [r for r in var if r["variation"] == v and r["config"] == c]
            if not sel:
                continue
            recs.append({"variation": v, "config": c, **group_stats(sel),
                         "mean_h_start_over_optimal": fmt(mean([r["h_start_over_optimal"] for r in sel]), 4)})
    write_csv(out / "agg_variation.csv", recs)
    recs = []
    for exp in ("D_wall", "D_split"):
        for s in ORDER["size"]:
            for c in configs:
                sel = [r for r in rows if r["experiment"] == exp and r["size"] == s and r["config"] == c]
                if sel:
                    recs.append({"experiment": exp, "size": s, "config": c, **group_stats(sel)})
    write_csv(out / "agg_difficult_disconnected.csv", recs)
    return configs


def key_findings(rows, by_inst, out: Path):
    kf = []

    def add(metric, value, note=""):
        kf.append({"metric": metric, "value": value, "note": note})

    exps = sorted({r["experiment"] for r in rows})
    add("total_instances", len(by_inst), "graph+start+goal combinations; every config ran on each")
    add("total_runs", len(rows), "one row per (instance, configuration)")
    for e in exps:
        add(f"instances[{e}]", sum(1 for k in by_inst if k.startswith(e + "|")))
    add("all_reported_paths_valid", int(all(r["path_valid"] for r in rows)),
        "every step is an edge and reported cost == sum of edge costs")
    solvable = [inst for inst in by_inst.values() if inst["ucs"]["success"]]
    unsolvable = [inst for inst in by_inst.values() if not inst["ucs"]["success"]]
    add("solvable_instances", len(solvable))
    add("unsolvable_instances", len(unsolvable), "all from D_split (wall with no gap)")
    add("unsolvable_all_configs_report_failure",
        int(all(not r["success"] for inst in unsolvable for r in inst.values())))
    for h in ("normal", "weakened", "zero", "inflated"):
        c = f"astar-{h}"
        ok = sum(1 for inst in solvable if inst[c]["is_optimal"])
        add(f"astar_{h}_matches_ucs_cost", f"{ok}/{len(solvable)}",
            "admissible" if h != "inflated" else "inadmissible probe (h x 2)")
    fact = [inst for k, inst in by_inst.items() if k.startswith("A_factorial|")]
    for c in ("astar-normal", "astar-weakened", "astar-zero", "astar-inflated", "greedy-normal", "greedy-zero"):
        red = [inst[c]["reduction_vs_ucs"] for inst in fact]
        add(f"factorial_{c}_mean_expansion_reduction_vs_ucs_pct", round(100 * st.mean(red), 2))
        add(f"factorial_{c}_median_expansion_reduction_vs_ucs_pct", round(100 * st.median(red), 2))
    red = [inst["astar-normal"]["reduction_vs_ucs"] for inst in fact]
    add("factorial_astar_normal_reduction_min_pct", round(100 * min(red), 2))
    add("factorial_astar_normal_reduction_max_pct", round(100 * max(red), 2))
    add("factorial_astar_normal_explored_fewer_than_ucs", f"{sum(1 for x in red if x > 0)}/{len(red)}")
    add("factorial_astar_normal_explored_more_than_ucs", f"{sum(1 for x in red if x < 0)}/{len(red)}")
    for c in ("greedy-normal", "greedy-zero", "astar-inflated"):
        pen = [inst[c]["penalty_pct"] for inst in fact]
        add(f"factorial_{c}_mean_cost_penalty_pct", round(st.mean(pen), 3))
        add(f"factorial_{c}_median_cost_penalty_pct", round(st.median(pen), 3))
        add(f"factorial_{c}_p90_cost_penalty_pct", round(sorted(pen)[int(0.9 * (len(pen) - 1))], 3))
        add(f"factorial_{c}_max_cost_penalty_pct", round(max(pen), 3))
        add(f"factorial_{c}_suboptimal_instances", f"{sum(1 for p in pen if p > 1e-7)}/{len(pen)}")
    same = sum(1 for inst in by_inst.values()
               if inst["greedy-normal"]["nodes_explored"] == inst["greedy-weakened"]["nodes_explored"]
               and inst["greedy-normal"]["cost"] == inst["greedy-weakened"]["cost"])
    add("greedy_weakened_identical_to_greedy_normal", f"{same}/{len(by_inst)}",
        "scaling h by a constant does not change Greedy's ordering")
    rt = [inst["astar-normal"]["runtime_ratio_vs_ucs"] for inst in fact
          if inst["astar-normal"]["runtime_ratio_vs_ucs"] is not None]
    add("factorial_astar_normal_mean_runtime_ratio_vs_ucs", round(st.mean(rt), 4), "<1 means faster than UCS")
    for s in ORDER["size"]:
        sel = [inst for inst in fact if inst["ucs"]["size"] == s]
        if not sel:
            continue
        for c in MAIN3:
            add(f"size{s}_{c}_mean_runtime_ms", round(st.mean(i[c]["runtime_ms_median"] for i in sel), 5))
    wall = [inst for k, inst in by_inst.items() if k.startswith("D_wall|")]
    for c in MAIN3:
        add(f"wall_{c}_mean_nodes_explored", round(st.mean(i[c]["nodes_explored"] for i in wall), 2))
        add(f"wall_{c}_mean_cost_penalty_pct", fmt(mean([i[c]["penalty_pct"] for i in wall]), 3))
    add("wall_astar_normal_mean_reduction_vs_ucs_pct",
        round(100 * st.mean(i["astar-normal"]["reduction_vs_ucs"] for i in wall), 2))
    add("wall_vs_factorial_long", "see agg_difficult_disconnected.csv",
        "heuristic points into the wall, so A*'s advantage shrinks")
    write_csv(out / "key_findings.csv", kf)
    return kf


# ------------------------------------------------------------------ charts
def style(ax, title, xlabel, ylabel):
    ax.set_title(title, loc="left", fontsize=12, color=INK, fontweight="bold")
    ax.set_xlabel(xlabel, color=MUTED)
    ax.set_ylabel(ylabel, color=MUTED)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color("#b8c0cb")
    ax.tick_params(colors=MUTED)


def save(fig, path):
    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)


def charts(rows, by_inst, out: Path):
    out.mkdir(parents=True, exist_ok=True)
    fact = [r for r in rows if r["experiment"] == "A_factorial"]
    sizes = [s for s in ORDER["size"] if any(r["size"] == s for r in fact)]

    # 1. nodes explored vs size
    fig, ax = plt.subplots(figsize=(8, 4.6))
    for c in MAIN3:
        ys = [st.mean(r["nodes_explored"] for r in fact if r["size"] == s and r["config"] == c) for s in sizes]
        ax.plot(sizes, ys, marker=MARKERS[c], color=COLORS[c], linewidth=2, markersize=8, label=LABELS[c])
        ax.annotate(f"{ys[-1]:.0f}", (sizes[-1], ys[-1]), textcoords="offset points", xytext=(8, -3),
                    color=INK, fontsize=9)
    style(ax, "Nodes explored grows with map size; A* and Greedy grow far slower than UCS",
          "Map size (nodes)", "Mean nodes explored")
    ax.set_xticks(sizes)
    ax.legend(frameon=False)
    save(fig, out / "01_nodes_explored_vs_size.png")

    # 2. A* reduction vs UCS by size and distance
    fig, ax = plt.subplots(figsize=(8, 4.6))
    blues = {"short": "#9ecae1", "medium": "#4292c6", "long": "#08519c"}
    w = 0.26
    for j, d in enumerate(ORDER["distance"]):
        ys = [100 * st.mean(r["reduction_vs_ucs"] for r in fact if r["size"] == s and r["distance"] == d
                            and r["config"] == "astar-normal") for s in sizes]
        xs = [i + (j - 1) * w for i in range(len(sizes))]
        ax.bar(xs, ys, width=w - 0.02, color=blues[d], label=f"{d} start-goal distance")
        for x, y in zip(xs, ys):
            ax.text(x, y + 0.8, f"{y:.0f}", ha="center", fontsize=8, color=INK)
    ax.set_xticks(range(len(sizes)), [str(s) for s in sizes])
    ax.set_ylim(0, 85)
    style(ax, "A* explores fewer nodes than UCS (same optimal cost)", "Map size (nodes)",
          "Mean reduction in nodes explored vs UCS (%)")
    ax.legend(frameon=False, ncol=3, loc="upper left")
    save(fig, out / "02_astar_reduction_by_size_distance.png")

    # 3. Greedy cost penalty by density (box)
    fig, ax = plt.subplots(figsize=(8, 4.6))
    data = [[r["penalty_pct"] for r in fact if r["density"] == d and r["config"] == "greedy-normal"]
            for d in ORDER["density"]]
    bp = ax.boxplot(data, patch_artist=True, widths=0.5, showfliers=True,
                    flierprops=dict(marker="o", markersize=3, markerfacecolor="#fdae6b", markeredgecolor="none"))
    ax.set_xticks([1, 2, 3], ORDER["density"])
    for b in bp["boxes"]:
        b.set(facecolor="#fdd0a2", edgecolor=COLORS["greedy-normal"])
    for k in ("medians",):
        for m in bp[k]:
            m.set(color=COLORS["greedy-normal"], linewidth=2)
    for i, d in enumerate(data, 1):
        ax.text(i + 0.3, st.mean(d), f"mean {st.mean(d):.1f}%", fontsize=9, color=INK, va="center")
    style(ax, "Greedy's route-cost penalty vs the optimal (UCS) route", "Walkway density",
          "Extra travel time vs optimal (%)")
    save(fig, out / "03_greedy_penalty_by_density.png")

    # 4. heuristic quality (A* and Greedy configs relative to UCS)
    cfgs = ["astar-zero", "astar-weakened", "astar-normal", "astar-inflated", "greedy-zero", "greedy-normal"]
    names = ["A* h=0", "A* 0.5h", "A* h", "A* 2h", "Greedy h=0", "Greedy h"]
    solv = [r for r in fact if r["success"]]
    red = [100 * st.mean(r["reduction_vs_ucs"] for r in fact if r["config"] == c) for c in cfgs]
    opt = [pct([r["is_optimal"] for r in solv if r["config"] == c]) for c in cfgs]
    pen = [st.mean(r["penalty_pct"] for r in solv if r["config"] == c) for c in cfgs]
    fig, axs = plt.subplots(1, 2, figsize=(10, 4.4))
    cols = ["#c6dbef", "#6baed6", "#1f5fbf", "#08306b", "#fdd0a2", "#e6550d"]
    axs[0].bar(names, red, color=cols)
    for i, y in enumerate(red):
        axs[0].text(i, y + (1 if y >= 0 else -4), f"{y:.0f}%", ha="center", fontsize=9, color=INK)
    style(axs[0], "Fewer nodes explored (vs UCS)", "", "Mean reduction vs UCS (%)")
    axs[0].tick_params(axis="x", rotation=25)
    axs[1].bar(names, pen, color=cols)
    for i, (y, o) in enumerate(zip(pen, opt)):
        axs[1].text(i, y + 0.3, f"+{y:.1f}%\n{o:.0f}% opt.", ha="center", fontsize=8, color=INK)
    style(axs[1], "Extra route cost (vs optimal)", "", "Mean cost penalty (%)")
    axs[1].tick_params(axis="x", rotation=25)
    fig.suptitle("Heuristic quality: stronger h means less search; inadmissible h or Greedy trades away optimality",
                 fontsize=11, color=INK, x=0.01, ha="left")
    save(fig, out / "04_heuristic_quality.png")

    # 5. runtime vs size
    fig, ax = plt.subplots(figsize=(8, 4.6))
    for c in MAIN3:
        ys = [st.mean(r["runtime_ms_median"] for r in fact if r["size"] == s and r["config"] == c) for s in sizes]
        ax.plot(sizes, ys, marker=MARKERS[c], color=COLORS[c], linewidth=2, markersize=8, label=LABELS[c])
    style(ax, "Search runtime (median of repeated runs) vs map size", "Map size (nodes)", "Mean runtime (ms)")
    ax.set_xticks(sizes)
    ax.legend(frameon=False)
    save(fig, out / "05_runtime_vs_size.png")

    # 6. cost-variation sweep
    var = [r for r in rows if r["experiment"] == "C_variation"]
    if var:
        vs = [v for v in ORDER["variation"] if any(r["variation"] == v for r in var)]
        fig, axs = plt.subplots(1, 2, figsize=(10, 4.2))
        ys = [100 * st.mean(r["reduction_vs_ucs"] for r in var if r["variation"] == v and r["config"] == "astar-normal")
              for v in vs]
        axs[0].plot(vs, ys, marker="o", color=COLORS["astar-normal"], linewidth=2, markersize=8)
        hq = [st.mean(r["h_start_over_optimal"] for r in var if r["variation"] == v and r["config"] == "ucs")
              for v in vs]
        for v, y, q in zip(vs, ys, hq):
            axs[0].annotate(f"{y:.0f}%\nh/h*={q:.2f}", (v, y), textcoords="offset points", xytext=(0, 8),
                            ha="center", fontsize=8, color=INK)
        axs[0].set_ylim(0, max(ys) * 1.3)
        style(axs[0], "A* reduction vs UCS", "Edge-cost variation", "Mean reduction (%)")
        ys = [st.mean(r["penalty_pct"] for r in var if r["variation"] == v and r["config"] == "greedy-normal")
              for v in vs]
        axs[1].plot(vs, ys, marker="^", color=COLORS["greedy-normal"], linewidth=2, markersize=8)
        style(axs[1], "Greedy cost penalty", "Edge-cost variation", "Mean extra cost (%)")
        fig.suptitle("More cost variation makes straight-line h less informative (250 nodes, medium density, long)",
                     fontsize=11, color=INK, x=0.01, ha="left")
        save(fig, out / "06_cost_variation_effect.png")

    # 7. difficult / disconnected
    fig, axs = plt.subplots(1, 2, figsize=(10, 4.2))
    for ax, exp, title in ((axs[0], "D_wall", "Wall with one gap (difficult)"),
                           (axs[1], "D_split", "No gap (disconnected, no route)")):
        sel = [r for r in rows if r["experiment"] == exp]
        w = 0.26
        for j, c in enumerate(MAIN3):
            ys = [st.mean(r["nodes_explored"] for r in sel if r["size"] == s and r["config"] == c) for s in sizes]
            ax.bar([i + (j - 1) * w for i in range(len(sizes))], ys, width=w - 0.02, color=COLORS[c],
                   label=LABELS[c])
        ax.set_xticks(range(len(sizes)), [str(s) for s in sizes])
        sr = pct([r["success"] for r in sel])
        style(ax, f"{title}\nsuccess rate {sr:.0f}%", "Map size (nodes)", "Mean nodes explored")
    axs[0].legend(frameon=False, fontsize=8)
    save(fig, out / "07_difficult_and_disconnected.png")

    # 8. cost distribution effect
    fig, axs = plt.subplots(1, 2, figsize=(10, 4.2))
    cds = ORDER["cost_dist"]
    ys = [100 * st.mean(r["reduction_vs_ucs"] for r in fact if r["cost_dist"] == d and r["config"] == "astar-normal")
          for d in cds]
    axs[0].bar(cds, ys, color=COLORS["astar-normal"])
    for i, y in enumerate(ys):
        axs[0].text(i, y + 0.6, f"{y:.0f}%", ha="center", fontsize=9, color=INK)
    style(axs[0], "A* reduction vs UCS", "Edge-cost distribution", "Mean reduction (%)")
    ys = [st.mean(r["penalty_pct"] for r in fact if r["cost_dist"] == d and r["config"] == "greedy-normal")
          for d in cds]
    axs[1].bar(cds, ys, color=COLORS["greedy-normal"])
    for i, y in enumerate(ys):
        axs[1].text(i, y + 0.2, f"+{y:.1f}%", ha="center", fontsize=9, color=INK)
    style(axs[1], "Greedy cost penalty", "Edge-cost distribution", "Mean extra cost (%)")
    save(fig, out / "08_cost_distribution_effect.png")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default=str(ROOT / "results" / "raw_results.csv"))
    ap.add_argument("--out", default=str(ROOT / "results"))
    a = ap.parse_args()
    rows, by_inst = load(Path(a.raw))
    out = Path(a.out)
    aggregate(rows, out / "aggregated")
    kf = key_findings(rows, by_inst, out / "aggregated")
    charts(rows, by_inst, out / "charts")
    for k in kf:
        print(f"{k['metric']}: {k['value']}  {k['note']}")
