# Shared single-instance resources on this machine: the OpenPLC control socket (one plc_main per WSL distro), the
# native wet owner's fixed OPC UA endpoint and the single Isaac instance. M1e-a (4 December) lost two startup attempts
# to overlapping launchers. Every acceptance or campaign launcher that uses any of them dot-sources this file and holds
# the lock for its whole run:
#
#   . "$PSScriptRoot/../../../setup/runtime_lock.ps1"   # path relative to the launcher
#   $lock = Enter-RuntimeLock 'w5_acceptance'
#   try { ... all steps ... } finally { Exit-RuntimeLock $lock }
#
# The lock is an exclusive handle (FileShare.None) on <main checkout>/outputs/.runtime.lock, so it is released by the
# operating system when the holder exits or crashes; no stale lock survives. Worktrees resolve the main checkout
# through `git rev-parse --git-common-dir`, so every checkout shares one lock. Waiting is Windows-side only: it never
# runs a command in the distro (a distro process would reset a quiet-window check). The holder's name and start time
# are written into the file for whoever is waiting.
function Get-RuntimeLockPath {
  $common = git rev-parse --path-format=absolute --git-common-dir
  $dir = Join-Path (Split-Path $common) 'outputs'
  New-Item -ItemType Directory -Force $dir | Out-Null
  Join-Path $dir '.runtime.lock'
}

function Enter-RuntimeLock([string]$Owner, [int]$MaxWaitMinutes = 1440) {
  $path = Get-RuntimeLockPath
  $t0 = Get-Date
  $reported = $false
  while ($true) {
    try {
      $fs = [System.IO.File]::Open($path, 'OpenOrCreate', 'ReadWrite', 'None')
      $fs.SetLength(0)
      $bytes = [System.Text.Encoding]::UTF8.GetBytes("$Owner pid=$PID since=$(Get-Date -Format o)`n")
      $fs.Write($bytes, 0, $bytes.Length); $fs.Flush()
      $waited = [int]((Get-Date) - $t0).TotalMinutes
      Write-Host "runtime lock acquired by $Owner after $waited min"
      return $fs
    } catch [System.IO.IOException] {
      if (-not $reported) { Write-Host "runtime lock busy; $Owner waits (Windows side only)"; $reported = $true }
      if (((Get-Date) - $t0).TotalMinutes -gt $MaxWaitMinutes) { throw "runtime lock not acquired within $MaxWaitMinutes min" }
      Start-Sleep -Seconds 30
    }
  }
}

function Exit-RuntimeLock($Lock) {
  if ($Lock) { $Lock.Dispose(); Write-Host "runtime lock released" }
}
