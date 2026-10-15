# Shared helpers for the setup scripts (dot-sourced; Windows PowerShell 5.1 compatible).

$script:Root = Split-Path -Parent $PSScriptRoot
$script:Results = New-Object System.Collections.Generic.List[object]

function Add-Result([string]$Step, [string]$Status, [string]$Detail) {
    # Status: OK, WARN, FAIL, SKIP
    $script:Results.Add([pscustomobject]@{ Step = $Step; Status = $Status; Detail = $Detail })
    $color = @{ OK = 'Green'; WARN = 'Yellow'; FAIL = 'Red'; SKIP = 'Gray' }[$Status]
    Write-Host ("[{0,-4}] {1}: {2}" -f $Status, $Step, $Detail) -ForegroundColor $color
}

function Show-Results {
    Write-Host ""
    $script:Results | Format-Table -AutoSize -Wrap | Out-String -Width 160 | Write-Host
    $fails = @($script:Results | Where-Object { $_.Status -eq 'FAIL' }).Count
    $warns = @($script:Results | Where-Object { $_.Status -eq 'WARN' }).Count
    Write-Host ("{0} failed, {1} warnings" -f $fails, $warns)
    return $fails
}

function Resolve-Blender([string]$Hint) {
    $candidates = @()
    if ($Hint) { $candidates += $Hint }
    if ($env:CPS_BLENDER) { $candidates += $env:CPS_BLENDER }
    $candidates += "$env:LOCALAPPDATA\Programs\Blender\Blender 5.2\blender.exe"
    $candidates += "$env:ProgramFiles\Blender Foundation\Blender 5.2\blender.exe"
    foreach ($c in $candidates) { if ($c -and (Test-Path $c)) { return (Resolve-Path $c).Path } }
    $cmd = Get-Command blender -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    return $null
}

function Invoke-Native([string]$Exe, [string[]]$Arguments) {
    # Runs a native program and returns its stdout as one string; stderr is dropped
    # (PowerShell 5.1 turns redirected stderr into error records).
    $old = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try { $out = & $Exe @Arguments 2>$null | Out-String }
    finally { $ErrorActionPreference = $old }
    return $out
}

function Get-DriverVersion {
    $smi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
    if (-not $smi) { return $null }
    $line = Invoke-Native $smi.Source @('--query-gpu=name,driver_version,memory.total', '--format=csv,noheader')
    $parts = $line.Trim().Split("`n")[0].Split(',') | ForEach-Object { $_.Trim() }
    return [pscustomobject]@{ Name = $parts[0]; Driver = $parts[1]; Memory = $parts[2] }
}

function Get-MangledProjectName([string]$Path) {
    # Claude Code keys per-project memory by the project path with every
    # non-alphanumeric character replaced by '-' (C:\a\b -> C--a-b).
    return ($Path -replace '[^A-Za-z0-9]', '-')
}

function Write-Utf8NoBom([string]$Path, [string]$Text) {
    [System.IO.File]::WriteAllText($Path, $Text, (New-Object System.Text.UTF8Encoding($false)))
}
