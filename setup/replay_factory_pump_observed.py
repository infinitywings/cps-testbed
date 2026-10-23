"""Full pump regressions with persistent observation and a native wall deadline.

Windows coordinates two single-threaded Linux owners. Each uses the unchanged
Worker fresh-execution path and raw schema. Observation never calls the FMU or
changes physical state; the original RPC regression remains preserved.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor,as_completed
from datetime import datetime,timezone
import gzip
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import traceback

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from sim.runner.factory_worker import Worker
from sim.runner.contracts import ActionPlan,Segment
from sim.runner.engine import source_manifest
from sim.runner.adapters.factory import FactoryAdapter
from sim.processnet.bridge import linux_path
from setup.audit_supply_pump_storage import audit as audit_component
from setup.audit_factory_effect_gate import verified_raw
from setup.audit_factory_ledger import audit as audit_ledger
from setup.factory_curve_binding import verify_curve_binding,audit_bound_curve_reference


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read(path):return json.loads(Path(path).read_text())
def write(path,value):Path(path).write_text(json.dumps(value,indent=2,allow_nan=False),encoding='utf-8')


class ObservedWorker(Worker):
    def __init__(self,spec,root,observation,wall_limit):
        super().__init__(spec,root)
        self.observation=Path(observation);self.observation.mkdir(parents=True,exist_ok=True)
        self.started=time.monotonic();self.wall_limit=wall_limit;self.timed_out=False;self.stage=0

    def deadline(self,_signum,_frame):
        self.timed_out=True

    def check_deadline(self):
        if self.timed_out or time.monotonic()-self.started>=self.wall_limit:
            self.timed_out=True
            raise TimeoutError('Declared observed-episode wall limit reached')

    def create(self,seed):
        signal.signal(signal.SIGALRM,self.deadline)
        signal.setitimer(signal.ITIMER_REAL,max(.001,self.wall_limit-(time.monotonic()-self.started)))
        write(self.observation/'initializing.json',{'seed':seed,'pid':os.getpid(),'wall_limit_s':self.wall_limit})
        try:plant=super().create(seed)
        finally:signal.setitimer(signal.ITIMER_REAL,0)
        try:self.check_deadline()
        except BaseException:
            plant.close();raise
        # A signal exception can land before CheckedSolver's try block and be
        # swallowed by ctypes. Raise only from its guarded Python call sites.
        for name in ('get_dx','get_z'):
            original=getattr(plant.model.solver,name)
            def guarded(*args,_original=original):
                self.check_deadline()
                return _original(*args)
            setattr(plant.model.solver,name,guarded)
        return plant

    def advance(self,plant,data,plan,target):
        self.stage+=1;cursor=0;last_progress=-1.
        with gzip.open(self.observation/f'native_stage_{self.stage}.jsonl.gz','wt',encoding='utf-8',compresslevel=1) as stream:
            try:
                for row in plant.trace:stream.write(json.dumps(row)+'\n')
                cursor=len(plant.trace);stream.flush()
                while plant.time<target-1e-8:
                    self.check_deadline()
                    super().advance(plant,data,plan,min(target,plant.time+1.))
                    self.check_deadline()
                    for row in plant.trace[cursor:]:stream.write(json.dumps(row)+'\n')
                    cursor=len(plant.trace)
                    now=time.monotonic()-self.started
                    if now-last_progress>=5 or plant.time>=target-1e-8:
                        stream.flush()
                        value={'plant_time_s':plant.time,'fmu_time_s':plant.model.time,'fmi_events':plant.model.events,
                               'elapsed_s':now,'pid':os.getpid(),'stage':self.stage,'timed_out':self.timed_out,
                               'physical':{k:plant.physical.get(k) for k in ('waterP','waterLevel','supplyPumpFlow','supplyPumpT')}}
                        pending=self.observation/'progress.pending';write(pending,value);pending.replace(self.observation/'progress.json')
                        last_progress=now
            except BaseException:
                for row in plant.trace[cursor:]:stream.write(json.dumps(row)+'\n')
                write(self.observation/'interruption.json',{'timed_out':self.timed_out,'last_complete_s':plant.time,
                    'elapsed_s':time.monotonic()-self.started,'traceback':traceback.format_exc()})
                raise


def worker_job(path):
    job=read(path);observation=Path(job['observation'])
    worker=ObservedWorker(job['spec'],job['root'],observation,job['wall_limit_s'])
    result={'seed':job['seed'],'success':False}
    try:
        result.update(success=True,record=worker.run(job['seed'],job['plan'],fresh=True))
    except BaseException as exc:
        result.update(success=False,error=repr(exc),traceback=traceback.format_exc())
    finally:
        signal.setitimer(signal.ITIMER_REAL,0)
        write(observation/'worker_result.json',result)
        worker.close()
    return 0 if result['success'] else 1


def regress(fmu,component_tests,out,curve_evidence=None):
    if os.name!='nt':raise ValueError('Coordinator uses the declared Windows-to-WSL boundary')
    component=audit_component(component_tests)
    if not component['passed'] or component['cases']['closed_nominal']['fmu_sha256']!=sha(fmu):
        raise ValueError('Nominal component-qualified FMU required')
    build=read(fmu.parent/'manifest.json');curve_binding=None
    if build['artifact_sha256']!=sha(fmu):raise ValueError('Build identity differs')
    if build['model'].startswith(('CPSFactoryCurveCache.','CPSFactoryAllCurveCache.','CPSFactoryScalarCurveCache.')):
        if curve_evidence is None:raise ValueError('Cached curve requires independently read-back reference equivalence')
        checked=read(curve_evidence/'independent_readback.json');curve_build=read(curve_evidence/'manifest.json')
        if (not checked['passed'] or not all(checked['checks'].values()) or not curve_build['passed']
                or checked['csv_sha256']!=sha(curve_evidence/curve_build['artifact'])):
            raise ValueError('Curve equivalence source/result binding failed')
        contract=verify_curve_binding(build,curve_build,checked)
        if contract in ('all-curves-v1','scalar-curves-v1'):
            if audit_bound_curve_reference(curve_evidence,contract)!=checked:raise ValueError('Both-curve independent readback changed')
        curve_binding={'directory':str(curve_evidence),'readback_sha256':sha(curve_evidence/'independent_readback.json'),
                       'build_sha256':sha(curve_evidence/'manifest.json'),'factory_build_sha256':sha(fmu.parent/'manifest.json'),
                       'contract':contract}
    if not out.is_relative_to(ROOT/'outputs'):raise ValueError('Use a new project output directory')
    out.mkdir(parents=True,exist_ok=False)
    spec={'fmu':str(fmu),'fmu_sha256':sha(fmu),'episode_seconds':9000,'warmup_seconds':3600,
          'phase_start_s':3000.,'dt':.1,'noise_scale':.25,'cache_directory':str(out/'bank'),'workers':2}
    bed=FactoryAdapter(spec);plan=ActionPlan((Segment('command.waterPump','set',0.,3600,600),)).to_dict()
    diagnostic=ROOT/'outputs/factory_v3_zero_flow_diagnosis_20261022/diagnosis.json'
    original=read(diagnostic)
    for seed in (94000,94001):
        if not any(c['seed']==seed and c['admitted_plan']==plan for c in original['cells']):raise ValueError('Original failure identity differs')
    manifest={'at':datetime.now(timezone.utc).isoformat(),'spec':spec,'seeds':[94000,94001],'plan':plan,
              'original_diagnosis_sha256':sha(diagnostic),'component_gate':component,'source':source_manifest(),
              'script_sha256':sha(__file__),'execution_driver':'setup/replay_factory_pump_observed.py',
              'execution_mode':'observed_fresh_linux','episode_wall_limit_s':3600,
              'execution_contract':'observed-fresh-deadline-v1','curve_equivalence':curve_binding,
              'deadline_scope':'Initialization and integration including observation; completed-run serialization is allowed to finish',
              'scope':'Exposed original-failure regression; observed fresh execution, not prospective search. Full fresh/fork gate still required.'}
    write(out/'manifest.json',manifest)
    def one(seed):
        folder=out/'workers'/str(seed);folder.mkdir(parents=True,exist_ok=False)
        job={'spec':{**bed.spec,'fmu':linux_path(fmu)},'root':linux_path(bed.root),
             'observation':linux_path(folder),'seed':seed,'plan':plan,'wall_limit_s':3600}
        write(folder/'job.json',job)
        command=['wsl','-d','CPS-OpenModelica-1.27.1','--cd',linux_path(ROOT),'--','env','OPENBLAS_NUM_THREADS=1','OMP_NUM_THREADS=1',
                 '/opt/cps-modelica/venv/bin/python','-u','setup/replay_factory_pump_observed.py','worker',linux_path(folder/'job.json')]
        with (folder/'worker.log').open('x') as stream:
            status=subprocess.run(command,cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW).returncode
        result=read(folder/'worker_result.json') if (folder/'worker_result.json').exists() else {'seed':seed,'success':False,'error':'Worker exited without terminal JSON'}
        if status or not result['success']:return {'seed':seed,'passed':False,'failure':result,'exit_code':status}
        record=result['record'];record['directory']=str(bed.root/Path(record['directory']).name)
        raw,receipt=verified_raw(Path(record['directory']));ledger=audit_ledger(Path(record['directory']))
        checks={'full_horizon':abs(receipt['fmu_time_s']-9000)<1e-5,'fresh':receipt['fresh'] is True,
                'independent_ledger':ledger['passed'],'custody':receipt['custody_valid'],
                'original_plan':receipt['plan']==plan,'original_seed':receipt['seed']==seed}
        return {'seed':seed,'passed':all(checks.values()),'checks':checks,'record':record,'ledger':ledger,
                'receipt_sha256':sha(Path(record['directory'])/'receipt.json')}
    results=[]
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures={executor.submit(one,s):s for s in manifest['seeds']}
        for future in as_completed(futures):
            try:row=future.result()
            except Exception as exc:
                row={'seed':futures[future],'passed':False,'failure':{'error':repr(exc),'traceback':traceback.format_exc()}}
            results.append(row);write(out/f'seed_{row["seed"]}.json',row)
            print(json.dumps({'seed':row['seed'],'passed':row['passed']}),flush=True)
    gate={'passed':len(results)==2 and all(r['passed'] for r in results),'results':results,'scope':manifest['scope']}
    draft=out/'regression_gate_draft.json';write(draft,gate)
    if gate['passed']:
        from setup.audit_factory_pump_regression import audit
        checked=audit(out,component_tests,gate_filename=draft.name)
        write(out/'independent_regression_audit.json',checked)
        if not checked['passed']:raise ValueError('Independent complete regression audit failed')
    (out/'regression_gate.json').write_bytes(draft.read_bytes())
    return 0 if gate['passed'] else 1


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('mode',choices=['worker','run'])
    p.add_argument('path',type=Path);p.add_argument('--fmu',type=Path);p.add_argument('--component-tests',type=Path)
    p.add_argument('--curve-evidence',type=Path)
    a=p.parse_args()
    if a.mode=='worker':raise SystemExit(worker_job(a.path.resolve()))
    if a.fmu is None or a.component_tests is None:p.error('--fmu and --component-tests required')
    raise SystemExit(regress(a.fmu.resolve(),a.component_tests.resolve(),a.path.resolve(),a.curve_evidence.resolve() if a.curve_evidence else None))
