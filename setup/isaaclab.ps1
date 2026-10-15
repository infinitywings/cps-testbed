<#
.SYNOPSIS
  Install Isaac Lab 3.0 (kit-less, Newton physics) next to the CPS project and check the GPU.

.DESCRIPTION
  Follows the official Isaac Lab 3.0 "Automatic setup with uv" path for Windows:
  clone branch release/3.0.0, let `uv run` install the core dependencies, and use the
  Newton backend (physics=newton_mjwarp) without installing Isaac Sim.

  One deviation from the official path: uv-managed Pythons are not used. On the RTX 3090 desktop
  (Windows 11 build 26300, uv 0.11.15) uv starts its managed Python through the junction
  %APPDATA%\uv\python\cpython-3.12-windows-x86_64-none, Win32 process creation through it fails and
  `uv run` stops with "Missing expected target directory for Python minor version link"
  (astral-sh/uv#19622). Isaac Lab's pyproject sets python-preference = "only-managed", which forces
  that path. So this script keeps a plain copy of python-build-standalone 3.12 in -Python, builds
  the venv from it, and runs uv with UV_PYTHON_PREFERENCE=only-system and UV_PYTHON_DOWNLOADS=never.
  Every later `uv` command in the Isaac Lab folder needs those two variables too.

  Isaac Lab was installed this way by hand on the RTX 3090 desktop on 2026-10-14 (Cartpole smoke
  test passed); the script reproduces those steps but has not been rerun end-to-end since.
  See docs/DEPLOY.md step 11 (11.1: the uv workaround).

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File setup\isaaclab.ps1
  powershell -ExecutionPolicy Bypass -File setup\isaaclab.ps1 -RunCartpole
#>
param(
    [string]$Dest = "C:\isaac\IsaacLab",
    [string]$Branch = "release/3.0.0",
    [string]$Python = "C:\isaac\python312",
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

# Plain Python 3.12: uv downloads python-build-standalone into a scratch folder and we copy the
# versioned folder (cpython-3.12.N-...), never the cpython-3.12-... minor-version junction next to it.
$py = Join-Path $Python 'python.exe'
if (Test-Path $py) { Add-Result 'Python 3.12' 'OK' "$Python already exists" }
else {
    $tmp = Join-Path $env:TEMP ("cps-uv-python-" + (Get-Date -Format 'yyyyMMdd-HHmmss'))
    $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    & uv python install 3.12 --install-dir $tmp --no-bin --no-registry 2>&1 | ForEach-Object { "$_" } | Out-Host
    $code = $LASTEXITCODE; $ErrorActionPreference = $old
    $src = Get-ChildItem $tmp -Directory -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -like 'cpython-3.12.*' -and -not ($_.Attributes -band [IO.FileAttributes]::ReparsePoint) } |
        Sort-Object Name | Select-Object -Last 1
    if ($code -ne 0 -or -not $src) { Add-Result 'Python 3.12' 'FAIL' "uv python install exited with $code, nothing usable in $tmp"; $f = Show-Results; exit 1 }
    New-Item -ItemType Directory -Force (Split-Path -Parent $Python) | Out-Null
    Copy-Item $src.FullName $Python -Recurse
    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
    Add-Result 'Python 3.12' 'OK' "$($src.Name) copied to $Python"
}

# From here on uv must not pick (or download) a managed Python; see .DESCRIPTION.
$env:UV_PYTHON_PREFERENCE = 'only-system'
$env:UV_PYTHON_DOWNLOADS = 'never'

if (Test-Path (Join-Path $Dest '.git')) { Add-Result 'Clone' 'OK' "$Dest already exists (not updated)" }
else {
    New-Item -ItemType Directory -Force (Split-Path -Parent $Dest) | Out-Null
    $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    & git clone https://github.com/isaac-sim/IsaacLab.git --branch $Branch $Dest 2>&1 | ForEach-Object { "$_" } | Out-Host
    $code = $LASTEXITCODE; $ErrorActionPreference = $old
    if ($code -ne 0) { Add-Result 'Clone' 'FAIL' "git clone exited with $code"; $f = Show-Results; exit 1 }
    Add-Result 'Clone' 'OK' "$Branch -> $Dest"
}

$cfg = Join-Path $Dest '.venv\pyvenv.cfg'
if (Test-Path $cfg) {
    $venvHome = ((Get-Content $cfg | Where-Object { $_ -match '^home\s*=' }) -replace '^home\s*=\s*', '').Trim()
    if ($venvHome -eq $Python) { Add-Result 'venv' 'OK' "$Dest\.venv built from $Python" }
    else { Add-Result 'venv' 'WARN' "$Dest\.venv built from $venvHome, not $Python. If uv run fails below, delete $Dest\.venv and rerun this script" }
} else {
    Push-Location $Dest
    try {
        $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
        & uv venv --python $py 2>&1 | ForEach-Object { "$_" } | Out-Host
        $code = $LASTEXITCODE; $ErrorActionPreference = $old
    } finally { Pop-Location }
    if ($code -ne 0) { Add-Result 'venv' 'FAIL' "uv venv exited with $code"; $f = Show-Results; exit 1 }
    Add-Result 'venv' 'OK' "$Dest\.venv created from $Python"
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
    Write-Host "`nTraining Cartpole with Newton (kit-less), 50 iterations."
    Push-Location $Dest
    try { & uv run isaaclab train --rl_library rsl_rl --task Isaac-Cartpole-Direct --max_iterations 50 physics=newton_mjwarp }
    finally { Pop-Location }
} else {
    Write-Host "`nSmoke test (manual, PowerShell, from $Dest):`n  `$env:UV_PYTHON_PREFERENCE='only-system'; `$env:UV_PYTHON_DOWNLOADS='never'`n  uv run isaaclab train --rl_library rsl_rl --task Isaac-Cartpole-Direct --max_iterations 50 physics=newton_mjwarp" -ForegroundColor Cyan
}
$f = Show-Results
exit $f
