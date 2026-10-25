"""New attempt from verified complete receipts; interrupted directories stay put.

No result is inferred from a partial world. The unchanged gate recomputes every
case from imported hash-verified current-backend arrays and new missing worlds.
"""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
from setup.run_factory_effect_gate import load,write_json
from setup.audit_factory_effect_gate import verified_raw,schedule_matches
from setup.audit_factory_ledger import audit as ledger
from setup.run_factory_comparison_v2 import verify_record_scope
from sim.runner.adapters.factory import FactoryAdapter
from sim.runner.contracts import digest
from sim.runner.engine import source_manifest

ROOT=Path(__file__).resolve().parents[1]
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def prepare(parent,out):
    parent,out=parent.resolve(),out.resolve()
    if not out.is_relative_to(ROOT/'outputs') or out.exists() or parent.is_relative_to(out) or out.is_relative_to(parent):
        raise ValueError('Use a fresh, separate workspace output attempt')
    old,bed=load(parent)
    if old['version']!=5 or 'domain_repair' not in old:
        raise ValueError('Expected the declared current trial-domain v5 gate')
    spec={**old['testbed'],'cache_directory':str(out/'bank')}
    target_bed=FactoryAdapter(spec)
    if target_bed.info['backend_id']!=old['backend_id']:
        raise ValueError('Backend changed; complete receipts cannot transfer')
    planned=[];incomplete=[]
    for case in old['controls']:
        result=parent/'cases'/case['name']/'result.json'
        if result.exists():
            saved=json.loads(result.read_text())
            if saved['case']!=case or [r['seed'] for r in saved['rows']]!=old['seeds']:
                raise ValueError('Completed case identity changed')
        for seed in old['seeds']:
            key=digest({'seed':seed,'plan':case['plan']});source=bed.root/key
            if not (source/'receipt.json').exists():
                incomplete.append({'case':case['name'],'seed':seed,'directory':str(source),'directory_exists':source.exists()})
                continue
            raw,receipt=verified_raw(source)
            verify_record_scope(raw,receipt,old,seed,case['plan'])
            if not schedule_matches(raw,case['plan']) or not ledger(source)['passed']:
                raise ValueError('Completed raw schedule/ledger failed')
            members={**receipt['files'],'receipt.json':sha(source/'receipt.json')}
            for name in members:
                path=source/name
                if Path(name).name!=name or path.is_symlink() or not path.is_file():
                    raise ValueError('Only flat regular receipt members can be imported')
            planned.append({'case':case['name'],'seed':seed,'source':str(source),'target':str(target_bed.root/key),'members':members})
    out.mkdir(parents=True,exist_ok=False)
    m=deepcopy(old);m['testbed']=spec;m['source']=source_manifest()
    m['continuation']={'id':'v5-verified-receipt-continuation-20261025','parent':str(parent),
        'parent_manifest_sha256':sha(parent/'manifest.json'),'import_plan_sha256':digest(planned),
        'incomplete_worlds_retained':incomplete,'preparer_sha256':sha(Path(__file__)),
        'rule':'No failed/partial world imported. Complete raw records retain original freshness flags. All case totals are recomputed by the unchanged gate.'}
    write_json(out/'manifest.json',m);(out/'manifest.sha256').write_text(digest(m))
    write_json(out/'continuation_import_plan.json',planned)
    for record in planned:
        source,target=Path(record['source']),Path(record['target'])
        target.mkdir(parents=True,exist_ok=False)
        for name,expected in record['members'].items():
            if sha(source/name)!=expected:raise ValueError('Source changed during import')
            shutil.copyfile(source/name,target/name)
            if sha(target/name)!=expected:raise ValueError('Imported bytes differ')
    (out/'continuation_preparer.py').write_bytes(Path(__file__).read_bytes())
    write_json(out/'continuation_import_receipt.json',{'passed':True,'imported_complete_worlds':len(planned),
        'incomplete_worlds_not_imported':incomplete,'plan_sha256':digest(planned)})
    print(json.dumps({'prepared':str(out),'imported_complete_worlds':len(planned),'missing_worlds':len(incomplete),'backend_id':m['backend_id']}),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--parent',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();prepare(a.parent,a.output)
