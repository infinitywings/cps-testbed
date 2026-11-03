"""Apply the preregistered FILL-STIFF rules (RKA jrn_01M6G9JNZEZT7EW6KPV58YQKZH) to the replay probe (offline; runs no model).

(R) reproduction: mean per-tick owner wall over 2410-2450 s >= 10x the mean over 2380-2400 s.
(A) attribution, only if reproduced: same step-relevant lightly damped pair rule as the residual-stiffness probe
(setup/analyze_stiffness_jacobians.py), with quiet/slow labels fixed by the preregistration. Matrices are actual DASSL
finite-difference iteration Jacobians at trial points, not validated physical poles.
"""
import argparse
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET
import numpy as np
from setup.analyze_stiffness_jacobians import HYDRAULIC,kind,modes

LABELS={2300.:'quiet',2390.:'quiet',2404.5:'quiet',2407.:'slow',2420.:'slow',2440.:'slow',2448.:'slow'}
QUIET_WALL=(2380.,2400.);SLOW_WALL=(2410.,2450.)


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def real_modes(m,h,names):
    """Step-relevant real eigenvalues (|lambda|h in [0.05,20]); reported for the 'other stiff mode' branch."""
    values,right=np.linalg.eig(m);left=np.linalg.inv(right).T
    out=[]
    for i,lam in enumerate(values):
        if abs(lam.imag)>1e-9*max(abs(lam),1) or lam.real>=0 or not .05<=abs(lam)*h<=20:continue
        part=np.abs(left[:,i]*right[:,i]);part=part/part.sum();top=np.argsort(-part)[:6]
        out.append({'eigenvalue':float(lam.real),'abs_lambda_h':float(abs(lam)*h),
            'hydraulic_participation':float(sum(part[j] for j in range(len(part)) if kind(names[j]) in HYDRAULIC)),
            'top_states':[[names[j],float(part[j])] for j in top]})
    return sorted(out,key=lambda x:-x['abs_lambda_h'])


def tick_walls(events):
    pub=[(round(e['time_s'],1),e['owner_wall_s']) for e in map(json.loads,events.read_text().splitlines()) if e['event']=='native_step_published']
    return {t:w-pub[i-1][1] for i,(t,w) in enumerate(pub) if i}


def main():
    p=argparse.ArgumentParser();p.add_argument('--probe',type=Path,required=True);p.add_argument('--xml',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args();out=a.output;out.mkdir(parents=True,exist_ok=False)
    (out/'executed_reader.py').write_bytes(Path(__file__).read_bytes())
    jac=a.probe/'owner/jacobians.jsonl';events=a.probe/'owner/io_events.jsonl'
    hashes={str(x):sha(x) for x in (jac,events,a.xml)}
    walls=tick_walls(events)
    mean=lambda lo,hi:float(np.mean([w for t,w in walls.items() if lo<t<=hi])) if any(lo<t<=hi for t in walls) else None
    quiet_wall,slow_wall=mean(*QUIET_WALL),mean(*SLOW_WALL)
    reproduced=bool(quiet_wall and slow_wall and slow_wall>=10*quiet_wall)
    names={int(v.get('classIndex')):v.get('name') for v in ET.parse(a.xml).getroot().find('ModelVariables') if v.get('classType')=='rSta'}
    names=[names[i] for i in range(len(names))];captures=[]
    for line in jac.read_text().splitlines() if jac.exists() else []:
        r=json.loads(line);n=r['n'];m=np.asarray(r['matrix']).reshape((n,n),order='F')
        if n!=len(names) or not np.isfinite(m).all():raise ValueError('Invalid captured Jacobian')
        spectrum=np.linalg.eigvals(m);found=modes(m,r['h'],names)
        captures.append({'gate_time_s':r['gate_time_s'],'time_s':r['time_s'],'label':LABELS.get(float(r['gate_time_s']),'unlisted'),
            'tick_wall_s':walls.get(round(np.ceil(r['time_s']*10)/10,1)),'h_s':r['h'],'order_k':r['ddaskr_k'],'order_kold':r['ddaskr_kold'],
            'steps_since_restart':r['ddaskr_nst'],'error_test_failures':r['ddaskr_netf'],'convergence_failures':r['ddaskr_ncfn'],
            'return_code':r['return_code'],'observer_memory_unchanged':r['observer_memory_unchanged'],
            'max_abs_lambda':float(np.abs(spectrum).max()),'positive_real_eigenvalues_gt_1e_3':int((spectrum.real>1e-3).sum()),
            'lightly_damped_step_relevant_pairs':len(found),'hydraulic_pairs':sum(x['hydraulic_participation']>=.5 for x in found),
            'leading_pairs':found[:3],'step_relevant_real':real_modes(m,r['h'],names)[:3]})
    quiet=[c for c in captures if c['label']=='quiet'];slow=[c for c in captures if c['label']=='slow']
    ratio=float(np.median([c['h_s'] for c in quiet])/np.median([c['h_s'] for c in slow])) if quiet and slow else None
    if not reproduced:verdict='not reproduced'
    elif ratio is None:verdict='inconclusive: captures do not span quiet and slow windows'
    elif ratio<10:verdict='not step-limited'
    elif all(c['hydraulic_pairs']>0 for c in slow):verdict='hydraulic ringing'
    elif not any(c['hydraulic_pairs']>0 for c in slow):verdict='other stiff mode'
    else:verdict='mixed'
    report={'reproduction':{'mean_tick_wall_2380_2400_s':quiet_wall,'mean_tick_wall_2410_2450_s':slow_wall,
            'ratio':slow_wall/quiet_wall if quiet_wall and slow_wall else None,'reproduced':reproduced},
        'captures':captures,'median_h_quiet_over_slow':ratio,'verdict':verdict,
        'rule':'R: mean tick wall 2410-2450 >= 10x 2380-2400; A: hydraulic ringing if h ratio >= 10 and every slow capture has a pair with '
            'damping < 0.2, |lambda|h in [0.05,20] and >= 50% pipe m_flows/pressure participation; other stiff mode if ratio >= 10 and no slow '
            'capture has one; not step-limited if ratio < 10; mixed otherwise',
        'counter_checks':{'captures':len(captures),'all_returned_success':all(c['return_code']==0 for c in captures),
            'observer_memory_unchanged':all(c['observer_memory_unchanged'] for c in captures)},
        'scope':'Actual DASSL iteration Jacobians at trial points; diagnostic attribution only, not validated physical poles or a remedy',
        'input_sha256':hashes,'whole_testbed_qualified':False}
    report['inputs_unchanged']=all(sha(Path(k))==v for k,v in hashes.items())
    (out/'readback.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(json.dumps({k:report[k] for k in ['reproduction','median_h_quiet_over_slow','verdict','counter_checks']},indent=2))
    for c in captures:
        print(c['gate_time_s'],round(c['time_s'],4),c['label'],'tick_wall=%s h=%.3g k=%d nst=%d etf=%d cvf=%d pairs=%d hyd=%d'%(c['tick_wall_s'],c['h_s'],
            c['order_k'],c['steps_since_restart'],c['error_test_failures'],c['convergence_failures'],c['lightly_damped_step_relevant_pairs'],c['hydraulic_pairs']))
        for x in c['leading_pairs'][:2]:print('   pair %.0f Hz zeta %.3g'%(x['frequency_hz'],x['damping_ratio']),x['top_states'][:3])
        for x in c['step_relevant_real'][:2]:print('   real %.3g |l|h %.3g'%(x['eigenvalue'],x['abs_lambda_h']),x['top_states'][:3])


if __name__=='__main__':main()
