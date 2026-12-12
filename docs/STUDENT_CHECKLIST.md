# Your checklist for today

The assignment says you must be able to understand, validate and explain everything you submit.
Do these yourself; they also produce the "independently tested" content for the AI-use note.

## Timeline
1. ~10 min: `scripts\build.ps1` (compile + self-test), `scripts\capture_env.ps1`, fill in `data/env/notes.md`.
2. Write `HYPOTHESES.md` and **git commit it before any measurement**.
3. ~2 min: `python scripts\run_experiments.py --profile smoke` to check that everything runs (don't report these numbers;
   delete `data\raw\*.csv` afterwards).
4. ~10 min: `python scripts\run_experiments.py --profile quick`. Don't touch the laptop while it runs.
5. `python -X utf8 scripts\analyze_plots.py`, look at every plot, and send the results back for the report.
6. Push to GitHub (scripts + raw data + processed data + plots + report).

## Validate by hand (pick at least 3, mention them in the report)
- Open Task Manager > Performance > CPU, right-click the graph > "Logical processors". Run
  `build\a1bench.exe pair --kind alu --cpus 2 --ms 10000` and check that exactly one logical CPU graph goes to 100%,
  and that it is the one you asked for.
- Check Fig. 1 against your CPU's spec sheet: do the latency steps sit at the L1d / L2 / L3 sizes in `data/env/topology.txt`?
- Convert the L1 latency to cycles (ns x GHz). Is it about 4-5 cycles? (Typical L1 load-to-use latency.)
- Re-run one point twice by hand, e.g. `build\a1bench.exe chase --size 262144 --cpu 2 --ant cache --ant-size 524288 --ant-cpu 3`,
  and compare with `data/raw/smt.csv`.
- In `data/raw/pitfall.csv`, look at `frac_same_core` for the `naive-unpinned` rows: how often were the two threads
  actually on the same physical core?

## Questions you should be able to answer
1. Why must the victim be a *dependent* pointer chase? What would independent random loads measure instead?
2. Why is every buffer written before timing starts? (Hint: what does Windows map for memory that was never written?)
3. What does an SMT sibling share with the victim that a different core does not? Which antagonist hits each shared resource?
4. Why can pinning make tail latency *worse* when there are more runnable threads than CPUs?
5. Why does a memory-streaming workload not speed up with a second thread, while a DRAM pointer chase can?
6. Use Amdahl-style reasoning: if two threads share one core's execution ports, what is the best-case speedup for ALU-bound work?
7. What is wrong with measuring "SMT interference" by just starting two unpinned threads?
