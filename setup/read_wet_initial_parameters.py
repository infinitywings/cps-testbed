"""Native initialization-only parameter introspection, never a production run.

Computed parameters absent from XML are read from the exact retained executable.
The stop time is zero ONLY for this declared readback; original setup/CSV stay intact.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]


def sha(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('build',type=Path);p.add_argument('--prefix',required=True,action='append')
    p.add_argument('--output',type=Path,required=True);a=p.parse_args();base=a.build.resolve();out=a.output.resolve()
    if not base.is_relative_to(ROOT/'outputs') or not out.is_relative_to(ROOT/'outputs') or out.exists():raise ValueError('Scoped retained build and fresh output required')
    owner=json.loads(base.with_name(base.name+'_bounded_receipt.json').read_text())
    if owner['status'] not in ['terminal','wall_budget_exhausted']:raise ValueError('Producer must be terminal')
    model=owner['command'][owner['command'].index('--model')+1]
    runtime=Path('/opt/cps-modelica/build')/base.name;exe=runtime/model;setup=runtime/(model+'_init.xml')
    names=[v.attrib['name'] for v in ET.parse(setup).getroot().find('ModelVariables')
        if v.attrib['name'].startswith(tuple(prefix+'.' for prefix in a.prefix)) and v.attrib.get('variability') in ['parameter','constant']
        and 'start' not in list(v)[0].attrib]
    if not names or any(',' in name for name in names):raise ValueError('Explicit supported scalar parameter names required')
    originals=[exe,setup,*runtime.glob('*_res.csv')];before={str(f):sha(f) for f in originals}
    out.mkdir(parents=True,exist_ok=False)
    (out/'executed_reader.py').write_bytes(Path(__file__).read_bytes())
    cmd=[str(exe),'-stopTime=0','-noemit','-r='+str(out/'unused_result.csv'),'-alarm=10','-output='+','.join(names)]
    with (out/'initial_values.log').open('x') as stream:
        proc=subprocess.Popen(cmd,cwd=runtime,stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
        group=os.getpgid(proc.pid)
        if group!=proc.pid or os.getsid(proc.pid)!=proc.pid:raise RuntimeError('Owned process isolation failed')
        try:code=proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            os.killpg(group,signal.SIGTERM)
            try:code=proc.wait(timeout=5)
            except subprocess.TimeoutExpired:os.killpg(group,signal.SIGKILL);code=proc.wait(timeout=5)
    log=(out/'initial_values.log').read_text(errors='replace');values={}
    for name in names:
        found=re.search(r'(?:^|,\s*)'+re.escape(name)+r'\s*=\s*([^,\s]+)',log,re.M)
        if found:values[name]=found[1]
    unchanged=all(sha(Path(f))==h for f,h in before.items())
    reported_time=re.search(r'\btime\s*=\s*([+0-9.eE-]+)',log)
    actual_time=float(reported_time[1]) if reported_time else None
    complete=code==0 and unchanged and len(values)==len(names) and actual_time==0
    result={'scope':'zero-duration native computed-parameter readback only; never physical/dynamic admission',
        'requested_initialization_only':True,'initialization_only_confirmed':complete,
        'requested_stop_time_s':0,'observed_output_time_s':actual_time,'exit_code':code,'command':cmd,
        'executable_sha256':before[str(exe)],'setup_sha256':before[str(setup)],
        'originals_sha256':before,'originals_unchanged':unchanged,
        'requested_parameters':len(names),'printed_parameters':len(values),'missing_parameters':sorted(set(names)-values.keys()),
        'values':values,'whole_testbed_qualified':False,'production_endpoints':None,
        'complete_parameter_readback':complete}
    (out/'readback.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ['command','values','originals_sha256','missing_parameters']},indent=2))
    raise SystemExit(0 if result['complete_parameter_readback'] else 1)


if __name__=='__main__':main()
