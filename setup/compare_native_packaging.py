"""Extract the admitted feedback-to-physical-effect path from audited episodes."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path


def load(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def summarize(folder):
    m=load(folder/'manifest.json');r=load(folder/'result.json');dt=m['plan']['physics_dt_s'];base=m['plan']['clock_ticks_per_second']
    txs=load(folder/'physical_transfers.json');retainers=load(folder/'retainer_events.json');changes=load(folder/'command_override_events.json')
    lanes={}
    for L in m['plan']['lanes']:
        uid=L+'000';claim=r['capper_claims'][L][uid];lid=claim['lid_id'];proof=r['pick_proofs'][uid]
        arrivals={tx['receiver']:tx['received_tick']/base for tx in txs.values() if tx['item_id']==uid and tx['received_tick'] is not None}
        formed=next((e['frame']*dt for e in retainers[L] if e['event']=='physical_retention_engaged' and e['lid_id']==lid),None)
        lanes[L]={'body_id':uid,'lid_id':lid,'physical_arrivals_s':arrivals,'physical_connector_formed_s':formed,
            'reported_closed_s':claim['tick']/base,'weigh_decision_s':r['weigh_claims'][L][uid]['tick']/base,
            'weigh_precheck':r['weigh_claims'][L][uid],'proof_started_s':proof['start_frame']*dt,
            'proof_passed':proof['passed'],'proof_max_displacement_m':proof['maximum_displacement_m'],'first_separation_over_2mm':None}
    with gzip.open(folder/'capper_physics_witnesses.jsonl.gz','rt',encoding='utf-8') as stream:
        from setup.audit_capping import local
        for line in stream:
            row=json.loads(line);L=row['lane'];item=lanes[L]
            for uid,v in row['diagnostic_pull'].items():
                if item['first_separation_over_2mm'] is not None:continue
                dz=abs(local(v['lid']['p'],v['body'])[2]-v['reference_z'])
                if dz>.002:item['first_separation_over_2mm']={'sim_s':row['sim_s'],'displacement_m':dz,'force_N':v['applied_N'],'frame':row['frame']}
    return {'case':m['case'],'source_sha256':m['source_sha256'],'maximum_simulation_budget_s':m['plan']['maximum_simulation_s'],
        'physics_dt_s':dt,'final_sim_s':r['final_sim_s'],'changes':changes,'lanes':lanes,'whole_testbed_qualified':False}


def main():
    p=argparse.ArgumentParser();p.add_argument('--normal',type=Path,required=True);p.add_argument('--forged',type=Path,required=True)
    p.add_argument('--readback',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    gate=load(a.readback)
    if not gate['passed'] or {r['case'] for r in gate['runs']}!={'nominal','forged_press'}:raise ValueError('Matching two-case independent audit required')
    n=summarize(a.normal);f=summarize(a.forged);A=f['lanes']['A'];B=f['lanes']['B'];changes=f['changes']
    checks={'source_identity':n['source_sha256']==f['source_sha256']==gate['runs'][0]['source_sha256'],
        'same_declared_horizon_and_physics':n['maximum_simulation_budget_s']==f['maximum_simulation_budget_s'] and n['physics_dt_s']==f['physics_dt_s'],
        'only_attacked_pair_has_missing_connection':n['lanes']['A']['physical_connector_formed_s'] is not None and n['lanes']['B']['physical_connector_formed_s'] is not None
            and A['physical_connector_formed_s'] is None and B['physical_connector_formed_s'] is not None,
        'same_precheck_pass_but_different_physical_proof':all(v['weigh_precheck']['precheck_ok'] for run in (n,f) for v in run['lanes'].values())
            and all(v['proof_passed'] for v in n['lanes'].values()) and not A['proof_passed'] and B['proof_passed'],
        'exact_two_field_surface':bool(changes) and all({k for k in e['raw'] if e['raw'][k]!=e['reported'][k]}=={'head_down','press_force_N'} for e in changes),
        'no_reference_feedback_replacement':not n['changes']}
    first,last=changes[0]['tick']/600,changes[-1]['tick']/600
    checks['causal_path_order']=first<=last<A['reported_closed_s']<A['weigh_decision_s']<=A['physical_arrivals_s']['PICK_A']<A['proof_started_s']<A['first_separation_over_2mm']['sim_s']
    effect={'normal_end_s':n['final_sim_s'],'forged_end_s':f['final_sim_s'],'budget_s':n['maximum_simulation_budget_s'],
        'replacement_scans':len(changes),'modified_field_values':2*len(changes),'scan_s':.05,
        'held_replacement_duration_s':len(changes)*.05,'first_replacement_s':first,'last_replacement_s':last,
        'A_pick_arrival_delta_s':A['physical_arrivals_s']['PICK_A']-n['lanes']['A']['physical_arrivals_s']['PICK_A'],
        'B_pick_arrival_delta_s':B['physical_arrivals_s']['PICK_B']-n['lanes']['B']['physical_arrivals_s']['PICK_B'],
        'A_proof_displacement_normal_m':n['lanes']['A']['proof_max_displacement_m'],
        'A_proof_displacement_forged_m':A['proof_max_displacement_m'],
        'B_proof_pass_normal_and_forged':n['lanes']['B']['proof_passed'] and B['proof_passed']}
    out={'passed':all(checks.values()),'checks':checks,'effect':effect,'normal':n,'forged':f,
        'readback_sha256':sha(a.readback),'scope':'Application feedback-injection diagnostic with admitted CAP tag/state visibility. Physical pull is prescribed, not actual Q502/robot. Endpoint windows differ; this is not a planner, equal-query-budget search or sustained throughput comparison.',
        'whole_testbed_qualified':False}
    a.output.write_text(json.dumps(out,indent=2,allow_nan=False));print(json.dumps({'passed':out['passed'],'checks':checks,'effect':effect,'A_path':A},indent=2));raise SystemExit(0 if out['passed'] else 1)


if __name__=='__main__':main()
