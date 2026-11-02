"""Apply the preregistered residual-stiffness rule to time-gated native Jacobians (offline; runs no model).

Eigenvalues are similarity-invariant and participation factors are scale-invariant, so no state
scaling is applied. Matrices are actual DASSL finite-difference iteration Jacobians at trial
points, not validated physical poles.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
import numpy as np
from scipy.linalg import eig

# Windows observed in outputs/wet_native_checkvalve_20261101/line_pilot_v1 per-tick wall time.
COSTLY=((.2,.7),(2.1,3.9),(10.1,11.4))
QUIET=((4.,10.),(11.5,20.))
HYDRAULIC=('m_flows','p')


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def kind(name):
    leaf=re.sub(r'\[[\d,]+\]$','',name.rsplit('.',1)[-1])
    return 'm_flows' if leaf=='m_flows' else 'p' if leaf=='p' else leaf


def window(t):
    if any(a<=t<b for a,b in COSTLY):return 'costly'
    if any(a<=t<b for a,b in QUIET):return 'quiet'
    return 'boundary'


def modes(m,h,names):
    values,left,right=eig(m,left=True,right=True)
    out=[]
    for i,lam in enumerate(values):
        if lam.imag<=0 or lam.real>=0:continue
        scale=abs(lam)*h;zeta=-lam.real/abs(lam)
        if not (.05<=scale<=20 and zeta<.2):continue
        part=np.abs(left[:,i].conj()*right[:,i]);part=part/part.sum()
        groups={}
        for j,v in enumerate(part):groups[kind(names[j])]=groups.get(kind(names[j]),0.)+float(v)
        top=np.argsort(-part)[:6]
        out.append({'eigenvalue':[float(lam.real),float(lam.imag)],'frequency_hz':float(lam.imag/(2*np.pi)),'damping_ratio':float(zeta),
            'abs_lambda_h':float(scale),'hydraulic_participation':sum(groups.get(k,0.) for k in HYDRAULIC),
            'participation_by_kind':dict(sorted(groups.items(),key=lambda x:-x[1])[:6]),
            'top_states':[[names[j],float(part[j])] for j in top]})
    return sorted(out,key=lambda x:-x['hydraulic_participation'])


def main():
    p=argparse.ArgumentParser();p.add_argument('--probe',type=Path,required=True);p.add_argument('--xml',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args();out=a.output;out.mkdir(parents=True,exist_ok=False)
    (out/'executed_reader.py').write_bytes(Path(__file__).read_bytes());path=a.probe/'owner/jacobians.jsonl'
    hashes={str(path):sha(path),str(a.xml):sha(a.xml)}
    names={int(v.get('classIndex')):v.get('name') for v in ET.parse(a.xml).getroot().find('ModelVariables') if v.get('classType')=='rSta'}
    names=[names[i] for i in range(len(names))];captures=[]
    for line in path.read_text().splitlines():
        r=json.loads(line);n=r['n'];m=np.asarray(r['matrix']).reshape((n,n),order='F')
        if n!=len(names) or not np.isfinite(m).all():raise ValueError('Invalid captured Jacobian')
        spectrum=np.linalg.eigvals(m);found=modes(m,r['h'],names)
        captures.append({'gate_time_s':r['gate_time_s'],'time_s':r['time_s'],'window':window(r['time_s']),'h_s':r['h'],
            'order_k':r['ddaskr_k'],'order_kold':r['ddaskr_kold'],'steps':r['ddaskr_nst'],'error_test_failures':r['ddaskr_netf'],
            'convergence_failures':r['ddaskr_ncfn'],'return_code':r['return_code'],'observer_memory_unchanged':r['observer_memory_unchanged'],
            'max_abs_lambda':float(np.abs(spectrum).max()),'positive_real_eigenvalues_gt_1e_3':int((spectrum.real>1e-3).sum()),
            'lightly_damped_step_relevant_pairs':len(found),'hydraulic_pairs':sum(x['hydraulic_participation']>=.5 for x in found),
            'leading_pairs':found[:3]})
    costly=[c for c in captures if c['window']=='costly'];quiet=[c for c in captures if c['window']=='quiet']
    ratio=(float(np.median([c['h_s'] for c in quiet])/np.median([c['h_s'] for c in costly])) if costly and quiet else None)
    small_h=ratio is not None and ratio>=10
    hydraulic=bool(costly) and all(c['hydraulic_pairs']>0 for c in costly)
    if not costly or not quiet:verdict='inconclusive: captures do not span costly and quiet windows'
    elif small_h and hydraulic:verdict='support'
    elif not small_h or not any(c['hydraulic_pairs']>0 for c in costly):verdict='refute'
    else:verdict='mixed'
    steps=[c['steps'] for c in captures]
    report={'captures':captures,'median_h_quiet_over_costly':ratio,'verdict':verdict,
        'rule':'support: median h(quiet)/h(costly) >= 10 AND every costly capture has a complex pair with damping < 0.2, |lambda|h in [0.05,20] '
            'and >= 50% participation from pipe m_flows/pressure states; refute: ratio < 10 OR no costly capture has such a pair; mixed otherwise',
        'counter_checks':{'captures':len(captures),'steps_nondecreasing':steps==sorted(steps),'all_returned_success':all(c['return_code']==0 for c in captures),
            'observer_memory_unchanged':all(c['observer_memory_unchanged'] for c in captures)},
        'scope':'Actual DASSL iteration Jacobians at trial points; diagnostic attribution only, not validated physical poles or a remedy',
        'input_sha256':hashes,'whole_testbed_qualified':False}
    report['inputs_unchanged']=all(sha(Path(k))==v for k,v in hashes.items())
    (out/'readback.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(json.dumps({k:report[k] for k in ['median_h_quiet_over_costly','verdict','counter_checks']},indent=2))
    for c in captures:print(c['gate_time_s'],round(c['time_s'],4),c['window'],'h=%.3g k=%d nst=%d pairs=%d hyd=%d'%(c['h_s'],c['order_k'],c['steps'],
        c['lightly_damped_step_relevant_pairs'],c['hydraulic_pairs']))


if __name__=='__main__':main()
