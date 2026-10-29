"""Solver-only control using an exact retained diagnostic executable and setup.

Run in the isolated Linux runtime. No physical parameter, initial value,
experiment horizon or accuracy override is passed to the retained executable.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import time

ROOT=Path(__file__).resolve().parents[1]


def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('source_build',type=Path)
    p.add_argument('--profile',choices=['retained_default','dassl_kinsol','ida_kinsol','ida_klu_kinsol','ida_dae_dense_kinsol','ida_internal_dense_kinsol','dassl_experimental_kinsol','ida_experimental_kinsol'],required=True)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--wall-seconds',type=float,default=90)
    a=p.parse_args();base=a.source_build.resolve();out=a.output.resolve()
    if not base.is_relative_to(ROOT/'outputs') or not out.is_relative_to(ROOT/'outputs') or out.exists() or not 30<=a.wall_seconds<=1800:
        raise ValueError('Scoped frozen source, fresh output and bounded wall budget required')
    owner=json.loads(base.with_name(base.name+'_bounded_receipt.json').read_text())
    if owner['status']=='running':raise ValueError('Retained base must be terminal')
    model=owner['command'][owner['command'].index('--model')+1]
    work=Path('/opt/cps-modelica/build')/base.name;exe=work/model;setup=work/(model+'_init.xml')
    out.mkdir(parents=True,exist_ok=False)
    for n,h in owner['source_sha256'].items():
        f=base/Path(n).name
        if sha(f)!=h:raise ValueError('Base source snapshot differs')
        shutil.copyfile(f,out/f.name)
    shutil.copyfile(base/'CPSProcess.mo',out/'CPSProcess.mo')
    shutil.copyfile(setup,out/setup.name);shutil.copyfile(exe,out/exe.name)
    (out/'base_ownership.json').write_text(json.dumps(owner,indent=2)+'\n')
    (out/'executed_runner.py').write_bytes(Path(__file__).read_bytes())
    flags=['-lv=LOG_STATS'] if a.profile=='retained_default' else ['-s='+a.profile.split('_')[0],'-nls='+('experimental-kinsol' if 'experimental' in a.profile else 'kinsol'),'-lv=LOG_STATS']
    if a.profile=='ida_internal_dense_kinsol':
        flags=['-s=ida','-nls=kinsol','-idaLS=dense','-jacobian=internalNumerical','-lv=LOG_STATS']
    if a.profile=='ida_klu_kinsol':
        flags=['-s=ida','-nls=kinsol','-idaLS=klu','-jacobian=coloredNumerical','-lv=LOG_STATS']
    if a.profile=='ida_dae_dense_kinsol':
        flags=['-s=ida','-daeMode','-nls=kinsol','-idaLS=dense','-jacobian=internalNumerical','-lv=LOG_STATS']
    artifact=out/'native_res.csv';cmd=[str(exe),*flags,'-r='+str(artifact)]
    record={'command':cmd,'profile':a.profile,'source_sha256':owner['source_sha256'],
            'base_executable_sha256':sha(exe),'base_setup_sha256':sha(setup),
            'wall_limit_s':a.wall_seconds,'status':'running','whole_testbed_qualified':False}
    receipt=out.with_name(out.name+'_bounded_receipt.json');started=time.monotonic()
    with (out/'native.log').open('x') as stream:
        proc=subprocess.Popen(cmd,cwd=work,stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
        group=os.getpgid(proc.pid)
        if group!=proc.pid or os.getsid(proc.pid)!=proc.pid:raise RuntimeError('Cannot establish isolated ownership')
        record.update(pid=proc.pid,process_group=group);receipt.write_text(json.dumps(record,indent=2)+'\n')
        timed_out=False
        try:code=proc.wait(timeout=a.wall_seconds)
        except subprocess.TimeoutExpired:
            timed_out=True;os.killpg(group,signal.SIGTERM)
            try:code=proc.wait(timeout=10)
            except subprocess.TimeoutExpired:os.killpg(group,signal.SIGKILL);code=proc.wait(timeout=10)
    record.update(status='wall_budget_exhausted' if timed_out else 'terminal',exit_code=code,wall_s=time.monotonic()-started)
    record['base_binary_and_setup_unchanged']=sha(exe)==record['base_executable_sha256'] and sha(setup)==record['base_setup_sha256']
    receipt.write_text(json.dumps(record,indent=2)+'\n')
    manifest={'passed':code==0 and not timed_out and record['base_binary_and_setup_unchanged'] and artifact.is_file(),
              'model':model,'source_sha256':sha(out/'CPSProcess.mo'),
              'extra_source_sha256':{Path(n).name:h for n,h in owner['source_sha256'].items()},
              'export_mode':'retained_exact_executable_solver_control','solver_flags':flags,
              'artifact':artifact.name,'artifact_sha256':sha(artifact) if artifact.is_file() else None,
              'wall_s':record['wall_s'],'scope':'diagnostic_solver_control_only'}
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');print(json.dumps(record,indent=2))
    return 124 if timed_out else code


if __name__=='__main__':raise SystemExit(main())
