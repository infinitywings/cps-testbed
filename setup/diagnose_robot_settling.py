"""Compare saved DOF solver velocity with actual canonical encoder motion.

Diagnosis only: this does not replace an original controller verdict or qualify
a different motion sensor. Both force/pose histories remain untouched.
"""
import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path
import numpy as np


def main():
    parser=argparse.ArgumentParser();parser.add_argument('folder',type=Path);parser.add_argument('--token',required=True);parser.add_argument('--output',type=Path,required=True);a=parser.parse_args();a.output.mkdir(parents=True,exist_ok=False)
    load=lambda n:json.loads((a.folder/n).read_text());m=load('manifest.json');p=m['robot_transfer_plan'];dt=m['plan']['physics_dt_s'];events=load('robot_motion_events.json')
    event=next(e for e in events if e['token']==a.token);after=event['frame']+round(p['motion_durations_s'][event['name']]/dt)
    previous=None;rows=[];longest={'solver':0,'encoder':0};consecutive={'solver':0,'encoder':0};maximum_residual=0.
    with gzip.open(a.folder/'handling_physics_witnesses.jsonl.gz','rt',encoding='utf-8') as stream:
        for line in stream:
            row=json.loads(line);raw=row['robot'];q=np.array(raw['joints']);encoder=(q-previous['q'])/dt if previous else np.zeros(6)
            if previous and row['frame']!=previous['frame']+1:raise ValueError('Encoder diagnosis requires complete primary physics')
            if raw['motion_token']==a.token and row['frame']>=after:
                error=raw['motion_pose_error_m_rad'];pose_ok=error is not None and error[0]<p['cartesian_position_tolerance_m'] and error[1]<p['cartesian_rotation_tolerance_rad']
                v=np.array(raw['joint_velocities']);peak={'solver':float(np.max(np.abs(v))),'encoder':float(np.max(np.abs(encoder)))}
                for name,speed in peak.items():
                    consecutive[name]=consecutive[name]+1 if pose_ok and speed<p['joint_velocity_tolerance_rad_s'] else 0;longest[name]=max(longest[name],consecutive[name])
                tool=np.array(raw['tool']['carrier']['p']);tool_speed=float(np.linalg.norm(tool-previous['tool'])/dt) if previous else 0.
                uid=a.token.split(':')[-1];b=row['bodies'].get(uid);body_speed=None
                if b and previous and previous.get('body') is not None:body_speed=float(np.linalg.norm(np.array(b['position_world_m'])-previous['body'])/dt)
                rows.append({'frame':row['frame'],'sim_s':row['sim_s'],'pose_ok':bool(pose_ok),'position_error_m':error[0] if error else None,'rotation_error_rad':error[1] if error else None,'solver_max_rad_s':peak['solver'],'encoder_max_rad_s':peak['encoder'],'tool_encoder_speed_m_s':tool_speed,'body_encoder_speed_m_s':body_speed,'solver':v.tolist(),'encoder':encoder.tolist()})
            uid=a.token.split(':')[-1];body=row['bodies'].get(uid)
            previous={'q':q,'frame':row['frame'],'tool':np.array(raw['tool']['carrier']['p']),'body':np.array(body['position_world_m']) if body else None}
    if not rows:raise ValueError('No complete after-target samples for the requested token')
    solver=np.array([r['solver'] for r in rows]);encoder=np.array([r['encoder'] for r in rows]);lag_errors={}
    for lag in range(-2,3):
        x,y=(solver[-lag:],encoder[:lag]) if lag<0 else (solver[:-lag],encoder[lag:]) if lag>0 else (solver,encoder)
        lag_errors[str(lag)]={'rms_rad_s':float(np.sqrt(np.mean((x-y)**2))),'maximum_rad_s':float(np.max(np.abs(x-y)))}
    summary={'token':a.token,'motion_start_frame':event['frame'],'target_end_frame':after,'dt_s':dt,'samples':len(rows),
             'first_sim_s':rows[0]['sim_s'],'last_sim_s':rows[-1]['sim_s'],'unchanged_velocity_tolerance_rad_s':p['joint_velocity_tolerance_rad_s'],'unchanged_required_settle_s':p['motion_settle_s'],
             'longest_continuous_observed_settle_s':{k:max(0,v-1)*dt for k,v in longest.items()},
             'maximum_solver_rad_s':float(np.max(np.abs(solver))),'maximum_encoder_rad_s':float(np.max(np.abs(encoder))),
             'median_solver_peak_rad_s':float(np.median(np.max(np.abs(solver),axis=1))),'median_encoder_peak_rad_s':float(np.median(np.max(np.abs(encoder),axis=1))),
             'maximum_target_pose_error_m_rad':[max(r[k] for r in rows) for k in ('position_error_m','rotation_error_rad')],
             'last_one_second_max_tool_encoder_speed_m_s':max(r['tool_encoder_speed_m_s'] for r in rows if r['sim_s']>=rows[-1]['sim_s']-1),
             'last_one_second_max_body_encoder_speed_m_s':max(r['body_encoder_speed_m_s'] for r in rows if r['sim_s']>=rows[-1]['sim_s']-1 and r['body_encoder_speed_m_s'] is not None),
             'solver_vs_encoder_lag_comparison':lag_errors,'original_controller_verdict':load('result.json')['handling']['fault'],
             'interpretation':'Post-hoc sensor diagnosis only. Original episode remains FAILED; no encoder-based native admission or full-cycle qualification yet.',
             'whole_testbed_qualified':False,'primary_sha256':hashlib.sha256((a.folder/'handling_physics_witnesses.jsonl.gz').read_bytes()).hexdigest(),'diagnostic_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    (a.output/'summary.json').write_text(json.dumps(summary,indent=2,allow_nan=False),encoding='utf-8')
    with (a.output/'samples.csv').open('x',newline='',encoding='utf-8') as stream:
        fields=[k for k in rows[0] if k not in ('solver','encoder')];writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader();writer.writerows({k:r[k] for k in fields} for r in rows)
    print(json.dumps(summary,indent=2,allow_nan=False),flush=True)


if __name__=='__main__':main()
