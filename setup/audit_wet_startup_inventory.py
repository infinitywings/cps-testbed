"""Run the independent cut reader for every explicit terminal ownership receipt."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]


def main():
    p=argparse.ArgumentParser();p.add_argument('--base',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=False);rows=[]
    for receipt in sorted(a.base.glob('*_bounded_receipt.json')):
        owner=json.loads(receipt.read_text())
        if owner['status'] not in ['terminal','wall_budget_exhausted']:raise ValueError('Live or unknown owner')
        name=receipt.name.removesuffix('_bounded_receipt.json');out=a.output/name
        run=subprocess.run([sys.executable,str(ROOT/'setup/audit_wet_startup_cut.py'),str(a.base/name),
            '--output',str(out),'--plan',str(a.plan)],capture_output=True,text=True)
        if not (out/'readback.json').is_file():raise RuntimeError(name+': '+run.stderr)
        r=json.loads((out/'readback.json').read_text())
        rows.append({'case':name,'exit_code':run.returncode,'passed':r['passed'],'outcome':r['outcome']})
    (a.output/'inventory.json').write_text(json.dumps(rows,indent=2)+'\n')
    print(json.dumps({'cases':len(rows),'pass':sum(r['passed'] for r in rows),
        'nonpass':sum(not r['passed'] for r in rows),'whole_testbed_qualified':False},indent=2))


if __name__=='__main__':main()
