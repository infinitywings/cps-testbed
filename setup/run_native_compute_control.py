"""Bounded fresh replay of an exact retained native binary with optional private BLAS."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import time

from sim.processnet.compute_runtime import environment
from sim.processnet.native_runtime import sha

ROOT=Path(__file__).resolve().parents[1]


def main():
    p=argparse.ArgumentParser();p.add_argument('--build',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--compute-runtime',type=Path);p.add_argument('--wall-seconds',type=int,default=180);a=p.parse_args()
    base=a.build.resolve();out=a.output.resolve();receipt=out.with_name(out.name+'_bounded_receipt.json')
    if not base.is_relative_to(ROOT/'outputs') or not out.is_relative_to(ROOT/'outputs') or out.exists() or receipt.exists() or not 30<=a.wall_seconds<=300:
        raise ValueError('Scoped terminal input, fresh output and bounded wall limit required')
    owner=json.loads(base.with_name(base.name+'_bounded_receipt.json').read_text())
    if owner['status'] not in ('terminal','wall_budget_exhausted'):raise ValueError('Original producer still live')
    model=owner['command'][owner['command'].index('--model')+1]
    original=Path('/opt/cps-modelica/build')/base.name
    out.mkdir(parents=True,exist_ok=False);runtime=out/'runtime';runtime.mkdir();members=[]
    for path in sorted(original.iterdir()):
        if not path.is_file() or not path.name.startswith(model):continue
        if path.name!=model and path.suffix not in ('.xml','.json','.bin'):continue
        target=runtime/path.name;shutil.copy2(path,target)
        if sha(path)!=sha(target):raise ValueError('Native replay artifact differs')
        members.append({'path':path.name,'sha256':sha(path),'bytes':path.stat().st_size})
    exe=runtime/model;exe.chmod(exe.stat().st_mode|0o100)
    (out/'executed_runner.py').write_bytes(Path(__file__).read_bytes())
    command=[str(exe),'-lv=LOG_STATS','-r='+str(out/'native_res.csv')]
    env=None;compute_record=None
    if a.compute_runtime:env,compute_record=environment(a.compute_runtime)
    started=time.monotonic()
    with (out/'native.log').open('x') as log:
        process=subprocess.Popen(command,cwd=runtime,stdout=log,stderr=subprocess.STDOUT,start_new_session=True,env=env)
        group=os.getpgid(process.pid)
        if group!=process.pid or os.getsid(process.pid)!=process.pid:raise ValueError('Native replay group not isolated')
        record={'status':'running','command':command,'model':model,'pid':process.pid,'group':group,'wall_limit_s':a.wall_seconds,
            'runtime_members':members,'compute_runtime':compute_record,'source_build':str(base),'whole_testbed_qualified':False}
        receipt.write_text(json.dumps(record,indent=2)+'\n');expired=False
        try:code=process.wait(timeout=a.wall_seconds)
        except subprocess.TimeoutExpired:
            expired=True;os.killpg(group,signal.SIGTERM)
            try:code=process.wait(timeout=5)
            except subprocess.TimeoutExpired:os.killpg(group,signal.SIGKILL);code=process.wait(timeout=5)
    record.update(status='wall_budget_exhausted' if expired else 'terminal',exit_code=code,wall_s=time.monotonic()-started)
    receipt.write_text(json.dumps(record,indent=2)+'\n')
    complete=code==0 and 'The simulation finished successfully.' in (out/'native.log').read_text(errors='replace')
    artifact=out/'native_res.csv'
    manifest={'passed':complete,'model':model,'artifact':artifact.name,'artifact_sha256':sha(artifact) if artifact.exists() else None,
        'export_mode':'native-exact-binary-compute-control','original_build':str(base),'runtime_members':members,
        'compute_runtime':compute_record,'whole_testbed_qualified':False,'physical_endpoints':None}
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps({k:v for k,v in record.items() if k not in ('runtime_members','command')},indent=2))
    raise SystemExit(0 if complete else 1)


if __name__=='__main__':main()
