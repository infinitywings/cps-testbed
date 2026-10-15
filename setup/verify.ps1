<#
.SYNOPSIS
  Headless end-to-end check of the CPS toolchain (no PLC-Lab GUI needed).

.DESCRIPTION
  In a temp folder: rebuilds conveyor_demo from build.py, lints it, exports the FBX with the
  MHJ operator, re-imports the FBX to check the tags survived, renders a preview on the GPU,
  reads the project's PLC-Lab bindings, and runs a private MQTT broker (same config as
  tools/mqtt/broker.yaml, other port) through an IPv4+IPv6 binary-payload self-test.
  Project files are not modified.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File setup\verify.ps1
#>
param(
    [string]$BlenderExe = "",
    [int]$BrokerPort = 18830,
    [switch]$SkipRender
)
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\_common.ps1"

$py = Join-Path $Root '.venv\Scripts\python.exe'
$skill = Join-Path $Root '.claude\skills\plclab3d\scripts'
$out = Join-Path $env:TEMP ("cps-verify-" + (Get-Date -Format 'yyyyMMdd-HHmmss'))
New-Item -ItemType Directory -Force $out | Out-Null
Write-Host "CPS verify - project: $Root`n           scratch: $out`n"

$blender = Resolve-Blender $BlenderExe
if (-not $blender) { Add-Result 'Blender' 'FAIL' 'not found (run bootstrap.ps1 -CheckOnly)' }
else {
    Copy-Item (Join-Path $Root 'models\conveyor_demo\build.py') $out
    $blend = Join-Path $out 'conveyor_demo.blend'
    $fbx = Join-Path $out 'conveyor_demo.fbx'

    $o = Invoke-Native $blender @('-b', '--factory-startup', '--python-exit-code', '1', '-P', (Join-Path $out 'build.py'))
    if ($LASTEXITCODE -eq 0 -and $o -match 'SAVED') { Add-Result 'Build (build.py)' 'OK' $blend } else { Add-Result 'Build (build.py)' 'FAIL' "exit $LASTEXITCODE" }

    $csvNew = Join-Path $out 'station0.symbols.csv'
    $csvRef = Join-Path $Root 'models\conveyor_demo\station0.symbols.csv'
    if ((Test-Path $csvNew) -and ((Get-FileHash $csvNew).Hash -eq (Get-FileHash $csvRef).Hash)) { Add-Result 'I/O table' 'OK' 'identical to the project copy' }
    else { Add-Result 'I/O table' 'FAIL' 'rebuilt station0.symbols.csv differs from the project copy' }

    $o = Invoke-Native $blender @('-b', $blend, '-P', (Join-Path $skill 'inspect_blend.py'))
    $m = [regex]::Match($o, 'OBJECTS (\d+)\s+TAGGED (\d+)')
    $warn = ([regex]::Matches($o, '(?m)^WARN')).Count
    if ($m.Success -and $m.Groups[1].Value -eq '16' -and $m.Groups[2].Value -eq '14' -and $warn -eq 0) { Add-Result 'Lint .blend' 'OK' '16 objects, 14 tagged, no warnings' }
    else { Add-Result 'Lint .blend' 'FAIL' "got '$($m.Value)', $warn warning(s)" }

    $o = Invoke-Native $blender @('-b', $blend, '--python-exit-code', '1', '-P', (Join-Path $skill 'export_fbx.py'), '--', $fbx)
    if ($o -match 'EXPORTED \(MHJ operator\)') { Add-Result 'Export FBX' 'OK' 'MHJ "Apply Scale & Export" operator' }
    elseif ($o -match 'EXPORTED \(fallback\)') { Add-Result 'Export FBX' 'WARN' 'MHJ add-on not enabled - used the fallback exporter' }
    else { Add-Result 'Export FBX' 'FAIL' "exit $LASTEXITCODE" }

    if (Test-Path $fbx) {
        $o = Invoke-Native $blender @('-b', '--factory-startup', '-P', (Join-Path $skill 'inspect_blend.py'), '--', $fbx)
        if ($o -match 'OBJECTS 16\s+TAGGED 14') { Add-Result 'FBX round trip' 'OK' 'all 14 tags survived' } else { Add-Result 'FBX round trip' 'FAIL' 'tag count changed' }
    }

    if ($SkipRender) { Add-Result 'GPU render' 'SKIP' '-SkipRender' }
    else {
        $png = Join-Path $out 'preview.png'
        $o = Invoke-Native $blender @('-b', '--factory-startup', $blend, '-P', (Join-Path $skill 'render_preview.py'), '--', $png)
        $m = [regex]::Match($o, 'RENDERED .* on (.+) in ([\d.]+)s')
        if ($m.Success -and $m.Groups[1].Value -match 'OPTIX|CUDA') { Add-Result 'GPU render' 'OK' "$($m.Groups[1].Value), $($m.Groups[2].Value) s -> $png" }
        elseif ($m.Success) { Add-Result 'GPU render' 'WARN' "rendered on $($m.Groups[1].Value) - no NVIDIA GPU found by Cycles" }
        else { Add-Result 'GPU render' 'FAIL' 'render_preview.py failed' }
    }
}

if (-not (Test-Path $py)) { Add-Result 'Python env' 'FAIL' '.venv missing - run bootstrap.ps1' }
else {
    $o = Invoke-Native $py @('-I', (Join-Path $skill 'cad_settings.py'), (Join-Path $Root 'models\conveyor_demo'), 'show')
    if ($o -match 'MoveForward": "M1' -and $o -match 'CreateNextItem": "K1') { Add-Result 'PLC-Lab bindings' 'OK' 'M1 -> belt, K1 -> creator, B1 -> light barrier' }
    else { Add-Result 'PLC-Lab bindings' 'FAIL' 'CadObjectsSettings.json missing the M1/K1 bindings' }

    $cfgText = [System.IO.File]::ReadAllText((Join-Path $Root 'tools\mqtt\broker.yaml')) -replace 'localhost:1883', "localhost:$BrokerPort"
    $cfg = Join-Path $out 'broker.yaml'
    Write-Utf8NoBom $cfg $cfgText
    $amqtt = Join-Path $Root '.venv\Scripts\amqtt.exe'
    $proc = Start-Process -FilePath $amqtt -ArgumentList @('-c', "`"$cfg`"") -PassThru -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $out 'broker.out') -RedirectStandardError (Join-Path $out 'broker.err')
    try {
        $up = $false
        for ($i = 0; $i -lt 40 -and -not $up; $i++) {
            Start-Sleep -Milliseconds 250
            try { $t = New-Object System.Net.Sockets.TcpClient; $t.Connect('127.0.0.1', $BrokerPort); $t.Close(); $up = $true } catch { }
        }
        if (-not $up) { Add-Result 'MQTT broker' 'FAIL' "amqtt did not listen on $BrokerPort (see $out\broker.err)" }
        else {
            $o = Invoke-Native $py @('-I', (Join-Path $PSScriptRoot 'mqtt_selftest.py'), '--port', "$BrokerPort")
            if ($LASTEXITCODE -eq 0) { Add-Result 'MQTT broker' 'OK' $o.Trim() } else { Add-Result 'MQTT broker' 'FAIL' $o.Trim() }
        }
    } finally {
        if (-not $proc.HasExited) { Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue }
        Get-CimInstance Win32_Process -Filter "ParentProcessId=$($proc.Id)" -ErrorAction SilentlyContinue |
            ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    }
}

$f = Show-Results
exit $f
