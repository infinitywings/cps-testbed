"""Sequential v2 stages after an already-finished effect gate.

Starts no duplicate effect process. Every stage exits on failure and keeps its log.
RKA review/ingestion is deliberately an agent closeout after local evidence exists.
"""
import argparse
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time
ROOT=Path(__file__).resolve().parents[1]


def main():
    p=argparse.ArgumentParser();p.add_argument('directory',type=Path);p.add_argument('--effect-gate',type=Path,required=True)
    p.add_argument('--from-stage',choices=['replay','prepare','normal','train','qualify','freeze','run','audit','report'],default='replay')
    a=p.parse_args();out=a.directory.resolve();gate=a.effect_gate.resolve()
    if not out.is_relative_to(ROOT/'outputs') or not gate.is_relative_to(ROOT/'outputs'):raise ValueError('Use workspace output directories')
    effect=json.loads((gate/'effect_gate.json').read_text())
    if not effect['passed']:raise ValueError('Effect gate has not passed; do not launch study stages')
    suite='setup/run_factory_comparison_v2.py';auditor='setup/audit_factory_comparison_v2.py';reporter='setup/report_factory_comparison_v2.py'
    if (out/'design.json').exists():
        design=json.loads((out/'design.json').read_text());policy=design.get('calibration_policy')
        if policy:
            if policy['contract']['id']!='finite_calibration_envelope_v1':raise ValueError('Unknown declared calibration policy')
            if a.from_stage in ('replay','prepare'):raise ValueError('Prepare calibration amendment explicitly, then start at normal')
            suite='setup/run_factory_calibration_v3.py';auditor='setup/audit_factory_calibration_v3.py';reporter='setup/report_factory_calibration_v3.py'
    control=ROOT/'outputs'/('pipeline-'+out.name+'-'+str(time.time_ns()));control.mkdir(exist_ok=False)
    python=sys.executable
    stages=[
        ('replay',['setup/run_factory_effect_gate.py','replay',str(gate)]),
        ('prepare',[suite,'prepare',str(out),'--effect-gate',str(gate)]),
        ('normal',[suite,'normal',str(out)]),
        ('train',[suite,'train',str(out)]),
        ('qualify',[suite,'qualify',str(out)]),
        ('freeze',[suite,'freeze',str(out)]),
        ('run',[suite,'run',str(out)]),
        ('audit',[auditor,str(out),'--output',str(out/'audit_v2.json')]),
        ('report',[reporter,str(out),'--audit',str(out/'audit_v2.json'),'--output',str(out/'REPORT.md')]),
    ]
    index=next(i for i,(name,_) in enumerate(stages) if name==a.from_stage)
    def state(stage,**details):
        record={'stage':stage,'pid':os.getpid(),'updated_at':datetime.now(timezone.utc).isoformat(),
                'study':str(out),'effect_gate':str(gate),**details}
        pending=control/'status.pending';pending.write_text(json.dumps(record,indent=2));pending.replace(control/'status.json')
        print(json.dumps(record),flush=True)
    child=None
    try:
        for name,args in stages[index:]:
            state(name)
            with (control/(name+'.log')).open('x',encoding='utf-8') as log:
                child=subprocess.Popen([python,'-u',*args],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
                state(name,child_pid=child.pid)
                code=child.wait()
            if code:raise RuntimeError(name+' failed; retained log '+str(control/(name+'.log')))
            (control/(name+'.complete.json')).write_text(json.dumps({'stage':name,'exit_code':code,'at':datetime.now(timezone.utc).isoformat()}))
        state('awaiting_archive_and_RKA_closeout',local_pipeline_complete=True)
    except BaseException as exc:
        state('failed',error=repr(exc),child_pid=child.pid if child else None,
              child_still_running=bool(child and child.poll() is None));raise


if __name__=='__main__':main()
