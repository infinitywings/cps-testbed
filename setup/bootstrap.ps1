<#
.SYNOPSIS
  Set up the CPS toolchain on a new Windows machine from the migration package.

.DESCRIPTION
  Checks the machine (Windows 11, NVIDIA driver, long paths, git, uv, Blender 5.2, PLC-Lab),
  then - unless -CheckOnly - creates the Python environment (.venv via uv sync), installs and
  enables the two Blender add-ons, sets Cycles to the NVIDIA GPU, points .mcp.json at this
  machine's uvx, rewrites user-specific paths in CLAUDE.md and the skill docs if the Windows
  user name differs, and installs the Claude memory files for this project folder.
  Nothing outside this folder, the Blender user config and ~/.claude is touched.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File setup\bootstrap.ps1 -CheckOnly
  powershell -ExecutionPolicy Bypass -File setup\bootstrap.ps1
#>
param(
    [switch]$CheckOnly,
    [string]$BlenderExe = "",
    [string]$ClaudeHome = "$env:USERPROFILE\.claude",
    [switch]$DryRunBlenderPrefs
)
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\_common.ps1"
Write-Host "CPS bootstrap - project folder: $Root`n"

# ---------------------------------------------------------------- checks
$os = Get-CimInstance Win32_OperatingSystem
if ([int]$os.BuildNumber -ge 22000) { Add-Result 'Windows' 'OK' "$($os.Caption) build $($os.BuildNumber)" }
else { Add-Result 'Windows' 'WARN' "$($os.Caption) - Isaac Sim 6.x / Isaac Lab 3.0 need Windows 11" }

$gpu = Get-DriverVersion
if (-not $gpu) { Add-Result 'NVIDIA GPU' 'FAIL' 'nvidia-smi not found - install the NVIDIA driver' }
else {
    $drv = [version]($gpu.Driver)
    $msg = "$($gpu.Name), driver $($gpu.Driver), $($gpu.Memory)"
    if ($drv -ge [version]'595.97') { Add-Result 'NVIDIA GPU' 'OK' $msg }
    elseif ($drv -ge [version]'580.88') { Add-Result 'NVIDIA GPU' 'WARN' "$msg - fine for Isaac Lab (>=580.88), Isaac Sim 6.1 wants >=595.97" }
    else { Add-Result 'NVIDIA GPU' 'WARN' "$msg - update the driver before installing Isaac Lab (>=580.88)" }
}

