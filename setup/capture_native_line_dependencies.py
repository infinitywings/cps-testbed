"""Capture used headers/library identities, official source text and link metadata."""
import hashlib
import json
from pathlib import Path
import shutil

ROOT=Path(__file__).resolve().parents[1]


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    base=ROOT/'outputs/wet_native_line_20261029';out=base/'dependencies'
    if out.exists():raise ValueError('Fresh dependency capture required')
    out.mkdir();members=[]
    bridge=json.loads((base/'input_bridge_build_v4/manifest.json').read_text())
    files={**bridge['abi_dependencies'],bridge['upstream_path']:bridge['upstream_sha256']}
    for name in ['/usr/include/omc/c/simulation/solver/dassl.h',
        '/usr/lib/x86_64-linux-gnu/blas/libblas.so.3.10.0','/usr/lib/x86_64-linux-gnu/lapack/liblapack.so.3.10.0']:
        files[name]=sha(Path(name))
    for name,expected in files.items():
        source=Path(name);target=out/'filesystem'/source.relative_to('/')
        if sha(source)!=expected:raise ValueError('Dependency changed since normal bridge build')
        target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,target)
        if sha(target)!=expected or sha(source)!=expected:raise ValueError('Captured bytes differ')
        members.append({'original_path':name,'path':str(target.relative_to(base)),'sha256':expected,'bytes':target.stat().st_size})
    upstream=[]
    for path in sorted((base/'upstream_1_27_1').glob('*.fetch.json')):
        data=json.loads(path.read_text());target=path.with_name(path.name.removesuffix('.fetch.json'))
        target.write_bytes(data['content'].encode('utf-8'))
        upstream.append({'url':data['url'],'path':str(target.relative_to(base)),'sha256':sha(target)})
    private=ROOT/'outputs/native_compute_dependencies_20261029/openblas_0_3_20/extracted'
    links=[]
    for path in sorted(private.rglob('*')):
        if path.is_symlink():links.append({'path':str(path.relative_to(private)),'target':str(path.readlink())})
    (ROOT/'outputs/native_compute_dependencies_20261029/openblas_0_3_20/symlink_inventory.json').write_text(json.dumps(
        {'links':links,'restore_basis':'Verified original Debian package, no post-install scripts or alternatives'},indent=2)+'\n')
    (out/'manifest.json').write_text(json.dumps({'members':members,'upstream':upstream,'all_bytes_verified':True,
        'scope':'Native control/diagnostic ABI and original linear algebra dependencies; no full-factory admission'},indent=2)+'\n')
    print(json.dumps({'dependencies':len(members),'versioned_sources':len(upstream),'private_links':len(links)}))


if __name__=='__main__':main()
