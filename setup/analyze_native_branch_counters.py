"""Apply the frozen support/refute criteria to a counter-only branch probe.

Offline reader; runs no model. Uses the last complete counter snapshot and the
retry-time side file; an incomplete trailing line is ignored, never repaired.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path

RETRY_AFTER_S=.07;SUPPORT_SHARE=.5;REFUTE_SHARE=.2;CENSOR_S=.5


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('--probe',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output;out.mkdir(parents=True,exist_ok=False);(out/'executed_reader.py').write_bytes(Path(__file__).read_bytes())
    owner=a.probe/'owner';counter=owner/'branch_counters.jsonl';retries=owner/'branch_counters.jsonl.retries.csv'
    inputs=[a.probe/'plan.json',a.probe/'result.json',counter,retries,owner/'io_events.jsonl']
    hashes={str(x):sha(x) for x in inputs if x.exists()}
    plan=json.loads((a.probe/'plan.json').read_text());result=json.loads((a.probe/'result.json').read_text())
    raw=counter.read_text() if counter.exists() else '';lines=raw.split('\n');complete=lines[:-1]
    snapshots=[json.loads(s) for s in complete if s];ignored=len(lines[-1].encode())
    retry_times=[]
    if retries.exists():
        rows=retries.read_text().split('\n')
        retry_times=[float(r.split(',')[0]) for r in rows[1:-1] if r]
    events=[json.loads(s) for s in (owner/'io_events.jsonl').read_text().splitlines() if s]
    steps=[{'target_s':e['target_s'],'time_s':e['time_s'],'wall_s':e['wall_duration_s']} for e in events if e['event']=='native_step_published']
    names=[s['name'] for s in plan['branch_counter']['signals']];recirculation=names.index('recirculation')
    observed=max([s['time_s'] for s in steps],default=0.)
    report={'snapshots':len(snapshots),'final_snapshot':bool(snapshots and snapshots[-1]['final']),'ignored_incomplete_tail_bytes':ignored,
        'boundary_reached':result.get('boundary_reached'),'observed_public_time_s':observed,'wall_s':result.get('wall_s'),'steps':steps}
    if not snapshots or observed<CENSOR_S:
        report['verdict']='inconclusive';report['reason']='process failure or censoring before 0.5 s'
    else:
        last=snapshots[-1];total=last['calls'];windows=[]
        for w in last['windows']:
            if not w['calls']:continue
            windows.append({'window':w['window'],'start_s':w['window']*plan['branch_counter']['window_s'],'calls':w['calls'],'share':w['calls']/total,
                'ode_calls':w['ode_calls'],'jacobian_context_calls':w['by_context'][4],'jacobian_bursts':w['jacobian_bursts'],'retry_bursts':w['retry_bursts'],
                'signals':{n:s for n,s in zip(names,w['signals'])}})
        flagged=sum(w['calls'] for w in windows if w['signals']['recirculation']['sign_changes']>0)/total
        late=[t for t in retry_times if t>RETRY_AFTER_S]
        counted=sum(w['retry_bursts'] for w in last['windows']);
        report.update(total_callbacks=total,jacobian_context_share=sum(w['by_context'][4] for w in last['windows'])/total,
            retry_bursts=counted,retry_times_recorded=len(retry_times),retry_times_complete=len(retry_times)==counted,
            retry_bursts_after_0_07_s=len(late),first_retry_after_0_07_s=min(late,default=None),
            share_of_callbacks_in_windows_with_recirculation_sign_change=flagged,windows=windows)
        if late and flagged>=SUPPORT_SHARE:report['verdict']='support'
        elif not late or flagged<REFUTE_SHARE:report['verdict']='refute'
        else:report['verdict']='mixed'
        if not report['final_snapshot']:report['censoring_note']='Counts end at the last complete snapshot before process close.'
    report.update(criteria=plan['criteria'],input_sha256=hashes,
        input_bytes_unchanged=all(sha(Path(k))==v for k,v in hashes.items()),
        scope='Solver-callback counts of an idle 1 s native diagnostic; not a physical trajectory, repair or qualification',
        whole_testbed_qualified=False)
    (out/'readback.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k not in ('windows','steps')},indent=2))
    raise SystemExit(not report['input_bytes_unchanged'])


if __name__=='__main__':main()
