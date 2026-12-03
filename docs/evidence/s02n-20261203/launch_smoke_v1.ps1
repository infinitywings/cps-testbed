# S0-2N development smoke (not evidence): forced release on the first order A000, two orders, unadmitted. One Isaac instance.
Set-Location C:\Users\missi\OneDrive\Desktop\workspace\CPS
$env:PYTHONPATH=(Get-Location).Path
$O='outputs/s02n_20261203'
$PIXI='C:\cps-envs\robot-platform\tools\pixi.exe'; $M='C:\cps-envs\robot-platform\pixi.toml'
"== smoke $(Get-Date -Format o)"
& $PIXI run --manifest-path $M python sim/materialflow/native_robot_cycle.py `
  --output $O/smoke_v1 --case weak_closure --inspection-profile configs/design/q502_retention_v9.json `
  --unload-profile configs/design/robot_unloading_v3.json --plan configs/design/robot_packaging_commissioning_v3.json --surface-rest-off --scrap-tray-exchange `
  --drop-recovery $O/dev_drop_A000.json --development-unadmitted --record-period-s 0.5 --record-after-s 150 --record-before-s 330 `
  --order-count 2 --maximum-sim-s 900 --maximum-wall-s 9000 *> "$O/smoke_v1.log"
"smoke exit $LASTEXITCODE"
"== done $(Get-Date -Format o)"
