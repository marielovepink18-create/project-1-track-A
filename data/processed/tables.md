# Processed results

Run: profile `quick`, 3 repetitions x 1000 ms, started 2026-12-11 19:45:39, host `Mei-chan`.

Victim CPU 2, SMT sibling 3, other-core CPU 0. Caches: L1d 32 KiB, L2 512 KiB, L3 4 MiB.


## Table 1. Working-set sweep (victim alone)

| Size | median ns/load | min | max |
|---|---|---|---|
| 4 KiB | 1.22 | 1.22 | 1.25 |
| 8 KiB | 1.22 | 1.22 | 1.22 |
| 16 KiB | 1.22 | 1.21 | 1.22 |
| 32 KiB | 1.22 | 1.22 | 1.22 |
| 64 KiB | 3.71 | 3.69 | 3.74 |
| 128 KiB | 3.68 | 3.67 | 3.69 |
| 256 KiB | 3.69 | 3.67 | 3.75 |
| 512 KiB | 3.92 | 3.81 | 4.15 |
| 1 MiB | 9.18 | 9.11 | 9.21 |
| 2 MiB | 10.42 | 10.37 | 10.75 |
| 4 MiB | 63.23 | 29.50 | 69.45 |
| 8 MiB | 101.54 | 92.47 | 106.90 |
| 16 MiB | 106.80 | 105.35 | 114.99 |
| 32 MiB | 113.64 | 113.42 | 114.32 |
| 64 MiB | 124.38 | 124.35 | 128.84 |
| 128 MiB | 129.80 | 128.91 | 132.08 |
| 256 MiB | 136.08 | 136.00 | 174.57 |

## Table 2. Affinity (median over reps)

| Level | Placement | Background | median ns | p99 ns | CPU changes | distinct CPUs |
|---|---|---|---|---|---|---|
| DRAM | pinned | 0 | 126.19 | 1470.91 | 0 | 1 |
| DRAM | pinned | 3 | 124.96 | 1514.62 | 0 | 1 |
| DRAM | pinned | 8 | 125.33 | 2256.13 | 0 | 1 |
| DRAM | unpinned | 0 | 126.37 | 335.19 | 118 | 4 |
| DRAM | unpinned | 3 | 124.28 | 319.35 | 92 | 4 |
| DRAM | unpinned | 8 | 124.04 | 4335.73 | 40 | 4 |
| L2 | pinned | 0 | 3.73 | 23.87 | 0 | 1 |
| L2 | pinned | 3 | 3.69 | 33.30 | 0 | 1 |
| L2 | pinned | 8 | 3.67 | 83.17 | 0 | 1 |
| L2 | unpinned | 0 | 3.78 | 7.89 | 167 | 4 |
| L2 | unpinned | 3 | 3.68 | 10.09 | 90 | 4 |
| L2 | unpinned | 8 | 3.68 | 109.32 | 39 | 4 |

## Table 3. SMT x cache interaction: victim slowdown (median over reps)

