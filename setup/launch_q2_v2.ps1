# Q2 v2 (docs/PLAN_NEXT_STEPS_20261109_EN.md, phase Q2): prepare -> normal -> qualify -> train -> freeze; run is a separate step.
param([ValidateSet('pre_run','run')][string]$Step='pre_run')
Set-Location C:\Users\missi\OneDrive\Desktop\workspace\CPS
$S = 'outputs/q2_comparison_v2'
$venv = '.venv/Scripts/python.exe'; $gdn = 'C:/cps-envs/gdn/Scripts/python.exe'
function Invoke-Stage($py, $stage) {
    $extra = @(); if ($stage -eq 'prepare') { $extra = @('--version', '2') }
    & $py setup/run_q2_comparison.py $stage $S @extra *> "outputs/q2_comparison_v2_$stage.log"
    "$stage exit $LASTEXITCODE"
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
if ($Step -eq 'pre_run') {
    Invoke-Stage $venv 'prepare'; Invoke-Stage $venv 'normal'; Invoke-Stage $venv 'qualify'
    Invoke-Stage $gdn 'train'; Invoke-Stage $gdn 'freeze'
} else { Invoke-Stage $gdn 'run' }
