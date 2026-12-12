# Capture the hardware/software environment for the report's Methodology section.
# Run from the repo root in PowerShell:
#   powershell -ExecutionPolicy Bypass -File scripts\capture_env.ps1
param([string]$OutFile = "data\env\environment.txt")
New-Item -ItemType Directory -Force -Path (Split-Path $OutFile) | Out-Null
function Section($title, $script) {
    "`n===== $title =====" | Out-File $OutFile -Append -Encoding utf8
    try { & $script | Out-String | Out-File $OutFile -Append -Encoding utf8 }
    catch { "(failed: $_)" | Out-File $OutFile -Append -Encoding utf8 }
}
"Captured: $(Get-Date -Format s)" | Out-File $OutFile -Encoding utf8
Section "Computer"  { Get-CimInstance Win32_ComputerSystem | Format-List Manufacturer, Model, TotalPhysicalMemory, NumberOfProcessors, NumberOfLogicalProcessors }
Section "CPU (cores vs logical processors = SMT on/off)" { Get-CimInstance Win32_Processor | Format-List Name, NumberOfCores, NumberOfLogicalProcessors, MaxClockSpeed, CurrentClockSpeed, L2CacheSize, L3CacheSize, VirtualizationFirmwareEnabled }
Section "Caches (Win32_CacheMemory, KB)" { Get-CimInstance Win32_CacheMemory | Format-Table Purpose, Level, InstalledSize, Associativity -AutoSize }
Section "Memory modules" { Get-CimInstance Win32_PhysicalMemory | Format-Table Manufacturer, Capacity, Speed, ConfiguredClockSpeed -AutoSize }
Section "OS"        { Get-CimInstance Win32_OperatingSystem | Format-List Caption, Version, BuildNumber, OSArchitecture, FreePhysicalMemory }
Section "Power plan" { powercfg /getactivescheme }
Section "Power source (BatteryStatus 2 = on AC)" { Get-CimInstance Win32_Battery | Format-List Name, BatteryStatus, EstimatedChargeRemaining }
Section "Processor performance policy (min/max state, boost) for the active plan" { powercfg /query SCHEME_CURRENT SUB_PROCESSOR }
Section "VBS / Core isolation (adds a hypervisor under Windows)" { Get-CimInstance -ClassName Win32_DeviceGuard -Namespace root\Microsoft\Windows\DeviceGuard | Format-List VirtualizationBasedSecurityStatus, SecurityServicesRunning }
Section "Hyper-V / WSL present?" { Get-CimInstance Win32_ComputerSystem | Format-List HypervisorPresent }
Section "Free disk space" { Get-Volume | Where-Object DriveLetter | Format-Table DriveLetter, FileSystem, Size, SizeRemaining -AutoSize }
Section "Busiest processes at capture time" { Get-Process | Sort-Object CPU -Descending | Select-Object -First 15 Name, CPU, WorkingSet | Format-Table -AutoSize }
Section "Python" { python --version }
Section "Compiler" { Get-Content data\env\compiler.txt -ErrorAction SilentlyContinue }
Section "a1bench topology" { if (Test-Path build\a1bench.exe) { & .\build\a1bench.exe topo } else { "build first" } }
Write-Host "wrote $OutFile"
