"""Hash-bind explicit closed wet-development versions; never infer qualification."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import zipfile

ROOT=Path(__file__).resolve().parents[1]


def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('--closed-through',type=int,required=True)
    p.add_argument('--closed-from',type=int,default=1)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output.resolve()
    if not out.is_relative_to(ROOT/'outputs') or out.exists():raise ValueError('Fresh project output required')
    base=ROOT/'outputs/wet_production_20261028'
    paths=[]
    for f in base.iterdir():
        match=re.match(r'cold_graph_v(\d+)(?:_|$)',f.stem if f.is_file() else f.name)
        if match and a.closed_from<=int(match[1])<=a.closed_through or f.name in ['pump_eos_reference_v1','pump_eos_frozen_audit_v1']:
            paths.extend(f.rglob('*') if f.is_dir() else [f])
    for n in ['models/materialflow/CPSWetProduction.mo','models/materialflow/CPSWetPump.mo',
              'models/materialflow/CPSWetMaterial.mo','models/materialflow/vendor',
              'setup/run_wet_production_bounded.py','setup/audit_wet_production_cold.py',
              'setup/audit_wet_pump_eos.py','setup/build_processnet.py',
              'tests/test_wet_production_failure_audit.py',
              'setup/archive_wet_production_checkpoint.py','docs/PROGRESS.md',
              'docs/scenarios/WET_PRODUCTION_PROGRESS_20261028_EN.md',
              'docs/scenarios/WET_PRODUCTION_REALIZATION_EN.md','docs/scenarios/CURRENT_DESIGN_AND_MEDIA_EN.md']:
        f=ROOT/n;paths.extend(f.rglob('*') if f.is_dir() else [f])
    paths.extend((ROOT/'configs/design').glob('wet*.json'))
    paths=sorted(set(f.resolve() for f in paths if f.is_file() and f.suffix!='.pyc'))
    if any(not f.is_relative_to(ROOT) or f.is_symlink() or f.name.startswith('.env') for f in paths):
        raise ValueError('Out-of-scope or credential source')
    out.mkdir(parents=True,exist_ok=False);archive=out/'wet_graph_closed.zip';members=[]
    with zipfile.ZipFile(archive,'x') as z:
        for f in paths:
            name=f.relative_to(ROOT).as_posix();digest=sha(f)
            z.write(f,name,compress_type=zipfile.ZIP_STORED if f.suffix=='.gz' else zipfile.ZIP_DEFLATED)
            if sha(f)!=digest:raise ValueError('Evidence changed during snapshot: '+name)
            members.append({'path':name,'sha256':digest,'bytes':f.stat().st_size})
    with zipfile.ZipFile(archive) as z:
        if z.testzip() is not None:raise ValueError('Archive CRC failure')
        for item in members:
            with z.open(item['path']) as f:
                if hashlib.file_digest(f,'sha256').hexdigest()!=item['sha256']:raise ValueError('Member mismatch')
    m={'archive':archive.name,'bytes':archive.stat().st_size,'sha256':sha(archive),
       'members':members,'members_verified':True,'closed_through_version':a.closed_through,
       'closed_from_version':a.closed_from,
       'scope':'Closed cold-graph implementation failures, exact raw snapshots, bounded diagnostics and EOS identity; not qualified dynamic/whole-factory evidence. Later live versions excluded.'}
    (out/'manifest.json').write_text(json.dumps(m,indent=2)+'\n')
    print(json.dumps({k:v for k,v in m.items() if k!='members'}))


if __name__=='__main__':main()
