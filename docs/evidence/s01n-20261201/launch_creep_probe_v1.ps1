# Executed on 1 December with the same commands from Git Bash: baseline first, then the other 8 variants (creep_probe_v1).
# After the sweep, variants disabled_at_rest and disabled_then_restart were added to the probe and run the same way into creep_probe_v1b.
# S0-1N v2 finding: resting-creep component probe, one Isaac instance at a time, after acceptance_v2 has ended.
Set-Location C:\Users\missi\OneDrive\Desktop\workspace\CPS
$env:PYTHONPATH=(Get-Location).Path
$O='outputs/s01n_20261201/creep_probe_v1'
$PIXI='C:\cps-envs\robot-platform\tools\pixi.exe'; $M='C:\cps-envs\robot-platform\pixi.toml'
New-Item -ItemType Directory -Force $O | Out-Null
foreach ($v in 'baseline','no_reset','no_surface_api','static_deck','ccd_off','sleep_default','stabilization','default_offsets','pgs') {
  "== $v $(Get-Date -Format o)"
  & $PIXI run --manifest-path $M python sim/materialflow/native_rest_creep_probe.py --output $O/$v --variant $v --sim-s 120 *> "$O/$v.log"
  "$v exit $LASTEXITCODE"
}
"== done $(Get-Date -Format o)"
