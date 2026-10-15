<#
.SYNOPSIS
  Build the migration package (zip) of the CPS project for another machine.

.DESCRIPTION
  Stages a clean copy of this folder (without .venv, dist, caches and .blend1 backups), adds the
  two Blender add-ons from this machine's Blender config and this project's Claude memory
  files, writes MANIFEST.txt with SHA-256 hashes, and zips it to dist\CPS-package-<date>.zip.
  With -IncludeInstallers it also packs the Blender 5.2.1 and PLC-Lab installer zips from
  -InstallerDir into installers\ (about 720 MB more).

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File setup\make_package.ps1
  powershell -ExecutionPolicy Bypass -File setup\make_package.ps1 -IncludeInstallers
#>
param(
    [string]$OutDir = "",
    [switch]$IncludeInstallers,
    [string]$InstallerDir = "$env:USERPROFILE\Downloads"
)
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\_common.ps1"
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem

if (-not $OutDir) { $OutDir = Join-Path $Root 'dist' }
$stamp = Get-Date -Format 'yyyyMMdd-HHmm'
$stageRoot = Join-Path $env:TEMP "cps-package-$stamp"
$stage = Join-Path $stageRoot 'CPS'
New-Item -ItemType Directory -Force $stage | Out-Null

$old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
& robocopy $Root $stage /E /NFL /NDL /NJH /NJS /NP /XD .venv dist __pycache__ /XF *.blend1 *.pyc | Out-Null
$rc = $LASTEXITCODE; $ErrorActionPreference = $old
if ($rc -ge 8) { throw "robocopy failed with $rc" }
Add-Result 'Project files' 'OK' "copied (robocopy code $rc)"

$addonSrc = "$env:APPDATA\Blender Foundation\Blender\5.2\scripts\addons"
$addonDst = Join-Path $stage 'setup\thirdparty\blender_addons'
New-Item -ItemType Directory -Force $addonDst | Out-Null
foreach ($a in @('plc_lab_3d_studio_blender_plugin_v3_17.py', 'blender_mcp.py')) {
    $p = Join-Path $addonSrc $a
    if (Test-Path $p) { Copy-Item $p $addonDst; Add-Result "Add-on $a" 'OK' 'packed' } else { Add-Result "Add-on $a" 'WARN' "not found in $addonSrc" }
}

$memSrc = Join-Path "$env:USERPROFILE\.claude\projects" ((Get-MangledProjectName $Root) + '\memory')
$memDst = Join-Path $stage 'setup\claude-memory'
New-Item -ItemType Directory -Force $memDst | Out-Null
if (Test-Path $memSrc) {
    Copy-Item (Join-Path $memSrc '*.md') $memDst
    Add-Result 'Claude memory' 'OK' "$(@(Get-ChildItem $memDst -Filter *.md).Count) file(s) from $memSrc"
} else { Add-Result 'Claude memory' 'WARN' "no memory folder at $memSrc" }

if ($IncludeInstallers) {
    $instDst = Join-Path $stageRoot 'installers'
    New-Item -ItemType Directory -Force $instDst | Out-Null
    foreach ($pattern in @('blender-5.2.1*windows*.zip', 'PLC-Lab-3D-Studio*.zip')) {
        $hit = Get-ChildItem $InstallerDir -Filter $pattern -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1
        if ($hit) { Copy-Item $hit.FullName $instDst; Add-Result "Installer $pattern" 'OK' $hit.Name } else { Add-Result "Installer $pattern" 'WARN' "not found in $InstallerDir" }
    }
}

$gpu = Get-DriverVersion
$blender = Resolve-Blender ''
$lines = @(
    "CPS migration package - built $(Get-Date -Format 'yyyy-MM-dd HH:mm') on $env:COMPUTERNAME",
    "Source folder : $Root",
    "Source GPU    : $($gpu.Name), driver $($gpu.Driver)",
    "Blender       : $(if ($blender) { (Invoke-Native $blender @('--version')).Split("`n")[0].Trim() } else { 'not found' })",
    "uv            : $((Invoke-Native 'uv' @('--version')).Trim())",
    "Start with    : CPS\docs\DEPLOY.md",
    "",
    "SHA-256  path"
)
Get-ChildItem $stageRoot -Recurse -File | Sort-Object FullName | ForEach-Object {
    $lines += ("{0}  {1}" -f (Get-FileHash $_.FullName -Algorithm SHA256).Hash.Substring(0, 16), $_.FullName.Substring($stageRoot.Length + 1))
}
Write-Utf8NoBom (Join-Path $stageRoot 'MANIFEST.txt') (($lines -join "`r`n") + "`r`n")

New-Item -ItemType Directory -Force $OutDir | Out-Null
$zip = Join-Path $OutDir "CPS-package-$stamp.zip"
if (Test-Path $zip) { Remove-Item $zip }
# Write entries ourselves: ZipFile.CreateFromDirectory in Windows PowerShell 5.1 stores
# backslash paths, which only Windows extracts correctly.
$fs = $null; $za = $null; $ok = $false
try {
    $fs = [System.IO.File]::Open($zip, [System.IO.FileMode]::Create)
    $za = New-Object System.IO.Compression.ZipArchive($fs, [System.IO.Compression.ZipArchiveMode]::Create)
    Get-ChildItem $stageRoot -Recurse -File | ForEach-Object {
        $entry = $_.FullName.Substring($stageRoot.Length + 1).Replace('\', '/')
        [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($za, $_.FullName, $entry, [System.IO.Compression.CompressionLevel]::Optimal) | Out-Null
    }
    $ok = $true
} finally {
    if ($za) { $za.Dispose() }
    if ($fs) { $fs.Dispose() }
    Remove-Item -Recurse -Force $stageRoot
    if (-not $ok -and (Test-Path $zip)) { Remove-Item $zip }
}
Add-Result 'Zip' 'OK' ("{0} ({1:N1} MB)" -f $zip, ((Get-Item $zip).Length / 1MB))
$f = Show-Results
exit $f
