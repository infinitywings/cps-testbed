"""Reconstruct the native support experiment from saved poses and contact forces."""
import argparse
import hashlib
import json
import math
import itertools
import statistics
from pathlib import Path
from sim.materialflow.transfers import PhysicalCustody


def load(path):return json.loads(path.read_text(encoding='utf-8'))
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def audit(folder):
    if (folder/'failure.json').exists():raise ValueError('Retained native failure is not accepted: '+str(folder))
    m=load(folder/'manifest.json');r=load(folder/'result.json')
    if sha(folder/'source_snapshot.py')!=m['source_sha256']:raise ValueError('Native source snapshot changed')
    design_path=folder/'design_snapshot.json'
    if sha(design_path)!=m['design_sha256']:raise ValueError('Design snapshot changed')
    d=load(design_path);out=d['outbound'][0];dock=out['external_dock']
    rows=[json.loads(line) for line in (folder/'trace.jsonl').read_text().splitlines()]
    if not rows:raise ValueError('Empty native trace')
    case=m['case'];mass=m['mass_kg'];deck=d['frame']['deck_z_m']+d['frame']['world_translation_m'][2]
    exit_y=out['external_exit_plane_y_m'];dock_end=dock['out_port'][1]
    lateral_min=dock['in_port'][0]-dock['width_m']/2;lateral_max=dock['in_port'][0]+dock['width_m']/2
    support_path='/World/GOOD_EXT_DOCK';last=-1.;stable_start=None;max_stable=0.;fell=False;max_step=0.;previous=None
    corners=list(itertools.product(*[(-s/2,s/2) for s in d['package']['body_size_m']]))
    medians={seg['id']:[] for seg in out['segments']+([dock] if case=='supported' else [])}
    displacement_speeds={key:[] for key in medians};max_cadence_error=0.
    max_bounds_error=0.
    custody=PhysicalCustody({'RESET_COMPONENT_OUT'},{'native.saved_pose_contact'})
    custody.admit('empty-body','/World/EmptyBody','RESET_COMPONENT_OUT',now=0)
    departures=set();receipts=set()
    for row in rows:
        now=row['sim_s'];pos=row['position_m'];v=row['velocity'];q=row['orientation_wxyz']
        numbers=[now,*pos,*v,*q,*row['aabb_min_m'],*row['aabb_max_m'],
                 *[x for force in row['contact_forces_N'].values() for x in force]]
        if not all(math.isfinite(x) for x in numbers) or now<=last:raise ValueError('Invalid native times/numbers')
        if row['body_path']!='/World/EmptyBody':raise ValueError('Body identity changed')
        fd_vy=None
        if previous is not None:
            max_step=max(max_step,math.dist(previous,pos))
            max_cadence_error=max(max_cadence_error,abs(now-last-m['physics_dt_s']))
            fd_vy=(pos[1]-previous[1])/(now-last)
        previous=pos;last=now
        lo,hi=row['aabb_min_m'],row['aabb_max_m'];force=row['contact_forces_N'].get(support_path,[0.,0.,0.])
        w,x,y,z=q
        matrix=[[1-2*(y*y+z*z),2*(x*y-w*z),2*(x*z+w*y)],
                [2*(x*y+w*z),1-2*(x*x+z*z),2*(y*z-w*x)],
                [2*(x*z-w*y),2*(y*z+w*x),1-2*(x*x+y*y)]]
        pts=[[pos[i]+sum(matrix[i][j]*c[j] for j in range(3)) for i in range(3)] for c in corners]
        expected_lo=[min(p[i] for p in pts) for i in range(3)]
        expected_hi=[max(p[i] for p in pts) for i in range(3)]
        max_bounds_error=max(max_bounds_error,*[abs(a-b) for a,b in zip(lo+hi,expected_lo+expected_hi)])
        tick=round(now*600)
        for tx,sender,receiver,boundary,end in [
            ('out_to_rcv','RESET_COMPONENT_OUT','GOOD_RCV',out['segments'][1]['in_port'][1],out['segments'][1]['out_port'][1]),
            ('rcv_to_external','GOOD_RCV','GOOD_EXT_DOCK',exit_y,dock_end)]:
            if tx not in departures and hi[1]>boundary and custody.items['empty-body']['owner']==sender:
                witness={'observer':'native.saved_pose_contact','tick':tick,'body_path':row['body_path'],
                    'zone':sender,'kind':'departure','checks':{'crossed_source_boundary':True}}
                if custody.observe_departure(tx,'empty-body',sender,receiver,witness,now=tick):departures.add(tx)
            reaction=row['contact_forces_N'].get('/World/'+receiver,[0,0,0])[2]
            if tx in departures and tx not in receipts and lo[1]>boundary and hi[1]<end and reaction>.25*mass*9.81 and abs(lo[2]-deck)<.005:
                witness={'observer':'native.saved_pose_contact','tick':tick,'body_path':row['body_path'],
                    'zone':receiver,'kind':'arrival','checks':{'fully_inside':True,'supported':True,'released':True}}
                if custody.observe_arrival(tx,witness,now=tick):receipts.add(tx)
        for seg in out['segments']+([dock] if case=='supported' else []):
            if (lo[1]>seg['in_port'][1]+.03 and hi[1]<seg['out_port'][1]-.03
                    and not row['belts_stopped'] and now>1 and abs(lo[2]-deck)<.005):
                medians[seg['id']].append(v[1])
                if fd_vy is not None:displacement_speeds[seg['id']].append(fd_vy)
        up=1-2*(q[1]**2+q[2]**2)
        supported=(case=='supported' and lo[1]>exit_y and hi[1]<dock_end and lo[0]>=lateral_min and hi[0]<=lateral_max
            and abs(lo[2]-deck)<.005 and force[2]>.25*mass*9.81)
        stable=bool(supported and up>.99 and math.sqrt(sum(x*x for x in v[:3]))<.02)
        stable_start=(now if stable_start is None else stable_start) if stable else None
        if stable_start is not None:max_stable=max(max_stable,now-stable_start)
        fell=fell or pos[2]<deck-.04
    speeds={k:{'samples':len(v),'median_m_s':statistics.median(v) if v else None} for k,v in medians.items()}
    speed_ok=all(v['samples']>=5 and abs(v['median_m_s']-m['speed_m_s'])<=.05*m['speed_m_s'] for v in speeds.values())
    fd_speeds={k:statistics.median(v) if v else None for k,v in displacement_speeds.items()}
    fd_ok=all(value is not None and abs(value-m['speed_m_s'])<=.05*m['speed_m_s'] for value in fd_speeds.values())
    conditions={'source_snapshot':True,'same_body_and_finite_monotone_trace':True,
        'pose_derived_bounds':max_bounds_error<2e-6,
        'actual_mass':abs(r['actual_mass_kg']-mass)<1e-6,'empty_fixture_contents':m['liquid_contents_kg']==0,
        'positive_supported_stability':(max_stable>=.5-1e-8 and not fell and max_step<.02) if case=='supported' else True,
        'negative_support_absent_and_fall':(support_path not in rows[-1]['contact_forces_N'] and fell and max_stable==0) if case=='absent_dock' else True,
        'reported_result_matches_readback':r['case_expectation_met'] is True and r['support_received']==(case=='supported'),
        'world_velocity_declared':'world;' in m.get('surface_velocity_frame',''),
        'measured_transport_speed_matches_command':speed_ok,
        'pose_displacement_speed_matches_command':fd_ok,
        'sampled_physics_clock_cadence':max_cadence_error<1e-6,
        'native_witness_custody_replay':custody.items['empty-body']['owner']==('GOOD_EXT_DOCK' if case=='supported' else 'transit:rcv_to_external'),
        'not_a_whole_testbed_result':r['whole_testbed_qualified'] is False}
    return {'folder':str(folder),'case':case,'checks':conditions,'passed':all(conditions.values()),
        'samples':len(rows),'max_supported_stable_s':max_stable,'max_pose_step_m':max_step,'fell_below_deck':fell,
        'max_reconstructed_bounds_error_m':max_bounds_error,'steady_speed_readback':speeds,
        'pose_displacement_median_speed_m_s':fd_speeds,'max_clock_cadence_error_s':max_cadence_error,
        'physical_custody_replay':{'final':custody.items['empty-body'],'events':custody.events,
            'scope':'post-run replay of actual saved geometry/contact witnesses; not online PLC control or plant shipment'},
        'source_sha256':m['source_sha256'],'design_sha256':m['design_sha256'],
        'files':{p.name:sha(p) for p in folder.iterdir() if p.is_file()},
        'scope':'exploratory one-empty-body support/velocity readback; 5% speed diagnostic added after local-frame scaling was discovered, not a pre-registered whole-factory gate; not fluid, closure, gripper, PLC/ROS or factory qualification'}


def main():
    p=argparse.ArgumentParser();p.add_argument('--supported',type=Path,required=True);p.add_argument('--absent',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    positive,negative=audit(a.supported),audit(a.absent)
    same=positive['source_sha256']==negative['source_sha256'] and positive['design_sha256']==negative['design_sha256']
    result={'passed':positive['passed'] and negative['passed'] and same,'paired_source_and_design':same,'cases':[positive,negative],'whole_testbed_qualified':False}
    with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!='cases'}))
    return 0 if result['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
