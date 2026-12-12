# Pre-experiment hypotheses

> **Write your predictions and `git commit` this file BEFORE running any experiment**, so the commit timestamp
> shows the predictions came first. For each one, say what trend you expect **and why** (which hardware or OS
> mechanism causes it). It is fine if a prediction turns out wrong: the report compares each one with the result.

Machine: `<<laptop model, CPU, cores / logical processors, L1d / L2 / L3 from data/env/environment.txt>>`

---

## H1. Working-set sweep (stage `ws`, Fig. 1)
*Experiment:* one thread, pinned to the victim CPU, follows a random pointer chain through a buffer of 4 KiB to
256 MiB. Every load depends on the previous one, so the time per load is the latency of wherever the data lives.

*What I expect the curve to look like, where it should step up, and why:*

- 

## H2. CPU affinity (stage `affinity`, Fig. 2)
*Experiment:* the same victim (data in L2, or in DRAM) runs either pinned to one logical CPU or unpinned (Windows
chooses). This is done with 0 background threads, with (logical CPUs - 1) busy unpinned background threads, and
with 2 x (logical CPUs) busy unpinned background threads (more threads than CPUs). Metrics: median and p99
latency of 2 ms samples, and how many times the victim changed CPU.

*Pinned vs unpinned when the machine is idle (median and p99), and why:*

- 

*Pinned vs unpinned when the machine is overloaded, and why:*

- 

## H3. SMT x cache interaction (stage `smt`, Figs. 3-4)
*Experiment:* the victim chase (data in L1, L2, L3 or DRAM) runs on the victim CPU while one antagonist thread runs
either on the victim's **SMT sibling** (same physical core) or on a **different core**. Antagonists: integer ALU
only (no memory), streaming over an L2-sized buffer, streaming over most of the L3, streaming over 256 MiB (DRAM
bandwidth). Metric: victim slowdown = latency with antagonist / latency alone.

*Which combinations should slow the victim most, which should do nothing, and why
(think about what an SMT sibling shares with the victim that another core does not):*

- 

## H4. Two-thread throughput (stage `smtpair`, Fig. 5)
*Experiment:* two identical threads on SMT siblings vs on two separate cores, compared with one thread. Workloads:
integer ALU, pointer chase in L2, pointer chase in DRAM, memory stream.

*For each workload, how much extra throughput the second thread gives on siblings vs separate cores, and why:*

- 

## H5. Flawed benchmark (stage `pitfall`, Fig. 6)
*Experiment:* the "obvious" SMT-interference test: start the victim and the antagonist without pinning either one
and compare with the victim alone. Compared against the pinned sibling / pinned other-core results.

*What the unpinned test will report compared with the pinned ones, and why:*

- 
