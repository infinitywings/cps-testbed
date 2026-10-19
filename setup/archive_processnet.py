"""Archive scoped source/evidence with member hashes; preserve all development failures.

Run only after the named study/development processes have stopped. This script
does not infer a passing scientific result from the existence of output files.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

ROOT=Path(__file__).resolve().parents[1]


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--exclude-prefix',action='append',default=[]);p.add_argument('--include-prefix',action='append',default=[]);p.add_argument('--skip-runtime-diagnostics',action='store_true');a=p.parse_args()
    out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    tracked=subprocess.check_output(['git','ls-files'],cwd=ROOT,text=True).splitlines()
    source=[ROOT/name for name in tracked if any(word in name.lower() for word in ('processnet','modelica','concentration','factory')) or name.startswith(('sim/plantwide/','sim/batchline/','sim/robotcell/','configs/robot/','THIRD_PARTY_LICENSES/')) or name in ('setup/run_robotcell.py','THIRD_PARTY.md')]
    source += [ROOT/'docs/PROJECT_CONTEXT.md',ROOT/'docs/PROGRESS.md']
    groups={'implementation':source}
    for directory in sorted((ROOT/'outputs').glob('processnet*')):
        if not directory.is_dir() or directory==out or out.is_relative_to(directory) or any(directory.name.startswith(prefix) for prefix in a.exclude_prefix):continue
        if a.include_prefix and not any(directory.name.startswith(prefix) for prefix in a.include_prefix):continue
        if 'qualification' in directory.name:
            groups[directory.name+'_metadata']=[f for f in directory.iterdir() if f.is_file()]
            for child in directory.iterdir():
                if child.is_dir():groups[directory.name+'_'+child.name]=list(child.rglob('*'))
        else:groups[directory.name]=list(directory.rglob('*'))
    # Installer archives/layers are reproducible from recorded publisher digests;
    # retain their metadata and diagnostic traces, not a redundant OS-image upload.
    if not a.skip_runtime_diagnostics:
        groups['runtime_diagnostics']=[f for f in (ROOT/'outputs/modelica_stage').rglob('*')
            if f.is_file() and f.suffix in ('.json','.jsonl','.txt','.log','.mos','.mo','.pem')]
    bundles=[]
    for name,paths in groups.items():
        paths=sorted(set(f.resolve() for f in paths if f.is_file() and f.suffix!='.pyc'))
        if not paths:continue
        target=out/(name+'.zip');members={}
        with zipfile.ZipFile(target,'x',zipfile.ZIP_DEFLATED) as archive:
            for file in paths:
                if not file.is_relative_to(ROOT) or file.name.startswith('.env'):raise ValueError('Out-of-scope artifact')
                relative=file.relative_to(ROOT).as_posix();members[relative]=hashlib.sha256(file.read_bytes()).hexdigest();archive.write(file,relative)
        if target.stat().st_size>=50*1024*1024:raise ValueError('Split oversized artifact: '+str(target))
        with zipfile.ZipFile(target) as archive:
            if archive.testzip() is not None:raise RuntimeError('Corrupt archive')
            for name,digest in members.items():
                if hashlib.sha256(archive.read(name)).hexdigest()!=digest:raise RuntimeError('Member hash mismatch')
        bundles.append({'path':str(target.relative_to(ROOT)),'bytes':target.stat().st_size,
                        'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'members':members})
    manifest={'commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
              'working_tree_status':subprocess.check_output(['git','status','--short'],cwd=ROOT,text=True).strip(),
              'excluded_prefixes':a.exclude_prefix,
              'included_prefixes':a.include_prefix,
              'scope':'Implementation and retained experiments, including failures. Consult each study audit for qualification.',
              'bundles':bundles,'total_bytes':sum(b['bytes'] for b in bundles)}
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2))
    print(json.dumps({'bundles':len(bundles),'total_bytes':manifest['total_bytes'],'commit':manifest['commit']}))


if __name__=='__main__':main()
