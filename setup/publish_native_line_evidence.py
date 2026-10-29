"""Publish exact selected native line evidence, retaining raw runtimes in RKA archive."""
import hashlib
import json
from pathlib import Path
import shutil

ROOT=Path(__file__).resolve().parents[1]


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    base=ROOT/'outputs/wet_native_line_20261029';out=ROOT/'docs/evidence/wet-native-line-20261029'
    receipts=list(base.glob('*_bounded_receipt.json'))
    if out.exists() or len(receipts)!=21 or any(json.loads(p.read_text())['status'] not in ('terminal','wall_budget_exhausted') for p in receipts):
        raise ValueError('Fresh publication and21closed producers required')
    out.mkdir(parents=True,exist_ok=False);members=[]
    def copy(path,relative):
        target=out/relative;target.parent.mkdir(parents=True,exist_ok=True);digest=sha(path);shutil.copyfile(path,target)
        if sha(path)!=digest or sha(target)!=digest:raise ValueError('Published evidence differs')
        members.append({'path':target.relative_to(out).as_posix(),'bytes':target.stat().st_size,'sha256':digest})
    for path in sorted(base.rglob('*')):
        if not path.is_file() or path.suffix=='.pyc':continue
        relative=path.relative_to(base)
        if any(p in ['runtime','retained_runtime','temporary','upstream_1_27_1','filesystem','mplconfig'] for p in relative.parts):continue
        if path.suffix not in ['.json','.jsonl','.log','.py','.c','.png','.svg']:continue
        copy(path,relative)
    for name in ['line_input_pilot_v4','line_input_pilot_v5','preopen_line_pilot_v1','line_input_openblas_v1']:
        copy(base/name/'line_res.csv',Path(name)/'line_res.csv')
    dependency=ROOT/'outputs/native_compute_dependencies_20261029/openblas_0_3_20'
    for name in ['download.json','runtime.json','symlink_inventory.json']:copy(dependency/name,Path('compute_dependency')/name)
    index={'bounded_producers':21,'members':members,'source_and_published_bytes_verified':True,
        'scope':'Legacy idle behavior preserved; actual cold source-line startup remains incomplete; all original failures retained',
        'complete_active_line_admissions':0,'whole_testbed_qualified':False}
    (out/'manifest.json').write_text(json.dumps(index,indent=2)+'\n')
    print(json.dumps({'members':len(members),'bytes':sum(p['bytes'] for p in members)}))


if __name__=='__main__':main()
