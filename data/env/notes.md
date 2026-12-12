# Environment notes

- Laptop plugged in during all runs: <<yes/no>>
- Windows power mode (Settings > System > Power): <<Best performance / Balanced>>
- Apps closed during runs: <<...>>
- Anything unusual (fans, updates running, PC used during run): <<...>>

## Commands run, in order
1. powershell -ExecutionPolicy Bypass -File scripts\build.ps1
2. powershell -ExecutionPolicy Bypass -File scripts\capture_env.ps1
3. git commit HYPOTHESES.md
4. python scripts\run_experiments.py --profile quick
5. python -X utf8 scripts\analyze_plots.py
