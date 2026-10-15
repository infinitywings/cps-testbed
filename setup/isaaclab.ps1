<#
.SYNOPSIS
  Install Isaac Lab 3.0 (kit-less, Newton physics) next to the CPS project and check the GPU.

.DESCRIPTION
  Follows the official Isaac Lab 3.0 "Automatic setup with uv" path for Windows:
  clone branch release/3.0.0, let `uv run` install the core dependencies, and use the
  Newton backend (physics=newton_mjwarp) without installing Isaac Sim.
  NOT tested on the machine that built this package (its RTX 4060 Laptop is below spec);
  written for the RTX 3090 / 128 GB / Windows 11 machine. See docs/DEPLOY.md step 11.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File setup\isaaclab.ps1
  powershell -ExecutionPolicy Bypass -File setup\isaaclab.ps1 -RunCartpole
#>
param(
    [string]$Dest = "C:\isaac\IsaacLab",
    [string]$Branch = "release/3.0.0",
    [switch]$RunCartpole
)
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\_common.ps1"

$lp = (Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem' -Name LongPathsEnabled -ErrorAction SilentlyContinue).LongPathsEnabled
if ($lp -ne 1) {
    Add-Result 'Long paths' 'FAIL' 'disabled. In an ADMIN PowerShell run: New-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem" -Name LongPathsEnabled -Value 1 -PropertyType DWORD -Force ; then open a new terminal'
    $f = Show-Results; exit 1
}
Add-Result 'Long paths' 'OK' 'enabled'

foreach ($t in @('git', 'uv')) {
    if (-not (Get-Command $t -ErrorAction SilentlyContinue)) { Add-Result $t 'FAIL' 'not found (run bootstrap.ps1 -CheckOnly)'; $f = Show-Results; exit 1 }
}

$gpu = Get-DriverVersion
if (-not $gpu) { Add-Result 'NVIDIA GPU' 'FAIL' 'nvidia-smi not found'; $f = Show-Results; exit 1 }
$drv = [version]($gpu.Driver)
if ($drv -lt [version]'580.88') { Add-Result 'NVIDIA GPU' 'FAIL' "$($gpu.Name) driver $($gpu.Driver) - Isaac Lab's CUDA 13 PyTorch needs >= 580.88"; $f = Show-Results; exit 1 }
elseif ($drv -lt [version]'581.42') { Add-Result 'NVIDIA GPU' 'WARN' "$($gpu.Name) driver $($gpu.Driver) - Isaac Lab recommends >= 581.42" }
else { Add-Result 'NVIDIA GPU' 'OK' "$($gpu.Name), driver $($gpu.Driver), $($gpu.Memory)" }

if (Test-Path (Join-Path $Dest '.git')) { Add-Result 'Clone' 'OK' "$Dest already exists (not updated)" }
else {
    New-Item -ItemType Directory -Force (Split-Path -Parent $Dest) | Out-Null
    $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    & git clone https://github.com/isaac-sim/IsaacLab.git --branch $Branch $Dest 2>&1 | ForEach-Object { "$_" } | Out-Host
    $code = $LASTEXITCODE; $ErrorActionPreference = $old
    if ($code -ne 0) { Add-Result 'Clone' 'FAIL' "git clone exited with $code"; $f = Show-Results; exit 1 }
    Add-Result 'Clone' 'OK' "$Branch -> $Dest"
}

Write-Host "`nInstalling core dependencies with uv (first run downloads PyTorch, Warp, Newton - several GB, can take a while)..."
Push-Location $Dest
try {
    $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    # No double quotes inside: Windows PowerShell 5.1 mangles them in native-command arguments.
    $probe = 'import torch, warp as wp; wp.init(); print(''TORCH'', torch.__version__, torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else ''-''); print(''WARP'', wp.__version__, [str(d) for d in wp.get_cuda_devices()])'
    $o = & uv run python -c $probe 2>&1 | ForEach-Object { $s = "$_"; Write-Host $s; $s } | Out-String
    $code = $LASTEXITCODE; $ErrorActionPreference = $old
} finally { Pop-Location }
$o -split "`r?`n" | Where-Object { $_ -match '^(TORCH|WARP)' } | ForEach-Object { Write-Host "    $_" }
if ($code -eq 0 -and $o -match 'TORCH \S+ True' -and $o -match "WARP .*cuda") { Add-Result 'PyTorch + Warp on GPU' 'OK' 'CUDA visible to both' }
else { Add-Result 'PyTorch + Warp on GPU' 'FAIL' "probe exited with $code - read the uv output above" }

if ($RunCartpole) {
    Write-Host "`nTraining Cartpole with Newton (kit-less). Watch for iteration logs, then Ctrl+C."
    Push-Location $Dest
    try { & uv run isaaclab train --rl_library rsl_rl --task Isaac-Cartpole-Direct physics=newton_mjwarp }
    finally { Pop-Location }
} else {
    Write-Host "`nSmoke test (manual, from $Dest):`n  uv run isaaclab train --rl_library rsl_rl --task Isaac-Cartpole-Direct physics=newton_mjwarp" -ForegroundColor Cyan
}
$f = Show-Results
exit $f
