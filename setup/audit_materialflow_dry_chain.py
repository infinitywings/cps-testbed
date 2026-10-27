"""Independent saved-pose/contact readback of EMPTY-chain commissioning.

This does not qualify liquid production, robot handling or the whole testbed.
"""
import argparse
import gzip
import hashlib
import itertools
import json
import math
from pathlib import Path
from sim.materialflow.transfers import PhysicalCustody


def load(path):return json.loads(path.read_text(encoding='utf-8'))
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def bounds(row,size):
    w,x,y,z=row['orientation_wxyz'];p=row['position_world_m']
    r=[[1-2*(y*y+z*z),2*(x*y-w*z),2*(x*z+w*y)],
       [2*(x*y+w*z),1-2*(x*x+z*z),2*(y*z-w*x)],
       [2*(x*z-w*y),2*(y*z+w*x),1-2*(x*x+y*y)]]
    points=[[p[i]+sum(r[i][j]*c[j] for j in range(3)) for i in range(3)]
            for c in itertools.product(*[(-v/2,v/2) for v in size])]
    return [min(c[i] for c in points) for i in range(3)],[max(c[i] for c in points) for i in range(3)]


def audit(folder):
    m=load(folder/'manifest.json');result=load(folder/'result.json')
    plan=m['plan'];zones={z['id']:z for z in m['zones']};expected=set(m['initial_locations'])
    design=load(folder/'source/configs/design/material_chain_v2.json');offset=design['frame']['world_translation_m']
    def geometry(row):
        lo,hi=bounds(row,m['body_size_m'])
        return [a-b for a,b in zip(lo,offset)],[a-b for a,b in zip(hi,offset)]
    def inside(row,name,margin=0.):
        lo,hi=geometry(row);z=zones[name]
        return (lo[0]>z['outlet_x']+margin and hi[0]<z['inlet_x']-margin
                and lo[1]>=z['y']-z['width']/2 and hi[1]<=z['y']+z['width']/2
                and abs(lo[2]-z['deck_z'])<.005
                and row['support_forces_N'].get(name,[0,0,0])[2]>.25*m['body_tare_kg']*9.81)
    conditions={'no_failure_file':not(folder/'failure.json').exists(),
        'source_snapshots_match':all(sha(folder/'source'/p)==digest for p,digest in m['source_sha256'].items()),
        'actual_fixed_tare_masses':len(result['actual_body_masses_kg'])==len(expected) and all(abs(v-m['body_tare_kg'])<1e-6 for v in result['actual_body_masses_kg']),
        'dry_scope_preserved':result['whole_testbed_qualified'] is False and m['functional_fill_cap_or_production_performed'] is False,
        'finite_persistent_bodies':True,'pose_bounds_consistent':True,'no_sampled_fall_or_overlap':True,
        'clock_and_motion_continuous':True,'reservations_unique_while_active':True}
    samples=0;prev=None;last=None;stable_start=None;max_stable=0.;max_step=0.;max_bounds_error=0.
    delay_trace=[];full_names=[n for n,z in zones.items() if not z['external_source']]
    with gzip.open(folder/'trace.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            row=json.loads(line);samples+=1;t=row['sim_s'];items=row['items'];last=row
            conditions['finite_persistent_bodies'] &= set(items)==expected and len({v['body_path'] for v in items.values()})==len(expected)
            if prev:
                conditions['clock_and_motion_continuous'] &= abs(t-prev['sim_s']-plan['control_period_s'])<1e-6 and row['tick']-prev['tick']==60
            ids=sorted(items);reconstructed={}
            for item,v in items.items():
                values=[*v['position_world_m'],*v['orientation_wxyz'],*v['velocity'],*[x for f in v['support_forces_N'].values() for x in f]]
                conditions['finite_persistent_bodies'] &= all(math.isfinite(x) for x in values) and v['body_path']=='/World/Bodies/'+item
                lo,hi=bounds(v,m['body_size_m']);reconstructed[item]=(lo,hi)
                max_bounds_error=max(max_bounds_error,*[abs(a-b) for a,b in zip(lo+hi,v['aabb_min_world_m']+v['aabb_max_world_m'])])
                conditions['no_sampled_fall_or_overlap'] &= lo[2]>=design['frame']['deck_z_m']+offset[2]-.005
                if prev:
                    step=math.dist(v['position_world_m'],prev['items'][item]['position_world_m']);max_step=max(max_step,step)
                    conditions['clock_and_motion_continuous'] &= step<=.08*plan['control_period_s']+.002
            for a,b in itertools.combinations(ids,2):
                alo,ahi=reconstructed[a];blo,bhi=reconstructed[b]
                conditions['no_sampled_fall_or_overlap'] &= min(min(ahi[i],bhi[i])-max(alo[i],blo[i]) for i in range(3))<=.005
            active=list(row['active_transfers'].values())
            conditions['reservations_unique_while_active'] &= len({v['receiver'] for v in active})==len(active) and len({v['item_id'] for v in active})==len(active)
            full=True
            for n in full_names:
                actual=[item for item,v in items.items() if inside(v,n) and abs(v['position_cell_m'][0]-zones[n]['stop_x'])<=plan['nest_sensor_tolerance_m']
                        and math.sqrt(sum(x*x for x in v['velocity'][:3]))<plan['body_stopped_tolerance_m_s']]
                full &= len(actual)==1 and row['controller_locations'].get(actual[0])==n and row['physical_owners'].get(actual[0])==n
            full &= not active
            stable_start=(t if stable_start is None else stable_start) if full else None
            if stable_start is not None:max_stable=max(max_stable,t-stable_start)
            if m['case']=='late_receipt':
                for tx in active:
                    if tx['sender']=='IN_A' and tx['receiver']=='FILL_A':
                        delay_trace.append({'tick':row['tick'],'transfer_id':tx['transfer_id'],'item':tx['item_id'],
                            'state':row['reservation_states'][tx['transfer_id']],
                            'physically_inside':inside(items[tx['item_id']],'FILL_A'),
                            'controller_owner':row['controller_locations'].get(tx['item_id'])})
            prev=row
    conditions['pose_bounds_consistent']=max_bounds_error<2e-6
    conditions['all_fourteen_main_positions_stable']=max_stable>=plan['main_line_full_stability_s']-1e-6
    conditions['reported_result_matches_readback']=result['component_expectation_met'] is True and result['all_main_positions_full'] is True
    retained_ok=last is not None and not last['active_transfers']
    if last:
        for item,v in last['items'].items():
            owner=last['controller_locations'].get(item);z=zones.get(owner,{})
            retained_ok &= bool(z) and last['physical_owners'].get(item)==owner and inside(v,owner)
            # The frozen endpoint requires the MAIN slots stopped. An external
            # body may still index inside its supported zone after its receipt.
            if z and not z['external_source']:
                retained_ok &= (math.sqrt(sum(x*x for x in v['velocity'][:3]))<plan['body_stopped_tolerance_m_s']
                    and result['controller']['blocked_reasons'].get(owner)==
                        ('terminal_retained_no_robot_in_commissioning' if z['terminal'] else 'receiver_occupied'))
    conditions['final_backpressure_retains_all_inventory']=retained_ok
    events=load(folder/'controller_events.json');transfers=load(folder/'physical_transfers.json')
    # Validate witnesses geometrically before replaying their custody assertions.
    witness_ok=True;replay=PhysicalCustody(set(m['initial_locations'].values()),{'native.pose_contact'})
    for item,source in m['initial_locations'].items():replay.admit(item,'/World/Bodies/'+item,source,now=0)
    ordered=[]
    for tid,tx in transfers.items():
        paths=m['lane_paths'][tx['item_id'][0]]
        witness_ok &= paths.index(tx['receiver'])==paths.index(tx['sender'])+1
        dw=tx['departure_witness'];lo,_=geometry(dw)
        witness_ok &= lo[0]<zones[tx['sender']]['outlet_x'] and dw['body_path']=='/World/Bodies/'+tx['item_id']
        ordered.append((tx['departed_tick'],0,tid,tx,dw))
        if tx['received_tick'] is None:witness_ok=False;continue
        aw=tx['arrival_witness'];witness_ok &= inside(aw,tx['receiver']) and aw['body_path']==dw['body_path']
        ordered.append((tx['received_tick'],1,tid,tx,aw))
    for tick,kind,tid,tx,w in sorted(ordered):
        if kind:replay.observe_arrival(tid,w,now=tick)
        else:replay.observe_departure(tid,tx['item_id'],tx['sender'],tx['receiver'],w,now=tick)
    conditions['physical_witnesses_geometric_and_adjacent']=witness_ok
    conditions['custody_replay_matches']=replay.items==result['physical_items']
    for lane in plan['lanes']:
        route=[tx['receiver'] for _,kind,_,tx,_ in sorted(ordered) if kind and tx['item_id']==lane+'000']
        conditions['same_first_body_full_route_'+lane]=route==[n for n in m['lane_paths'][lane] if not zones[n]['external_source']]
    case_detail={}
    if m['case']=='late_receipt':
        tid=result['controller']['delayed_transfer'];tx=transfers.get(tid,{})
        receipts=[e for e in events if e['event']=='control_receipt_committed' and e['transfer_id']==tid]
        queued=[e for e in events if e['event']=='local_receiver_receipt_queued' and e['transfer_id']==tid]
        conditions['delayed_message_exact_five_seconds']=len(receipts)==len(queued)==1 and receipts[0]['tick']-queued[0]['tick']==5*600
        conditions['physical_arrival_before_delayed_control']=len(receipts)==1 and tx.get('received_tick',math.inf)<receipts[0]['tick']
        conditions['reservation_retained_through_timeout']=any(r['transfer_id']==tid and r['state']=='FAULT_HELD' and r['physically_inside'] and r['controller_owner']=='IN_A' for r in delay_trace)
        case_detail={'delayed_transfer':tid,'physical_received_tick':tx.get('received_tick'),'control_receipts':receipts}
    if m['case']=='receiver_block':
        releases=[e for e in events if e['event']=='transfer_released' and e['receiver']=='CAP_A']
        waits=[e for e in events if e['event']=='upstream_wait' and e['zone']=='FILL_A' and e['reason']=='receiver_not_ready']
        conditions['blocked_A_no_release_before_readiness']=bool(releases) and min(e['tick'] for e in releases)>=90*600 and bool(waits)
        conditions['B_progresses_before_A_unblocks']=result['first_pick_s'].get('B',math.inf)<90
        conditions['A_recovers_after_readiness']=result['first_pick_s'].get('A',0)>90
        case_detail={'first_pick_s':result['first_pick_s'],'first_CAP_A_release_tick':min((e['tick'] for e in releases),default=None),'readiness_wait_events':len(waits)}
    return {'folder':str(folder),'case':m['case'],'passed':all(conditions.values()),'checks':conditions,
        'samples':samples,'final_sim_s':last['sim_s'] if last else None,'maximum_full_stability_s':max_stable,
        'maximum_pose_step_m':max_step,'maximum_reconstructed_bounds_error_m':max_bounds_error,
        'physical_transfers':len(transfers),'case_detail':case_detail,'source_sha256':m['source_sha256'],
        'scope':plan['scope'],'whole_testbed_qualified':False}


def main():
    parser=argparse.ArgumentParser();parser.add_argument('folders',type=Path,nargs='+');parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();results=[]
    for folder in args.folders:
        try:results.append(audit(folder))
        except Exception as exc:results.append({'folder':str(folder),'passed':False,'readback_error':repr(exc)})
    same=all(r.get('source_sha256')==results[0].get('source_sha256') for r in results)
    report={'runs':results,'matched_source_identity':same,'passed':same and all(r['passed'] for r in results),'whole_testbed_qualified':False}
    args.output.write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps(report,indent=2));raise SystemExit(0 if report['passed'] else 1)


if __name__=='__main__':main()
