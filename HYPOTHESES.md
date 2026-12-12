# Pre-experiment hypotheses

> **Write your predictions and `git commit` this file BEFORE running any experiment**, so the commit timestamp
> shows the predictions came first. For each one, say what trend you expect **and why** (which hardware or OS
> mechanism causes it). It is fine if a prediction turns out wrong: the report compares each one with the result.

Machine: `<<laptop model, CPU, cores / logical processors, L1d / L2 / L3 from data/env/environment.txt>>`

---

## H1. Working-set sweep (stage `ws`, Fig. 1)
I expect latency to increase as the buffer gets larger because the data eventually exceeds L1 and L2 cache capacity, 
forcing the CPU to access slower cache levels and eventually RAM.
- 

## H2. CPU affinity (stage `affinity`, Fig. 2)
When idle, I expect pinned and unpinned runs to have similar median latency, but pinned runs may be slightly more consistent. 
When overloaded, I expect pinned runs to have more consistent latency because the thread cannot move between cores and lose its warm cache.

- 

*Pinned vs unpinned when the machine is overloaded, and why:*

- 

## H3. SMT x cache interaction (stage `smt`, Figs. 3-4)
I expect the greatest slowdown when the victim and antagonist share an SMT core, 
especially when both compete for L1/L2 cache or execution units. 
A thread on a separate core should cause less interference, although workloads that use L3 or RAM 
can still compete for shared resources.

- 

## H4. Two-thread throughput (stage `smtpair`, Fig. 5)
I expect two threads on separate cores to provide the greatest throughput for all workloads because each core has its 
own execution units. SMT siblings should provide a smaller improvement for workloads that require heavy computation, 
but may help more when threads spend time waiting on memory.

- 

## H5. Flawed benchmark (stage `pitfall`, Fig. 6)
I expect the unpinned test to show less slowdown than the pinned sibling test because Windows will likely place the 
two threads on separate cores. This means the test may not accurately measure SMT interference since the threads are 
not guaranteed to share a physical core.
- 
