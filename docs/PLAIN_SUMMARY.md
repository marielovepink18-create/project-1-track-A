# Plain-language summary of the A1 results

**Terms.** A *core* is one real processor. *SMT* (hyperthreading) lets one core run two threads at once; those two
"logical CPUs" are *siblings* and share almost everything in the core: L1 and L2 cache and the load/store machinery.
Your laptop has 2 cores x 2 = 4 logical CPUs. The *L3* cache (4 MiB) is shared by both cores. *Pinning* (affinity) means
telling Windows "run this thread only on CPU 2". The *victim* is the thread being measured; the *antagonist* is a thread
that gets in its way.

**H1, cache sizes (you were right).** Reading data gets slower in clear steps exactly at your cache sizes: 1.2 ns
(L1), 3.7 ns (L2), about 10 ns (L3), 100-136 ns (RAM). RAM is about 100x slower than L1.

**H2, pinning (half right).** Pinning did not change typical speed at all. Surprise: on a mostly idle laptop the pinned
thread had *worse* worst-case delays (3-4x), because it can't escape whatever else Windows runs on that CPU (Chrome,
interrupts), while an unpinned thread just moves. When the laptop was totally overloaded, pinning helped a little, as
you predicted.

**H3, SMT x cache (half right).** If the victim's data is in L1/L2 (private to a core), only a sibling hurts it, and only
a bit (up to 11 %), as you predicted. But if the victim's data is in L3 (shared by both cores), an antagonist on the
*other* core made it 8-12x slower, because together they overflow the shared L3. The same antagonist on the sibling did
nothing, because sharing a core slowed the *antagonist* itself 5-50x, so it never moved enough data to push the victim
out. Main lesson: which placement hurts depends on which cache level the data lives in.

**H4, two threads (right).** Two separate cores give about 2x. Siblings give 1.5x for math and 1.6x for memory-waiting
work, because a sibling can use the time the other thread spends waiting. Exception: a memory stream is limited by RAM
speed, which every core shares, so it gets almost nothing from either (1.12x / 1.13x).

**H5, flawed test (right result, reason half right).** Without pinning, the two threads shared a core only 32-48 % of the
time (about random chance), so the test measured a blend and reported less slowdown (1.02x instead of 1.07x). Windows
did not reliably keep them apart, it just didn't keep them together either.
