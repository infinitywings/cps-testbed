"""Pinned optional library bootstrap; no global Modelica or desktop settings change."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import urllib.request
import zipfile

ROOT=Path(__file__).resolve().parents[1]


def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def linux_path(path):
    path=path.resolve();drive=path.drive.removesuffix(':').lower()
    if len(drive)!=1:raise ValueError('Explicit mounted drive required')
    return '/mnt/'+drive+'/'+path.as_posix().split(':',1)[1].lstrip('/')


def main():
    p=argparse.ArgumentParser();p.add_argument('--archive',type=Path)
    p.add_argument('--install-local',action='store_true');a=p.parse_args()
    cfg=json.loads((ROOT/'configs/modelica/buildings_14_0_0.json').read_text())
    archive=(a.archive or ROOT/'outputs/modelica_dependencies/Buildings-v14.0.0.zip').resolve()
    if not archive.is_relative_to(ROOT/'outputs'):raise ValueError('Project output archive required')
    archive.parent.mkdir(parents=True,exist_ok=True)
    if not archive.exists():
        if a.install_local:raise ValueError('Download before isolated offline installation')
        with urllib.request.urlopen(cfg['archive_url'],timeout=60) as src,archive.open('xb') as dst:
            size=0
            while data:=src.read(1024*1024):
                size+=len(data)
                if size>cfg['archive_bytes']:raise ValueError('Unexpected archive size')
                dst.write(data)
    if archive.stat().st_size!=cfg['archive_bytes'] or sha(archive)!=cfg['archive_sha256']:
        raise ValueError('Preserve mismatching archive; expected official digest differs')
    if os.name=='nt' and not a.install_local:
        cmd=['wsl','-d',cfg['runtime_distribution'],'--',cfg['runtime_python'],linux_path(Path(__file__)),
             '--install-local','--archive',linux_path(archive)]
        return subprocess.run(cmd,check=False).returncode
    if not a.install_local:raise ValueError('Use --install-local in the isolated Linux runtime')
    parent=Path(cfg['runtime_install_parent']).resolve()
    if not parent.is_relative_to('/opt/cps-modelica'):raise ValueError('Isolated runtime destination required')
    library=parent/cfg['archive_root'];expected={}
    with zipfile.ZipFile(archive) as z:
        for item in z.infolist():
            dest=(parent/item.filename).resolve()
            if not dest.is_relative_to(library) or stat.S_ISLNK(item.external_attr>>16):
                raise ValueError('Unsafe library archive entry')
            if item.filename.endswith(('.mo','.order','.c','.h')):
                expected[str(dest.relative_to(library))]=hashlib.sha256(z.read(item)).hexdigest()
        if not library.exists():
            parent.mkdir(parents=True,exist_ok=False);z.extractall(parent)
    for name,digest in expected.items():
        if not (library/name).is_file() or sha(library/name)!=digest:
            raise ValueError('Preserve changed installed library: '+name)
    manifest={'release':cfg['version'],'archive_sha256':cfg['archive_sha256'],
              'package_path':str(library/'package.mo'),'package_sha256':sha(library/'package.mo'),
              'verified_source_files':[{'path':n,'sha256':h} for n,h in sorted(expected.items())]}
    target=ROOT/cfg['install_manifest'];target.parent.mkdir(parents=True,exist_ok=True)
    encoded=json.dumps(manifest,indent=2)+'\n'
    if target.exists() and json.loads(target.read_text())!=manifest:raise ValueError('Preserve prior conflicting installation record')
    target.write_text(encoded)
    print(json.dumps({'library':cfg['library'],'release':cfg['version'],'verified_source_files':len(expected),'manifest':str(target)}))
    return 0


if __name__=='__main__':raise SystemExit(main())
