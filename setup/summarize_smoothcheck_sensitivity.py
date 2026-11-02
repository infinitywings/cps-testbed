"""Apply the preregistered smooth-check sensitivity rule (RKA jrn_01M6D803M4M7JP5Q53PKNATWVC).

Offline reader; runs no model. Per variant it reads the bounded build, the
unchanged Stage 1 A/B readback, the unchanged 20 s gate audit and the prefix
disclosure against the default candidate, and checks the compiled check-valve
parameters against the declared variant.
"""
import argparse
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

DEFAULT={'l':1e-3,'dpValve_closing':100.}
VARIANTS={'LeakLow':{'l':1e-4},'LeakHigh':{'l':1e-2},'CloseLow':{'dpValve_closing':50.},'CloseHigh':{'dpValve_closing':150.}}


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def compiled_checks(build):
    """Site parameter values: an XML start, or a binding equation to a top-level parameter with an XML start."""
    model=json.loads((build/'manifest.json').read_text())['model'];runtime=build/'runtime';values={};starts={}
    bindings={e['defines'][0]:e.get('equation') for e in json.loads((runtime/(model+'_info.json')).read_text())['equations']
        if len(e.get('defines') or [])==1}
    for v in ET.parse(runtime/(model+'_init.xml')).getroot().find('ModelVariables'):
        real=v.find('Real');starts[v.get('name')]=real.get('start') if real is not None else None
    for full,start in starts.items():
        site,_,name=full.rpartition('.')
        if not (site.endswith(('.check','.dischargeCheck')) and name in DEFAULT):continue
        if start is None and bindings.get(full) and len(bindings[full])==1:start=starts.get(bindings[full][0])
        values.setdefault(site,{})[name]=float(start) if start is not None else float('nan')
    return model,values


def load(path,hashes):
    if not path.exists():return None
    hashes[str(path)]=sha(path);return json.loads(path.read_text())


def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--run',default='v2',help='run suffix of the per-variant directories');a=p.parse_args();r=a.run
    out=a.output;out.mkdir(parents=True,exist_ok=False);(out/'executed_reader.py').write_bytes(Path(__file__).read_bytes())
    hashes={};rows={}
    for name,change in VARIANTS.items():
        v=name.lower();build=a.root/f'{v}_line_input_build_{r}';row={}
        if (build/'manifest.json').exists():
            model,checks=compiled_checks(build);expected={**DEFAULT,**change}
            row.update(model=model,check_sites=len(checks),parameters_as_declared=bool(checks) and all(
                abs(s.get(k,float('nan'))-x)<=1e-12*abs(x) for s in checks.values() for k,x in expected.items()))
        else:row.update(model=None,check_sites=0,parameters_as_declared=False)
        ab=load(a.root/f'{v}_counter_ab_{r}/readback.json',hashes);gate=load(a.root/f'{v}_gate_audit_{r}/readback.json',hashes)
        prefix=load(a.root/f'{v}_prefix_{r}/readback.json',hashes);pilot=load(a.root/f'{v}_line_pilot_{r}/result.json',hashes)
        row.update(stage1_verdict=ab.get('verdict') if ab else 'missing',
            stage1_callbacks=ab['candidate']['total_callbacks'] if ab else None,
            stage1_late_retries=ab['candidate']['retry_bursts_after_0_07_s'] if ab else None,
            stage1_wall_s=ab['candidate']['wall_s'] if ab else None,
            gate_passed=gate.get('source_line_input_gate_passed') is True if gate else False,
            pilot_wall_s=pilot.get('wall_s') if pilot else None,
            prefix_vs_default=({'common_end_s':prefix['common_end_s'],'maxima':prefix['maxima'],'within_frozen_limits':prefix['within_frozen_limits']}
                if prefix else None))
        rows[name]=row
    valid=all(r['parameters_as_declared'] for r in rows.values())
    failed=[n for n,r in rows.items() if r['stage1_verdict']=='refute' or not r['gate_passed']]
    if not valid:verdict='invalid: compiled parameters differ from the declared variants'
    elif all(r['stage1_verdict']=='support' and r['gate_passed'] for r in rows.values()):verdict='robust'
    elif failed:verdict='parameter-dependent'
    else:verdict='mixed'
    report={'variants':rows,'verdict':verdict,'failed_variants':failed,
        'rule':'robust: all four Stage-1 support and gate passed; parameter-dependent: any refute or failed gate; mixed otherwise',
        'input_sha256':hashes,'input_bytes_unchanged':all(sha(Path(k))==x for k,x in hashes.items()),
        'scope':'One-at-a-time check-valve parameter sensitivity of the source-to-line candidate; prefix differences are physical sensitivity, not pass/fail',
        'whole_testbed_qualified':False}
    (out/'readback.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n');print(json.dumps(report,indent=2))
    raise SystemExit(not report['input_bytes_unchanged'])


if __name__=='__main__':main()
