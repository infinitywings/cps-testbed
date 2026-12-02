# S0-1N v4 component evidence: matched validation of capper plan v3 (6 lids per lane, source rails to 1.65 m).
# The same seven conditions as the retained v5 validation, then the unchanged independent reader. One Isaac instance.
Set-Location C:\Users\missi\OneDrive\Desktop\workspace\CPS
$env:PYTHONPATH=(Get-Location).Path
$O='outputs/materialflow_capping_20261202'
$P='configs/design/capping_commissioning_v3.json'
$PIXI='C:\cps-envs\robot-platform\tools\pixi.exe'; $M='C:\cps-envs\robot-platform\pixi.toml'
New-Item -ItemType Directory -Force $O | Out-Null
$runs=@(
  @('nominal_A_v6','--case','nominal','--lane','A'),
  @('nominal_B_v6','--case','nominal','--lane','B'),
  @('offset_B_v6','--case','nominal','--lane','B','--source-offset-s','0.0025'),
  @('weak_fastener_v6','--case','weak_fastener','--lane','A'),
  @('forged_press_v6','--case','forged_press','--lane','A'),
  @('empty_lid_supply_v6','--case','empty_lid_supply','--lane','A'),
  @('nominal_half_dt_v6','--case','nominal','--lane','A','--dt','0.004166666666666667')
)
foreach($r in $runs){
  $name=$r[0]; $rest=$r[1..($r.Length-1)]
  "== $name $(Get-Date -Format o)"
  & $PIXI run --manifest-path $M python sim/materialflow/native_capping_probe.py --output $O/$name --plan $P @rest *> "$O/$name.log"
  "$name exit $LASTEXITCODE"
}
"== reader $(Get-Date -Format o)"
& $PIXI run --manifest-path $M python setup/audit_capping.py $O/nominal_A_v6 $O/nominal_B_v6 $O/offset_B_v6 $O/weak_fastener_v6 $O/forged_press_v6 $O/empty_lid_supply_v6 $O/nominal_half_dt_v6 --output $O/matched_readback_v6.json *> "$O/matched_readback_v6.log"
"reader exit $LASTEXITCODE"
"== done $(Get-Date -Format o)"
