# Build build\a1bench.exe with MinGW gcc (CLion's bundled copy is found automatically) and run the self-test.
#   powershell -ExecutionPolicy Bypass -File scripts\build.ps1
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
$gcc = (Get-Command gcc -ErrorAction SilentlyContinue).Source
if (-not $gcc) {
    $candidates = @(
        "C:\Program Files\JetBrains\CLion*\bin\mingw\bin\gcc.exe",
        "$env:LOCALAPPDATA\Programs\CLion*\bin\mingw\bin\gcc.exe",
        "$env:LOCALAPPDATA\JetBrains\Toolbox\apps\CLion\*\*\bin\mingw\bin\gcc.exe",
        "$env:LOCALAPPDATA\JetBrains\Toolbox\apps\clion\bin\mingw\bin\gcc.exe",
        "C:\msys64\ucrt64\bin\gcc.exe", "C:\msys64\mingw64\bin\gcc.exe"
    )
    foreach ($c in $candidates) { $hit = Get-ChildItem $c -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | Select-Object -First 1; if ($hit) { $gcc = $hit.FullName; break } }
}
if (-not $gcc) { Write-Error "No gcc found. Install CLion's bundled MinGW or MSYS2, or pass the path: `$env:Path += ';C:\path\to\mingw\bin'" }
Write-Host "Using $gcc"
$env:Path = (Split-Path $gcc) + ";" + $env:Path   # so the exe finds MinGW runtime DLLs if needed
New-Item -ItemType Directory -Force -Path build, data\env | Out-Null
& $gcc -O2 -march=native -Wall -Wextra -static -o build\a1bench.exe src\a1bench.c
if ($LASTEXITCODE -ne 0) { Write-Error "compile failed" }
"$gcc`n$(& $gcc --version | Select-Object -First 1)`nflags: -O2 -march=native -Wall -Wextra -static" | Out-File data\env\compiler.txt -Encoding utf8
Write-Host "Built build\a1bench.exe. Self-test:"
& .\build\a1bench.exe check | Tee-Object -FilePath data\env\selftest.txt
& .\build\a1bench.exe topo  | Tee-Object -FilePath data\env\topology.txt
