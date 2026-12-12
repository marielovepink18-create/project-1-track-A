# OS and CPU Feature Exploration: Report

**Course:** ECSE 4320/6320 Advanced Computer Systems, Project A1  **Author:** `Marie Morales`  **Date:** `<<date>>`

> DRAFT: sections marked `<<...>>` are filled in after the measurements. Numbers come from `data/processed/tables.md`.

## 0. AI-use note

**Tools:** Claude (Anthropic), in a chat/coding session.

**What it generated:** the benchmark program `src/a1bench.c`, the build, run, analysis and environment scripts, the
repository layout, the skeleton of this report, and this draft.

**What I did myself:**
- I wrote my own predictions in `HYPOTHESES.md` and committed them before running any experiment.
- I built the benchmark on my laptop with CLion's MinGW and checked the self-test output (`data/env/selftest.txt`).
- I ran every experiment on my own laptop and checked the plots.
- `<<hand validations you did, from docs/STUDENT_CHECKLIST.md, e.g. Task Manager check of pinning, L1 latency in cycles>>`
- `<<anything that broke and how you fixed it>>`
- I read each results section, checked the numbers against `data/processed/tables.md`, and corrected the wording where
  it did not match what I understood or what the data showed.

**Checked independently of the AI:** the pointer chain is verified to be one cycle through every line before each
run, pinning is verified by sampling the CPU each thread actually runs on, and the flawed benchmark in Section 6 was
caught by that placement check, not by trusting the code.

## 1. Methodology

| Item | Value |
|---|---|
| Machine | `<<model>>`, `<<CPU>>`, `<<cores>>` cores / `<<threads>>` logical processors (SMT `<<on>>`) |
| Caches | L1d `<<>>` per core, L2 `<<>>` per core, L3 `<<>>` shared (from `GetLogicalProcessorInformationEx`) |
| Memory | `<<RAM size, speed>>` |
| OS | `<<Windows 11 edition, build>>`, VBS/Core isolation `<<on/off>>` |
| Power | `<<plugged in>>`, power mode `<<Best performance/Balanced>>`; no frequency pinning is possible on Windows Home, so boost stays enabled |
| Compiler / flags | `<<MinGW gcc version>>`, `-O2 -march=native -static` |
| Pinning | `SetThreadAffinityMask` to one logical CPU per thread; placement checked by sampling `GetCurrentProcessorNumber` |
| CPU roles | victim = CPU `<<>>`, its SMT sibling = CPU `<<>>`, other core = CPU `<<>>` |
| Repetitions | `quick` profile: 3 repetitions x 1 s per configuration, configurations shuffled within each repetition |
| Statistic | per run: median and p99 of ~2 ms latency samples; reported: median over repetitions, error bars = min-max |
| Hardware counters | not available: Windows has no `perf`, and AMD uProf / Intel VTune were not installed (low disk). OS statistics used instead: CPU migrations and co-location sampled in-process, antagonist throughput |

**Sanity checks.** Before each run the benchmark verifies that the pointer chain is a single cycle that visits every
cache line exactly once. `a1bench check` verifies that a pinned thread never leaves its CPU and that the topology and
cache sizes are read correctly. All buffers are written before timing, so no page faults or reads of the shared zero
page land in a timed region. Antagonists signal "running" and get a 100 ms warm-up before measurement starts.

## 2. Hypotheses and outcome

Predictions are in `HYPOTHESES.md` (committed before the first measurement).

| H | Prediction (short) | Outcome |
|---|---|---|
| H1 | `<<>>` | `<<>>` |
| H2 | `<<>>` | `<<>>` |
| H3 | `<<>>` | `<<>>` |
| H4 | `<<>>` | `<<>>` |
| H5 | `<<>>` | `<<>>` |

## 3. Mechanism 1: CPU affinity

**Question.** Does pinning a latency-sensitive thread to one logical CPU make it faster or more predictable than
letting the Windows scheduler place it, and does the answer change when the machine is overloaded?

**Hypothesis.** See H2.

**Microbenchmark.** The victim pointer chase (data in L2, or in DRAM) runs either pinned (`--cpu V`) or unpinned
(`--cpu -1`), with 0, N-1 or 2N unpinned busy ALU threads (N = logical CPUs). Latency is sampled in 2 ms chunks.

**Controlled variables.** Same binary, working set, chain permutation (fixed seed), power mode, run length; only the
victim's affinity and the background thread count change.

**Metrics.** Median and p99 chunk latency, number of CPU changes of the victim, distinct CPUs used.

