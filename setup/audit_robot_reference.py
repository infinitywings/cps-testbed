"""Offline diagnostic of sampled JTC references, separate from physical outcomes."""
import argparse
import json
from pathlib import Path
import numpy as np


def audit(directory):
    directory = Path(directory)
    events = json.loads((directory/'client/result.json').read_text())['events']
    rows = [json.loads(s) for s in (directory/'server/controller_states.jsonl').read_text().splitlines()]
    result, previous = [], None
    for i, event in enumerate(events):
        if event['event'] != 'motion_started':
            continue
        following = []
        for other in events[i+1:]:
            if other['event'] == 'motion_started':
                break
            following.append(other)
        done = next((e for e in following if e['event']=='motion_done' and e['name']==event['name']), None)
        if done is None:
            result.append({'name':event['name'], 'complete':False})
            previous = None
            continue
        start = event.get('reference_initial', previous if previous is not None else event.get('initial',event.get('measured_initial')))
        target = event['target']
        # Exclude message transport and endpoint settle margins. This is a sampled
        # diagnostic, not a proof of the full continuous reference or actual velocity.
        window = [r for r in rows if event['time_s']+.15 <= r['stamp_s'] <= done['time_s']-.3]
        if not window:
            raise ValueError('No controller samples for '+event['name'])
        positions = np.array([r['reference']['positions'] for r in window])
        lo, hi = np.minimum(start,target), np.maximum(start,target)
        excess = np.maximum(np.maximum(lo-positions,positions-hi),0)
        velocities = np.array([r['reference']['velocities'] for r in window])
        result.append({'name':event['name'],'complete':True,'samples':len(window),
                       'reference_envelope_excess_rad':float(excess.max()),
                       'peak_sampled_reference_velocity_rad_s':float(abs(velocities).max()),
                       'configured_profile_rad_s':event.get('profile_peak_rad_s',.6)})
        previous=target
    complete=[r for r in result if r['complete']]
    return {'source':str(directory),'motions':result,'complete_motions':len(complete),
            'maximum_reference_envelope_excess_rad':max((r['reference_envelope_excess_rad'] for r in complete),default=None),
            'maximum_reference_velocity_rad_s':max((r['peak_sampled_reference_velocity_rad_s'] for r in complete),default=None),
            'limit':'Sampled reference diagnostic. Failed/incomplete movements reported separately. No contact realism or actual joint hard-bound claim.'}


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('directory',type=Path);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();result=audit(args.directory)
    with args.output.open('x') as stream:json.dump(result,stream,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!='motions'},indent=2))
