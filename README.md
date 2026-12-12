# OS and CPU Feature Exploration: CPU Affinity x SMT/Cache Interference (ECSE 4320/6320, Project A1)

Microbenchmarks that study two mechanisms and one interaction on a Windows laptop:

- **Mechanism 1: CPU affinity / scheduling.** Pinned vs OS-scheduled threads, idle and overloaded.
- **Mechanism 2: SMT and the cache hierarchy.** Pointer-chase latency across L1/L2/L3/DRAM, and how much a second
  hardware thread adds or takes away.
- **Interaction: SMT x cache level.** An antagonist on the victim's SMT sibling vs on another core, with the
  victim's data in L1, L2, L3 or DRAM. Affinity decides placement, and the cache level decides whether that placement matters.
- **AI-resilience checkpoint:** the plausible unpinned "co-run" test and why it measures the scheduler instead of SMT.

Everything is scripted. `src/a1bench.c` is one portable C file (Windows/Linux). `run_experiments.py` runs every
configuration in shuffled order and stores raw CSV rows in `data/raw/`. `analyze_plots.py` writes `data/processed/`
and `plots/`.

## What I actually ran (my results)

- **Machine:** HP Laptop 17z-cp000, AMD Athlon Gold 3150U (2 cores / 4 threads, SMT on; L1d 32 KiB, L2 512 KiB per core,
  L3 4 MiB shared), about 10 GB DDR4-2400, Windows 11 Home build 22631 (VBS on). Details in `data/env/`.
- **Compiler:** CLion 2026.2.3 bundled MinGW gcc 15.2.0, `-O2 -march=native -static`. Self-test: 16/16 PASS.
- **Profile:** `quick` (3 repetitions per configuration, 1 s measured per run), 12/11/2026 19:45-19:51, all 5 stages, no failures.
- **CPU roles:** victim CPU 2, SMT sibling CPU 3, other core CPU 0.
- **Environment:** on AC power, HP Recommended power plan; Chrome and the Claude app were open.
- **Commands (PowerShell, in the repo folder):**
  ```powershell
  powershell -ExecutionPolicy Bypass -File scripts\build.ps1
  powershell -ExecutionPolicy Bypass -File scripts\capture_env.ps1
  python scripts\run_experiments.py --profile quick
  python -X utf8 scripts\analyze_plots.py
  ```
- **Headline results:** see `REPORT.md`. Pinning gave the same median latency but a 3-4x worse p99 on an idle laptop.
  An antagonist on the *other core* slowed an L3-resident victim 7.7-12x, while the same antagonist on the SMT sibling did
  not slow it at all. A second hardware thread adds 48-64 % throughput, except for memory streaming (12 %).

## One-time setup (Windows)

1. **Python 3.10+** with `pip install -r requirements.txt` (only numpy + matplotlib, about 60 MB).
2. **C compiler:** CLion's bundled MinGW is enough. `scripts\build.ps1` finds it automatically
   (also checks `gcc` on PATH and MSYS2).
3. Plug in the laptop, set Windows power mode to **Best performance**, close browsers/games/sync clients,
   and don't use the PC while it runs.

Disk use is small: the exe is under 1 MB and all data and plots together are under 5 MB.

## Commands (PowerShell, in the repo folder)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build.ps1          # compile + self-test (writes data\env\selftest.txt)
powershell -ExecutionPolicy Bypass -File scripts\capture_env.ps1    # hardware/OS/power description
# write HYPOTHESES.md and git commit it now, before measuring
python scripts\run_experiments.py --profile quick                   # all stages, about 8-10 min
python -X utf8 scripts\analyze_plots.py                              # data\processed + plots
```

Single stages can be run with `--stages ws,affinity,smt,smtpair,pitfall` (any subset). `--profile standard` (5 reps,
2 s runs, about 25 min) also exists. `--profile smoke` is a 1-minute pipeline test, so don't report its numbers.
(`-X utf8` avoids a Windows text-encoding crash when writing `tables.md`.)

## How CPUs are chosen

`a1bench topo` reads the logical-processor-to-core map from Windows (`GetLogicalProcessorInformationEx`).
The **victim** is the first logical CPU of the last physical core (CPU 0 handles more interrupts), the
**sibling** is the other logical CPU of the same core, and **other core** is the first logical CPU of a different
core. The choice is printed at start and saved in `data/raw/run_config.json`. If the machine has no SMT, sibling
configurations are skipped.

## Repository layout

| Path | Content |
|---|---|
| `src/a1bench.c` | benchmark: `topo`, `chase` (victim + antagonist + background load), `pair` (2-thread throughput), `check` (self-test) |
| `scripts/build.ps1` | finds MinGW gcc, compiles, runs the self-test |
| `scripts/run_experiments.py` | experiment matrix, shuffled order, raw CSV output |
| `scripts/analyze_plots.py` | summaries, `data/processed/tables.md`, figures |
| `scripts/capture_env.ps1` | hardware/OS/power description |
| `data/env/` | environment, compiler, self-test, notes |
| `data/raw/`, `data/processed/`, `plots/` | measurements, summaries, figures |
| `HYPOTHESES.md` | my pre-experiment predictions |
| `REPORT.md` | the report, including the AI-use note |
| `docs/STUDENT_CHECKLIST.md` | what to validate by hand |
| `docs/PLAIN_SUMMARY.md` | plain-language explanation of the results |

## Method summary (details in REPORT.md)

- Victim = dependent pointer chase over a random single-cycle permutation of 64-byte lines (Sattolo), so the
  prefetcher can't hide latency and loads can't overlap. Latency is sampled in ~2 ms chunks to get median and p99.
- All buffers are fully written before timing (no page faults or zero-page reads in the timed region).
- Antagonists start first and must report "running", and every run has a 100 ms warm-up before measuring.
- Each configuration is repeated (3 or 5 times) in shuffled order. Reported values are the median over repetitions,
  with min-max error bars.
- Where each thread actually ran is sampled during the run (`GetCurrentProcessorNumber`), so placement is verified
  rather than assumed.
