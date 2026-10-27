"""Reconstruct the actual body-floor contact load path without Isaac imports."""
import argparse
import gzip
import json
import math
from pathlib import Path
from setup.audit_capping import load,sha,world,local


def audit(folder):
    m=load(folder/'manifest.json');r=load(folder/'result.json');p=m['plan'];s=m['package'];dt=m['physics_dt_s'];mass=p['calibration_gross_kg'];weight=mass*p['gravity_m_s2']
    expected_carrier=p['tool_density_kg_m3']*sum(math.prod(p[k]) for k in ('bridge_size_m','post_size_m'))
    rod=p['tool_density_kg_m3']*math.prod(p.get('calibration_rod_size_m',[0,0,0]));expected_carrier+=rod
    expected_jaw=p['tool_density_kg_m3']*sum(math.prod(p[k]) for k in ('jaw_stem_size_m','ledge_size_m'))
    clock=load(folder/'clock_driver_checks.json')
    checks={'source_snapshots':all(sha(folder/'source'/n)==h for n,h in m['source_sha256'].items()),
        'no_native_failure':not(folder/'failure.json').exists(),
        'manual_clock':len(clock)==3 and all(abs(c['manual_dt_s']-dt)<1e-8 and c['manual_steps']==1 and c['render_extra_steps']==0 for c in clock),
        'frame_time_and_finite_states':True,'density_mass_readback':True,'actual_floor_to_ledge_load_path':True,
        'no_sampled_pose_reset':True,'no_payload_attachment_or_robot_credit':m['payload_constraints_to_tool']==0 and m['post_start_payload_pose_velocity_assignments']==0
            and m['robot_or_production_performed'] is False and r['robot_or_production_performed'] is False and r['whole_testbed_qualified'] is False}
    maximum_lift=0.;maximum_down=0.;mass_error=0.;motion_error=0.;rows=0;previous=None;hold=[];pre=[];last=[];producer_hold=[];drop_in_window=False
    hold_metrics=[];maximum_toe_plane_error=0.;contact_sum_error=0.;maximum_contact_box_error=0.;hold_contact_box_error=0.
    with gzip.open(folder/'trace.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            v=json.loads(line);rows+=1;b=v['body'];f=v['frame'];t=v['tool'];normal=v['normal_forces_N'];friction=v['friction_forces_N']
            checks['frame_time_and_finite_states'] &= f==rows and abs(v['sim_s']-f*dt)<1e-7
            checks['frame_time_and_finite_states'] &= all(math.isfinite(x) for body in [b,t['carrier']]+t['jaws'] for key in ('p','q','v','w') for x in body[key])
            mass_error=max(mass_error,abs(v['body_mass_kg']-mass),abs(t['carrier_mass_kg']-expected_carrier),*[abs(x-expected_jaw) for x in t['jaw_masses_kg']])
            lift=b['p'][2]-p['initial_body_root_m'][2];maximum_lift=max(maximum_lift,lift);maximum_down=max(maximum_down,-b['v'][2])
            if previous:
                motion_error=max(motion_error,math.dist([b['p'][j]-previous['body']['p'][j] for j in range(3)],[x*dt for x in b['v']]))
            foot_z=sum(c[2] for c in normal[1:]);coarse_foot_z=foot_z;deck=normal[0][2]
            in_hold=round(p['hold_start_s']/dt)<=f<round(p['hold_end_s']/dt)
            if 'normal_contacts' in v:
                foot_z=0.
                for j,pair in enumerate(v['normal_contacts']):
                    summed=[sum(c['force_N']*c['normal'][k] for c in pair) for k in range(3)]
                    contact_sum_error=max(contact_sum_error,*[abs(summed[k]-normal[j][k]) for k in range(3)])
                    if j==0:continue
                    sign=-1 if j==1 else 1;jaw=t['jaws'][j-1]
                    ledge_center=[0,-sign*(p['jaw_stem_size_m'][1]/2+p['ledge_size_m'][1]/2),p['ledge_center_z_m']]
                    stem_center=[0,0,p['jaw_stem_center_z_m']]
                    for c in pair:
                        if c['force_N']<1e-4:continue
                        jp=local(c['point_world_m'],jaw);bp=local(c['point_world_m'],b)
                        outside=lambda point,center,size:max(max(abs(point[k]-center[k])-size[k]/2,0.) for k in range(3))
                        ledge_error=outside(jp,ledge_center,p['ledge_size_m']);stem_error=outside(jp,stem_center,p['jaw_stem_size_m'])
                        body_error=outside(bp,[0,0,0],s['body_size_m']);error=max(min(ledge_error,stem_error),body_error)
                        maximum_contact_box_error=max(maximum_contact_box_error,error)
                        if in_hold and v['command']['close']:hold_contact_box_error=max(hold_contact_box_error,error)
                        if ledge_error<.001 and abs(bp[2]+s['body_size_m'][2]/2)<.001:
                            foot_z+=c['force_N']*c['normal'][2]
            # A side face can supply tangential support. Upward normal load
            # must instead coincide with the actual underside ledges.
            for j,sign in enumerate((-1,1)):
                if 'normal_contacts' in v:break  # Pointwise reconstruction replaces the center proxy.
                if normal[j+1][2]<=.1*weight:continue
                point=[0,-sign*(p['jaw_stem_size_m'][1]/2+p['ledge_size_m'][1]/2),p['ledge_center_z_m']+p['ledge_size_m'][2]/2]
                point=local(world(point,t['jaws'][j]),b);error=abs(point[2]+s['body_size_m'][2]/2)
                maximum_toe_plane_error=max(maximum_toe_plane_error,error)
                checks['actual_floor_to_ledge_load_path'] &= error<.001 and abs(point[0])<s['body_size_m'][0]/2 and abs(point[1])<s['body_size_m'][1]/2
            ok=lift>=p['minimum_observed_lift_m'] and foot_z>=p['minimum_ledge_weight_fraction']*weight and abs(deck)<=p['maximum_deck_weight_fraction_in_hold']*weight
            if in_hold:
                hold.append(bool(ok));hold_metrics.append({'lift_m':lift,'ledge_normal_fraction':foot_z/weight,'side_friction_vertical_fraction':sum(c[2] for c in friction[1:])/weight,'deck_fraction':deck/weight})
                producer_hold.append(lift>=p['minimum_observed_lift_m'] and coarse_foot_z>=p['minimum_ledge_weight_fraction']*weight and abs(deck)<=p['maximum_deck_weight_fraction_in_hold']*weight)
            if round(p['hold_start_s']/dt)<=f<round(p['drop_open_start_s']/dt):pre.append(bool(ok))
            if round(p.get('drop_window_start_s',17.)/dt)<=f<round(p.get('drop_window_end_s',18.)/dt) and -b['v'][2]>p['minimum_drop_speed_m_s']:drop_in_window=True
            previous=v;last.append(v)
            if len(last)>round(1/dt):last.pop(0)
    checks['density_mass_readback']=mass_error<1e-6
    if 'normal_contacts' in previous:
        checks['primary_contact_vector_reconstruction']=contact_sum_error<.001
        checks['stable_hold_contact_points_on_actual_geometry']=hold_contact_box_error<.001
    checks['no_sampled_pose_reset']=motion_error<.002
    checks['frame_time_and_finite_states'] &= rows==round(p['maximum_simulation_s']/dt)==r['frames']
    final_deck=previous['normal_forces_N'][0][2];supported=final_deck>p['minimum_final_deck_weight_fraction']*weight and abs(previous['body']['p'][2]-p['initial_body_root_m'][2])<.002
    checks['final_supported_release']=supported and all(v['normal_forces_N'][0][2]>.5*weight for v in last)
    if m['case'] in ('nominal','low_friction'):
        checks['all_prescribed_hold_samples']=len(hold)==round((p['hold_end_s']-p['hold_start_s'])/dt) and all(hold)
    elif m['case']=='no_close':
        checks['missed_close_does_not_move_body']=maximum_lift<p['maximum_no_grip_lift_m'] and not any(hold)
    elif m['case']=='open_during_hold':
        checks['physical_release_and_drop']=len(pre)==round((p['drop_open_start_s']-p['hold_start_s'])/dt) and all(pre) and maximum_lift>=p['minimum_observed_lift_m'] and drop_in_window and not all(hold)
    checks['native_summary_reconstructed']=r['case_expectation_met'] is True and abs(r['maximum_body_lift_m']-maximum_lift)<1e-9 and abs(r['maximum_down_speed_m_s']-maximum_down)<1e-9 and r['hold_good_samples']==sum(producer_hold)
    return {'folder':str(folder),'passed':all(checks.values()),'case':m['case'],'physics_dt_s':dt,'checks':checks,'maximum_body_lift_m':maximum_lift,
        'maximum_down_speed_m_s':maximum_down,'hold_samples':len(hold),'hold_good_samples':sum(hold),
        'minimum_hold_ledge_weight_fraction':min(v['ledge_normal_fraction'] for v in hold_metrics),
        'maximum_hold_side_friction_weight_fraction':max(abs(v['side_friction_vertical_fraction']) for v in hold_metrics),
        'maximum_toe_floor_plane_error_m':maximum_toe_plane_error,'maximum_mass_error_kg':mass_error,'maximum_motion_reconstruction_error_m':motion_error,
        'maximum_contact_force_vector_error_N':contact_sum_error,'maximum_contact_point_box_error_m':maximum_contact_box_error,
        'maximum_stable_hold_contact_box_error_m':hold_contact_box_error,'drop_in_requested_window':drop_in_window,
        'source_sha256':m['source_sha256'],'robot_or_production_performed':False,'whole_testbed_qualified':False}


def main():
    p=argparse.ArgumentParser();p.add_argument('folders',type=Path,nargs='+');p.add_argument('--output',required=True,type=Path);a=p.parse_args();runs=[]
    for folder in a.folders:
        try:runs.append(audit(folder))
        except Exception as exc:runs.append({'folder':str(folder),'passed':False,'error':repr(exc)})
    same=all(r.get('source_sha256')==runs[0].get('source_sha256') for r in runs)
    cases={r.get('case') for r in runs};complete={'nominal','low_friction','no_close','open_during_hold'}<=cases and len({r.get('physics_dt_s') for r in runs if r.get('case')=='nominal'})>=2
    result={'passed':same and all(r['passed'] for r in runs),'same_declared_sources':same,'full_component_cohort_present':complete,'runs':runs,'robot_or_production_performed':False,'whole_testbed_qualified':False}
    a.output.write_text(json.dumps(result,indent=2,allow_nan=False));print(json.dumps(result,indent=2));raise SystemExit(0 if result['passed'] else 1)


if __name__=='__main__':main()
