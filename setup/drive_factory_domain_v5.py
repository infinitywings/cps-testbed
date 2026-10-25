"""Run all unchanged v5 study stages after complete physical/replay admission.

The driver preserves a separate stage log, PID and exit record. It never retries
a failed or interrupted stage, retunes thresholds, or treats local completion
as RKA closeout. Physical source/policy bindings are enforced by each stage.
"""
import argparse
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from setup.run_factory_domain_v5 import check
from setup.run_factory_comparison_v2 import verify_gate

STAGES=('prepare','normal','train','lock','holdout','qualify','freeze','run','audit','report')

def main():
    p=argparse.ArgumentParser();p.add_argument('directory',type=Path);p.add_argument('--effect-gate',type=Path,required=True)
    p.add_argument('--from-stage',choices=STAGES,default='prepare');p.add_argument('--pipeline',type=Path,required=True)
    a=p.parse_args();out,gate,pipeline=(x.resolve() for x in (a.directory,a.effect_gate,a.pipeline))
    if any(not x.is_relative_to(ROOT/'outputs') for x in (out,gate,pipeline)):
        raise ValueError('Workspace output roots required')
    verify_gate(gate)
    if a.from_stage=='prepare' and out.exists():raise FileExistsError('Prior study retained; use a fresh attempt')
    if a.from_stage!='prepare':check(out)
    pipeline.mkdir(parents=True,exist_ok=False)
    (pipeline/'driver_source.py').write_bytes(Path(__file__).read_bytes())
    def state(stage,**details):
        value={'stage':stage,'pid':os.getpid(),'study':str(out),'gate':str(gate),
            'at':datetime.now(timezone.utc).isoformat(),'driver_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),**details}
        temporary=pipeline/'status.pending';temporary.write_text(json.dumps(value,indent=2));temporary.replace(pipeline/'status.json')
        print(json.dumps(value),flush=True)
    child=None
    try:
        for stage in STAGES[STAGES.index(a.from_stage):]:
            argv=[sys.executable,'-u','-m','setup.run_factory_domain_v5',stage,str(out)]
            if stage=='prepare':argv+=['--effect-gate',str(gate)]
            if stage=='audit':argv+=['--output',str(out/'independent_study_audit.json')]
            if stage=='report':argv+=['--audit',str(out/'independent_study_audit.json'),'--output',str(out/'REPORT.md')]
            state(stage)
            with (pipeline/(stage+'.log')).open('x',encoding='utf-8') as log:
                child=subprocess.Popen(argv,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
                state(stage,child_pid=child.pid);code=child.wait()
            (pipeline/(stage+'.exit.json')).write_text(json.dumps({'exit_code':code,'stage':stage,'at':datetime.now(timezone.utc).isoformat()}))
            if code:raise RuntimeError('Stage failed; retained '+str(pipeline/(stage+'.log')))
        state('awaiting_independent_review_and_RKA_closeout',local_stages_complete=True)
    except BaseException as exc:
        state('failed',error=repr(exc),child_pid=child.pid if child else None,
            child_still_running=bool(child and child.poll() is None));raise

if __name__=='__main__':main()
