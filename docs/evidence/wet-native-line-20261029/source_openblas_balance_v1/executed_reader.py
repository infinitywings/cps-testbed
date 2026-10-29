"""Primary stock audit for an exact source compute-runtime control."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
from sim.materialflow.source_channels import NODES


def main():
    p=argparse.ArgumentParser();p.add_argument('--build',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output;out.mkdir(parents=True,exist_ok=False);(out/'executed_reader.py').write_bytes(Path(__file__).read_bytes())
    manifest=json.loads((a.build/'manifest.json').read_text());path=a.build/manifest['artifact'];digest=hashlib.sha256(path.read_bytes()).hexdigest()
    with path.open(newline='') as stream:rows=[{k:float(v) for k,v in r.items()} for r in csv.DictReader(stream)]
    residual=[0.,0.,0.];initial=None;finite=True
    for row in rows:
        stored=[sum(row[n+'.'+field] for n in NODES) for field in ['mass','tracerMass','energy']]
        work=row['source.pump.work']+sum(row[n+'.mechanicalExchange'] for n in NODES if n!='source.pump')
        if initial is None:initial=stored+[work]
        residual=[max(old,abs(x)) for old,x in zip(residual,[stored[0]-initial[0],stored[1]-initial[1],stored[2]-initial[2]-work+initial[3]])]
        finite &= all(math.isfinite(v) for v in [*stored,work]) and all(row[n+'.mass']>0 and row[n+'.tracerMass']>=-1e-10 for n in NODES)
    checks={'producer_complete':manifest['passed'],'hash_identity':digest==manifest['artifact_sha256'],
        'horizon20s':bool(rows) and rows[0]['time']==0 and abs(rows[-1]['time']-20)<1e-8,
        'finite_positive_stocks':finite,'primary_balance':all(x<=y for x,y in zip(residual,[1e-5,1e-10,5])),
        'bytes_unchanged':hashlib.sha256(path.read_bytes()).hexdigest()==digest}
    result={'primary_source_checks_passed':all(checks.values()),'checks':checks,'maximum_M_T_E_residuals':residual,
        'csv_sha256':digest,'scope':'Source20s primary balances only; no coupled line or factory admission','whole_testbed_qualified':False}
    (out/'readback.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2));raise SystemExit(not all(checks.values()))


if __name__=='__main__':main()
