"""R3 development check: replay the motion catalogue on a recorded PLC-cell run (adapter-planned) and compare.

Feeds robot_jobs.JobCatalogue the run's PLC command words (cell_plc_trace) and the joint positions measured at each
scan (handling stream), with the run's frame calibration and activation hold. Every job the catalogue issues must
match the run's motion-start event (token, decided frame) and its points must equal, bitwise, the per-frame
references the adapter sent (ros2_control_trace). HOME is excluded: the adapter started it at initialization.
Run with the Pixi interpreter (the same numpy/scipy as Isaac).
"""
import gzip
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sim.materialflow.robot_jobs import JobCatalogue  # noqa: E402


def main(case):
    case = Path(case)
    m = json.loads((case / 'manifest.json').read_text())
    dt = m['plan']['physics_dt_s']
    startup = json.loads((case / 'ros2_control_startup.json').read_text())
    hold = next(s for s in startup['stages'] if s['stage'] == 'activated')['activation_hold']
    cal = json.loads((case / 'robot_frame_calibration.json').read_text())
    cat = JobCatalogue(ROOT, m, (case / 'robot.urdf').read_text(encoding='utf-8'), 30)
    cat.hold = hold
    plc = {r['frame']: r for r in (json.loads(l) for l in gzip.open(case / 'cell_plc_trace.jsonl.gz', 'rt'))}
    refs = {}
    for l in gzip.open(case / 'ros2_control_trace.jsonl.gz', 'rt'):
        r = json.loads(l)
        refs[r['frame']] = r['reference']
    events = {e['token']: e for e in json.loads((case / 'robot_motion_events.json').read_text())
              if e.get('event') == 'motor_motion_started'}
    jobs, bad = [], []
    for l in gzip.open(case / 'handling_physics_witnesses.jsonl.gz', 'rt'):
        a = json.loads(l)
        f = a['frame']
        if f == cal['frame'] + 1 and cat.world_root is None:
            pass
        if f not in plc:
            continue
        if cat.world_root is None and f > cal['frame']:
            tip = np.array(cal['correction']) @ np.array(cal['flange_to_grasp'])
            cat.calibrate(cal['world_root'], tip.tolist())
        if cat.token == '' and cat.points is None:
            cat.token = 'HOME:startup'  # the adapter's initialization HOME; its trajectory starts at frame 30
            ev = events['HOME:startup']
            n = round(m['robot_transfer_plan']['motion_durations_s']['HOME'] / dt)
            cat.points = np.array([refs[ev['frame'] + k] for k in range(n + 1)])
            cat.start = ev['frame']
        job = cat.step(f, f * dt + startup_offset(case), dt, plc[f]['qw'], a['robot']['joints'])
        if job is None:
            continue
        ev = events.get(job['token'])
        pts = np.array(job['points'])
        sent = np.array([refs[job['start_frame'] + k] for k in range(len(pts)) if job['start_frame'] + k in refs])
        ok = ev is not None and ev['decided_frame'] == f and ev['frame'] == job['start_frame'] and np.array_equal(pts[:len(sent)], sent)
        jobs.append(job['token'])
        if not ok:
            bad.append({'token': job['token'], 'frame': f, 'event_decided': ev and ev['decided_frame'],
                        'max_diff': float(np.max(np.abs(pts[:len(sent)] - sent))) if len(sent) else None})
    print(json.dumps({'jobs': len(jobs), 'mismatched': bad[:10], 'events': len(events) - 1}, indent=1))


def startup_offset(case):
    # sim time at frame f is the plant origin (after the ROS2 startup) plus f*dt; read it from the ROS2 trace.
    r = json.loads(gzip.open(case / 'ros2_control_trace.jsonl.gz', 'rt').readline())
    return r['sim_s'] - r['frame'] * json.loads((case / 'manifest.json').read_text())['plan']['physics_dt_s']


if __name__ == '__main__':
    main(sys.argv[1])
