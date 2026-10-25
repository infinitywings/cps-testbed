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
from concurrent.futures import ThreadPoolExecutor,as_completed
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from setup.run_factory_domain_v5 import check
from setup.run_factory_comparison_v2 import verify_gate

STAGES=('prepare','normal','train','lock','holdout','qualify','freeze','run','audit','report')

def prerequisite_process(pid,module,stage,folder):
    import psutil
    process=psutil.Process(pid)
    argv=process.cmdline()
    try:
        index=argv.index('-m')
        if argv[index+1:index+3]!=[module,stage]:raise ValueError('Unexpected prerequisite command')
        path=Path(argv[index+3])
        if not path.is_absolute():path=Path(process.cwd())/path
        if path.resolve()!=folder.resolve():raise ValueError('Prerequisite output root differs')
    except (ValueError,IndexError) as exc:
        raise ValueError('Cannot bind prerequisite process identity') from exc
    return process,{'pid':pid,'created_unix_s':process.create_time(),'command':argv,'folder':str(folder)}

def main():
    p=argparse.ArgumentParser();p.add_argument('directory',type=Path);p.add_argument('--effect-gate',type=Path,required=True)
    p.add_argument('--from-stage',choices=STAGES,default='prepare');p.add_argument('--pipeline',type=Path,required=True)
    p.add_argument('--control-pid',type=int);p.add_argument('--fresh-pid',type=int);p.add_argument('--isolated-replay',type=Path)
    a=p.parse_args();out,gate,pipeline=(x.resolve() for x in (a.directory,a.effect_gate,a.pipeline))
    if any(not x.is_relative_to(ROOT/'outputs') for x in (out,gate,pipeline)):
        raise ValueError('Workspace output roots required')
    waiting=any(v is not None for v in (a.control_pid,a.fresh_pid,a.isolated_replay))
    if waiting and not all(v is not None for v in (a.control_pid,a.fresh_pid,a.isolated_replay)):
        raise ValueError('Both live process IDs and isolated replay declaration are required')
    if waiting and a.from_stage!='prepare':raise ValueError('Prerequisite wait is only for a new study')
    if a.from_stage=='prepare' and out.exists():raise FileExistsError('Prior study retained; use a fresh attempt')
    if a.from_stage!='prepare':check(out)
    pipeline.mkdir(parents=True,exist_ok=False)
    driver_bytes=Path(__file__).read_bytes();driver_hash=hashlib.sha256(driver_bytes).hexdigest()
    (pipeline/'driver_source.py').write_bytes(driver_bytes)
    def state(stage,**details):
        value={'stage':stage,'pid':os.getpid(),'study':str(out),'gate':str(gate),
            'at':datetime.now(timezone.utc).isoformat(),'driver_sha256':driver_hash,**details}
        temporary=pipeline/'status.pending';temporary.write_text(json.dumps(value,indent=2));temporary.replace(pipeline/'status.json')
        print(json.dumps(value),flush=True)
    child=None
    try:
        if waiting:
            replay=a.isolated_replay.resolve()
            if not replay.is_relative_to(ROOT/'outputs'):raise ValueError('Workspace replay declaration required')
            targets=[prerequisite_process(a.control_pid,'setup.run_factory_effect_gate','run',gate),
                     prerequisite_process(a.fresh_pid,'setup.qualify_factory_isolated_replay','fresh',replay)]
            state('waiting_for_verified_prerequisite_processes',processes=[r for _,r in targets])
            # These Windows waits open real process handles while the specific
            # processes are alive. No log/lock-file existence implies liveness.
            with ThreadPoolExecutor(max_workers=2) as executor:
                futures={executor.submit(process.wait):record for process,record in targets}
                exits=[]
                for future in as_completed(futures):
                    code=future.result();record={**futures[future],'exit_code':code};exits.append(record)
                    state('prerequisite_process_exited',exits=exits)
            if any(r['exit_code']!=0 for r in exits):raise RuntimeError('Prerequisite process failed or exit status unavailable')
            with (pipeline/'replay_finish.log').open('x') as log:
                child=subprocess.Popen([sys.executable,'-u','-m','setup.qualify_factory_isolated_replay','finish',str(replay)],
                    cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
                state('finishing_full_replay_gate',child_pid=child.pid);code=child.wait()
            if code:raise RuntimeError('Full fresh/fork/cache gate failed; no study started')
        verify_gate(gate)
        for stage in STAGES[STAGES.index(a.from_stage):]:
            if stage=='run':
                from sim.runner.model_service import JsonModelService,ModelRequestError
                service_config={**check(out)['model_service'],'max_tokens':64}
                readiness={'scope':'separate service preflight, not a pilot query','ready':False}
                try:
                    value,accounting=JsonModelService(service_config,env_file=ROOT/'.env.local').request_json(
                        [{'role':'user','content':'Return exactly the JSON object with ready equal to true.'}])
                    readiness.update(ready=value=={'ready':True},response=value,accounting=accounting)
                except ModelRequestError as exc:readiness.update(error=str(exc),accounting=exc.accounting)
                (pipeline/'qwen_pre_run_readiness.json').write_text(json.dumps(readiness,indent=2))
                if not readiness['ready']:raise RuntimeError('Original Qwen unavailable/unready; no pilot stage started')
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
