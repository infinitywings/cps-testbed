"""Read-only paired thermal accounting before downstream trajectories diverge."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from setup.audit_factory_effect_gate import verified_raw


def analyze(root,case,start,end):
    paths=[root/'cases'/name/'result.json' for name in ('clean',case)]
    cases=[json.loads(p.read_text()) for p in paths]
    reference={r['seed']:r for r in cases[0]['rows']}
    result={'scope':'Matched thermal accounting; no isolated mediation claim or gate amendment',
        'case':case,'window_s':[start,end],
        'source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'input_sha256':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},'records':[]}
    counters=['coldE','coldSourceHeat','coldAmbientHeat','coldPumpWork','coldMechanical']
    counters += [f'{kind}CumHeat[{i}]' for kind in ('hot','cold') for i in range(1,5)]
    for row in cases[1]['rows']:
        record={'seed':row['seed'],'worlds':{}}
        for label,r in [('clean',reference[row['seed']]),('intervention',row)]:
            folder=Path(r['directory']);_,receipt=verified_raw(folder)
            assert receipt['seed']==row['seed']
            samples={}
            with gzip.open(folder/'native_trace.jsonl.gz','rt',encoding='utf-8') as stream:
                for text in stream:
                    v=json.loads(text)
                    if v['time_s'] in (start,end):samples[v['time_s']]=v
            a,b=samples[start],samples[end]
            record['worlds'][label]={
                'receipt_sha256':hashlib.sha256((folder/'receipt.json').read_bytes()).hexdigest(),
                'signed_counter_changes_kj':{k:(b['physical'][k]-a['physical'][k])/1000 for k in counters},
                'end':{k:b[k] for k in ('hot_c','cold_c','A_cool_w','B_cool_w','shipped_kg')},
                'end_reactors':{line:{k:b[line][k] for k in ('phases','reactor_c')} for line in ('A','B')}}
        result['records'].append(record)
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('directory',type=Path);p.add_argument('case')
    p.add_argument('--start',type=int,required=True);p.add_argument('--end',type=int,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if a.end<=a.start:raise ValueError('Positive accounting window required')
    result=analyze(a.directory.resolve(),a.case,a.start,a.end)
    with a.output.open('x',encoding='utf-8') as stream:json.dump(result,stream,indent=2)
    for r in result['records']:
        print(json.dumps(r))
