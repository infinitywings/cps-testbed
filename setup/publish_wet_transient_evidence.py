"""Publish immutable source-transient diagnostics with independently checked bytes."""
import hashlib
import json
from pathlib import Path
import shutil
import argparse

ROOT=Path(__file__).resolve().parents[1]


def sha(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('--append-master-contract',action='store_true');a=p.parse_args()
    base=ROOT/'outputs/wet_transient_diagnosis_20261029';out=ROOT/'docs/evidence/wet-transient-20261029'
    if a.append_master_contract:
        index_path=out/'manifest.json';old=index_path.read_bytes();index=json.loads(old)
        if not all(sha(out/m['path'])==m['sha256'] for m in index['members']):raise ValueError('Prior portable bytes differ')
        source=base/'fmi_master_contract_v1';prior=source/'portable_manifest_before.json'
        if prior.exists():raise ValueError('Preserve prior append attempt')
        prior.write_bytes(old)
        for path in sorted(source.iterdir()):
            if not path.is_file():continue
            target=out/'fmi_master_contract_v1'/path.name
            if target.exists():raise ValueError('Append must not replace evidence')
            target.parent.mkdir(parents=True,exist_ok=True);digest=sha(path);shutil.copyfile(path,target)
            if sha(path)!=digest or sha(target)!=digest:raise ValueError('Append bytes differ')
            index['members'].append({'path':target.relative_to(out).as_posix(),'bytes':target.stat().st_size,'sha256':digest})
        index_path.write_text(json.dumps(index,indent=2)+'\n')
        print(json.dumps({'members':len(index['members']),'prior_manifest_preserved':True}));return
    receipts=sorted(base.glob('*_bounded_receipt.json'))
    if len(receipts)!=5 or any(json.loads(p.read_text())['status']!='terminal' for p in receipts):
        raise ValueError('Five closed producers required')
    if out.exists():raise ValueError('Preserve prior portable evidence')
    out.mkdir(parents=True,exist_ok=False);members=[]
    def copy(source,relative):
        target=out/relative;target.parent.mkdir(parents=True,exist_ok=True);digest=sha(source)
        shutil.copyfile(source,target)
        if sha(source)!=digest or sha(target)!=digest:raise ValueError('Evidence changed while publishing')
        members.append({'path':target.relative_to(out).as_posix(),'bytes':target.stat().st_size,'sha256':digest})
    for receipt in receipts:
        name=receipt.name.removesuffix('_bounded_receipt.json');case=base/name
        copy(receipt,Path(name)/'ownership.json')
        for item in ['manifest.json','result.json','initial_metadata.json','plan.json','successful_solver_returns.jsonl','transient_prefix.csv','source_res.csv']:
            if (case/item).is_file():copy(case/item,Path(name)/item)
        for source in sorted((case/'source').rglob('*.py')):
            copy(source,Path(name)/'executed_sources'/source.relative_to(case/'source'))
        for item in ['readback.json','executed_reader.py','plan.json']:
            copy(base/'independent_inventory_v2'/name/item,Path(name)/'independent_admission'/item)
    for name in ['error_window_v2_audit_v1','error_window_v2_audit_v2','xml_nominals_bdf2_v2_prefix_audit_v1',
            'native_water_tight_v1_reference_audit','fmi_interface_inspection_v1','verification_v1']:
        for source in sorted((base/name).rglob('*')):
            if source.is_file() and source.suffix!='.pyc':copy(source,Path(name)/source.relative_to(base/name))
    copy(base/'independent_inventory_v2/inventory.json',Path('admission_inventory.json'))
    index={'scope':'Five terminal producers; short successful diagnostic and tighter native reference only',
        'whole_testbed_qualified':False,'new_fmi_source_admissions':0,'native_reference_source_admissions':1,
        'members':members,'all_source_and_published_bytes_verified':True}
    (out/'manifest.json').write_text(json.dumps(index,indent=2)+'\n')
    print(json.dumps({'members':len(members),'bytes':sum(m['bytes'] for m in members)}))


if __name__=='__main__':main()
