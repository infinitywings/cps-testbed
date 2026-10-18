<# Isolated native ROS2 Jazzy / Isaac Sim runtime. No existing IsaacLab environment is changed. #>
param([string]$Dest = 'C:\cps-envs\robot-platform', [switch]$InstallSim)
$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$manifest = Join-Path $repoRoot 'configs\robot\runtime\pixi.toml'
$toolDir = Join-Path $Dest 'tools'
New-Item -ItemType Directory -Force -Path $toolDir | Out-Null
$pixi = Join-Path $toolDir 'pixi.exe'
if (-not (Test-Path -LiteralPath $pixi)) {
    $url = 'https://github.com/prefix-dev/pixi/releases/download/v0.82.0/pixi-x86_64-pc-windows-msvc.zip'
    $zip = Join-Path $toolDir 'pixi-v0.82.0.zip'
    Invoke-WebRequest -Uri $url -OutFile $zip
    Expand-Archive -LiteralPath $zip -DestinationPath $toolDir
    Get-FileHash -LiteralPath $zip -Algorithm SHA256 | ConvertTo-Json | Set-Content (Join-Path $toolDir 'pixi-sha256.json')
}
$targetManifest = Join-Path $Dest 'pixi.toml'
if (Test-Path -LiteralPath $targetManifest) {
    if ((Get-FileHash $manifest).Hash -ne (Get-FileHash $targetManifest).Hash) {
        throw "Existing manifest differs: $targetManifest. Preserve it and choose a new runtime directory."
    }
} else {
    Copy-Item -LiteralPath $manifest -Destination $targetManifest
}
$trackedLock = Join-Path $repoRoot 'configs\robot\runtime\pixi.lock'
$targetLock = Join-Path $Dest 'pixi.lock'
if (Test-Path -LiteralPath $targetLock) {
    if ((Get-FileHash $trackedLock).Hash -ne (Get-FileHash $targetLock).Hash) {
        throw "Existing lock differs: $targetLock. Use a new runtime directory for the recorded environment."
    }
} else { Copy-Item -LiteralPath $trackedLock -Destination $targetLock }
& $pixi install --locked --manifest-path $targetManifest
if ($LASTEXITCODE -ne 0) { throw 'ROS2 Pixi installation failed' }
& $pixi run --manifest-path $targetManifest python -c "import rclpy; from sensor_msgs.msg import JointState; from control_msgs.action import FollowJointTrajectory; print('ROS2_JAZZY_IMPORT_OK')"
if ($LASTEXITCODE -ne 0) { throw 'ROS2 imports failed' }
if ($InstallSim) {
    $python = Join-Path $Dest '.pixi\envs\default\python.exe'
    & uv pip install --python $python 'torch==2.11.0+cu128' 'torchvision==0.26.0+cu128' 'torchaudio==2.11.0+cu128' --index-url https://download.pytorch.org/whl/cu128
    if ($LASTEXITCODE -ne 0) { throw 'PyTorch installation failed' }
    # Both indexes are explicitly trusted here; NVIDIA and PyPI split exact pinned dependencies.
    & uv pip install --python $python -r (Join-Path $repoRoot 'configs\robot\runtime\pip-overlay.txt') --extra-index-url https://pypi.nvidia.com --extra-index-url https://download.pytorch.org/whl/cu128 --index-strategy unsafe-best-match --prerelease allow
    if ($LASTEXITCODE -ne 0) { throw 'Isaac Sim installation failed' }
    & uv pip check --python $python
    if ($LASTEXITCODE -ne 0) { throw 'Runtime dependency consistency check failed' }
    & $pixi run --manifest-path $targetManifest python (Join-Path $PSScriptRoot 'robot_runtime_inventory.py') --output (Join-Path $Dest 'runtime_inventory.json')
    if ($LASTEXITCODE -ne 0) { throw 'Runtime inventory failed' }
}
