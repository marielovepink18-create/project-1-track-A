#!/usr/bin/env python3
"""Run the A1 experiments and store raw CSV rows in data/raw/.

  python scripts/run_experiments.py --profile quick
  python scripts/run_experiments.py --profile quick --stages smt,pitfall

Stages
  ws        working-set sweep, victim alone, pinned           (mechanism 2: cache hierarchy)
  affinity  pinned vs OS-scheduled victim, idle and loaded    (mechanism 1: CPU affinity)
  smt       victim x antagonist kind x placement               (interaction: SMT x cache level)
  smtpair   throughput of 2 threads on SMT siblings vs 2 cores (when SMT helps / does not)
  pitfall   the flawed "unpinned co-run" design vs pinned      (AI-resilience checkpoint)

Within every repetition the configurations run in a freshly shuffled order, so
slow drift (temperature, boost clocks, background tasks) is spread over all
configurations instead of biasing the last ones.
"""
import argparse, json, os, platform, random, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXE = ROOT / "build" / ("a1bench.exe" if os.name == "nt" else "a1bench")

PROFILES = {"quick": dict(reps=3, ms=1000), "standard": dict(reps=5, ms=2000), "smoke": dict(reps=1, ms=300)}
CHASE_HDR = ("size,cpu,ant,ant_size,ant_cpu,bg,median_ns,mean_ns,p95_ns,p99_ns,max_ns,chunks,"
             "cpu_changes,distinct_cpus,frac_same_core,frac_sibling,ant_rate")
PAIR_HDR = "kind,size,cpus,nthreads,rate0,rate1,total_rate,where0,where1"
KB, MB = 1 << 10, 1 << 20


def bench(args, env=None):
    r = subprocess.run([str(EXE)] + [str(a) for a in args], capture_output=True, text=True, env=env)
    if r.returncode != 0:
        raise RuntimeError(f"a1bench {' '.join(map(str, args))} failed ({r.returncode}): {r.stderr.strip()}")
    return r.stdout.strip()


def topology():
    t = {"cpus": {}}
    for line in bench(["topo"]).splitlines():
        f = line.split(",")
        if f[0] == "cpu":
            t["cpus"][int(f[1])] = {"core": int(f[3]), "sibling": int(f[5])}
        else:
            t[f[0]] = int(f[1])
    return t


