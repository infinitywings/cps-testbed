"""Bounded immutable factory-runner evidence bundles, including failed trials."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import zipfile
ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--include',type=Path,action='append',required=True);parser.add_argument('--report',type=Path)
    args=parser.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
    source=subprocess.check_output(['git','ls-files'],cwd=ROOT,text=True).splitlines()
    paths=[ROOT/p for p in source if p.startswith(('sim/runner/','sim/processnet/','sim/plantwide/','sim/batchline/','sim/detectors/gdn/','configs/scenarios/','models/processnet/','THIRD_PARTY_LICENSES/'))
        or p in ('docs/PROJECT_CONTEXT.md','docs/PROGRESS.md','pyproject.toml','uv.lock','THIRD_PARTY.md')
        or 'factory' in p.lower()]
    paths.append(ROOT/'outputs/processnet_factory_me_dev_v1/ProcessNet.fmu')
    for item in args.include:
        item=item.resolve()
        if not item.is_relative_to(ROOT) or out.is_relative_to(item):raise ValueError('Out-of-scope or recursive archive')
        if item.is_file():paths.append(item)
        elif item.is_dir():paths.extend(p for p in item.rglob('*') if p.is_file() and p.suffix!='.pyc')
        else:raise FileNotFoundError('Archive input missing: '+str(item))
    paths=sorted(set(paths));bundles=[];part=0;archive=None;members={};target=None;central_bytes=0
    def finish():
        archive.close()
        with zipfile.ZipFile(target) as check:
            if check.testzip():raise RuntimeError('Corrupt archive')
            for name,sha in members.items():
                if hashlib.sha256(check.read(name)).hexdigest()!=sha:raise RuntimeError('Member hash mismatch')
        if target.stat().st_size>=50*1024**2:raise ValueError('Bundle too large; split input files explicitly')
        bundles.append({'path':str(target.relative_to(ROOT)),'bytes':target.stat().st_size,
            'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'members':members.copy()})
    for path in paths:
        if path.name.startswith('.env'):raise ValueError('Credential file excluded')
        name=path.relative_to(ROOT).as_posix();name_bytes=len(name.encode('utf-8'))
        size=path.stat().st_size
        # 9000 s compressed traces exceed 12 MiB. Checking only the current
        # 40 MiB position can produce a >50 MiB upload after one more member.
        # Reserve a conservative deflate/header bound and central-directory size.
        next_member_bound=size+size//1000+1024+name_bytes*2
        projected=(archive.fp.tell() if archive else 0)+next_member_bound+central_bytes+128+name_bytes
        if not archive or archive.fp.tell()>40*1024**2 or projected>48*1024**2:
            if archive:finish()
            part+=1;target=out/f'evidence-{part:03d}.zip';members={};central_bytes=0
            archive=zipfile.ZipFile(target,'x',zipfile.ZIP_DEFLATED)
        members[name]=hashlib.sha256(path.read_bytes()).hexdigest()
        archive.write(path,name)
        central_bytes+=128+name_bytes
    if archive:finish()
    if args.report:
        report=args.report.resolve();target=out/report.name;shutil.copyfile(report,target)
        sha=hashlib.sha256(target.read_bytes()).hexdigest()
        bundles.append({'path':str(target.relative_to(ROOT)),'bytes':target.stat().st_size,'sha256':sha,'format':'markdown',
            'members':{report.relative_to(ROOT).as_posix():sha}})
    manifest={'commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        'scope':'Factory runner implementation and actual FMU studies, retaining all successful and failed episodes; consult versioned audits and report.',
        'bundles':bundles,'total_bytes':sum(b['bytes'] for b in bundles)}
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2))
    print(json.dumps({'bundles':len(bundles),'bytes':manifest['total_bytes'],'commit':manifest['commit']}))


if __name__=='__main__':main()
