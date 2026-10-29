"""Compare an explicitly incomplete source prefix; never upgrade full admission."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path


def sha(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def load(build):
    manifest=json.loads((build/'manifest.json').read_text());path=build/manifest['artifact']
    digest=sha(path)
    if digest!=manifest['artifact_sha256']:raise ValueError('Artifact hash differs')
    rows=[{k:float(v) for k,v in r.items()} for r in csv.DictReader(path.open(newline=''))]
    if not rows:raise ValueError('No prefix observations')
    if not all(math.isfinite(v) for r in rows for v in r.values()):raise ValueError('Nonfinite trajectory value')
    if any(b['time']<a['time'] for a,b in zip(rows,rows[1:])):raise ValueError('Nonmonotonic observations')
    return manifest,path,digest,rows


def main():
    p=argparse.ArgumentParser();p.add_argument('case',type=Path);p.add_argument('--reference',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--plan',type=Path,default=Path('configs/design/wet_startup_cuts_v24.json'));a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=False);reader=Path(__file__).read_bytes()
    (a.output/'executed_reader.py').write_bytes(reader);(a.output/'plan.json').write_bytes(a.plan.read_bytes())
    plan=json.loads(a.plan.read_text());cm,cp,chash,c=load(a.case);rm,rp,rhash,r=load(a.reference)
    owner=json.loads(a.case.with_name(a.case.name+'_bounded_receipt.json').read_text())
    checks={'terminal_incomplete_source':owner['status'] in ('terminal','wall_budget_exhausted') and cm['passed'] is False,
        'completed_native_reference':rm['passed'] is True,'same_model':cm['model']==rm['model'],
        'source_matches':all(sha(a.case/Path(n).name)==h for n,h in owner['source_sha256'].items())}
    nodes=['source.'+n for n in ['raw','pump','header','bypass','suction']]+['feed[1]','feed[2]','receiver[1]','receiver[2]']
    fields={'mass_kg':[n+'.mass' for n in nodes]+[f'feed[{i}].transferredMass' for i in [1,2]],
        'tracer_kg':[n+'.tracerMass' for n in nodes]+[f'feed[{i}].transferredTracer' for i in [1,2]],
        'energy_J':[n+'.energy' for n in nodes]+['source.pump.work']+[n+'.mechanicalExchange' for n in nodes if n!='source.pump']+
            [f'feed[{i}].transferredEnthalpy' for i in [1,2]],
        'pressure_Pa':['source.pressure','source.pump.pressure'],
        'flow_kg_s':['source.bypass.massFlow','feed[1].massFlow','feed[2].massFlow']}
    index=lambda rows:{round(v['time']*10):v for v in rows if abs(v['time']-round(v['time']*10)/10)<1e-8}
    ci,ri=index(c),index(r);required=set(range(round(c[-1]['time']*10)+1))
    checks['full_prefix_observation_grid']=required<=ci.keys() and required<=ri.keys()
    maxima={metric:max(abs(ci[i][name]-ri[i][name]) for i in required for name in names)
            for metric,names in fields.items()} if checks['full_prefix_observation_grid'] else None
    checks['prefix_reference_within_original_limits']=maxima is not None and all(maxima[k]<=v for k,v in plan['pt_reference_limits'].items())
    checks['prefix_commands_match']=checks['full_prefix_observation_grid'] and all(ci[i][name]==ri[i][name]
        for i in required for name in ['source.pumpCommand','feed[1].command','feed[2].command'])
    maximum=[0.,0.,0.];initial=None
    for v in c:
        total=[sum(v[n+'.'+f] for n in nodes) for f in ['mass','tracerMass','energy']]
        work=v['source.pump.work']+sum(v[n+'.mechanicalExchange'] for n in nodes if n!='source.pump')
        if initial is None:initial=total+[work]
        maximum=[max(old,abs(value)) for old,value in zip(maximum,[total[0]-initial[0],total[1]-initial[1],total[2]-initial[2]-work+initial[3]])]
    limits=[plan[k] for k in ['mass_residual_limit_kg','tracer_residual_limit_kg','energy_residual_limit_J']]
    checks['prefix_primary_conservation']=all(x<=y for x,y in zip(maximum,limits))
    checks['positive_prefix_stocks']=all(v[n+'.mass']>0 for v in c for n in nodes)
    checks['unchanged_inputs']=sha(cp)==chash and sha(rp)==rhash and Path(__file__).read_bytes()==reader
    result={'prefix_checks_passed':all(checks.values()),'checks':checks,
        'scope':'Incomplete source prefix only; no full20s physical admission, speed or attack-effect claim',
        'full_physical_admission_passed':False,'full_physical_endpoints':None,'whole_testbed_qualified':False,
        'prefix_end_s':c[-1]['time'],'common_prefix_times':len(required),'maximum_prefix_reference_differences':maxima,
        'maximum_prefix_primary_residuals':maximum,'candidate_csv_sha256':chash,'reference_csv_sha256':rhash}
    (a.output/'readback.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n');print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['prefix_checks_passed'] else 1)


if __name__=='__main__':main()
