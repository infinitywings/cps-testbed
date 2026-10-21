"""Archive a gate's exact frozen source, using its commit only as a hash-checked fallback."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from sim.runner.config import read_json


def snapshot(folder):
    m=read_json(folder/'manifest.json');revision=m['source']['git_commit']
    sources=dict(m['source']['files'])
    sources['setup/run_factory_effect_gate.py']=m['script_sha256']
    sources['setup/audit_factory_effect_gate.py']=m['auditor_sha256']
    if 'batch_coverage' in m:
        sources['setup/factory_batch_coverage.py']=m['batch_coverage']['script_sha256']
    if 'preparer_sha256' in m:
        sources['setup/prepare_factory_effect_extension.py']=m['preparer_sha256']
    contents={}
    for name,expected in sources.items():
        path=(ROOT/name).resolve()
        if not path.is_relative_to(ROOT) or path.name.startswith('.env'):raise ValueError('Source path outside scope')
        data=path.read_bytes() if path.is_file() else b''
        if hashlib.sha256(data).hexdigest()!=expected:
            data=subprocess.check_output(['git','show',revision+':'+name],cwd=ROOT)
        if hashlib.sha256(data).hexdigest()!=expected:raise ValueError('Frozen source unavailable: '+name)
        contents[name]=data
    for name,profile in m['profiles'].items():
        contents['frozen_profiles/'+name+'.json']=(json.dumps(profile,indent=2)+'\n').encode()
    archive=folder/'source_snapshot.zip'
    with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED) as z:
        for name,data in contents.items():z.writestr(name,data)
    members={name:hashlib.sha256(data).hexdigest() for name,data in contents.items()}
    with zipfile.ZipFile(archive) as z:
        if z.testzip() is not None:raise ValueError('Archive corrupt')
        if any(hashlib.sha256(z.read(name)).hexdigest()!=expected for name,expected in members.items()):raise ValueError('Archive readback mismatch')
    result={'git_commit':revision,'sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'bytes':archive.stat().st_size,'members':members}
    with (folder/'source_snapshot.json').open('x',encoding='utf-8') as stream:json.dump(result,stream,indent=2)
    print(json.dumps({'members':len(members),'bytes':result['bytes'],'sha256':result['sha256']}))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('directory',type=Path);a=p.parse_args();snapshot(a.directory.resolve())