| Victim | Antagonist | Placement | median ns | alone ns | slowdown | p99 ns |
|---|---|---|---|---|---|---|
| DRAM | alu | other | 125.38 | 126.34 | 0.99x | 231.19 |
| DRAM | alu | sibling | 128.15 | 126.34 | 1.01x | 1503.87 |
| DRAM | cache | other | 125.44 | 126.34 | 0.99x | 274.56 |
| DRAM | cache | sibling | 124.57 | 126.34 | 0.99x | 433.21 |
| DRAM | llc | other | 130.19 | 126.34 | 1.03x | 454.80 |
| DRAM | llc | sibling | 126.21 | 126.34 | 1.00x | 264.11 |
| DRAM | mem | other | 189.81 | 126.34 | 1.50x | 810.36 |
| DRAM | mem | sibling | 125.53 | 126.34 | 0.99x | 1539.63 |
| L1 | alu | other | 1.23 | 1.23 | 1.00x | 1.70 |
| L1 | alu | sibling | 1.22 | 1.23 | 0.99x | 2.11 |
| L1 | cache | other | 1.22 | 1.23 | 0.99x | 2.64 |
| L1 | cache | sibling | 1.32 | 1.23 | 1.07x | 2.68 |
| L1 | llc | other | 1.23 | 1.23 | 0.99x | 4.46 |
| L1 | llc | sibling | 1.34 | 1.23 | 1.09x | 3.65 |
| L1 | mem | other | 1.24 | 1.23 | 1.01x | 1.77 |
| L1 | mem | sibling | 1.38 | 1.23 | 1.11x | 2.77 |
| L2 | alu | other | 3.72 | 3.73 | 1.00x | 6.09 |
| L2 | alu | sibling | 3.67 | 3.73 | 0.99x | 11.83 |
| L2 | cache | other | 3.72 | 3.73 | 1.00x | 14.29 |
| L2 | cache | sibling | 3.73 | 3.73 | 1.00x | 18.89 |
| L2 | llc | other | 3.74 | 3.73 | 1.00x | 10.52 |
| L2 | llc | sibling | 3.74 | 3.73 | 1.00x | 12.86 |
| L2 | mem | other | 3.78 | 3.73 | 1.01x | 7.45 |
| L2 | mem | sibling | 4.13 | 3.73 | 1.11x | 19.99 |
| L3 | alu | other | 10.98 | 11.32 | 0.97x | 84.20 |
| L3 | alu | sibling | 10.47 | 11.32 | 0.93x | 56.57 |
| L3 | cache | other | 10.72 | 11.32 | 0.95x | 87.95 |
| L3 | cache | sibling | 10.61 | 11.32 | 0.94x | 87.10 |
| L3 | llc | other | 87.44 | 11.32 | 7.73x | 192.96 |
| L3 | llc | sibling | 10.35 | 11.32 | 0.91x | 114.22 |
| L3 | mem | other | 137.54 | 11.32 | 12.15x | 301.26 |
| L3 | mem | sibling | 10.47 | 11.32 | 0.93x | 108.60 |

## Table 6. Antagonist throughput, sibling / other core

| Victim | Antagonist | ratio |
|---|---|---|
| L1 | alu | 0.881 |
| L1 | cache | 0.185 |
| L1 | llc | 0.212 |
| L1 | mem | 0.667 |
| L2 | alu | 0.851 |
| L2 | cache | 0.092 |
| L2 | llc | 0.075 |
| L2 | mem | 0.332 |
| L3 | alu | 1.039 |
| L3 | cache | 0.049 |
| L3 | llc | 0.028 |
| L3 | mem | 0.143 |
| DRAM | alu | 0.224 |
| DRAM | cache | 0.035 |
| DRAM | llc | 0.022 |
| DRAM | mem | 0.091 |

## Table 4. Two-thread throughput scaling (vs one thread)

| Workload | Placement | scaling |
|---|---|---|
| alu | single | 1.00x |
| alu | siblings | 1.48x |
| alu | cores | 2.16x |
| chase-L2 | single | 1.00x |
| chase-L2 | siblings | 1.60x |
| chase-L2 | cores | 1.97x |
| chase-DRAM | single | 1.00x |
| chase-DRAM | siblings | 1.64x |
| chase-DRAM | cores | 2.04x |
| mem | single | 1.00x |
| mem | siblings | 1.12x |
| mem | cores | 1.13x |

## Table 5. Pitfall: flawed vs corrected design

| Victim | Antagonist | Design | median ns | slowdown | % samples on same core |
|---|---|---|---|---|---|
| L1 | alu | naive-unpinned | 1.23 | 0.98x | 44% |
| L1 | alu | pinned-sibling | 1.23 | 1.00x | 100% |
| L1 | alu | pinned-other | 1.23 | 1.00x | 0% |
| L1 | cache | naive-unpinned | 1.28 | 1.02x | 41% |
| L1 | cache | pinned-sibling | 1.32 | 1.07x | 100% |
| L1 | cache | pinned-other | 1.22 | 0.99x | 0% |
| L2 | alu | naive-unpinned | 3.68 | 1.00x | 48% |
| L2 | alu | pinned-sibling | 3.65 | 0.99x | 100% |
| L2 | alu | pinned-other | 3.70 | 1.01x | 0% |
| L2 | cache | naive-unpinned | 3.71 | 1.00x | 32% |
| L2 | cache | pinned-sibling | 3.73 | 1.01x | 100% |
| L2 | cache | pinned-other | 3.70 | 1.01x | 0% |
