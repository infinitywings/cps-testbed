"""Continue already-declared study stages as prerequisites finish; no retuning."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import subprocess
import sys
import time
ROOT=Path(__file__).resolve().parents[1]


def main():
    p=argparse.ArgumentParser();p.add_argument('directory',type=Path);a=p.parse_args();out=a.directory.resolve()
    if not out.is_relative_to(ROOT/'outputs'):raise ValueError('Study must be in workspace outputs')
    state_path=out/'pipeline_status.json'
    if state_path.exists():raise FileExistsError('Do not overwrite an existing pipeline record')
    def state(stage,**fields):
        value={'stage':stage,'updated_at':datetime.now(timezone.utc).isoformat(),**fields}
        pending=out/'pipeline_status.pending';pending.write_text(json.dumps(value,indent=2));pending.replace(state_path)
        print(json.dumps(value),flush=True)
    def wait_for(path,failures):
        while True:
            for failure in failures:
                if failure.exists():raise RuntimeError('Prerequisite failure retained at '+str(failure))
            if path.exists():
                try:return json.loads(path.read_text())
                except json.JSONDecodeError:pass
            time.sleep(30)
    python='C:/cps-envs/gdn/Scripts/python.exe'
    def execute(stage,args):
        state(stage)
        with (out/(stage+'.log')).open('x',encoding='utf-8') as log:
            result=subprocess.run([python,*args],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
        if result.returncode:raise RuntimeError(stage+' exited '+str(result.returncode))
    try:
        state('waiting_for_normal_data')
        wait_for(out/'normal_manifest.json',[out/'normal_failure.json'])
        execute('train',['setup/run_factory_comparison.py','train',str(out)])
        state('waiting_for_full_replay_gate')
        gate=wait_for(ROOT/'outputs/factory_runner_prefix_full_v1/audit.json',[])
        if not gate['passed']:raise RuntimeError('Full replay gate failed; no comparison launched')
        execute('freeze',['setup/run_factory_comparison.py','freeze',str(out)])
        execute('run',['setup/run_factory_comparison.py','run',str(out)])
        execute('audit',['setup/audit_factory_comparison.py',str(out),'--output',str(out/'audit_v1.json')])
        state('ready_for_review',audit_passed=True)
    except BaseException as exc:
        state('pipeline_failed',error=repr(exc));raise


if __name__=='__main__':main()
