# Plan S0-1N v1b: v1's launch with PYTHONPATH set. v1's preflight simulation stands (exit 0); its two readers and the
# acceptance run had failed at start-up (No module named 'setup'; then no gate files). Readers rerun on the same preflight,
# then the acceptance run in a fresh folder (acceptance_v1b). One Isaac instance.
Set-Location C:\Users\missi\OneDrive\Desktop\workspace\CPS
$env:PYTHONPATH=(Get-Location).Path
$O='outputs/s01n_20261201'
$PIXI='C:\cps-envs\robot-platform\tools\pixi.exe'; $M='C:\cps-envs\robot-platform\pixi.toml'
"== preflight v1 reused (outputs/s01n_20261201/path_preflight_v1)"
& $PIXI run --manifest-path $M python setup/audit_q502_idle.py $O/path_preflight_v1 --output $O/path_preflight_v1b_idle_readback.json --from-path *> "$O/path_preflight_v1b_idle_readback.log"
"idle reader exit $LASTEXITCODE"
& $PIXI run --manifest-path $M python setup/audit_q502_robot_path.py $O/path_preflight_v1 --output $O/path_preflight_v1b_readback.json --cycle *> "$O/path_preflight_v1b_readback.log"
"path reader exit $LASTEXITCODE"
"== acceptance $(Get-Date -Format o)"
& $PIXI run --manifest-path $M python sim/materialflow/native_robot_cycle.py `
  --output $O/acceptance_v1b --case weak_closure --inspection-profile configs/design/q502_retention_v8.json `
  --unload-profile configs/design/robot_unloading_v3.json `
  --fixture-gate $O/path_preflight_v1b_idle_readback.json --robot-path-gate $O/path_preflight_v1b_readback.json `
  --order-count 12 --boundary-backpressure-hold-s 60 --maximum-sim-s 3600 --maximum-wall-s 21600 *> "$O/acceptance_v1b.log"
"acceptance exit $LASTEXITCODE"
& $PIXI run --manifest-path $M python setup/audit_robot_cycle.py $O/acceptance_v1b --output $O/acceptance_v1b_cycle_readback.json *> "$O/acceptance_v1b_cycle_readback.log"
"cycle reader exit $LASTEXITCODE"
& $PIXI run --manifest-path $M python setup/audit_boundary_sink.py $O/acceptance_v1b --output $O/acceptance_v1b_boundary_readback.json *> "$O/acceptance_v1b_boundary_readback.log"
"boundary reader exit $LASTEXITCODE"
"== done $(Get-Date -Format o)"
