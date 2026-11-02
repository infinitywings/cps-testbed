"""Attribute captured trial-Jacobian differences to one-sided RHS branches.

Offline reader over existing passive/nominal-floor captures; it runs no model.
OpenModelica 1.27.1 jacA_numColored perturbs column i by +delta when yp[i]>=0
and by -delta otherwise. At a kink (closed check valve, clamped actuator) the
two directions sample different one-sided derivatives.
"""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import sys
import xml.etree.ElementTree as ET
import numpy as np

BIG=1e3


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    records=[json.loads(s) for s in path.read_text().splitlines()]
    for r in records:r['M']=np.asarray(r['matrix']).reshape((r['n'],r['n']),order='F')
    return records


def main():
    p=argparse.ArgumentParser();p.add_argument('--probe',type=Path,action='append',required=True)
    p.add_argument('--xml',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output;out.mkdir(parents=True,exist_ok=False);(out/'executed_reader.py').write_bytes(Path(__file__).read_bytes())
    paths=[d/'owner/jacobians.jsonl' for d in a.probe];hashes={str(x):sha(x) for x in paths+[a.xml]}
    names={int(v.get('classIndex')):v.get('name') for v in ET.parse(a.xml).getroot().find('ModelVariables') if v.get('classType')=='rSta'}
    runs={d.name:load(x) for d,x in zip(a.probe,paths)}
    checks={'three_records_per_probe':all(len(r)==3 for r in runs.values()),
        'all_observer_fingerprints_unchanged':all(m['observer_memory_unchanged'] for r in runs.values() for m in r),
        'all_returned_success':all(m['return_code']==0 for r in runs.values() for m in r),
        'shapes_match_xml_states':all(m['n']==len(names) for r in runs.values() for m in r)}
    flipping=set()
    for r in runs.values():
        for x,y in zip(r,r[1:]):
            flip=((x['M']==0)!=(y['M']==0))&(np.maximum(np.abs(x['M']),np.abs(y['M']))>BIG)
            flipping|={int(c) for c in np.unique(np.where(flip)[1])}
    columns=[];deterministic=True
    for c in sorted(flipping):
        observed=[]
        for run,r in runs.items():
            for m in r:
                rows=np.where(np.abs(m['M'][:,c])>BIG)[0]
                observed.append({'probe':run,'sequence':m['sequence'],'y':m['y'][c],'yp':m['yp'][c],'perturbation_sign':1 if m['h']*m['yp'][c]>=0 else -1,
                    'large_rows':[names[int(i)] for i in rows],'large_values':[float(m['M'][i,c]) for i in rows]})
        support={}
        for o in observed:support.setdefault(o['perturbation_sign'],set()).add(tuple(o['large_rows']))
        consistent=all(len(v)==1 for v in support.values()) and len(support)==2 and len({next(iter(v)) for v in support.values()})==2
        deterministic&=consistent
        columns.append({'column':c,'state':names[c],'support_is_function_of_perturbation_sign':consistent,
            'maximum_abs_yp':max(abs(o['yp']) for o in observed),'observations':observed})
    keep=np.array([i not in flipping for i in range(len(names))])
    comparisons=[]
    for run,r in runs.items():
        for x,y in zip(r,r[1:]):
            full=np.linalg.norm(y['M']-x['M'])/np.linalg.norm(x['M'])
            rest=np.linalg.norm((y['M']-x['M'])[:,keep])/np.linalg.norm(x['M'][:,keep])
            comparisons.append({'probe':run,'first':x['sequence'],'second':y['sequence'],'unscaled_relative_difference':float(full),
                'unscaled_relative_difference_excluding_branch_columns':float(rest),
                'relative_state_change':float(np.linalg.norm(np.asarray(y['y'])-x['y'])/max(np.linalg.norm(x['y']),1))})
    floor_effect=None
    if len(runs)==2:
        (na,ra),(nb,rb)=runs.items();x,y=ra[0],rb[0]
        if x['y']==y['y'] and x['yp']==y['yp']:
            d=y['M']-x['M'];cols=np.argsort(-np.linalg.norm(d,axis=0))[:8]
            floor_effect={'baseline':na,'candidate':nb,'sequence':1,'identical_y_yp':True,
                'unscaled_relative_difference':float(np.linalg.norm(d)/np.linalg.norm(x['M'])),
                'largest_changed_columns':[{'state':names[int(c)],'diagonal_baseline':float(x['M'][c,c]),'diagonal_candidate':float(y['M'][c,c]),
                    'column_change_norm':float(np.linalg.norm(d[:,c]))} for c in cols]}
    checks['input_bytes_unchanged']=all(sha(Path(k))==v for k,v in hashes.items())
    report={'capture_checks_passed':all(checks.values()),'checks':checks,
        'branch_columns':len(columns),'all_branch_supports_determined_by_perturbation_sign':bool(deterministic),
        'large_entry_threshold':BIG,'columns':columns,'matrix_comparisons':comparisons,'nominal_floor_effect':floor_effect,
        'interpretation':'Large trial-Jacobian differences come from one-sided finite differences at RHS kinks; perturbation side follows the sign of numerically-zero yp. Diagnostic of solver inputs only: not a validated physical pole, root-cause proof for the line timeout, or a repair.',
        'reader_runtime':{'python':sys.version,'numpy':np.__version__,'platform':platform.platform()},
        'input_sha256':hashes,'whole_testbed_qualified':False}
    (out/'readback.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k!='columns'},indent=2))
    raise SystemExit(not report['capture_checks_passed'])


if __name__=='__main__':main()