$lp = (Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem' -Name LongPathsEnabled -ErrorAction SilentlyContinue).LongPathsEnabled
if ($lp -eq 1) { Add-Result 'Long paths' 'OK' 'enabled' }
else { Add-Result 'Long paths' 'WARN' 'disabled - needed for Isaac Lab; see docs/DEPLOY.md step 3' }

foreach ($tool in @(@('git', 'winget install --id Git.Git -e'), @('uv', 'winget install --id astral-sh.uv -e'))) {
    $c = Get-Command $tool[0] -ErrorAction SilentlyContinue
    if ($c) { Add-Result $tool[0] 'OK' $c.Source }
    else { Add-Result $tool[0] 'FAIL' "not found - install with: $($tool[1]) (then open a new terminal)" }
}
$uvx = Get-Command uvx -ErrorAction SilentlyContinue

$blender = Resolve-Blender $BlenderExe
if (-not $blender) { Add-Result 'Blender' 'FAIL' 'Blender 5.2 not found - see docs/DEPLOY.md step 4 (or pass -BlenderExe)' }
else {
    $ver = (Invoke-Native $blender @('--version')).Split("`n")[0].Trim()
    $default = "$env:LOCALAPPDATA\Programs\Blender\Blender 5.2\blender.exe"
    if ($ver -notmatch '^Blender 5\.2') { Add-Result 'Blender' 'WARN' "$ver at $blender - the toolchain was built on 5.2.1" }
    elseif ($blender -ne $default) { Add-Result 'Blender' 'WARN' "$ver at $blender - CLAUDE.md/SKILL.md assume $default; set CPS_BLENDER or move it" }
    else { Add-Result 'Blender' 'OK' "$ver" }
}

$plclab = "${env:ProgramFiles(x86)}\MHJ-Software\PLC-Lab-3D-Studio\PLC-Lab 3D Studio.exe"
if (Test-Path $plclab) { Add-Result 'PLC-Lab 3D Studio' 'OK' $plclab }
else { Add-Result 'PLC-Lab 3D Studio' 'WARN' 'not installed - only needed for the GUI simulation (docs/DEPLOY.md step 5)' }

if ($CheckOnly) { $f = Show-Results; exit $f }

# ---------------------------------------------------------------- install
$haveUv = Get-Command uv -ErrorAction SilentlyContinue
if ($haveUv) {
    Push-Location $Root
    try {
        $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
        & uv sync 2>&1 | ForEach-Object { "$_" } | Out-Host   # uv logs to stderr; print it as plain text
        $code = $LASTEXITCODE; $ErrorActionPreference = $old
    } finally { Pop-Location }
    if ($code -eq 0 -and (Test-Path "$Root\.venv\Scripts\python.exe")) { Add-Result 'Python env' 'OK' '.venv created with uv sync (paho-mqtt, amqtt)' }
    else { Add-Result 'Python env' 'FAIL' "uv sync exited with $code" }
} else { Add-Result 'Python env' 'SKIP' 'uv missing' }

if ($blender) {
    $addonDir = "$env:APPDATA\Blender Foundation\Blender\5.2\scripts\addons"
    New-Item -ItemType Directory -Force $addonDir | Out-Null
    $src = Join-Path $PSScriptRoot 'thirdparty\blender_addons'
    if (Test-Path $src) {
        foreach ($f in Get-ChildItem $src -Filter *.py) {
            $dst = Join-Path $addonDir $f.Name
            if (Test-Path $dst) { Add-Result "Add-on $($f.BaseName)" 'OK' 'already installed (kept as is)' }
            else { Copy-Item $f.FullName $dst; Add-Result "Add-on $($f.BaseName)" 'OK' "copied to $addonDir" }
        }
    } else { Add-Result 'Blender add-ons' 'WARN' "no $src - build the package with make_package.ps1" }

    $a = @('-b', '--python-exit-code', '1', '-P', (Join-Path $PSScriptRoot 'blender_setup.py'), '--')
    if ($DryRunBlenderPrefs) { $a += '--dry-run' }
    $out = Invoke-Native $blender $a
    $lines = ($out -split "`r?`n") | Where-Object { $_ -match '^(ADDON|CYCLES|PREFERENCES|DRY RUN)' }
    $lines | ForEach-Object { Write-Host "    $_" }
    if ($LASTEXITCODE -eq 0) { Add-Result 'Blender prefs' 'OK' (($lines | Where-Object { $_ -match '^CYCLES' }) -join '') }
    else { Add-Result 'Blender prefs' 'FAIL' 'blender_setup.py failed - see lines above' }
} else { Add-Result 'Blender add-ons/prefs' 'SKIP' 'Blender missing' }

$mcp = Join-Path $Root '.mcp.json'
if ($uvx -and (Test-Path $mcp)) {
    $text = [System.IO.File]::ReadAllText($mcp)
    $new = $text -replace '"command":\s*"[^"]*uvx(\.exe)?"', ('"command": "' + ($uvx.Source -replace '\\', '/') + '"')
    if ($new -ne $text) { Write-Utf8NoBom $mcp $new; Add-Result '.mcp.json' 'OK' "blender MCP now uses $($uvx.Source)" }
    else { Add-Result '.mcp.json' 'OK' 'uvx path already correct' }
} else { Add-Result '.mcp.json' 'SKIP' 'uvx or .mcp.json missing' }

if ($env:USERNAME -ne 'cheng') {
    $docs = @("$Root\CLAUDE.md") + @(Get-ChildItem "$Root\.claude\skills" -Recurse -Filter *.md | ForEach-Object { $_.FullName })
    $n = 0
    foreach ($d in $docs) {
        $t = [System.IO.File]::ReadAllText($d)
        $u = $t.Replace('C:\Users\cheng\', "C:\Users\$env:USERNAME\").Replace('/c/Users/cheng/', "/c/Users/$env:USERNAME/").Replace('C:/Users/cheng/', "C:/Users/$env:USERNAME/")
        if ($u -ne $t) { Write-Utf8NoBom $d $u; $n++ }
    }
    Add-Result 'User paths in docs' 'OK' "rewrote cheng -> $env:USERNAME in $n file(s)"
} else { Add-Result 'User paths in docs' 'OK' 'same user name, nothing to rewrite' }

$memSrc = Join-Path $PSScriptRoot 'claude-memory'
if (Test-Path $memSrc) {
    $memDst = Join-Path $ClaudeHome ("projects\" + (Get-MangledProjectName $Root) + "\memory")
    New-Item -ItemType Directory -Force $memDst | Out-Null
    $copied = 0; $kept = 0
    foreach ($f in Get-ChildItem $memSrc -Filter *.md) {
        $dst = Join-Path $memDst $f.Name
        if (Test-Path $dst) { $kept++ } else { Copy-Item $f.FullName $dst; $copied++ }
    }
    Add-Result 'Claude memory' 'OK' "$copied copied, $kept already present -> $memDst"
} else { Add-Result 'Claude memory' 'SKIP' 'no setup\claude-memory in this copy' }

$f = Show-Results
if ($f -eq 0) { Write-Host "`nNext: powershell -ExecutionPolicy Bypass -File setup\verify.ps1" -ForegroundColor Cyan }
exit $f
