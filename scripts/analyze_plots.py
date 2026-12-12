#!/usr/bin/env python3
"""data/raw/*.csv -> data/processed/{summary CSVs, tables.md} and plots/*.png.

  python -X utf8 scripts/analyze_plots.py
  python -X utf8 scripts/analyze_plots.py --data-dir _synthetic/data --out-dir _synthetic   (pipeline test)

Statistic: each configuration is repeated (reps); we report the median over
repetitions of the per-run median chunk latency, and min/max over repetitions as
the error bar. Tail metrics (p99) are the median over repetitions of per-run p99.
"""
import argparse, csv, json, statistics as st
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
ap = argparse.ArgumentParser()
ap.add_argument("--data-dir", default=str(ROOT / "data" / "raw"))
ap.add_argument("--out-dir", default=str(ROOT))
A = ap.parse_args()
RAW = Path(A.data_dir)
PROC, PLOTS = Path(A.out_dir) / ("data/processed" if A.out_dir == str(ROOT) else "processed"), Path(A.out_dir) / "plots"
PROC.mkdir(parents=True, exist_ok=True); PLOTS.mkdir(parents=True, exist_ok=True)
STAMP = None
for marker in ("SYNTHETIC", "TEST_DATA"):
    if (RAW / marker).exists():
        STAMP = (RAW / marker).read_text().strip() or "TEST DATA - NOT REPORT RESULTS"

# palette: fixed categorical order (validated reference palette), text in neutral inks
C = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#6a4ce2"]
INK, INK2, GRID = "#191919", "#666666", "#e5e5e5"
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
                     "grid.color": GRID, "grid.linewidth": 0.6, "axes.edgecolor": "#999999", "axes.axisbelow": True,
                     "lines.linewidth": 2, "lines.markersize": 5, "savefig.dpi": 160, "savefig.bbox": "tight",
                     "text.color": INK, "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2})


def load(name):
    p = RAW / f"{name}.csv"
    return list(csv.DictReader(open(p, newline=""))) if p.exists() else []


def save(fig, name):
    if STAMP:
        fig.text(0.5, 0.5, STAMP, ha="center", va="center", fontsize=22, color="#ec4647", alpha=0.25, rotation=20)
    fig.savefig(PLOTS / name); plt.close(fig)
    print("wrote", PLOTS / name)


def human(b):
    b = float(b)
    for u in ("B", "KiB", "MiB", "GiB"):
        if b < 1024: return f"{b:g} {u}"
        b /= 1024
    return f"{b:g} TiB"


def agg(rows, key, val):
    g = defaultdict(list)
    for r in rows:
        g[key(r)].append(float(r[val]))
    return {k: (st.median(v), min(v), max(v), len(v)) for k, v in g.items()}


def write_csv(name, header, rows):
    with open(PROC / name, "w", newline="") as f:
        w = csv.writer(f); w.writerow(header); w.writerows(rows)


cfg = json.loads((RAW / "run_config.json").read_text()) if (RAW / "run_config.json").exists() else {}
topo = cfg.get("topology", {})
plan = cfg.get("plan", {})
tables = ["# Processed results\n", f"Run: profile `{cfg.get('profile')}`, {cfg.get('reps')} repetitions x {cfg.get('ms')} ms, "
          f"started {cfg.get('started')}, host `{cfg.get('host')}`.\n",
          f"Victim CPU {plan.get('victim')}, SMT sibling {plan.get('sibling')}, other-core CPU {plan.get('other')}. "
          f"Caches: L1d {human(topo.get('l1d', 0))}, L2 {human(topo.get('l2', 0))}, L3 {human(topo.get('l3', 0))}.\n"]
if STAMP:
    tables.insert(1, f"**{STAMP}**\n")
levels = plan.get("levels", {})
LV = [l for l in ("L1", "L2", "L3", "DRAM") if l in levels]

