"""Externally bounded20s FMI source control on an exact frozen exported model."""
import argparse
import csv
import ctypes
import hashlib
import json
import multiprocessing
import os
from pathlib import Path
import shutil
import sys
import time
import traceback

ROOT=Path(__file__).resolve().parents[1]


def sha(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def worker(out,plan):
    from sim.materialflow.wet_source_owner import WetSourceOwner,FIELDS
    out=Path(out);owner=None;result={'completed':False,'physical_endpoints':None};started=time.monotonic()
    wire={'notifications':0,'last_time_s':None,'monotonic_time':True}
    with (out/'native.log').open('x') as log:
        sys.stdout.flush();sys.stderr.flush();os.dup2(log.fileno(),1);os.dup2(log.fileno(),2)
        try:
            for name,digest in plan['python_source_sha256'].items():
                if sha(ROOT/name)!=digest:raise ValueError('Worker source changed: '+name)
            owner=WetSourceOwner(plan['fmu'],plan['fmu_sha256'],plan['model'],max_internal_steps=plan['max_internal_calls'],
                max_order=plan['maximum_bdf_order'],stability_detection=plan['stability_limit_detection'],
                nominal_source=plan['nominal_source'],integration_mode=plan['integration_mode'],
                radau_jacobian=plan['radau_jacobian'],jacobian_relative_step=plan['jacobian_relative_step'])
            (out/'initial_metadata.json').write_text(json.dumps(owner.metadata(),indent=2)+'\n')
            if owner.model.internal_master:
                owner.model.internal_master.progress_hook=lambda record:(out/'internal_progress.json').write_text(json.dumps(record)+'\n')
            if plan['integration_mode'] in ('internal','radau'):
                original=owner.model.fmu.completedIntegratorStep
                def observed_completed():
                    t=owner.model.time
                    if wire['last_time_s'] is not None and t<wire['last_time_s']:wire['monotonic_time']=False
                    wire['notifications']+=1;wire['last_time_s']=t
                    return original()
                owner.model.fmu.completedIntegratorStep=observed_completed
            if plan['transient_error_probe']:
                from sim.materialflow.wet_transient_probe import run
                result.update(run(owner,out))
                return
            if plan['rhs_probe_only']:
                from sim.processnet.rhs_probe import probe
                (out/'rhs_probe.json').write_text(json.dumps(probe(owner.model),indent=2,allow_nan=False)+'\n')
                result['diagnostic_completed']=True
                return
            with (out/'source_res.csv').open('x',newline='',buffering=1) as stream:
                writer=csv.DictWriter(stream,fieldnames=['time',*FIELDS]);writer.writeheader();writer.writerow(owner.read())
                with (out/'internal_requests.jsonl').open('x',buffering=1) as protocol:
                    for tick in range(1,201):
                        row=owner.step()
                        if abs(row['time']-tick*.1)>1e-8:raise ValueError('Noncanonical source clock')
                        writer.writerow(row)
                        if owner.model.internal_master:
                            observed=owner.model.internal_master.metadata()
                            if not wire['monotonic_time'] or wire['notifications']!=observed['completed_notifications_total']:
                                raise RuntimeError('Independent FMI callback wire count/clock differs')
                            protocol.write(json.dumps({'tick':tick,'time_s':row['time'],'master':observed,'wire':dict(wire)})+'\n')
                        if tick%10==0:(out/'progress.json').write_text(json.dumps({'samples':tick,'sim_s':row['time']})+'\n')
            result.update(completed=True,samples=200,final_time_s=owner.model.time,metadata=owner.metadata())
        except BaseException as exc:
            result.update(error=repr(exc),traceback=traceback.format_exc());traceback.print_exc()
        finally:
            if owner:
                try:
                    if owner.model.integration_mode=='radau':
                        result['solver_diagnostics']=owner.model.internal_driver.diagnostics()
                        (out/'radau_trial_diagnostic.json').write_text(json.dumps(owner.model.internal_driver.trial_diagnostics(),indent=2,allow_nan=False)+'\n')
                    else:
                        from sim.processnet.cvode_diagnostics import snapshot
                        result['solver_diagnostics']=snapshot(owner.model)
                    result['metadata']=owner.metadata()
                except BaseException as exc:result['diagnostic_error']=repr(exc)
                try:owner.close()
                except BaseException as exc:
                    result.update(completed=False,close_error=repr(exc))
            result['wall_s']=time.monotonic()-started
            result['callback_wire']=wire
            (out/'result.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
            sys.stdout.flush();sys.stderr.flush();ctypes.CDLL(None).fflush(None)


def main():
    p=argparse.ArgumentParser();p.add_argument('--build',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--wall-seconds',type=int,default=90);p.add_argument('--rhs-probe-only',action='store_true')
    p.add_argument('--max-order',type=int,choices=[2,5],default=5)
    p.add_argument('--stability-detection',action='store_true')
    p.add_argument('--transient-error-probe',action='store_true')
    p.add_argument('--nominal-source',choices=['runtime','xml'],default='runtime')
    p.add_argument('--max-internal-steps',type=int,choices=[20000,25000],default=20000)
    p.add_argument('--integration-mode',choices=['legacy','internal','radau'],default='legacy')
    p.add_argument('--radau-jacobian',choices=['adaptive','bounded','reset'],default='adaptive')
    p.add_argument('--jacobian-relative-step',type=float,choices=[2**-26,2**-27],default=2**-26)
    a=p.parse_args();base=a.build.resolve();out=a.output.resolve()
    if a.max_order==2 and a.stability_detection:p.error('Separate order2 and selective stability controls')
    if a.transient_error_probe and (a.rhs_probe_only or a.max_order!=2):
        p.error('The preregistered short transient diagnostic requires BDF2 and excludes initial-point probing')
    if a.transient_error_probe and a.integration_mode!='legacy':p.error('Legacy error observer is not an internal-step observer')
    if a.integration_mode=='radau' and a.stability_detection:p.error('CVODE stability detector does not apply to Radau')
    if a.integration_mode=='radau' and a.max_order!=5:p.error('Do not pass BDF order controls to Radau')
    if a.radau_jacobian!='adaptive' and a.integration_mode!='radau':p.error('Bounded Radau Jacobian requires Radau mode')
    if a.radau_jacobian!='bounded' and a.jacobian_relative_step!=2**-26:p.error('Explicit relative-step control applies only to the fixed bounded policy')
    if not base.is_relative_to(ROOT/'outputs') or not out.is_relative_to(ROOT/'outputs') or out.exists() or not 30<=a.wall_seconds<=1800:
        raise ValueError('Scoped frozen export and fresh bounded output required')
    build=json.loads((base/'manifest.json').read_text());fmu=base/build['artifact']
    if not build['passed'] or build['export_mode']!='FMI2-me' or sha(fmu)!=build['artifact_sha256']:raise ValueError('Exact successful ME export required')
    if build['model']!='CPSWetDiagnostics.SourceWaterBuildingsPTEquilibrated':raise ValueError('Initial owner scope is the fixed water-source model')
    if sha(base/'CPSProcess.mo')!=build['source_sha256']:raise ValueError('Primary source snapshot changed')
    receipt=out.with_name(out.name+'_bounded_receipt.json')
    if receipt.exists():raise ValueError('Preserve prior ownership receipt')
    out.mkdir(parents=True,exist_ok=False)
    shutil.copyfile(base/'CPSProcess.mo',out/'CPSProcess.mo')
    sources={}
    for name,digest in build['extra_source_sha256'].items():
        if sha(base/name)!=digest:raise ValueError('Frozen physical source changed')
        shutil.copyfile(base/name,out/name);sources[name]=digest
    python_sources={}
    for name in ['setup/check_wet_source_me.py','sim/materialflow/wet_source_owner.py','sim/materialflow/finite_feed_step_budget.py',
        'sim/materialflow/finite_feed.py','sim/materialflow/wet_worker.py','sim/processnet/model_exchange.py','sim/processnet/fmi.py','sim/processnet/state_domains.py',
        'sim/processnet/cvode_diagnostics.py','sim/processnet/rhs_probe.py','sim/materialflow/wet_transient_probe.py',
        'sim/processnet/state_nominals.py','sim/processnet/internal_steps.py','sim/processnet/radau_driver.py','sim/processnet/bounded_jacobian.py']:
        path=ROOT/name;python_sources[name]=sha(path);target=out/'source'/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,target)
    plan={'model':build['model'],'fmu':str(fmu),'fmu_sha256':sha(fmu),'python_source_sha256':python_sources,
        'end_s':20,'dt':.1,'solver_tolerance':1e-9,'max_step_s':.02,
        'max_cvode_steps':None if a.integration_mode=='radau' else a.max_internal_steps,'max_internal_calls':a.max_internal_steps,
        'rhs_probe_only':a.rhs_probe_only,'maximum_bdf_order':None if a.integration_mode=='radau' else a.max_order,
        'transient_error_probe':a.transient_error_probe,
        'nominal_source':a.nominal_source,
        'integration_mode':a.integration_mode,
        'radau_jacobian':a.radau_jacobian,'jacobian_relative_step':a.jacobian_relative_step,
        'stability_limit_detection':a.stability_detection,'whole_testbed_qualified':False}
    if a.transient_error_probe:plan['diagnostic_schedule']='20 exact owner.step(.1) startup calls, then2.001..2.050s targets in.001s increments; diagnostic only'
    (out/'plan.json').write_text(json.dumps(plan,indent=2)+'\n')
    record={'status':'running','wall_limit_s':a.wall_seconds,
        'scope':'FMI2 transient error diagnostic only' if a.transient_error_probe else
            ('FMI2 initial-point diagnostic only' if a.rhs_probe_only else 'FMI2 ModelExchange source control only'),
        'source_sha256':sources,'whole_testbed_qualified':False}
    process=multiprocessing.get_context('spawn').Process(target=worker,args=(str(out),plan));started=time.monotonic();process.start()
    record['pid']=process.pid;receipt.write_text(json.dumps(record,indent=2)+'\n');process.join(a.wall_seconds);expired=process.is_alive()
    if expired:
        process.terminate();process.join(10)
        if process.is_alive():process.kill();process.join(10)
    if process.is_alive():raise RuntimeError('Owned FMI worker did not stop')
    result=json.loads((out/'result.json').read_text()) if (out/'result.json').is_file() else None
    completed=not expired and process.exitcode==0 and result is not None and result.get('completed') is True
    record.update(status='wall_budget_exhausted' if expired else 'terminal',exit_code=process.exitcode,wall_s=time.monotonic()-started)
    receipt.write_text(json.dumps(record,indent=2)+'\n')
    manifest={'passed':completed,'model':build['model'],'source_sha256':sha(out/'CPSProcess.mo'),
        'extra_source_sha256':sources,'export_mode':'FMI2-me-CVODE-source-control','artifact':'source_res.csv',
        'artifact_sha256':sha(out/'source_res.csv') if (out/'source_res.csv').is_file() else None,
        'fmu_sha256':plan['fmu_sha256'],'solver_tolerance':1e-9,'maximum_internal_step_s':.02,
        'maximum_cvode_steps_per_output':None if a.integration_mode=='radau' else a.max_internal_steps,
        'maximum_internal_calls_per_output':a.max_internal_steps,'whole_testbed_qualified':False}
    manifest['maximum_bdf_order']=plan['maximum_bdf_order']
    manifest['stability_limit_detection']=a.stability_detection
    manifest['nominal_source']=a.nominal_source
    manifest['integration_mode']=a.integration_mode
    manifest['radau_jacobian']=a.radau_jacobian
    if a.integration_mode=='radau':manifest['export_mode']='FMI2-me-Radau-source-control'
    if a.rhs_probe_only:manifest['export_mode']='FMI2-me-initial-RHS-diagnostic-only'
    if a.transient_error_probe:
        manifest.update(export_mode='FMI2-me-transient-error-diagnostic-only',artifact='transient_prefix.csv',
            artifact_sha256=sha(out/'transient_prefix.csv') if (out/'transient_prefix.csv').is_file() else None)
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');print(json.dumps(record,indent=2));print(json.dumps(manifest,indent=2))
    diagnostic_completed=(a.rhs_probe_only or a.transient_error_probe) and not expired and process.exitcode==0 and result is not None and result.get('diagnostic_completed') is True
    raise SystemExit(0 if completed or diagnostic_completed else 1)


if __name__=='__main__':main()
