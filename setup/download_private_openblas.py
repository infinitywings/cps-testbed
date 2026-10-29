"""Fetch the exact Ubuntu Jammy LP64 dependency; no installation or activation."""
import hashlib
import json
from pathlib import Path
import urllib.request

ROOT=Path(__file__).resolve().parents[1]
URL='https://archive.ubuntu.com/ubuntu/pool/universe/o/openblas/libopenblas0-pthread_0.3.20+ds-1_amd64.deb'
EXPECTED='12f1a06f966803bc4c03b5ef5e587da182944a6727178d8e7ce62d58586127b4'


def main():
    out=ROOT/'outputs/native_compute_dependencies_20261029/openblas_0_3_20'
    if out.exists():raise ValueError('Fresh dependency capture required')
    out.mkdir(parents=True,exist_ok=False);target=out/URL.rsplit('/',1)[1]
    with urllib.request.urlopen(URL,timeout=60) as response,target.open('xb') as stream:
        while chunk:=response.read(1024**2):stream.write(chunk)
    digest=hashlib.sha256(target.read_bytes()).hexdigest()
    if digest!=EXPECTED or target.stat().st_size!=6803228:raise ValueError('Official package digest/size mismatch')
    record={'url':URL,'file':target.name,'bytes':target.stat().st_size,'sha256':digest,
        'expected_hash_origin':'Installed Ubuntu22.04 Jammy apt-cache show libopenblas0-pthread0.3.20+ds-1',
        'verified':True,'activated':False,'system_configuration_changed':False}
    (out/'download.json').write_text(json.dumps(record,indent=2)+'\n');print(json.dumps(record,indent=2))


if __name__=='__main__':main()
