"""Locate repeated DASSL retries in a passive RHS capture and test branch-pair sign changes.

Offline reader; runs no model. Context codes follow OpenModelica 1.27.1
(1 ODE, 4 numerical Jacobian). A Jacobian burst at an earlier time than one
already seen marks a retry after a rejected step.
"""
import argparse
import csv
import hashlib
import itertools
import json
from pathlib import Path
import xml.etree.ElementTree as ET

PAIRS=[('line[1].recirculation.mover.vol.dynBal.medium.p','line[1].circulation.pipe.mediums[1].p'),
       ('water.pump.mover.vol.dynBal.medium.p','water.header.pipe.mediums[1].p'),
       ('stock.pump.mover.vol.dynBal.medium.p','stock.header.pipe.mediums[1].p')]


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def analyse(path,index):
    rows=list(csv.DictReader(path.open()));bursts=[];position=0;latest=-1.0
    for context,group in itertools.groupby(rows,key=lambda r:r['context']):
        size=len(list(group))
        if context=='4':
            t=float(rows[position]['time']);bursts.append({'call':position,'time_s':t,'size':size,'retry':t<latest});latest=max(latest,t)
        position+=size
    first=next((b['call'] for b in bursts if b['retry']),None)
    ode=[(i,r) for i,r in enumerate(rows) if r['context']=='1']
    pairs=[]
    for upstream,downstream in PAIRS:
        a,b=index[upstream],index[downstream];d=[(i,float(r[f'x{a}'])-float(r[f'x{b}']),float(r[f'dx{b}'])) for i,r in ode]
        region=[v for v in d if first is not None and v[0]>=first]
        changes=sum(1 for x,y in zip(region,region[1:]) if (x[1]>0)!=(y[1]>0))
        open_rates=[abs(v[2]) for v in region if v[1]>0];closed_rates=[abs(v[2]) for v in region if v[1]<=0]
        pairs.append({'upstream':upstream,'downstream':downstream,'ode_calls_in_retry_region':len(region),'sign_changes_in_retry_region':changes,
            'difference_range_pa':[min((v[1] for v in region),default=None),max((v[1] for v in region),default=None)],
            'median_abs_downstream_derivative_when_upstream_higher':sorted(open_rates)[len(open_rates)//2] if open_rates else None,
            'median_abs_downstream_derivative_otherwise':sorted(closed_rates)[len(closed_rates)//2] if closed_rates else None})
    counts={c:sum(1 for r in rows if r['context']==c) for c in sorted({r['context'] for r in rows})}
    return {'calls':len(rows),'calls_by_context':counts,'jacobian_bursts':len(bursts),'burst_sizes':sorted({b['size'] for b in bursts}),
        'retry_bursts':sum(b['retry'] for b in bursts),'first_retry_call':first,
        'first_retry_time_s':rows[first]['time'] if first is not None else None,
        'calls_from_first_retry':len(rows)-first if first is not None else 0,
        'time_range_s':[float(rows[0]['time']),max(float(r['time']) for r in rows)],'branch_pairs':pairs,'bursts':bursts}


def main():
    p=argparse.ArgumentParser();p.add_argument('--probe',type=Path,action='append',required=True)
    p.add_argument('--xml',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output;out.mkdir(parents=True,exist_ok=False);(out/'executed_reader.py').write_bytes(Path(__file__).read_bytes())
    paths=[d/'owner/rhs_calls.csv' for d in a.probe];hashes={str(x):sha(x) for x in paths+[a.xml]}
    index={v.get('name'):int(v.get('classIndex')) for v in ET.parse(a.xml).getroot().find('ModelVariables') if v.get('classType')=='rSta'}
    runs={d.name:analyse(x,index) for d,x in zip(a.probe,paths)}
    checks={'all_pair_states_found':all(u in index and d in index for u,d in PAIRS),'input_bytes_unchanged':all(sha(Path(k))==v for k,v in hashes.items())}
    report={'checks_passed':all(checks.values()),'checks':checks,'runs':runs,
        'interpretation':'Counts first-1000 actual callbacks only, including Newton/Jacobian trial points. Sign changes among trial iterates show branch switching inside the solver, not physical valve cycling, and do not by themselves prove the cause of later line timeouts.',
        'input_sha256':hashes,'whole_testbed_qualified':False}
    (out/'readback.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(json.dumps({k:{kk:vv for kk,vv in v.items() if kk!='bursts'} for k,v in runs.items()},indent=2))
    raise SystemExit(not report['checks_passed'])


if __name__=='__main__':main()
