# OS and CPU Feature Exploration: Report

**Course:** ECSE 4320/6320 Advanced Computer Systems, Project A1  **Author:** `Marie Morales`  **Date:** 12/11/2026

**Mechanisms studied:** (1) CPU affinity / thread placement by the Windows scheduler, (2) SMT (simultaneous
multithreading) and the cache hierarchy. **Interaction:** SMT placement x the cache level the victim's data lives in.

## 0. AI-use note

**Tools:** Claude (Anthropic), in a chat/coding session.

**What it generated:** the benchmark program `src/a1bench.c`, the build, run, analysis and environment scripts, the
repository layout, the skeleton of this report, and this draft of the results and analysis text.

**What I did myself:**
- I wrote my own predictions in `HYPOTHESES.md` before running any experiment (file saved 19:43, run started 19:45 on 12/11).
- I built the benchmark on my laptop with CLion's bundled MinGW (gcc 15.2.0) and checked the self-test: all 16 checks
  passed (`data/env/selftest.txt`).
- I captured the environment, ran the full `quick` profile on my own laptop, and generated the plots.
- I checked the pinning myself. While running a1bench.exe pair --kind alu --cpus 2 --ms 10000, I watched the per-CPU 
- graphs in Windows Resource Monitor. CPU 2 went to about 100% for the 10 seconds while CPUs 0, 1 and 3 stayed at their 
- normal background level. I repeated it and got the same result.
- I read each results section, checked the numbers against `data/processed/tables.md`, and corrected the wording where
  it did not match what I understood or what the data showed.

**Checked independently of the AI's code:** the pointer chain is verified to be one cycle through every line before every
run, and pinning is verified by sampling the CPU each thread actually ran on. The flawed benchmark in Section 6 was
exposed by that placement measurement, not by trusting the code.

## 1. Methodology

| Item | Value |
|---|---|
| Machine | HP Laptop 17z-cp000, AMD Athlon Gold 3150U (Zen, 2 cores / 4 logical processors, SMT on), base 2.4 GHz, boost up to 3.3 GHz |
| Caches (from `GetLogicalProcessorInformationEx`) | L1d 32 KiB per core, L2 512 KiB per core, L3 4 MiB shared by both cores |
| Memory | about 10 GB (4 GB Hynix + 8 GB ADATA DDR4), running at 2400 MT/s |
| OS | Windows 11 Home 23H2, build 22631. VBS / Core isolation running, so Windows runs on top of the Hyper-V hypervisor |
| Power | on AC power (61 % charge), "HP Recommended" power plan, max processor state 100 %. Boost cannot be disabled on this machine, so clocks are not fixed |
| Background | Chrome and the Claude app were open while the experiments ran (see `data/env/environment.txt`) |
| Compiler / flags | MinGW gcc 15.2.0 (CLion 2026.2.3), `-O2 -march=native -Wall -Wextra -static` |
| Pinning | `SetThreadAffinityMask` to one logical CPU per thread; placement verified by sampling `GetCurrentProcessorNumber` |
| CPU roles | Windows numbers CPUs 0,1 = core 0 and 2,3 = core 1. Victim = CPU 2, SMT sibling = CPU 3, other core = CPU 0 |
| Victim working sets | L1: 16 KiB, L2: 256 KiB, L3: 2 MiB, DRAM: 64 MiB (half of each cache level, so the data fits with room to spare) |
| Repetitions | `quick` profile: 3 repetitions x 1 s per configuration, order shuffled within each repetition, 19:45-19:51 |
| Statistic | each run: median and p99 of ~2 ms latency samples. Reported: median over the 3 repetitions, error bars = min-max |
| Hardware counters | not available. Windows has no `perf`, and AMD uProf was not installed (about 9 GB free disk). Used instead: CPU migrations and co-location sampled in-process, and antagonist throughput |

**Sanity checks.** Before each run the benchmark verifies the pointer chain is a single cycle visiting every 64-byte line
exactly once. `a1bench check` verified that a pinned thread never leaves its CPU (all 4 CPUs) and that the topology
and cache sizes match the CPU's specification. All buffers are written before timing, so no page faults or zero-page reads
fall in a timed region. Antagonists signal "running" and get a 100 ms warm-up first. `errors.log` is empty, so no
configuration failed.

## 2. Hypotheses and outcome

Predictions are in `HYPOTHESES.md`.

