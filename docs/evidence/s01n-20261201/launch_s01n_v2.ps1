# Plan S0-1N v2 (S0_1_BOUNDARY_SINK_20261201_EN.md, revision v2): the v1 launch with PYTHONPATH and Q502 v9 (Q502_LOOSE_LID_20261201_EN.md).
# Fresh admission preflight, its two readers, the acceptance run and both verdict readers. One Isaac instance.
Set-Location C:\Users\missi\OneDrive\Desktop\workspace\CPS
$env:PYTHONPATH=(Get-Location).Path
$O='outputs/s01n_20261201'
$PIXI='C:\cps-envs\robot-platform\tools\pixi.exe'; $M='C:\cps-envs\robot-platform\pixi.toml'
"== preflight $(Get-Date -Format o)"
& $PIXI run --manifest-path $M python sim/materialflow/native_robot_cycle.py `
  --output $O/path_preflight_v2 --case nominal --robot-path-preflight --inspection-profile configs/design/q502_retention_v9.json `
  --unload-profile configs/design/robot_unloading_v3.json --record-period-s 0.5 --record-before-s 3.0 *> "$O/path_preflight_v2.log"
"preflight exit $LASTEXITCODE"
& $PIXI run --manifest-path $M python setup/audit_q502_idle.py $O/path_preflight_v2 --output $O/path_preflight_v2_idle_readback.json --from-path *> "$O/path_preflight_v2_idle_readback.log"
"idle reader exit $LASTEXITCODE"
& $PIXI run --manifest-path $M python setup/audit_q502_robot_path.py $O/path_preflight_v2 --output $O/path_preflight_v2_readback.json --cycle *> "$O/path_preflight_v2_readback.log"
"path reader exit $LASTEXITCODE"
"== acceptance $(Get-Date -Format o)"
& $PIXI run --manifest-path $M python sim/materialflow/native_robot_cycle.py `
  --output $O/acceptance_v2 --case weak_closure --inspection-profile configs/design/q502_retention_v9.json `
  --unload-profile configs/design/robot_unloading_v3.json `
  --fixture-gate $O/path_preflight_v2_idle_readback.json --robot-path-gate $O/path_preflight_v2_readback.json `
  --order-count 12 --boundary-backpressure-hold-s 60 --maximum-sim-s 3600 --maximum-wall-s 21600 *> "$O/acceptance_v2.log"
"acceptance exit $LASTEXITCODE"
& $PIXI run --manifest-path $M python setup/audit_robot_cycle.py $O/acceptance_v2 --output $O/acceptance_v2_cycle_readback.json *> "$O/acceptance_v2_cycle_readback.log"
"cycle reader exit $LASTEXITCODE"
& $PIXI run --manifest-path $M python setup/audit_boundary_sink.py $O/acceptance_v2 --output $O/acceptance_v2_boundary_readback.json *> "$O/acceptance_v2_boundary_readback.log"
"boundary reader exit $LASTEXITCODE"
"== done $(Get-Date -Format o)"
