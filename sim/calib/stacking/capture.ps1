<#
.SYNOPSIS
  Grab a screen region at a fixed rate into PNG files named by Unix time in ms (f_<ms>.png).
  Used to measure part stacking in PLC-Lab 3D, which has no pose output: align the frames with the
  soft-PLC's `t0_epoch` to put them on the episode clock. Coordinates are physical pixels.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File capture.ps1 -X 400 -Y 300 -W 1600 -H 700 -Seconds 45 -Fps 5 -Out C:\tmp\frames
#>
param(
    [Parameter(Mandatory)][int]$X, [Parameter(Mandatory)][int]$Y,
    [Parameter(Mandatory)][int]$W, [Parameter(Mandatory)][int]$H,
    [double]$Seconds = 45, [double]$Fps = 5,
    [Parameter(Mandatory)][string]$Out
)
Add-Type -AssemblyName System.Drawing
Add-Type @'
using System.Runtime.InteropServices;
public static class Dpi { [DllImport("user32.dll")] public static extern bool SetProcessDPIAware(); }
'@
[Dpi]::SetProcessDPIAware() | Out-Null
New-Item -ItemType Directory -Force $Out | Out-Null

$bmp = New-Object System.Drawing.Bitmap $W, $H
$g = [System.Drawing.Graphics]::FromImage($bmp)
$period = 1.0 / $Fps
$sw = [System.Diagnostics.Stopwatch]::StartNew()
$n = 0
while ($sw.Elapsed.TotalSeconds -lt $Seconds) {
    $ms = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
    $g.CopyFromScreen($X, $Y, 0, 0, $bmp.Size)
    $bmp.Save((Join-Path $Out "f_$ms.png"), [System.Drawing.Imaging.ImageFormat]::Png)
    $n++
    $wait = ($n * $period) - $sw.Elapsed.TotalSeconds
    if ($wait -gt 0) { Start-Sleep -Milliseconds ([int]($wait * 1000)) }
}
$g.Dispose(); $bmp.Dispose()
Write-Host "captured $n frames in $([math]::Round($sw.Elapsed.TotalSeconds, 1)) s to $Out"
