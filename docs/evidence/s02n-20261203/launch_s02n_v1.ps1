# Plan S0-2N v1 with Amendments 2 and 3 (docs/scenarios/S0_2_FILLED_GRIP_20261203_EN.md): the S0-1N v5 configuration with six orders, no
# back-pressure hold and the declared drop recovery (forced release of A001 in Q_HOVER). Fresh admission preflight with
# the tray present and its readers, the acceptance run and its three verdict readers. One Isaac instance.
Set-Location C:\Users\missi\OneDrive\Desktop\workspace\CPS
$env:PYTHONPATH=(Get-Location).Path
$O='outputs/s02n_20261203'
$D='configs/design/drop_recovery_v2.json'; $L='configs/design/grip_hold_lock_v2.json'
$PIXI='C:\cps-envs\robot-platform\tools\pixi.exe'; $M='C:\cps-envs\robot-platform\pixi.toml'
"== preflight $(Get-Date -Format o)"
& $PIXI run --manifest-path $M python sim/materialflow/native_robot_cycle.py `
  --output $O/path_preflight_v1 --case nominal --robot-path-preflight --inspection-profile configs/design/q502_retention_v9.json `
  --unload-profile configs/design/robot_unloading_v3.json --plan configs/design/robot_packaging_commissioning_v3.json --surface-rest-off --scrap-tray-exchange `
  --drop-recovery $D --grip-hold-lock $L --arm-velocity-feedforward --record-period-s 0.5 --record-before-s 3.0 *> "$O/path_preflight_v1.log"
"preflight exit $LASTEXITCODE"
& $PIXI run --manifest-path $M python setup/audit_q502_idle.py $O/path_preflight_v1 --output $O/path_preflight_v1_idle_readback.json --from-path *> "$O/path_preflight_v1_idle_readback.log"
"idle reader exit $LASTEXITCODE"
& $PIXI run --manifest-path $M python setup/audit_q502_robot_path.py $O/path_preflight_v1 --output $O/path_preflight_v1_readback.json --cycle *> "$O/path_preflight_v1_readback.log"
"path reader exit $LASTEXITCODE"
& $PIXI run --manifest-path $M python setup/audit_filled_grip.py $O/path_preflight_v1 --preflight --output $O/path_preflight_v1_tray_readback.json *> "$O/path_preflight_v1_tray_readback.log"
"tray preflight reader exit $LASTEXITCODE"
if ($LASTEXITCODE -ne 0) { "tray preflight failed: acceptance not started"; exit 1 }
"== acceptance $(Get-Date -Format o)"
& $PIXI run --manifest-path $M python sim/materialflow/native_robot_cycle.py `
  --output $O/acceptance_v1 --case weak_closure --inspection-profile configs/design/q502_retention_v9.json `
  --unload-profile configs/design/robot_unloading_v3.json --plan configs/design/robot_packaging_commissioning_v3.json --surface-rest-off --scrap-tray-exchange `
  --fixture-gate $O/path_preflight_v1_idle_readback.json --robot-path-gate $O/path_preflight_v1_readback.json `
  --drop-recovery $D --grip-hold-lock $L --arm-velocity-feedforward --order-count 6 --maximum-sim-s 2400 --maximum-wall-s 30000 *> "$O/acceptance_v1.log"
"acceptance exit $LASTEXITCODE"
& $PIXI run --manifest-path $M python setup/audit_robot_cycle.py $O/acceptance_v1 --output $O/acceptance_v1_cycle_readback.json *> "$O/acceptance_v1_cycle_readback.log"
"cycle reader exit $LASTEXITCODE"
& $PIXI run --manifest-path $M python setup/audit_boundary_sink.py $O/acceptance_v1 --scope s02n --output $O/acceptance_v1_boundary_readback.json *> "$O/acceptance_v1_boundary_readback.log"
"boundary reader exit $LASTEXITCODE"
& $PIXI run --manifest-path $M python setup/audit_filled_grip.py $O/acceptance_v1 --output $O/acceptance_v1_filled_grip_readback.json *> "$O/acceptance_v1_filled_grip_readback.log"
"filled grip reader exit $LASTEXITCODE"
"== done $(Get-Date -Format o)"
