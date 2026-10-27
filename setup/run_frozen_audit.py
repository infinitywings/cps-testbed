"""Execute a reader from an immutable local source snapshot.

Long readers must not hash a newer working file than the code they imported.
The parent records the initial source set; the child imports only that copy.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from datetime import datetime,timezone

ROOT=Path(__file__).resolve().parents[1]
MODULES={'setup.audit_robot_cycle','setup.audit_q502_robot_path','setup.audit_q502_idle','setup.audit_q502','setup.audit_native_recording'}


def main():
    parser=argparse.ArgumentParser();parser.add_argument('module',choices=sorted(MODULES));parser.add_argument('folder',type=Path);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--cycle',action='store_true');parser.add_argument('--from-path',action='store_true');a=parser.parse_args()
    if a.cycle and a.module!='setup.audit_q502_robot_path' or a.from_path and a.module!='setup.audit_q502_idle':raise ValueError('Explicit reader-specific scope required')
    folder=a.folder.resolve();output=a.output.resolve()
    if not folder.is_relative_to(ROOT/'outputs') or not folder.is_dir() or not output.is_relative_to(ROOT/'outputs'):raise ValueError('Explicit project evidence/output folders required')
    output.mkdir(parents=True,exist_ok=False);snapshot=output/'snapshot';sources={}
    for group in ('setup','sim'):
        for path in sorted((ROOT/group).rglob('*.py')):
            if path.is_symlink():raise ValueError('Do not follow source snapshot symlinks')
            name=path.relative_to(ROOT).as_posix();data=path.read_bytes();target=snapshot/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data);sources[name]=hashlib.sha256(data).hexdigest()
    command=[sys.executable,'-m',a.module,str(folder),'--output',str(output/'readback.json')]
    if a.cycle:command.append('--cycle')
    if a.from_path:command.append('--from-path')
    manifest={'module':a.module,'source_sha256':sources,'command':command,'dataset':str(folder),'started_utc':datetime.now(timezone.utc).isoformat(),'wrapper_sha256':sources['setup/run_frozen_audit.py'],'python':sys.version,'snapshot_root':str(snapshot)}
    (output/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    environment=os.environ.copy();environment['PYTHONPATH']=str(snapshot)
    with (output/'reader.log').open('x',encoding='utf-8') as stream:child=subprocess.run(command,cwd=snapshot,env=environment,stdout=stream,stderr=subprocess.STDOUT)
    stable=all(hashlib.sha256((snapshot/name).read_bytes()).hexdigest()==sha for name,sha in sources.items())
    readback=json.loads((output/'readback.json').read_text()) if (output/'readback.json').exists() else None
    receipt={'child_exit_code':child.returncode,'source_snapshot_unchanged':stable,'scientific_reader_passed':readback.get('passed') if readback else None,'reader_result_present':readback is not None,'finished_utc':datetime.now(timezone.utc).isoformat(),
             'readback_sha256':hashlib.sha256((output/'readback.json').read_bytes()).hexdigest() if readback else None,'snapshot_manifest_sha256':hashlib.sha256((output/'manifest.json').read_bytes()).hexdigest(),'whole_testbed_qualified':False}
    (output/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8');print(json.dumps(receipt,indent=2),flush=True)
    raise SystemExit(child.returncode if stable and readback is not None else 2)


if __name__=='__main__':main()