def plan(t):
    """Pick victim / sibling / other-core CPUs and the per-level working sets."""
    cpus = t["cpus"]
    cores = sorted({c["core"] for c in cpus.values()})
    # victim: first logical CPU of the LAST core (CPU 0 takes more interrupts/DPCs on Windows)
    victim = min(c for c, v in cpus.items() if v["core"] == cores[-1])
    sibling = cpus[victim]["sibling"]
    other = min(c for c, v in cpus.items() if v["core"] != cores[-1]) if len(cores) > 1 else -1
    l1, l2, l3 = t.get("l1d", 32 * KB), t.get("l2", 512 * KB), t.get("l3", 0)
    levels = {"L1": l1 // 2, "L2": l2 // 2}
    if l3 >= 2 * l2:
        levels["L3"] = l3 // 2
    levels["DRAM"] = min(max(64 * MB, 16 * l3), 256 * MB)  # well past L3, small enough for low-RAM laptops
    return dict(victim=victim, sibling=sibling, other=other, levels=levels,
                cache_ant=l2, llc_ant=(l3 * 3) // 4 if l3 >= 2 * l2 else 0, mem_ant=256 * MB)


def run_stage(name, configs, kind, reps, outdir, env, log):
    hdr = CHASE_HDR if kind == "chase" else PAIR_HDR
    rows, t0 = [], time.time()
    for rep in range(reps):
        order = configs[:]
        random.shuffle(order)
        for i, (label, args) in enumerate(order):
            print(f"[{name}] rep {rep + 1}/{reps}  {i + 1}/{len(order)}  {label}", flush=True)
            try:
                out = bench([kind] + args, env)
            except RuntimeError as e:
                log.write(str(e) + "\n"); print("   FAILED:", e); continue
            rows += [f"{label},{rep},{l}" for l in out.splitlines() if l]
    with open(outdir / f"{name}.csv", "w", newline="") as f:
        f.write(f"label,rep,{hdr}\n" + "\n".join(rows) + "\n")
    print(f"[{name}] {len(rows)} rows in {time.time() - t0:.0f} s", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="quick", choices=PROFILES)
    ap.add_argument("--stages", default="ws,affinity,smt,smtpair,pitfall")
    ap.add_argument("--data-dir", default=str(ROOT / "data" / "raw"))
    ap.add_argument("--seed", type=int, default=4320)
    a = ap.parse_args()
    if not EXE.exists():
        sys.exit(f"{EXE} not found: build it first (see README)")
    random.seed(a.seed)
    prof = PROFILES[a.profile]
    reps, ms = prof["reps"], prof["ms"]
    outdir = Path(a.data_dir); outdir.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    t = topology()
    p = plan(t)
    ncpu = t["ncpu"]
    V, S, O = p["victim"], p["sibling"], p["other"]
    smt = S >= 0
    cfg = dict(profile=a.profile, reps=reps, ms=ms, seed=a.seed, started=time.strftime("%Y-%m-%d %H:%M:%S"),
               host=platform.node(), platform=platform.platform(), python=platform.python_version(),
               topology=t, plan=p, stages=a.stages)
    (outdir / "run_config.json").write_text(json.dumps(cfg, indent=2, default=str))
    (outdir / "topology.csv").write_text(bench(["topo"]) + "\n")
    print(f"ncpu={ncpu} victim=cpu{V} sibling=cpu{S} other-core=cpu{O} levels={p['levels']}")
    if not smt:
        print("WARNING: no SMT sibling found for the victim CPU; sibling placements are skipped.")
    log = open(outdir / "errors.log", "a")
    T = ["--ms", ms]
    stages = a.stages.split(",")

    if "ws" in stages:
        sizes = [1 << k for k in range(12, 29)]  # 4 KiB .. 256 MiB
        run_stage("ws", [(f"ws_{s}", ["--size", s, "--cpu", V] + T) for s in sizes], "chase", reps, outdir, env, log)

    if "affinity" in stages:
        cf = []
        for lvl in ("L2", "DRAM"):
            size = p["levels"][lvl]
            for bg in (0, ncpu - 1, 2 * ncpu):
                for pin, cpu in (("pinned", V), ("unpinned", -1)):
                    cf.append((f"{lvl}|{pin}|bg{bg}", ["--size", size, "--cpu", cpu, "--bg", bg] + T))
        run_stage("affinity", cf, "chase", reps, outdir, env, log)

    if "smt" in stages:
        ants = [("alu", 0), ("cache", p["cache_ant"])] + ([("llc", p["llc_ant"])] if p["llc_ant"] else []) + [("mem", p["mem_ant"])]
        places = ([("sibling", S)] if smt else []) + ([("other", O)] if O >= 0 else [])
        cf = []
        for lvl, size in p["levels"].items():
            cf.append((f"{lvl}|none|alone", ["--size", size, "--cpu", V] + T))
            for ant, asz in ants:
                kind = "cache" if ant in ("cache", "llc") else ant
                for place, acpu in places:
                    cf.append((f"{lvl}|{ant}|{place}", ["--size", size, "--cpu", V, "--ant", kind,
                                                        "--ant-size", max(asz, 4096), "--ant-cpu", acpu] + T))
        run_stage("smt", cf, "chase", reps, outdir, env, log)

    if "smtpair" in stages:
        kinds = [("alu", 1 * MB), ("chase", p["levels"]["DRAM"]), ("chase", p["levels"]["L2"]), ("mem", p["mem_ant"])]
        cf = []
        for kind, size in kinds:
            tag = f"{kind}-{'DRAM' if size >= 64 * MB else 'L2'}" if kind == "chase" else kind
            cf.append((f"{tag}|single", ["--kind", kind, "--size", size, "--cpus", V, "--ms", ms]))
            if smt:
                cf.append((f"{tag}|siblings", ["--kind", kind, "--size", size, "--cpus", f"{V}+{S}", "--ms", ms]))
            if O >= 0:
                cf.append((f"{tag}|cores", ["--kind", kind, "--size", size, "--cpus", f"{V}+{O}", "--ms", ms]))
        run_stage("smtpair", cf, "pair", reps, outdir, env, log)

    if "pitfall" in stages:
        cf = []
        for lvl in ("L1", "L2"):
            size = p["levels"][lvl]
            cf.append((f"{lvl}|none|alone-unpinned", ["--size", size, "--cpu", -1] + T))
            cf.append((f"{lvl}|none|alone-pinned", ["--size", size, "--cpu", V] + T))
            for ant, asz in (("alu", 0), ("cache", p["cache_ant"])):
                cf.append((f"{lvl}|{ant}|naive-unpinned", ["--size", size, "--cpu", -1, "--ant", ant,
                                                           "--ant-size", max(asz, 4096), "--ant-cpu", -1] + T))
                if smt:
                    cf.append((f"{lvl}|{ant}|pinned-sibling", ["--size", size, "--cpu", V, "--ant", ant,
                                                               "--ant-size", max(asz, 4096), "--ant-cpu", S] + T))
                if O >= 0:
                    cf.append((f"{lvl}|{ant}|pinned-other", ["--size", size, "--cpu", V, "--ant", ant,
                                                             "--ant-size", max(asz, 4096), "--ant-cpu", O] + T))
        run_stage("pitfall", cf, "chase", reps, outdir, env, log)

    cfg["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    (outdir / "run_config.json").write_text(json.dumps(cfg, indent=2, default=str))
    print("done. Next: python -X utf8 scripts/analyze_plots.py")


if __name__ == "__main__":
    main()
