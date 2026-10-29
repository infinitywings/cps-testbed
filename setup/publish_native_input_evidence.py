"""Publish selected exact IO evidence; full binaries/generated sources stay archived."""
import hashlib
import json
from pathlib import Path
import shutil

ROOT=Path(__file__).resolve().parents[1]


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    base=ROOT/'outputs/wet_native_io_20261029';out=ROOT/'docs/evidence/wet-native-inputs-20261029'
    if out.exists():raise ValueError('Preserve prior publication')
    receipts=sorted(base.glob('*_bounded_receipt.json'))
    if len(receipts)!=10 or any(json.loads(p.read_text())['status']!='terminal' for p in receipts):raise ValueError('Ten closed producers required')
    out.mkdir(parents=True,exist_ok=False);members=[]
    def copy(path,relative):
        target=out/relative;target.parent.mkdir(parents=True,exist_ok=True);digest=sha(path)
        shutil.copyfile(path,target)
        if sha(path)!=digest or sha(target)!=digest:raise ValueError('Published bytes differ')
        members.append({'path':target.relative_to(out).as_posix(),'bytes':target.stat().st_size,'sha256':digest})
    for path in sorted(base.rglob('*')):
        if not path.is_file() or path.suffix=='.pyc':continue
        relative=path.relative_to(base)
        if any(p in ['runtime','retained_runtime','temporary','upstream_1_27_1'] for p in relative.parts):continue
        if path.suffix not in ['.json','.jsonl','.log','.py','.c']:continue
        copy(path,relative)
    for name in ['water_input_full_v1','stock_input_full_v1']:
        copy(base/name/'source_res.csv',Path(name)/'source_res.csv')
    record={'scope':'Two20s typed-input source admissions plus original failures; no full-factory qualification',
        'bounded_producers':10,'adapter_compilations':3,'whole_testbed_qualified':False,
        'members':members,'source_and_published_bytes_verified':True}
    (out/'manifest.json').write_text(json.dumps(record,indent=2)+'\n')
    print(json.dumps({'members':len(members),'bytes':sum(p['bytes'] for p in members)}))


if __name__=='__main__':main()
