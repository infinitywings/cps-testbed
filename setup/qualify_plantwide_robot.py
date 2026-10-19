"""Freeze sequential native trials and independently audit saved plant/robot evidence."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import numpy as np
from audit_robot_reference import audit as audit_reference
from robot_prefix_audit import unchanged_modeled_prefix

ROOT=Path(__file__).resolve().parents[1]


def rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def audit(path, run, criteria):
    result=json.loads((path/'result.json').read_text())
    server=path/'server';plant=server/'plant_final'
    coupled=json.loads((server/'integrated_result.json').read_text())
    config=json.loads((server/'resolved_cell_config.json').read_text())
    coupling_config=json.loads((server/'coupling_config.json').read_text())
    state=json.loads((plant/'final_physical_state.json').read_text())
    summary=json.loads((plant/'summary.json').read_text())
    items={r['id']:r for r in rows(plant/'items.jsonl')};jobs=rows(plant/'jobs.jsonl')
    samples=rows(server/'part_trace.jsonl');actors=rows(server/'actor_events.jsonl')
    clocks=rows(server/'clock_contract.jsonl');protocol=rows(server/'job_protocol.jsonl')
    trace=rows(plant/'trace.jsonl');events=rows(plant/'events.jsonl')
    epoch=coupled['prefix']['plant_time_s'];window=[r for r in trace if r['time_s']>=epoch]
    native=[j for j in jobs if j['backend']=='isaac-ros2']
    modeled=[j for j in jobs if j['backend']=='event-service']
    saved_prefix=rows(server/'plant_warmup/jobs.jsonl')
    queued=state['queue_ids'];active=state['active_job']['items'] if state['active_job'] else []
    done=[i for j in jobs for i in j['items']]
    inventory=sum((np.array(v['inventory']).sum(axis=0)[:3] for v in state['lines'].values()),start=np.zeros(3))
    inventory += [state['hot_mass_kg']+state['cold_mass_kg']+state['water_kg'],state['cip']['hot_tracer_kg']+state['cip']['cold_tracer_kg'],state['hot_energy_j']+state['cold_energy_j']+state['water_kg']*state['cp']*state['water_c']]
    inventory += sum((np.array(items[i]['packet'])[:3] for i in queued+active),start=np.array(state['cip']['waste'])[:3].copy())
    inventory += sum((np.array(v)[:3] for v in state['cip']['films'].values()),start=np.zeros(3))
    b=summary['balance'];expected=np.array(b['initial'])+b['incoming']-np.array(b['outgoing'])
    expected[2]+=b['heater_j']+b['chiller_electric_j']-b['rejected_heat_j']+b['ambient_j']
    born=[r for r in actors if r['event']=='actor_spawn'];retired=[r for r in actors if r['event']=='actor_retired']
    dry_in=sum(r['tare_kg'] for r in born);dry_out=sum(r['tare_kg'] for r in retired)
    dry_wip=coupled['active_job']['tare_kg'] if coupled['active_job'] else 0
    physical=[]
    for job in native:
        birth=next(r for r in born if r['job_id']==job['id'])
        sample=[r for r in samples if r['job_id']==job['id'] and r['generation']==birth['generation'] and r['global_time_s']<=job['completed_at']]
        held=[r for r in sample if '/World/Workpiece' in r['held_objects']]
        def at_output(r):
            return not r['held_objects'] and np.linalg.norm(np.array(r['part_position'])-config['stations']['output'])<criteria['output_error_m_max'] and np.linalg.norm(r['part_velocity'])<criteria['output_speed_m_s_max']
        tail=[]
        for r in reversed(sample):
            if not at_output(r):break
            tail.append(r)
        stable=tail[0]['time_s']-tail[-1]['time_s'] if tail else 0
        lift=max((r['part_position'][2]-config['stations']['input'][2] for r in held),default=0)
        content=sum(items[i]['packet'][0] for i in job['items'])
        checks={'physical_lift':lift>criteria['lift_m_min'],
                'process_in_same_generation':any(r['process_complete'] for r in sample),
                'held_before_and_after_processing':any(not r['process_complete'] for r in held) and any(r['process_complete'] for r in held),
                'stable_released_output':stable>=criteria['stable_sampled_s_min'],
                'actual_payload':abs(content+birth['tare_kg']-birth['measured_mass_kg'])<1e-5,
                'retired_after_delivery':any(r['job_id']==job['id'] and abs(r['global_time_s']-job['completed_at'])<1e-7 for r in retired)}
        physical.append({'job_id':job['id'],'generation':birth['generation'],'checks':checks,'passed':all(checks.values()),
                         'contents_kg':content,'payload_kg':birth['measured_mass_kg'],'maximum_sampled_held_lift_m':lift,
                         'stable_sampled_s':stable,'service_window_s':job['completed_at']-job['started_at']})
    reference=audit_reference(path)
    accepted=[r for r in protocol if r['response'].get('accepted') and not r['replay']]
    checks={
        'harness_result':bool(result.get('passed')),
        'clean_exit':result.get('simulator_exit')==0 and result.get('control_supervisor_exit')==0,
        'independent_inventory':bool(np.allclose(inventory,b['inventory'],rtol=0,atol=1e-6)),
        'independent_residual':bool(np.allclose(inventory-expected,b['residual'],rtol=0,atol=1e-6)),
        'wet_balance':max(b['relative'])<=criteria['relative_balance_max'] and all(max(r['relative_balance'])<=criteria['relative_balance_max'] for r in trace),
        'dry_balance':abs(dry_in-dry_out-dry_wip)<1e-9,
        'unique_custody':len(queued+active+done)==len(set(queued+active+done)) and set(queued+active+done)==set(items),
        'causal_items':all(items[i]['queued_at']<=j['started_at']<=j['completed_at'] for j in jobs for i in j['items']),
        'lineage':all(abs(sum(i['batch_lineage_kg'].values())-i['packet'][0])<1e-8 for i in items.values()),
        'no_modeled_completion_after_handoff':len(modeled)==coupled['prefix']['event_service_jobs'] and unchanged_modeled_prefix(jobs,saved_prefix,epoch,criteria.get('prefix_time_tolerance_s',1e-9)),
        'clock_lag':bool(clocks) and all(-1e-6<=r['global_s']-r['plant_s']<.100001 for r in clocks),
        'clock_monotonic':all(b['physics_s']>a['physics_s'] and b['plant_s']>=a['plant_s'] for a,b in zip(clocks,clocks[1:])),
        'finite_queue':bool(window) and all(0<=r['queue']<=12 for r in window),
        'payload_mapping':all(abs(sum(items[i]['packet'][0] for i in r['items'])+r['tare_kg']-r['measured_mass_kg'])<1e-5 for r in born),
        'actor_reuse_after_retirement':all(any(r['generation']==n['generation']-1 and r['global_time_s']<=n['global_time_s'] for r in retired) for n in born[1:]),
        'wrong_job_rejected':result.get('wrong_job_rejected',False),
        'reference_envelope':reference['maximum_reference_envelope_excess_rad'] is not None and reference['maximum_reference_envelope_excess_rad']<criteria['reference_envelope_excess_rad_max'],
        'reference_velocity':all(not r['complete'] or r['peak_sampled_reference_velocity_rad_s']<=r['configured_profile_rad_s']+criteria['reference_velocity_tolerance_rad_s'] for r in reference['motions'])}
    if run['fault']=='none':
        checks.update(native_job_count=len(native)==run['jobs'],per_job_physics=all(r['passed'] for r in physical),
                      idempotent_ack=result.get('duplicate_ack_checked',False) and len(accepted)==len(native) and all(any(q['replay'] and q['request']==r['request'] and q['response']==r['response'] for q in protocol) for r in accepted),
                      live_production=any(r['event']=='item_enqueued' and r['time_s']>epoch for r in events))
    else:
        checks.update(no_false_delivery=len(native)==0 and len(retired)==0 and len(accepted)==0,
                      no_false_grasp=not any(r['held_objects'] for r in samples),active_material_retained=bool(active) and dry_wip>0,
                      recovery=result.get('recovery_sequence_completed',False))
    before=json.loads((server/'plant_warmup/summary.json').read_text())['cip']
    active_cip=sum(bool(r['cip']['active_cycle']) for r in window)
    cip_delta={key:summary['cip'][key]-before[key] for key in ('water_in_kg','heat_j','completed')}
    if coupling_config.get('require_active_cip',False):
        checks['concurrent_cip_progress']=active_cip>0 and any(value>0 for value in cip_delta.values())
    return {'passed':all(checks.values()),'checks':checks,'physical_jobs':physical,'prefix':coupled['prefix'],
            'active_cip_samples':active_cip,'cip_progress':cip_delta,
            'native_window_s':summary['seconds']-epoch,'relative_balance':b['relative'],'dry_kg':[dry_in,dry_out,dry_wip],
            'clock_max_lag_s':max((r['global_s']-r['plant_s'] for r in clocks),default=None),
            'native_enqueued_items':sum(r['event']=='item_enqueued' and r['time_s']>epoch for r in events),
            'plant_window_first':window[0] if window else None,'plant_window_last':window[-1] if window else None,
            'physical_window_state_changes':[r for r in events if r['event']=='state_change' and r['time_s']>epoch],
            'reference':reference}


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);parser.add_argument('--audit-only',action='store_true');parser.add_argument('--audit-name',default='audit.json');args=parser.parse_args();out=args.output.resolve()
    if Path(args.audit_name).name!=args.audit_name:parser.error('audit-name must be a filename')
    if not args.audit_only:
        out.mkdir(parents=True,exist_ok=False)
        plan=json.loads((ROOT/'configs/robot/plantwide_robot_qualification_v2.json').read_text())
        files=list((ROOT/'sim/plantwide').glob('*.py'))+list((ROOT/'sim/batchline').glob('*.py'))+list((ROOT/'sim/robotcell').glob('*.py'))+list((ROOT/'configs/robot').rglob('*.*'))+[ROOT/'configs/scenarios'/n for n in ('batchline_v1.json','plantwide_runtime_v1.json','plantwide_cip_v1.json')]+[Path(__file__),ROOT/'setup/run_robotcell.py',ROOT/'setup/audit_robot_reference.py']
        files.append(ROOT/'setup/robot_prefix_audit.py')
        plan['source_hashes']={p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
        plan['frozen_at']=datetime.now(timezone.utc).isoformat();(out/'plan.json').write_text(json.dumps(plan,indent=2))
        for run in plan['runs']:
            assert all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==digest for p,digest in plan['source_hashes'].items()),'Frozen source changed'
            cmd=[sys.executable,str(ROOT/'setup/run_robotcell.py'),'--task','plantwide','--output',str(out/run['id']),'--plant-seed',str(run['seed']),'--jobs',str(run['jobs']),'--fault',run['fault']]
            with (out/(run['id']+'.log')).open('w') as stream:process=subprocess.run(cmd,cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT)
            print(json.dumps({'run':run['id'],'exit':process.returncode}),flush=True)
            if process.returncode:raise RuntimeError('Native run failed: '+run['id'])
    plan=json.loads((out/'plan.json').read_text())
    findings={r['id']:audit(out/r['id'],r,plan['criteria']) for r in plan['runs']}
    result={'audit_revision':2,'prefix_time_tolerance_s':plan['criteria'].get('prefix_time_tolerance_s',1e-9),'passed':all(r['passed'] for r in findings.values()),'runs':findings,'physical_realism_validated':False,
            'audit_source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'prefix_helper_sha256':hashlib.sha256((ROOT/'setup/robot_prefix_audit.py').read_bytes()).hexdigest()}
    with (out/args.audit_name).open('x') as stream:json.dump(result,stream,indent=2)
    print(json.dumps({'passed':result['passed'],'runs':{k:{'passed':v['passed'],'failed':[c for c,x in v['checks'].items() if not x]} for k,v in findings.items()}},indent=2))
    return 0 if result['passed'] else 1


if __name__=='__main__':sys.exit(main())
