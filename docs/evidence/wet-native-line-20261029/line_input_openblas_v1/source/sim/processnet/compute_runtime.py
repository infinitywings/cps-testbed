"""Opt-in hash-bound process-local linear algebra; system defaults untouched."""
import json
import os
from pathlib import Path
from .native_runtime import sha


def environment(profile):
    record=json.loads(Path(profile).read_text());root=Path(record['root']).resolve();directory=Path(record['library_directory']).resolve()
    if not record['prepared'] or record['threads']!=1 or not directory.is_relative_to(root):raise ValueError('Unqualified private compute runtime metadata')
    for member in record['members']:
        path=(root/member['path']).resolve()
        if not path.is_relative_to(root) or sha(path)!=member['sha256']:raise ValueError('Private runtime member changed')
    if sha(directory/'libopenblas.so.0')!=record['library_sha256']:raise ValueError('Private BLAS library changed')
    if os.environ.get('LD_PRELOAD'):raise ValueError('Unrecorded loader preload not admitted')
    env=dict(os.environ);env['OPENBLAS_NUM_THREADS']='1'
    env['LD_LIBRARY_PATH']=str(directory)+((':'+env['LD_LIBRARY_PATH']) if env.get('LD_LIBRARY_PATH') else '')
    return env,{'profile':str(Path(profile).resolve()),'profile_sha256':sha(Path(profile)),
        'library_directory':str(directory),'library_sha256':record['library_sha256'],
        'configuration':record['configuration'],'environment':{k:env[k] for k in ['OPENBLAS_NUM_THREADS','LD_LIBRARY_PATH']}}


def loaded_libraries(pid,record):
    text=(Path('/proc')/str(pid)/'maps').read_text()
    paths=sorted({line.split()[-1] for line in text.splitlines() if '.so' in line and any(s in line for s in ['blas','lapack'])})
    directory=Path(record['library_directory']).resolve()
    if not paths or any(not Path(p).resolve().is_relative_to(directory) for p in paths if 'libblas.so' in p or 'liblapack.so' in p):
        raise ValueError('Native process did not load the selected private BLAS/LAPACK')
    return paths
