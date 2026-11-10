"""Offline reader of the ROS2 robot path in a native cycle run (gate R1 criteria, docs/PLAN_NEXT_STEPS_20261109_EN.md).

Reads only saved outputs: ros2_control_startup.json, ros2_requests.json, ros2_control_trace.jsonl.gz and
robot_motion_events.json in the case folder, plus the external motion client's own JSONL trace.
Checks:
- the controllers were activated through the declared startup and the request log was closed;
- every motion the adapter started was sent as exactly one request (a motion started on the final frame is exempt);
- every request was acknowledged as accepted, and its start stamp lies after the acknowledgement in simulation time;
- every request whose last point lies at least --result-margin-s before the end has a result, and the client trace
  shows the same request -> acknowledgement -> result chain for each token;
- each frame's articulation target equals the adapter's reference sample within --target-tolerance-rad.
Reported only: result status counts, acknowledgement wall cost, the largest target deviation and where it occurred.
"""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import numpy as np


def main():
    p=argparse.ArgumentParser();p.add_argument('folder',type=Path);p.add_argument('--client-trace',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--target-tolerance-rad',type=float,default=1e-6);p.add_argument('--result-margin-s',type=float,default=1.0)
    a=p.parse_args();f=a.folder
    try:result=audit(f,a.client_trace,a.target_tolerance_rad,a.result_margin_s)
    except Exception as exc:result={'passed':False,'error':repr(exc)}
    result['auditor_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    a.output.write_text(json.dumps(result,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k!='requests'},indent=2));raise SystemExit(0 if result['passed'] else 1)


def audit(f,client_trace,tolerance,margin):
    load=lambda n:json.loads((f/n).read_text(encoding='utf-8'))
    stages=[s['stage'] for s in load('ros2_control_startup.json')['stages']];log=load('ros2_requests.json')
    requests=log['requests'];acks=log['acks'];results=log['results'];events=load('robot_motion_events.json')
    rows=[]
    with gzip.open(f/'ros2_control_trace.jsonl.gz','rt',encoding='utf-8') as s:
        for line in s:rows.append(json.loads(line))
    if not rows:raise ValueError('empty ROS2 control trace')
    end_frame=rows[-1]['frame'];end_s=rows[-1]['sim_s']
    started=[e for e in events if e['event']=='motor_motion_started']
    by_token={}
    for r in requests:by_token.setdefault(r['token'],[]).append(r)
    motion_tokens=[e['token'] for e in started]
    unsent=[e['token'] for e in started if e['token'] not in by_token and e['frame']<end_frame]
    checks={'startup_activated_and_log_closed':'activated' in stages and 'motion_client_connected' in stages and stages[-1]=='closed',
        'every_started_motion_sent_once':not unsent and all(len(v)==1 for v in by_token.values())
            and all(e['frame']==by_token[e['token']][0]['frame']+log['lead_frames'] for e in started if e['token'] in by_token),
        'every_request_acknowledged_accepted':all(r['acknowledged'] and acks.get(r['token'],{}).get('accepted') is True for r in requests),
        'start_stamp_after_acknowledgement':all(r['start_s']>acks[r['token']]['sim_s']+1e-9 for r in requests if r['token'] in acks)}
    # The last point lies at start_s + (points-1) * physics dt; dt is recovered from the trace rows.
    frame_dt=float(np.median(np.diff([r['sim_s'] for r in rows[:200]])))
    due=[r for r in requests if r['start_s']+(r['points']-1)*frame_dt<=end_s-margin]
    checks['every_due_request_answered']=all(r['token'] in results for r in due)
    client={};
    for line in client_trace.read_text(encoding='utf-8').splitlines():
        d=json.loads(line)
        if 'token' in d:client.setdefault(d['token'],[]).append(d['event'])
    checks['client_trace_matches']=all(client.get(r['token'],[])[:2]==['request','ack'] and (r['token'] not in results or client[r['token']][2:3]==['result']) for r in requests)
    worst=(0.,None)
    for row in rows:
        d=float(np.max(np.abs(np.array(row['target'])-np.array(row['reference']))))
        if d>worst[0]:worst=(d,{'frame':row['frame'],'sim_s':row['sim_s'],'token':row['token']})
    checks['frame_targets_match_reference']=worst[0]<=tolerance
    status={}
    for r in results.values():status[str(r['status'])]=status.get(str(r['status']),0)+1
    ack=[r['ack_wall_ms'] for r in requests]
    return {'passed':all(checks.values()),'checks':checks,'frames':len(rows),'end_frame':end_frame,'end_sim_s':end_s,
        'requests':len(requests),'started_motions':len(motion_tokens),'unsent_started_motions':unsent,'due_requests':len(due),
        'results':len(results),'result_status_counts':status,'max_abs_target_minus_reference_rad':worst[0],'worst_frame':worst[1],
        'ack_wall_ms':{'median':float(np.median(ack)),'max':float(np.max(ack))} if ack else None,'frame_dt_s':frame_dt,
        'target_tolerance_rad':tolerance,'result_margin_s':margin}


if __name__=='__main__':main()
