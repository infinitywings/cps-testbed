"""Publish a small, byte-verified portable index; full original evidence stays in RKA."""
import hashlib
import json
from pathlib import Path
import shutil

ROOT=Path(__file__).resolve().parents[1]


def sha(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def main():
    base=ROOT/'outputs/wet_jacobian_diagnosis_20261029'
    out=ROOT/'docs/evidence/wet-jacobian-20261029'
    receipts=sorted(base.glob('*_bounded_receipt.json'))
    if len(receipts)!=12 or any(json.loads(p.read_text())['status']!='terminal' for p in receipts):
        raise ValueError('Exactly twelve closed producers required')
    if out.exists():raise ValueError('Preserve prior published evidence')
    out.mkdir(parents=True,exist_ok=False);members=[]

    def copy(source,relative):
        target=out/relative;target.parent.mkdir(parents=True,exist_ok=True)
        digest=sha(source);shutil.copyfile(source,target)
        if sha(source)!=digest or sha(target)!=digest:raise ValueError('Publication bytes changed')
        members.append({'path':str(target.relative_to(out).as_posix()),'sha256':digest,'bytes':target.stat().st_size})

    for receipt in receipts:
        case=receipt.name.removesuffix('_bounded_receipt.json');folder=base/case
        copy(receipt,Path(case)/'ownership.json')
        for name in ['manifest.json','result.json','initial_metadata.json','source_res.csv','plan.json']:
            if (folder/name).is_file():copy(folder/name,Path(case)/name)
        audit=base/'independent_inventory_v1'/case
        for name in ['readback.json','executed_reader.py','plan.json']:
            copy(audit/name,Path(case)/'independent_audit'/name)
        for source in sorted((folder/'source').rglob('*.py')):
            copy(source,Path(case)/'executed_sources'/source.relative_to(folder/'source'))
    for folder,names in [('pressure_block_affinity_audit_v1',['readback.json','printed_block.txt','executed_reader.py']),
                         ('water_me_initial_probe_v1',['rhs_probe.json']),
                         ('independent_inventory_v1',['inventory.json'])]:
        for name in names:copy(base/folder/name,Path(folder)/name)
    result={'scope':'Twelve terminal implementation diagnostics; zero new physical admissions',
        'whole_testbed_qualified':False,'members':members,'source_and_published_bytes_verified':True}
    (out/'manifest.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'members':len(members),'bytes':sum(m['bytes'] for m in members),'whole_testbed_qualified':False}))


if __name__=='__main__':main()
