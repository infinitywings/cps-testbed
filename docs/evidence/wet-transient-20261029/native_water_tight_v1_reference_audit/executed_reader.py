"""Compare completed active source traces at the frozen common0.1s observations.

Equivalence here is limited to the declared20s source experiment, never factory scope.
"""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path


def sha(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def observations(build):
    manifest=json.loads((build/'manifest.json').read_text())
    if not manifest['passed']:raise ValueError('Completed producer required')
    path=build/manifest['artifact'];digest=sha(path)
    if digest!=manifest['artifact_sha256']:raise ValueError('Artifact digest differs')
    rows={}
    with path.open(newline='') as stream:
        for row in csv.DictReader(stream):
            t=float(row['time']);index=round(t*10)
            if abs(t-index/10)<1e-8:rows[index]=row
    return manifest,path,digest,rows


def main():
    p=argparse.ArgumentParser();p.add_argument('--reference',type=Path,required=True)
    p.add_argument('--candidate',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--plan',type=Path,default=Path('configs/design/wet_startup_cuts_v18.json'));a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=False);reader=Path(__file__).read_bytes()
    (a.output/'executed_reader.py').write_bytes(reader);(a.output/'plan.json').write_bytes(a.plan.read_bytes())
    plan=json.loads(a.plan.read_text());rm,rp,rhash,r=observations(a.reference);cm,cp,chash,c=observations(a.candidate)
    nodes=['source.'+n for n in ['raw','pump','header','bypass','suction']]+['feed[1]','feed[2]','receiver[1]','receiver[2]']
    fields={'mass_kg':[n+'.mass' for n in nodes]+['feed[1].transferredMass','feed[2].transferredMass'],
        'tracer_kg':[n+'.tracerMass' for n in nodes]+['feed[1].transferredTracer','feed[2].transferredTracer'],
        'energy_J':[n+'.energy' for n in nodes]+['source.pump.work']+
            [n+'.mechanicalExchange' for n in nodes if n!='source.pump']+
            ['feed[1].transferredEnthalpy','feed[2].transferredEnthalpy'],
        'pressure_Pa':['source.pressure','source.pump.pressure'],
        'flow_kg_s':['feed[1].massFlow','feed[2].massFlow','source.bypass.massFlow']}
    horizon=round(plan['simulation_horizon_s']*10);required=set(range(horizon+1));common=sorted(required&r.keys()&c.keys())
    checks={'full_frozen_observation_grid':required<=r.keys() and required<=c.keys(),
        'same_source_medium_schedule':rm['model'].replace('PTEquilibrated','Equilibrated')==cm['model'].replace('PTEquilibrated','Equilibrated'),
        'actual_commands_match':all(all(float(r[t][n])==float(c[t][n]) for n in
            ['source.pumpCommand','feed[1].command','feed[2].command']) for t in common)}
    maxima={};locations={}
    for metric,names in fields.items():
        valid=bool(common) and all(math.isfinite(float(rows[t][n])) for rows in [r,c] for t in common for n in names)
        checks[metric+'_finite_values']=valid
        if not valid:
            maxima[metric]=None;locations[metric]=None;checks[metric+'_within_limit']=False
            continue
        value,name,index=max((abs(float(r[t][n])-float(c[t][n])),n,t) for t in common for n in names)
        maxima[metric]=value;locations[metric]={'field':name,'time_s':index/10}
        checks[metric+'_within_limit']=value<=plan['pt_reference_limits'][metric]
    checks['source_bytes_unchanged']=sha(rp)==rhash and sha(cp)==chash and Path(__file__).read_bytes()==reader
    result={'passed':all(checks.values()),'scope':'common-grid equivalence only for the active20s source experiment',
        'whole_testbed_qualified':False,'checks':checks,'common_times':len(common),
        'maximum_absolute_differences':maxima,'maximum_locations':locations,
        'limits':plan['pt_reference_limits'],'reference_csv_sha256':rhash,'candidate_csv_sha256':chash,
        'reader_sha256':hashlib.sha256(reader).hexdigest()}
    (a.output/'readback.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n');print(json.dumps(result,indent=2,allow_nan=False))
    raise SystemExit(0 if result['passed'] else 1)


if __name__=='__main__':main()
