"""Extract a verified LP64 runtime into project outputs, never install it."""
import ctypes
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import tarfile

ROOT=Path(__file__).resolve().parents[1]


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    base=ROOT/'outputs/native_compute_dependencies_20261029/openblas_0_3_20'
    record=json.loads((base/'download.json').read_text());package=base/record['file']
    if sha(package)!=record['sha256']:raise ValueError('Package bytes differ')
    root=base/'extracted'
    if root.exists():raise ValueError('Preserve prior runtime extraction')
    originals=[Path('/usr/lib/x86_64-linux-gnu/blas/libblas.so.3.10.0'),Path('/usr/lib/x86_64-linux-gnu/lapack/liblapack.so.3.10.0')]
    before={str(p):sha(p) for p in originals}
    payload=subprocess.run(['dpkg-deb','--fsys-tarfile',str(package)],capture_output=True,check=True,timeout=20).stdout
    with tarfile.open(fileobj=io.BytesIO(payload)) as archive:
        for member in archive:
            target=(root/member.name).resolve()
            if not target.is_relative_to(root.resolve()):raise ValueError('Archive path outside private runtime')
            if member.issym():
                if Path(member.linkname).is_absolute() or not (target.parent/member.linkname).resolve().is_relative_to(root.resolve()):
                    raise ValueError('External library symlink refused')
            if member.islnk():
                if not (root/member.linkname).resolve().is_relative_to(root.resolve()):raise ValueError('External archive hardlink refused')
    subprocess.run(['dpkg-deb','--extract',str(package),str(root)],check=True,timeout=30)
    directory=root/'usr/lib/x86_64-linux-gnu/openblas-pthread';library=directory/'libopenblas.so.0'
    os.environ['OPENBLAS_NUM_THREADS']='1'
    dll=ctypes.CDLL(str(library));dll.openblas_get_config.restype=ctypes.c_char_p
    config=dll.openblas_get_config().decode()
    if 'USE64BITINT' in config:raise ValueError('ILP64 is incompatible with the qualified native ABI')
    dll.openblas_get_num_threads.restype=ctypes.c_int;threads=dll.openblas_get_num_threads()
    if threads!=1:raise ValueError('Fixed one-thread profile not applied')
    n=ctypes.c_int(2);nrhs=ctypes.c_int(1);info=ctypes.c_int(-1)
    a=(ctypes.c_double*4)(3,1,1,2);b=(ctypes.c_double*2)(9,8);pivot=(ctypes.c_int*2)()
    dll.dgesv_(ctypes.byref(n),ctypes.byref(nrhs),a,ctypes.byref(n),pivot,b,ctypes.byref(n),ctypes.byref(info))
    if info.value!=0 or max(abs(b[0]-2),abs(b[1]-3))>1e-12:raise ValueError('LP64 solve check failed')
    members=[{'path':str(p.relative_to(root)),'sha256':sha(p),'bytes':p.stat().st_size} for p in sorted(root.rglob('*')) if p.is_file() and not p.is_symlink()]
    unchanged=all(sha(Path(p))==h for p,h in before.items())
    if not unchanged:raise ValueError('Qualified system runtime changed')
    manifest={'prepared':True,'library_directory':str(directory),'root':str(root),'library_sha256':sha(library),
        'members':members,'configuration':config,'threads':threads,'lp64_solve':list(b),'system_originals_sha256':before,
        'system_libraries_unchanged':unchanged,'global_environment_changed':False,'package_sha256':record['sha256'],
        'scope':'Private one-thread LP64 compute runtime candidate only; physical equivalence unqualified'}
    (base/'runtime.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps({k:v for k,v in manifest.items() if k!='members'},indent=2))


if __name__=='__main__':main()