# ---------------------------------------------------------------- 1. working-set sweep
ws = load("ws")
if ws:
    s = agg(ws, lambda r: int(r["size"]), "median_ns")
    xs = sorted(s)
    write_csv("ws_summary.csv", ["size_bytes", "median_ns", "min_ns", "max_ns", "n"], [[x, *s[x]] for x in xs])
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    ax.plot(xs, [s[x][0] for x in xs], color=C[0], marker="o", label="victim alone, pinned")
    ax.fill_between(xs, [s[x][1] for x in xs], [s[x][2] for x in xs], color=C[0], alpha=0.2, lw=0)
    ax.set_xscale("log", base=2); ax.set_yscale("log")
    ax.set_xticks(xs[::2]); ax.set_xticklabels([human(x) for x in xs[::2]], fontsize=8)
    for name, key in (("L1d", "l1d"), ("L2", "l2"), ("L3", "l3")):
        if topo.get(key):
            ax.axvline(topo[key], color="#bbbbbb", ls="--", lw=1, zorder=0)
            ax.text(topo[key], ax.get_ylim()[1], f" {name} = {human(topo[key])}", fontsize=8, color=INK2, va="top", rotation=90)
    ax.set_xlabel("Working-set size"); ax.set_ylabel("Latency per dependent load (ns, log)")
    ax.set_title("Fig. 1  Pointer-chase latency vs working set (cache hierarchy)")
    save(fig, "01_working_set.png")
    tables.append("\n## Table 1. Working-set sweep (victim alone)\n\n| Size | median ns/load | min | max |\n|---|---|---|---|")
    tables += [f"| {human(x)} | {s[x][0]:.2f} | {s[x][1]:.2f} | {s[x][2]:.2f} |" for x in xs]

# ---------------------------------------------------------------- 2. affinity
af = load("affinity")
if af:
    key = lambda r: tuple(r["label"].split("|"))
    med, p99 = agg(af, key, "median_ns"), agg(af, key, "p99_ns")
    mig, dist = agg(af, key, "cpu_changes"), agg(af, key, "distinct_cpus")
    bgs = sorted({k[2] for k in med}, key=lambda b: int(b[2:]))
    rows = []
    for k in sorted(med):
        rows.append([*k, *med[k][:3], *p99[k][:3], mig[k][0], dist[k][0]])
    write_csv("affinity_summary.csv", ["level", "placement", "background", "median_ns", "median_min", "median_max",
                                       "p99_ns", "p99_min", "p99_max", "cpu_changes_median", "distinct_cpus_median"], rows)
    fig, axs = plt.subplots(2, 2, figsize=(12, 7))
    for col, lvl in enumerate(("L2", "DRAM")):
        for row, (summ, yl) in enumerate(((med, "Median chunk latency (ns/load)"), (p99, "p99 chunk latency (ns/load, log)"))):
            ax = axs[row][col]
            for i, pin in enumerate(("pinned", "unpinned")):
                xs = [j + (i - 0.5) * 0.38 for j in range(len(bgs))]
                ys = [summ.get((lvl, pin, b), (float("nan"),) * 3)[0] for b in bgs]
                lo = [y - summ.get((lvl, pin, b), (0, y, y))[1] for b, y in zip(bgs, ys)]
                hi = [summ.get((lvl, pin, b), (0, y, y))[2] - y for b, y in zip(bgs, ys)]
                ax.bar(xs, ys, width=0.36, color=C[i], label=pin if (row, col) == (0, 0) else None,
                       yerr=[lo, hi], error_kw=dict(ecolor=INK2, lw=1, capsize=2))
                if row == 0:
                    for x, b in zip(xs, bgs):
                        m = mig.get((lvl, pin, b))
                        if m and m[0] > 0:
                            ax.text(x, 0, f"{m[0]:.0f} mig", ha="center", va="bottom", fontsize=7, color="white")
            ax.set_xticks(range(len(bgs)))
            ax.set_xticklabels([f"{int(b[2:])} background\nthreads" for b in bgs], fontsize=8)
            if row == 1: ax.set_yscale("log")
            ax.set_ylabel(yl); ax.grid(axis="x", visible=False)
            ax.set_title(f"Victim in {lvl} ({human(levels.get(lvl, 0))})", fontsize=10)
    axs[0][0].legend(frameon=False)
    fig.subplots_adjust(hspace=0.5)
    fig.suptitle("Fig. 2  CPU affinity: pinned vs OS-scheduled victim, idle and with unpinned background load")
    save(fig, "02_affinity.png")
    tables.append("\n## Table 2. Affinity (median over reps)\n\n| Level | Placement | Background | median ns | p99 ns | CPU changes | distinct CPUs |\n|---|---|---|---|---|---|---|")
    tables += [f"| {r[0]} | {r[1]} | {r[2][2:]} | {r[3]:.2f} | {r[6]:.2f} | {r[9]:.0f} | {r[10]:.0f} |" for r in rows]

