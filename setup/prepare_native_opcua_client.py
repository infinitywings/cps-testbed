"""Create or verify a separate offline client environment; never modify solver venv."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]


def main():
    p=argparse.ArgumentParser();p.add_argument('--verify-existing',action='store_true');a=p.parse_args()
    environment=Path('/opt/cps-modelica/opcua-client-2.1.0')
    base=ROOT/'outputs/wet_native_opcua_20261029/dependencies';wheels=base/'wheels';receipt=base/'client_environment.json'
    if sys.platform!='linux' or not wheels.is_dir() or receipt.exists():raise ValueError('Fresh Linux client verification receipt required')
    if environment.exists() and not a.verify_existing:raise ValueError('Preserve existing environment; explicitly verify it')
    if not environment.exists():
        subprocess.run([sys.executable,'-m','venv',str(environment)],check=True)
        with (base/'offline_install.log').open('x') as log:
            subprocess.run([str(environment/'bin/python'),'-m','pip','--isolated','install','--no-index','--find-links',str(wheels),
                '-r',str(ROOT/'configs/modelica/native_opcua_client.lock')],stdout=log,stderr=subprocess.STDOUT,check=True)
    actual=subprocess.check_output([str(environment/'bin/python'),'-m','pip','freeze'],text=True)
    expected=(ROOT/'configs/modelica/native_opcua_client.lock').read_text()
    normalized=lambda text:sorted(line.strip().lower().replace('_','-') for line in text.splitlines() if line.strip())
    if normalized(actual)!=normalized(expected):raise ValueError('Client package lock differs')
    (base/'installed_requirements.txt').write_text(actual)
    digest=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
    native=Path('/usr/lib/x86_64-linux-gnu/omc/libomopcua.so');copy=base/'libomopcua.so'
    if copy.exists() and digest(copy)!=digest(native):raise ValueError('Preserve differing native library')
    if not copy.exists():copy.write_bytes(native.read_bytes())
    record={'environment':str(environment),'client_version':'2.1.0','package_lock_matches':True,
        'qualified_solver_environment_modified':False,'native_library_sha256':digest(copy),
        'wheels':[{'name':f.name,'bytes':f.stat().st_size,'sha256':digest(f)} for f in sorted(wheels.glob('*.whl'))],
        'scope':'Client dependency/capability record only; no physical qualification'}
    receipt.write_text(json.dumps(record,indent=2)+'\n');print(json.dumps({k:v for k,v in record.items() if k!='wheels'}))


if __name__=='__main__':main()
