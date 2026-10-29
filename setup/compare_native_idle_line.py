"""Compare complete legacy idle trajectories after hardware/controller extraction."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
from sim.materialflow.line_channels import LINE_STOCKS


def read(folder):
    m=json.loads((folder/'manifest.json').read_text());path=folder/m['artifact']
    if not m['passed'] or hashlib.sha256(path.read_bytes()).hexdigest()!=m['artifact_sha256']:raise ValueError('Complete hash-bound trajectory required')
    with path.open(newline='') as stream:rows=[{k:float(v) for k,v in r.items()} for r in csv.DictReader(stream)]
    return {round(r['time']*10):r for r in rows if abs(r['time']-round(r['time']*10)/10)<1e-8},m['artifact_sha256']


def main():
    p=argparse.ArgumentParser();p.add_argument('--candidate',type=Path,required=True);p.add_argument('--reference',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args();out=a.output;out.mkdir(parents=True,exist_ok=False)
    (out/'executed_reader.py').write_bytes(Path(__file__).read_bytes());c,ch=read(a.candidate);r,rh=read(a.reference);common=set(range(201))&c.keys()&r.keys()
    fields={'mass_kg':[f'line.{n}.mass' for n in LINE_STOCKS],
        'tracer_kg':[f'line.{n}.tracerMass' for n in LINE_STOCKS],
        'energy_J':[f'line.{n}.energy' for n in LINE_STOCKS]+['line.recirculation.work']+
            [f'line.{n}.mechanicalExchange' for n in LINE_STOCKS if n!='recirculation'],
        'pressure_Pa':['line.recirculation.pressure'],
        'flow_kg_s':[f'line.{n}.massFlow' for n in ['waterFeed','stockFeed','toReactor','toBuffer','toReceiver']]}
    maxima={key:max(abs(c[t][name]-r[t][name]) for t in common for name in names) for key,names in fields.items()}
    limits={'mass_kg':1e-5,'tracer_kg':1e-10,'energy_J':5,'pressure_Pa':5,'flow_kg_s':1e-4}
    passed=len(common)==201 and all(maxima[k]<=v for k,v in limits.items())
    report={'legacy_idle_equivalence_passed':passed,'common_times':len(common),'maxima':maxima,'limits':limits,
        'candidate_sha256':ch,'reference_sha256':rh,'scope':'Refactored legacy idle line20s only, not active source/line or factory',
        'whole_testbed_qualified':False}
    (out/'readback.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2));raise SystemExit(not passed)


if __name__=='__main__':main()