| H | Prediction (short) | Outcome |
|---|---|---|
| H1 | Latency rises as the buffer outgrows L1, L2, then goes to RAM | **Matched.** Clear steps at 32 KiB, 512 KiB and 4 MiB: 1.22 → 3.7 → ~10 → 100-136 ns |
| H2 | Idle: same median, pinned slightly more consistent. Overloaded: pinned more consistent | **Partly.** Medians identical (within 1-2 %). Idle: pinned was *less* consistent (p99 24 vs 8 ns in L2). Heavily overloaded (8 threads): pinned p99 was lower, as predicted |
| H3 | Biggest slowdown on the SMT sibling, especially for L1/L2; other core less, though L3/RAM can still compete | **Partly.** For L1/L2 victims the sibling was worse (up to 1.11x vs 1.0x). But the largest slowdowns were from the *other core* when the victim lives in L3 (7.7x and 12.2x), where the sibling caused none |
| H4 | Separate cores best for all; SMT helps less for compute, more for memory waiting | **Matched**, except memory streaming, where separate cores also gave nothing (1.13x vs 1.12x). SMT: ALU 1.48x, chase 1.60-1.64x |
| H5 | Unpinned test shows less slowdown than pinned sibling, because Windows puts threads on separate cores | **Result matched, reason only partly.** Less slowdown (1.02x vs 1.07x), but Windows did not keep them apart: they shared a core 32-48 % of the time, about what random placement gives (1/3) |

## 3. Mechanism 1: CPU affinity

**Question.** Does pinning a latency-sensitive thread to one logical CPU make it faster or more predictable than
letting Windows place it, and does the answer change when the machine is overloaded?

**Microbenchmark.** The victim pointer chase (data in L2, or in DRAM) runs either pinned to CPU 2 or unpinned, with 0, 3
(N-1) or 8 (2N) unpinned busy ALU threads (N = 4 logical CPUs). Latency is sampled in ~2 ms chunks.

**Controlled variables.** Same binary, working set and chain (fixed seed), power plan and run length. Only the victim's
affinity and the number of background threads change.

**Metrics.** Median and p99 chunk latency, number of CPU changes, distinct CPUs used.

**Expected failure mode (written before running).** With more runnable threads than CPUs, a pinned thread cannot move
away from a busy CPU and has to wait out other threads' time slices, so its tail latency could be worse than unpinned.

**Results (Fig. 2, Table 2).**

| Victim | Background threads | median pinned / unpinned (ns) | p99 pinned / unpinned (ns) | CPU changes (unpinned) |
|---|---|---|---|---|
| L2 | 0 | 3.73 / 3.78 | **23.9 / 7.9** | 167 |
| L2 | 3 | 3.69 / 3.68 | 33.3 / 10.1 | 90 |
| L2 | 8 | 3.67 / 3.68 | **83.2 / 109.3** | 39 |
| DRAM | 0 | 126.2 / 126.4 | **1471 / 335** | 118 |
| DRAM | 3 | 125.0 / 124.3 | 1515 / 319 | 92 |
| DRAM | 8 | 125.3 / 124.0 | **2256 / 4336** | 40 |

**Analysis.**
- *Median latency does not depend on affinity at all* (differences ≤ 1.5 %). The unpinned victim moved between CPUs 90-167
  times per second, across all 4 logical CPUs. Each move costs a cold L1/L2 on the new core, but refilling 256 KiB from L3
  takes only microseconds, which is lost inside a 2 ms sample. So Windows' migrations are cheap for this working set.
- *Idle or moderately loaded, pinning made the tail 3-4x worse.* The p99 rose from 8 to 24 ns (L2) and from 335 to 1471
  ns (DRAM). A pinned thread cannot get away from whatever else Windows runs on CPU 2: interrupts/DPCs, Chrome and Claude
  threads, and with VBS on, hypervisor activity. An unpinned thread is moved off a CPU the moment something else wants it.
  The pinned result was worse in all 3 repetitions (p99 10, 24 and 102 ns vs 6-8 ns unpinned), although the size of the gap varied.
- *Heavily overloaded (8 busy threads on 4 CPUs), pinning helped the tail* (83 vs 109 ns, 2256 vs 4336 ns), as I
  predicted. Every CPU is now busy, so moving no longer finds an idle CPU. It only adds cold caches and time spent waiting
  in another CPU's queue. The unpinned victim migrated less (40 times) but each move landed it behind other threads.
- So the "expected failure mode" I wrote down did **not** happen at 2x oversubscription. Pinning hurt in the *opposite*
  regime: a mostly idle machine with background activity, which is the normal state of a laptop.

## 4. Mechanism 2: SMT and the cache hierarchy

**Question.** What is the latency of each cache level on this CPU, and how much throughput does a second hardware thread on
the same core add for different kinds of work?

**Microbenchmarks.** (a) Working-set sweep, 4 KiB to 256 MiB, victim alone and pinned (Fig. 1). (b) Two identical threads
on SMT siblings (CPUs 2+3) vs on two cores (CPUs 2+0) vs one thread, for integer ALU math, an L2-resident chase, a DRAM
chase and a memory stream over 256 MiB (Fig. 5).