# ---------------------------------------------------------------- 3. SMT x cache interaction
sm = load("smt")
if sm:
    key = lambda r: tuple(r["label"].split("|"))
    med = agg(sm, key, "median_ns")
    p99 = agg(sm, key, "p99_ns")
    alone = {k[0]: v[0] for k, v in med.items() if k[1] == "none"}
    ants = [a for a in ("alu", "cache", "llc", "mem") if any(k[1] == a for k in med)]
    places = [p for p in ("sibling", "other") if any(k[2] == p for k in med)]
    rows = []
    for k in sorted(med):
        if k[1] == "none": continue
        rows.append([*k, med[k][0], alone[k[0]], med[k][0] / alone[k[0]], med[k][1] / alone[k[0]], med[k][2] / alone[k[0]], p99[k][0]])
    write_csv("smt_summary.csv", ["level", "antagonist", "placement", "median_ns", "alone_ns", "slowdown",
                                  "slowdown_min", "slowdown_max", "p99_ns"], rows)
    sd = {(r[0], r[1], r[2]): (r[5], r[6], r[7]) for r in rows}
    ANTL = {"alu": "ALU (compute only)", "cache": f"cache: stream over L2-size ({human(plan.get('cache_ant', 0))})",
            "llc": f"LLC: stream over {human(plan.get('llc_ant', 0))}", "mem": f"memory: stream over {human(plan.get('mem_ant', 0))}"}
    fig, axs = plt.subplots(1, len(ants), figsize=(3.6 * len(ants), 4), sharey=True)
    axs = axs if len(ants) > 1 else [axs]
    for ax, ant in zip(axs, ants):
        for i, pl in enumerate(places):
            xs = [j + (i - (len(places) - 1) / 2) * 0.38 for j in range(len(LV))]
            ys = [sd.get((l, ant, pl), (float("nan"),) * 3)[0] for l in LV]
            lo = [y - sd.get((l, ant, pl), (0, y, y))[1] for l, y in zip(LV, ys)]
            hi = [sd.get((l, ant, pl), (0, y, y))[2] - y for l, y in zip(LV, ys)]
            ax.bar(xs, ys, width=0.36, color=C[i], label={"sibling": "antagonist on SMT sibling", "other": "antagonist on other core"}[pl],
                   yerr=[lo, hi], error_kw=dict(ecolor=INK2, lw=1, capsize=2))
            for x, y in zip(xs, ys):  # label only effects outside +-5%, so labels don't collide
                if y == y and abs(y - 1) >= 0.05: ax.text(x, y + 0.05, f"{y:.2f}x", ha="center", va="bottom", fontsize=7, color=INK)
        ax.axhline(1, color=INK2, lw=1)
        ax.set_xticks(range(len(LV))); ax.set_xticklabels([f"victim in\n{l}" for l in LV], fontsize=8)
        ax.set_title(ANTL[ant], fontsize=9); ax.grid(axis="x", visible=False)
    axs[0].set_ylabel("Victim slowdown vs alone (x)")
    axs[0].legend(frameon=False, fontsize=8, loc="upper left")
    fig.suptitle("Fig. 3  Interaction: SMT placement changes interference depending on where the victim's data lives")
    save(fig, "03_smt_x_cache.png")
    # heatmap view of the same numbers
    if places:
        import numpy as np
        rlabels = [f"{a} / {p}" for a in ants for p in places]
        M = np.array([[sd.get((l, a, p), (np.nan,))[0] for l in LV] for a in ants for p in places])
        fig, ax = plt.subplots(figsize=(1.6 * len(LV) + 2.5, 0.45 * len(rlabels) + 1.5))
        im = ax.imshow(M, cmap="Blues", vmin=1, vmax=max(1.5, np.nanmax(M)), aspect="auto")
        for i in range(M.shape[0]):
            for j in range(M.shape[1]):
                v = M[i, j]
                ax.text(j, i, f"{v:.2f}x", ha="center", va="center", fontsize=8, color="white" if v > (1 + np.nanmax(M)) / 2 else INK)
        ax.set_xticks(range(len(LV))); ax.set_xticklabels([f"victim {l}" for l in LV])
        ax.set_yticks(range(len(rlabels))); ax.set_yticklabels(rlabels, fontsize=8); ax.grid(False)
        fig.colorbar(im, ax=ax, label="slowdown vs alone")
        ax.set_title("Fig. 4  Slowdown matrix (antagonist / placement x victim level)", fontsize=10)
        save(fig, "04_smt_heatmap.png")
    tables.append("\n## Table 3. SMT x cache interaction: victim slowdown (median over reps)\n\n| Victim | Antagonist | Placement | median ns | alone ns | slowdown | p99 ns |\n|---|---|---|---|---|---|---|")
    tables += [f"| {r[0]} | {r[1]} | {r[2]} | {r[3]:.2f} | {r[4]:.2f} | {r[5]:.2f}x | {r[8]:.2f} |" for r in rows]
    # antagonist throughput (does the antagonist suffer too?)
    ar = agg([r for r in sm if r["ant"] != "none"], key, "ant_rate")
    write_csv("smt_antagonist_rate.csv", ["level", "antagonist", "placement", "ant_rate_median"], [[*k, v[0]] for k, v in sorted(ar.items())])
    # Fig. 7: how fast does the ANTAGONIST run on the sibling, relative to on the other core?
    if len(places) == 2:
        fig, ax = plt.subplots(figsize=(7.5, 4))
        for i, ant in enumerate(ants):
            xs = [j + (i - (len(ants) - 1) / 2) * 0.2 for j in range(len(LV))]
            ys = [ar[(l, ant, "sibling")][0] / ar[(l, ant, "other")][0] if (l, ant, "sibling") in ar and (l, ant, "other") in ar else float("nan") for l in LV]
            ax.bar(xs, ys, width=0.18, color=C[i], label=ANTL[ant])
            for x, y in zip(xs, ys):
                if y == y: ax.text(x, y * 1.08, f"{y:.2f}", ha="center", va="bottom", fontsize=6.5)
        ax.set_yscale("log"); ax.axhline(1, color=INK2, lw=1)
        ax.set_xticks(range(len(LV))); ax.set_xticklabels([f"victim in {l}" for l in LV], fontsize=8)
        ax.set_ylabel("Antagonist throughput: on sibling / on other core (log)"); ax.grid(axis="x", visible=False)
        ax.legend(frameon=False, fontsize=7, loc="upper left", bbox_to_anchor=(1.01, 1))
        ax.set_title("Fig. 7  The antagonist itself is throttled when it shares a core with the victim", fontsize=10)
        save(fig, "07_antagonist_throughput.png")
        tables.append("\n## Table 6. Antagonist throughput, sibling / other core\n\n| Victim | Antagonist | ratio |\n|---|---|---|")
        tables += [f"| {l} | {a} | {ar[(l, a, 'sibling')][0] / ar[(l, a, 'other')][0]:.3f} |" for l in LV for a in ants if (l, a, "sibling") in ar and (l, a, "other") in ar]