**Expected failure mode.** Pinning removes the scheduler's freedom: with more runnable threads than CPUs a pinned
thread cannot move away from a busy CPU, so it has to wait out other threads' time slices. Its tail latency can then be
worse than an unpinned thread's.

**Results (Fig. 2, Table 2).** `<<>>`

**Analysis.** `<<tie to: migration cost = cold L1/L2 on the new core, time-slice length, Windows ideal-processor
heuristic, run-queue imbalance>>`

## 4. Mechanism 2: SMT and the cache hierarchy

**Question.** What is the latency of each cache level on this CPU, and how much throughput does a second hardware
thread on the same core add for different kinds of work?

**Hypotheses.** See H1 and H4.

**Microbenchmarks.** (a) Working-set sweep, 4 KiB to 256 MiB, victim alone and pinned (Fig. 1). (b) Two identical
threads on SMT siblings vs on two cores vs one thread, for integer ALU, an L2-resident chase, a DRAM chase and a
memory stream (Fig. 5).

**Controlled variables.** Pinned CPUs, fixed seed, the same 1 s window, warm-up before timing.

**Metrics.** ns per dependent load; total operations per second relative to one thread.

**Expected failure mode.** SMT only helps when one thread leaves execution resources idle. If the work is already
limited by a resource both threads share (ALU ports, or DRAM bandwidth for a stream), a second thread adds little.

**Results (Figs. 1 and 5, Tables 1 and 4).** `<<>>`

**Analysis.** `<<cycles per level = ns x clock; latency-bound vs throughput-bound; memory-level parallelism; shared
ports and L1/L2 on a Zen core>>`

## 5. Interaction: SMT placement x cache level

**Question.** Does placing an antagonist on the victim's SMT sibling (same physical core) hurt more than placing it on
another core, and how does the answer depend on which cache level the victim's data lives in?

**Hypothesis.** See H3.

**Design.** Victim chase at four working sets (L1, L2, L3, DRAM, chosen from the detected cache sizes). The antagonist
is either compute-only ALU, a stream over an L2-sized buffer, a stream over 3/4 of the L3, or a stream over 256 MiB.
It runs on the sibling or on another core. Slowdown = victim median latency with antagonist / alone.

**Results (Figs. 3 and 4, Table 3).** `<<>>`

**Analysis.** `<<which resource is shared at each placement: sibling shares L1d, L2, TLBs, load/store units and
issue ports; another core shares only L3 and the memory controller. So affinity decides which shared resources are in
play, and the victim's working set decides which of them it depends on>>`

## 6. AI-resilience checkpoint: a plausible but flawed benchmark

**The flawed design.** The first version of an "SMT interference" test (the version an AI assistant typically
writes) starts the victim and the antagonist as two ordinary threads and compares against the victim alone, with no
affinity at all. It compiles, runs and gives stable numbers.

**Why it is wrong.** Without pinning, the scheduler places the two threads on *different physical cores* whenever an
idle core is available, so the "co-run" rarely shares a core. The test then reports "SMT causes little interference"
when it really measured cross-core effects plus migrations. The benchmark records, during the run, how often victim
and antagonist were on the same core (`frac_same_core`), which exposes this.

**Correction.** Pin both threads explicitly (sibling vs other core), verify placement by sampling, and report the
co-location fraction next to every result.

**Results (Fig. 6, Table 5).** `<<>>`

Two smaller pitfalls avoided in the final design: (1) reading a buffer that was allocated but never written measures
Windows' shared zero page, not the working set, so all buffers are written first. (2) Independent random loads
(`sum += a[rand() % n]`) measure throughput with many misses in flight plus the cost of `rand()`, not latency, so the
victim is a dependent chase.

## 7. Negative / failure cases

`<<from the data: e.g. pinning hurts under oversubscription; SMT adds ~nothing for the memory stream; ALU antagonist
does not hurt a DRAM-bound victim; cross-core antagonist does not touch an L1-resident victim>>`

## 8. Limitations

- One laptop, one OS. Windows background activity (indexing, Defender, updates) adds noise, which the repetitions and
  shuffled order reduce but do not remove.
- Boost clocks were not fixed (not possible on this machine), so absolute ns values depend on temperature.
- No hardware performance counters, so cache/TLB misses are inferred from latency steps and placement, not counted.
- `<<anything else>>`

## 9. Reproduce

See `README.md`. Raw rows are in `data/raw/`, the configuration of every run is in `data/raw/run_config.json`.