**Controlled variables.** Pinned CPUs, fixed seed, 1 s measurement window after a 100 ms warm-up.

**Metrics.** ns per dependent load; total operations per second relative to one thread.

**Expected failure mode.** SMT only helps if one thread leaves part of the core idle. If both threads are limited by the
same shared resource (execution ports for ALU work, DRAM bandwidth for a stream), the second thread adds little.

**Results (Fig. 1, Table 1).** Plateaus: **1.22 ns** up to 32 KiB, **3.7 ns** from 64-256 KiB, **9-10 ns** at 1-2 MiB,
then **100-136 ns** from 8 MiB up. At the measured boost clock this is about 4 cycles (L1), 12 cycles (L2) and 34 cycles (L3),
which matches published Zen latencies. (Assumption: the core ran at its 3.3 GHz boost. 1.22 ns x 3.3 GHz = 4.0
cycles, the documented Zen L1 latency. At 2.4 GHz it would be 2.9 cycles, which is impossible.) The 4 MiB point has a wide
error bar (30-69 ns) because the buffer exactly fills the L3, which is shared with the other core and with Windows. DRAM
latency keeps climbing from 101 to 136 ns between 8 and 256 MiB. That fits TLB misses: Zen's L2 TLB covers about 6 MiB
with 4 KiB pages, so larger buffers add a page-table walk to most loads. This is inferred, not counted.

**Results (Fig. 5, Table 4).**

| Workload | 2 threads, SMT siblings | 2 threads, separate cores |
|---|---|---|
| integer ALU | 1.48x | 2.16x |
| pointer chase, L2 | 1.60x | 1.97x |
| pointer chase, DRAM | 1.64x | 2.04x |
| memory stream | **1.12x** | **1.13x** |

**Analysis.** The ALU loop keeps 4 independent multiply chains busy, so it already uses much of the core's multiplier
and ALU capacity, and a sibling adds only 48 %. A pointer chase leaves the core idle while each load is in flight, and the
sibling fills those idle cycles, so it gets 60-64 %. That is the case SMT was designed for. The memory stream is
limited by DRAM bandwidth (8.3 GB/s of array updated per second, i.e. about 16.5 GB/s of read+write traffic), which both cores share, so neither SMT nor a second core helps. This is the
negative case for "more threads = more throughput". Values slightly above 2.0x for separate cores (2.16x) are noise from
boost clocks and background load during the single-thread measurement (3 repetitions only).

## 5. Interaction: SMT placement x cache level

**Question.** Does an antagonist on the victim's SMT sibling hurt more than one on the other core, and does the answer
depend on which cache level the victim's data lives in?

**Design.** Victim chase at L1, L2, L3 and DRAM working sets. Antagonist: compute-only ALU; a stream over 512 KiB (L2-size);
a stream over 3 MiB (most of L3); or a stream over 256 MiB (DRAM). It runs either on the sibling (CPU 3) or on the other
core (CPU 0). Slowdown = victim median latency with antagonist / alone.

**Results (Figs. 3, 4 and 7; Tables 3 and 6).** Victim slowdown (sibling / other core):

| Antagonist | victim L1 | victim L2 | victim L3 | victim DRAM |
|---|---|---|---|---|
| ALU | 0.99 / 1.00 | 0.99 / 1.00 | 0.93 / 0.97 | 1.01 / 0.99 |
| stream 512 KiB | **1.07** / 0.99 | 1.00 / 1.00 | 0.94 / 0.95 | 0.99 / 0.99 |
| stream 3 MiB | **1.09** / 0.99 | 1.00 / 1.00 | 0.91 / **7.73** | 1.00 / 1.03 |
| stream 256 MiB | **1.11** / 1.01 | **1.11** / 1.01 | 0.93 / **12.15** | 0.99 / **1.50** |

**Analysis.** Which placement hurts depends completely on the victim's cache level, and the dependence flips:
- *Victim in L1/L2 (private to a core):* only the **sibling** hurts it, by 7-11 %. The sibling shares the victim's L1d,
  L2 and load/store pipelines, and the streaming antagonists evict some victim lines and compete for those
  pipelines. A thread on the other core shares none of these, so it has no effect (0.99-1.01x). The ALU antagonist uses no
  memory and does nothing at either placement.
- *Victim in L3 (shared by both cores):* the **other core** is devastating. A 3 MiB stream on core 0 makes the victim
  7.7x slower and a 256 MiB stream makes it 12x slower. The victim's 2 MiB plus the antagonist's data no longer fit in the
  4 MiB L3 together, so the victim's lines are evicted and its loads go to DRAM (87-138 ns, close to the 126 ns DRAM latency).
  The **same antagonist on the sibling caused no slowdown** (0.91-0.94x).
