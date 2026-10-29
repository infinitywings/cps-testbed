"""Short diagnostic-only replay of an exact terminal native executable/setup.

The full original horizon and accuracy are retained. Output is disabled and the
owned process has a wall alarm; no physical endpoint can be inferred from it.
"""
import argparse
import collections
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import time

ROOT=Path(__file__).resolve().parents[1]


def sha(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def summarize(log,info):
    text=log.read_text(errors='replace')
    pattern=re.compile(r'Solve nonlinear system (\d+) at time ([+0-9.eE-]+)')
    starts=list(pattern.finditer(text));systems={}
    equations={str(e['eqIndex']):e for e in json.loads(info.read_text()).get('equations',[]) if 'eqIndex' in e}
    for i,start in enumerate(starts):
        body=text[start.end():starts[i+1].start() if i+1<len(starts) else len(text)]
        n=start[1];t=float(start[2]);eq=equations.get(n,{})
        row=systems.setdefault(n,{'equation_index':int(n),'section':eq.get('section'),
            'defines':eq.get('defines',[]),'logged_calls':0,'times_s':[t,t],
            'reported_counters':{},'solution_status_counts':{},'blocks_without_solution_status':0})
        row['logged_calls']+=1;row['times_s']=[min(row['times_s'][0],t),max(row['times_s'][1],t)]
        # Runtime output counters may be cumulative (observed7,14,...1076 in
        # the retained source log). Summing each report would overcount work.
        for label,key in [('function evaluations','function_evaluations'),
                          ('jacobian evaluations','jacobian_evaluations'),('iterations','iterations')]:
            for value in map(int,re.findall(r'number of '+label+r'\s*:\s*(\d+)',body)):
                counter=row['reported_counters'].setdefault(key,{'first':value,'last':value,'maximum':value,'decreases':0,'reports':0})
                counter['decreases']+=value<counter['last'];counter['last']=value
                counter['maximum']=max(counter['maximum'],value);counter['reports']+=1
        statuses=re.findall(r'Solution status:\s*([A-Z_]+)',body)
        counts=collections.Counter(statuses)
        for k,v in counts.items():row['solution_status_counts'][k]=row['solution_status_counts'].get(k,0)+v
        row['blocks_without_solution_status']+=not statuses
    return {'interpretation':'Reported counters may be cumulative and are never summed across calls. First/last/maximum and counter decreases retained. Not CPU attribution; logging changes wall overhead. Missing final blocks are incomplete, not zero cost.',
        'logged_nonlinear_calls':len(starts),'maximum_logged_simulation_s':max((float(s[2]) for s in starts),default=None),
        'systems':sorted(systems.values(),key=lambda r:r['reported_counters'].get('function_evaluations',{}).get('maximum',0),reverse=True)}


def main():
    p=argparse.ArgumentParser();p.add_argument('build',type=Path);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--wall-seconds',type=int,default=5);a=p.parse_args();base=a.build.resolve();out=a.output.resolve()
    if not base.is_relative_to(ROOT/'outputs') or not out.is_relative_to(ROOT/'outputs') or out.exists() or not 1<=a.wall_seconds<=10:
        raise ValueError('Terminal scoped build, fresh output and1..10s diagnostic alarm required')
    receipt=base.with_name(base.name+'_bounded_receipt.json');owner=json.loads(receipt.read_text())
    if owner['status'] not in ['terminal','wall_budget_exhausted']:raise ValueError('Original native producer is not terminal')
    model=owner['command'][owner['command'].index('--model')+1]
    runtime=Path('/opt/cps-modelica/build')/base.name
    exe=runtime/model;setup=runtime/(model+'_init.xml');info=runtime/(model+'_info.json')
    originals=[exe,setup,*runtime.glob('*_res.csv')]
    before={str(path):sha(path) for path in originals}
    for name,digest in owner['source_sha256'].items():
        if sha(base/Path(name).name)!=digest:raise ValueError('Frozen source differs from original receipt')
    out.mkdir(parents=True,exist_ok=False)
    (out/'original_ownership.json').write_bytes(receipt.read_bytes())
    (out/'executed_profiler.py').write_bytes(Path(__file__).read_bytes())
    for source in [exe,setup,info]:shutil.copyfile(source,out/source.name)
    cmd=[str(exe),'-noemit','-r='+str(out/'unused_result.csv'),
        '-lv=LOG_STATS,LOG_SOLVER,LOG_NLS','-alarm='+str(a.wall_seconds)]
    started=time.monotonic();profile={'scope':'short retained diagnostic only; original900s/accuracy unchanged',
        'command':cmd,'status':'running','original_sha256':before,'whole_testbed_qualified':False,
        'physical_endpoints':None,'original_source_sha256':owner['source_sha256']}
    (out/'receipt.json').write_text(json.dumps(profile,indent=2)+'\n')
    with (out/'nls.log').open('x') as stream:
        proc=subprocess.Popen(cmd,cwd=runtime,stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
        group=os.getpgid(proc.pid)
        if group!=proc.pid or os.getsid(proc.pid)!=proc.pid:raise RuntimeError('Owned process isolation failed')
        try:code=proc.wait(timeout=a.wall_seconds+5)
        except subprocess.TimeoutExpired:
            os.killpg(group,signal.SIGTERM)
            try:code=proc.wait(timeout=5)
            except subprocess.TimeoutExpired:os.killpg(group,signal.SIGKILL);code=proc.wait(timeout=5)
    profile.update(status='terminal',exit_code=code,wall_s=time.monotonic()-started,
        originals_unchanged=all(sha(Path(path))==digest for path,digest in before.items()),
        nls_log_sha256=sha(out/'nls.log'))
    (out/'receipt.json').write_text(json.dumps(profile,indent=2)+'\n')
    report=summarize(out/'nls.log',out/info.name)
    (out/'nonlinear_reports.json').write_text(json.dumps(report,indent=2)+'\n')
    if not profile['originals_unchanged']:raise ValueError('Original runtime changed')
    print(json.dumps({k:v for k,v in profile.items() if k!='original_source_sha256'},indent=2))
    print(json.dumps({k:v for k,v in report.items() if k!='systems'},indent=2))


if __name__=='__main__':main()
