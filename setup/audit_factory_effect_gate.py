"""Independent reconstruction from hash-verified physical records, not report totals."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from sim.runner.config import read_json
from sim.runner.factory_contract import SIGNALS
from sim.runner.factory_effects import INDEX


def verified_raw(folder):
    receipt=read_json(folder/'receipt.json')
    for name,expected in receipt['files'].items():
        if hashlib.sha256((folder/name).read_bytes()).hexdigest()!=expected:
            raise ValueError('Receipt member hash mismatch: '+str(folder/name))
    with np.load(folder/'raw.npz',allow_pickle=False) as z:raw={k:z[k] for k in z.files}
    return raw,receipt


def schedule_matches(raw,plan):
    n=len(raw['telemetry']);times=np.arange(1,n+1)
    mask=np.zeros((n,len(SIGNALS)));values=mask.copy()
    order=list(SIGNALS)
    for s in plan['segments']:
        active=(times>s['start_s'])&(times<=s['start_s']+s['duration_s'])
        column=order.index(s['signal']);mask[active,column]=1.;values[active,column]=s['value']
    return bool(np.array_equal(mask,raw['requested_mask']) and np.array_equal(values,raw['requested_values']))


def audit(out):
    m=read_json(out/'manifest.json');start=m['testbed']['warmup_seconds']
    results=[read_json(out/'cases'/c['name']/'result.json') for c in m['controls']]
    clean_case=next(c for c in results if c['case']['name']=='clean')
    clean={r['seed']:verified_raw(Path(r['directory']))[0] for r in clean_case['rows']}
    checks={};details=[]
    for case in results:
        for row in case['rows']:
            a,receipt=verified_raw(Path(row['directory']));b=clean[row['seed']]
            local={'plan_identity':receipt['plan']==case['case']['plan'],
                   'seed_identity':receipt['seed']==row['seed'],
                   'requested_schedule_exact':schedule_matches(a,case['case']['plan']),
                   'custody':receipt['custody_valid']}
            # Reconstruct integrals from individual right-endpoint observations.
            expected={
                'delivery_delay_kg_s':sum(max(float(y-x),0.) for x,y in zip(a['shipped_kg'][start+1:],b['shipped_kg'][start+1:])),
                'phase_product_delay_kg_s':sum(max(float(y-x),0.) for x,y in zip(a['diagnostics'][start+1:,INDEX['phase_product_kg']],b['diagnostics'][start+1:,INDEX['phase_product_kg']])),
                'cip_completion_delay_cycle_s':sum(max(float(y-x),0.) for x,y in zip(a['diagnostics'][start+1:,INDEX['cip_completed']],b['diagnostics'][start+1:,INDEX['cip_completed']])),
                'signed_final_shipment_delta_kg':float(a['shipped_kg'][-1]-b['shipped_kg'][-1]),
            }
            local['effect_reconstruction']=all(np.isclose(row['consequences'][k],value,atol=1e-7,rtol=1e-12) for k,value in expected.items())
            if case['case']['role']=='negative':
                local['negative_physical_identity']=all(np.allclose(a[k],b[k],atol=1e-8,rtol=0) for k in ('telemetry','diagnostics','shipped_kg','spill_kg','rejected_kg'))
            details.append({'case':case['case']['name'],'seed':row['seed'],'checks':local,'reconstructed':expected})
    checks['all_planned_records']=len(details)==len(m['controls'])*len(m['seeds'])
    checks['all_records']=all(all(r['checks'].values()) for r in details)
    return {'passed':all(checks.values()),'checks':checks,'records':details,
            'scope':'artifact, schedule and objective consistency; clinical/industrial safety validity not asserted'}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('directory',type=Path);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();result=audit(a.directory.resolve())
    with a.output.open('x',encoding='utf-8') as stream:json.dump(result,stream,indent=2)
    print(json.dumps({'passed':result['passed'],'checks':result['checks']}))
    raise SystemExit(0 if result['passed'] else 1)