# ---------------------------------------------------------------- 5. SMT throughput
sp = load("smtpair")
if sp:
    key = lambda r: tuple(r["label"].split("|"))
    tot = agg(sp, key, "total_rate")
    kinds = [k for k in ("alu", "chase-L2", "chase-DRAM", "mem") if (k, "single") in tot]
    rows = []
    for k in kinds:
        base = tot[(k, "single")][0]
        for pl in ("single", "siblings", "cores"):
            if (k, pl) in tot:
                rows.append([k, pl, tot[(k, pl)][0], tot[(k, pl)][0] / base, tot[(k, pl)][1] / base, tot[(k, pl)][2] / base])
    write_csv("smtpair_summary.csv", ["workload", "placement", "total_rate", "scaling", "scaling_min", "scaling_max"], rows)
    sc = {(r[0], r[1]): r[3:] for r in rows}
    fig, ax = plt.subplots(figsize=(7.5, 4))
    pls = [p for p in ("siblings", "cores") if any(r[1] == p for r in rows)]
    for i, pl in enumerate(pls):
        xs = [j + (i - (len(pls) - 1) / 2) * 0.38 for j in range(len(kinds))]
        ys = [sc.get((k, pl), (float("nan"),) * 3)[0] for k in kinds]
        lo = [y - sc.get((k, pl), (0, y, y))[1] for k, y in zip(kinds, ys)]
        hi = [sc.get((k, pl), (0, y, y))[2] - y for k, y in zip(kinds, ys)]
        ax.bar(xs, ys, width=0.36, color=C[i], label={"siblings": "2 threads on SMT siblings (1 core)", "cores": "2 threads on 2 cores"}[pl],
               yerr=[lo, hi], error_kw=dict(ecolor=INK2, lw=1, capsize=2))
        for x, y in zip(xs, ys):
            if y == y: ax.text(x, y + 0.03, f"{y:.2f}", ha="center", va="bottom", fontsize=8)
    ax.axhline(1, color=INK2, lw=1); ax.axhline(2, color="#bbbbbb", lw=1, ls="--")
    names = {"alu": "integer ALU", "chase-L2": "pointer chase\n(L2-resident)", "chase-DRAM": "pointer chase\n(DRAM)", "mem": "memory stream\n(bandwidth)"}
    ax.set_xticks(range(len(kinds))); ax.set_xticklabels([names[k] for k in kinds], fontsize=8)
    ax.set_ylabel("Total throughput vs 1 thread (x)"); ax.grid(axis="x", visible=False)
    ax.set_title("Fig. 5  When does a second hardware thread add throughput?"); ax.legend(frameon=False, fontsize=8)
    save(fig, "05_smt_throughput.png")
    tables.append("\n## Table 4. Two-thread throughput scaling (vs one thread)\n\n| Workload | Placement | scaling |\n|---|---|---|")
    tables += [f"| {r[0]} | {r[1]} | {r[3]:.2f}x |" for r in rows]

