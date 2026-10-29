"""Check live/native equality, raw event-phase delivery and exact runtime identity."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path


def sha(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('case',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=False);reader=Path(__file__).read_bytes()
    (a.output/'executed_reader.py').write_bytes(reader)
    paths={name:a.case/name for name in ['source_res.csv','native_res.csv','snapshots.jsonl','plan.json','result.json','manifest.json']}
    before={name:sha(path) for name,path in paths.items()};plan=json.loads(paths['plan.json'].read_text());result=json.loads(paths['result.json'].read_text())
    live=[{k:float(v) for k,v in r.items()} for r in csv.DictReader(paths['source_res.csv'].open(newline=''))]
    native=list(csv.DictReader(paths['native_res.csv'].open(newline='')))
    raw=[json.loads(s) for s in paths['snapshots.jsonl'].read_text().splitlines()]
    fields=list(live[0]);index={round(float(r['time'])*10):r for r in native if abs(float(r['time'])-round(float(r['time'])*10)/10)<1e-8}
    delivered={0:raw[0]}
    for r in raw[1:]:delivered[round(r['target_s']*10)]=r
    checks={'source_producer_completed':result.get('full_source_producer_completed') is True and result['process_exit_code']==0,
        'exact_201_grid':len(live)==201 and all(abs(r['time']-i*.1)<1e-8 for i,r in enumerate(live)),
        'raw_sequences':len(raw)==204 and [r['native_sequence'] for r in raw[1:]]==list(range(1,204)),
        'raw_monotonic':all(b['time']>=a['time'] for a,b in zip(raw,raw[1:])),
        'raw_no_overshoot':all(r['time']<=r['target_s']+1e-8 for r in raw[1:]),
        'declared_event_phases':sorted(r['target_s'] for r in raw[1:] if r['phase']=='declared_event')==plan['scheduled_event_phases']==[1.,2.,10.],
        'raw_to_delivered_exact':set(delivered)==set(range(201)) and all(all(r[name]==delivered[i][name] for name in fields) for i,r in enumerate(live)),
        'native_complete_grid':set(range(201))<=index.keys(),
        'exact_runtime_copy':all(sha(a.case/'runtime'/m['path'])==m['sha256'] for m in plan['runtime_members'])}
    maxima={name:None for name in fields}
    if checks['native_complete_grid']:
        maxima={name:max(abs(r[name]-float(index[i][name])) for i,r in enumerate(live)) for name in fields}
        checks['live_native_roundtrip_consistency']=all(all(math.isclose(r[name],float(index[i][name]),rel_tol=1e-12,abs_tol=1e-12) for name in fields) for i,r in enumerate(live))
    else:checks['live_native_roundtrip_consistency']=False
    checks['inputs_unchanged']=all(sha(paths[name])==digest for name,digest in before.items()) and Path(__file__).read_bytes()==reader
    report={'transport_source_checks_passed':all(checks.values()),'checks':checks,
        'scope':'Exact timed water-source/declared-event transport only; no generic boundary-event, plant-actuation or factory qualification',
        'whole_testbed_qualified':False,'live_rows':len(live),'raw_frames':len(raw),
        'maximum_live_native_absolute_differences':maxima,'input_sha256':before,'reader_sha256':hashlib.sha256(reader).hexdigest()}
    (a.output/'readback.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k not in ['maximum_live_native_absolute_differences','input_sha256']},indent=2))
    raise SystemExit(0 if report['transport_source_checks_passed'] else 1)


if __name__=='__main__':main()