- *Victim in DRAM:* only the 256 MiB stream on the other core matters (1.50x). It competes for DRAM bandwidth and the memory
  controller's queues, so each of the victim's misses waits longer.

**Why does the sibling not thrash the L3?** Fig. 7 shows the antagonist's own throughput. On the sibling, the streaming
antagonists ran **5-50x slower** than on the other core (e.g. the 3 MiB stream: 0.7 vs 25.7 GB/s with an L3 victim; even
the ALU loop ran 4.5x slower next to a DRAM-bound victim). An antagonist moving that little data cannot evict a 2 MiB
working set. My explanation, which I can't confirm without counters: a streaming loop needs many memory operations in
flight at once, and SMT makes the two threads share or split the core's structures that hold them (load/store queues, L1
miss buffers, the retire queue). The latency-bound victim needs only one load at a time, so it keeps going, while the
stream is starved. The interaction is therefore: **affinity decides which resources the two threads share** (sibling:
L1/L2/pipeline, other core: L3/DRAM), **and the victim's working set decides which of those it depends on**.
(Values below 1.0, e.g. 0.91x, are run-to-run variation of the "alone" baseline at 2 MiB, which sits near the size of the
shared L3 and is sensitive to background processes.)

## 6. AI-resilience checkpoint: a plausible but flawed benchmark

**The flawed design.** The obvious "SMT interference" test, which an AI assistant typically writes first, starts the victim
and the antagonist as two ordinary threads and compares against the victim alone, with no affinity. It compiles, runs, and
gives stable-looking numbers.

**Why it is wrong.** Nothing makes the two threads share a core, so the test measures a mixture of sibling, other-core and
time-sliced placements that changes from run to run. The benchmark samples where both threads ran: in the unpinned runs
they shared a physical core only **32-48 %** of the time (Table 5), close to the 1/3 expected if Windows placed them at
random among 4 logical CPUs. So the measured slowdown is diluted: with the 512 KiB stream on an L1 victim it reports
**1.02x**, while the pinned sibling test gives **1.07x** and the pinned other-core test 0.99x. 1.02x is roughly 40 % x 7 %,
which is what dilution predicts. Worse, Section 5 shows that the two placements can have opposite effects (L3 victim: 0.9x
vs 7.7x), so an unpinned test could report anything between them depending on where Windows happened to put the threads.

**Correction.** Pin both threads explicitly (sibling vs other core), verify placement by sampling during the run, and report
the co-location fraction next to every result.

My hypothesis H5 got the direction right (less slowdown) but assumed Windows would separate the threads. The data shows
it doesn't do so reliably, which is a second reason not to trust the unpinned test.

Two other pitfalls were avoided in the final design: (1) reading a buffer that was allocated but never written measures
Windows' shared zero page, not the working set, so all buffers are written first. (2) Independent random loads
(`sum += a[rand() % n]`) measure throughput with many misses in flight plus the cost of `rand()`, not latency, so the
victim is a dependent chase.

## 7. Negative / failure cases

- **Pinning made tail latency worse on an idle laptop** (3-4x higher p99), the opposite of the usual "pin for predictability" advice.
- **SMT and a second core give nothing for bandwidth-bound work** (memory stream 1.12x / 1.13x).
- **The "sibling is worse" rule fails for L3-resident data:** there the other core caused a 7.7-12x slowdown and the sibling none.
- **A compute-only antagonist never hurt the victim** at either placement, so SMT interference needs a shared *memory* resource here.
- **The unpinned co-run test under-reports and is unstable** (Section 6).

## 8. Limitations

- One laptop, quick profile (3 repetitions x 1 s). Chrome and the Claude app were open during the run, and VBS was on,
  which adds background noise to the tail metrics.
- Boost clocks could not be fixed, so absolute ns values depend on temperature. The cycle counts in Section 4 assume 3.3 GHz.
- No hardware performance counters, so cache/TLB misses are inferred from latency steps and antagonist throughput, not
  counted. The explanation for antagonist throttling in Section 5 is therefore a hypothesis.
- The 2 ms latency sample length is calibrated per run, and samples stretch when the thread is descheduled (0.5-5 ms in
  practice), so p99 values are best compared within one condition.
- The 256 MiB antagonist reports progress once per full pass, so when it is throttled to 2-3 passes per second (Fig. 7) its throughput is only accurate to about ±1 pass.

## 9. Reproduce

See `README.md`. Raw rows are in `data/raw/`, the CPU roles and working sets of this run are in `data/raw/run_config.json`.