# ---------------------------------------------------------------- 6. pitfall
pf = load("pitfall")
if pf:
    key = lambda r: tuple(r["label"].split("|"))
    med = agg(pf, key, "median_ns")
    same = agg([r for r in pf if float(r["frac_same_core"]) >= 0], key, "frac_same_core")
    rows = []
    for lvl in ("L1", "L2"):
        if (lvl, "none", "alone-pinned") not in med: continue
        base_p, base_u = med[(lvl, "none", "alone-pinned")][0], med[(lvl, "none", "alone-unpinned")][0]
        for ant in ("alu", "cache"):
            for pl in ("naive-unpinned", "pinned-sibling", "pinned-other"):
                k = (lvl, ant, pl)
                if k in med:
                    base = base_u if pl.startswith("naive") else base_p
                    rows.append([lvl, ant, pl, med[k][0], med[k][0] / base, same.get(k, (float("nan"),))[0]])
    write_csv("pitfall_summary.csv", ["level", "antagonist", "design", "median_ns", "slowdown", "frac_samples_same_core"], rows)
    d = {(r[0], r[1], r[2]): r for r in rows}
    combos = [(l, a) for l in ("L1", "L2") for a in ("alu", "cache") if (l, a, "naive-unpinned") in d]
    designs = [p for p in ("naive-unpinned", "pinned-sibling", "pinned-other") if any(k[2] == p for k in d)]
    fig, ax = plt.subplots(figsize=(8.5, 4))
    for i, pl in enumerate(designs):
        xs = [j + (i - (len(designs) - 1) / 2) * 0.27 for j in range(len(combos))]
        ys = [d.get((l, a, pl), [0] * 6)[4] for l, a in combos]
        ax.bar(xs, ys, width=0.25, color=[C[4], C[0], C[1]][i],
               label={"naive-unpinned": "flawed: both threads unpinned", "pinned-sibling": "corrected: pinned to SMT siblings",
                      "pinned-other": "corrected: pinned to different cores"}[pl])
        for x, (l, a) in zip(xs, combos):
            r = d.get((l, a, pl))
            if r: ax.text(x, r[4] + 0.02, f"{r[4]:.2f}x\n{100 * r[5]:.0f}% co-loc", ha="center", va="bottom", fontsize=6.5)
    ax.axhline(1, color=INK2, lw=1)
    ax.set_xticks(range(len(combos))); ax.set_xticklabels([f"victim {l}\n+ {a} antagonist" for l, a in combos], fontsize=8)
    ax.set_ylabel("Measured victim slowdown (x)"); ax.grid(axis="x", visible=False); ax.legend(frameon=False, fontsize=8)
    ax.set_title("Fig. 6  AI-resilience checkpoint: an unpinned 'SMT interference' test measures the scheduler, not SMT")
    save(fig, "06_pitfall.png")
    tables.append("\n## Table 5. Pitfall: flawed vs corrected design\n\n| Victim | Antagonist | Design | median ns | slowdown | % samples on same core |\n|---|---|---|---|---|---|")
    tables += [f"| {r[0]} | {r[1]} | {r[2]} | {r[3]:.2f} | {r[4]:.2f}x | {100 * r[5]:.0f}% |" for r in rows]

(PROC / "tables.md").write_text("\n".join(tables) + "\n", encoding="utf-8")
print("wrote", PROC / "tables.md")
