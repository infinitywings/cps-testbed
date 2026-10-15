<#
.SYNOPSIS
  Throughput / VRAM sweep of the Isaac Lab conveyor_demo env, one process per N.
  Appends to sim/isaac/conveyor_demo/results/bench.jsonl.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File sim\isaac\conveyor_demo\sweep.ps1
  powershell -ExecutionPolicy Bypass -File sim\isaac\conveyor_demo\sweep.ps1 -Det run_to_run -Sizes 64,1024,4096
#>
param(
    [int[]]$Sizes = @(1, 4, 16, 64, 256, 1024, 2048, 4096, 8192, 16384),
    [string[]]$Attacks = @('none', 'random'),
    [string]$Det = 'not_guaranteed',
    [int]$Steps = 2000,
    [string]$Tag = 'sweep',
    [string]$IsaacLab = 'C:\isaac\IsaacLab'
)
$ErrorActionPreference = 'Continue'
$env:PYTHONDONTWRITEBYTECODE = '1'
$run = Join-Path $PSScriptRoot 'run.py'
$py = Join-Path $IsaacLab '.venv\Scripts\python.exe'
Push-Location $IsaacLab
try {
    foreach ($attack in $Attacks) {
        foreach ($n in $Sizes) {
            $out = & $py $run bench --num_envs $n --steps $Steps --attack $attack --det $Det --tag $Tag 2>&1 | ForEach-Object { "$_" }
            $line = $out | Where-Object { $_ -like 'RESULT*' } | Select-Object -Last 1
            if ($line) { Write-Host $line } else { Write-Host "N=$n attack=$attack FAILED"; $out | Select-Object -Last 20 | Write-Host }
        }
    }
} finally { Pop-Location }
