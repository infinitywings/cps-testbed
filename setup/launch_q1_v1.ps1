# Q1 v1 (docs/PLAN_NEXT_STEPS_20261109_EN.md, phase Q): prepare -> qualify -> freeze; run is a separate step.
param([ValidateSet('pre_run','run')][string]$Step='pre_run')
Set-Location C:\Users\missi\OneDrive\Desktop\workspace\CPS
$S = 'outputs/q1_faults_v1b'
$venv = '.venv/Scripts/python.exe'
function Invoke-Stage($stage) {
    & $venv setup/run_q1_faults.py $stage $S *> "outputs/q1_faults_v1b_$stage.log"
    "$stage exit $LASTEXITCODE"
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
if ($Step -eq 'pre_run') { Invoke-Stage 'prepare'; Invoke-Stage 'qualify'; Invoke-Stage 'freeze' } else { Invoke-Stage 'run' }
