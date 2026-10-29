"""Run one fresh cold-graph build in an owned process group with a wall budget.

Use the isolated Linux runtime. A timeout is censored implementation evidence,
never a physical outcome. Do not retry into an existing experiment folder.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--wall-seconds', type=float, default=600)
    p.add_argument('--conservative-pump', action='store_true')
    a = p.parse_args()
    out = a.output.resolve()
    if not out.is_relative_to(ROOT/'outputs') or out.exists() or not 30<=a.wall_seconds<=1800:
        raise ValueError('Fresh project output and bounded 30..1800 second budget required')
    receipt = out.with_name(out.name+'_bounded_receipt.json')
    if receipt.exists():raise ValueError('Preserve prior ownership receipt')
    model = 'CPSWetProduction.ConservativeColdReference' if a.conservative_pump else 'CPSWetProduction.ColdReference'
    cmd = [sys.executable,str(ROOT/'setup/build_processnet.py'),'--output',str(out),
           '--model',model,'--simulate','--seconds','900','--tolerance','1e-9']
    sources = ['models/materialflow/CPSWetMaterial.mo','models/materialflow/vendor/CPSTraceVessels.mo',
               'models/materialflow/vendor/CPSTraceMachines.mo','models/materialflow/CPSWetProduction.mo']
    if a.conservative_pump:sources.insert(-1,'models/materialflow/CPSWetPump.mo')
    hashes = {}
    for name in sources:
        data = (ROOT/name).read_bytes();hashes[name] = hashlib.sha256(data).hexdigest()
        cmd += ['--extra-source',str(ROOT/name)]
    out.parent.mkdir(parents=True,exist_ok=True)
    wrapper_bytes = Path(__file__).read_bytes()
    out.with_name(out.name+'_executed_wrapper.py').write_bytes(wrapper_bytes)
    out.with_name(out.name+'_executed_builder.py').write_bytes((ROOT/'setup/build_processnet.py').read_bytes())
    log = out.with_name(out.name+'_bounded.log')
    started = time.monotonic()
    with log.open('x') as stream:
        proc = subprocess.Popen(cmd,cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
        pid, group = proc.pid, os.getpgid(proc.pid)
        if group!=pid or os.getsid(pid)!=pid:
            proc.terminate();raise RuntimeError('Owned process group could not be isolated')
        record = {'command':cmd,'pid':pid,'process_group':group,'wall_limit_s':a.wall_seconds,
                  'source_sha256':hashes,'status':'running','whole_testbed_qualified':False,
                  'executed_wrapper_sha256':hashlib.sha256(wrapper_bytes).hexdigest()}
        receipt.write_text(json.dumps(record,indent=2)+'\n')
        timed_out = False
        try:code = proc.wait(timeout=a.wall_seconds)
        except subprocess.TimeoutExpired:
            # This is the process group created and verified above, never a WSL-wide stop.
            timed_out = True;os.killpg(group,signal.SIGTERM)
            try:code = proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(group,signal.SIGKILL);code = proc.wait(timeout=10)
    record.update(status='wall_budget_exhausted' if timed_out else 'terminal',exit_code=code,
                  wall_s=time.monotonic()-started,physical_outcome='inconclusive_pending_independent_audit')
    record['frozen_build_sources_match_receipt'] = all((out/Path(name).name).is_file()
        and hashlib.sha256((out/Path(name).name).read_bytes()).hexdigest()==h for name,h in hashes.items())
    receipt.write_text(json.dumps(record,indent=2)+'\n')
    print(json.dumps(record,indent=2))
    return 124 if timed_out else code


if __name__=='__main__':raise SystemExit(main())
