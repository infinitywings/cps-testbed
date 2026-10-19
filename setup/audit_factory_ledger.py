"""Reconstruct final stocks/boundaries from persisted physical and custody records.

This does not call Plant.balance(). External concentrate and process-ambient
integrals remain measured boundary counters; FMU source/work and inventories
are independently assembled. This gate requires zero unrecorded spill.
"""
import argparse
import json
import gzip
from pathlib import Path
import numpy as np


def rows(path):
    if not path.exists() and path.name=='trace.jsonl':
        with gzip.open(path.with_name('native_trace.jsonl.gz'),'rt',encoding='utf-8') as stream:
            return [json.loads(line) for line in stream if line.strip()]
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def audit(folder):
    state=json.loads((folder/'final_physical_state.json').read_text())
    summary=json.loads((folder/'summary.json').read_text());p=state['modelica'];cip=state['cip']
    first=next(r for r in rows(folder/'trace.jsonl') if r['time_s']==0.)
    p0=first['physical'];cp=4186.
    initial_line_mass=sum(sum(first[l]['inventory_kg']) for l in ('A','B'))
    initial_b=sum(first[l]['inventory_kg'][1] for l in ('A','B'))
    # Films retain their physical mass over conservative exchange and cleaning.
    film_mass=sum(v[0] for v in cip['films'].values())
    initial=np.array([p0['waterMass']+p0['hotM']+p0['coldM']+p0['phaseM']+initial_line_mass+film_mass,
        initial_b,p0['waterE']+p0['hotE']+p0['coldE']+p0['phaseE']+(initial_line_mass+film_mass)*cp*25.])
    stocks=np.array([p['waterMass']+p['hotM']+p['coldM']+p['phaseM'],0.,p['waterE']+p['hotE']+p['coldE']+p['phaseE'],0.])
    for line in state['lines'].values():stocks+=np.array(line['inventory']).sum(axis=0)
    stocks+=np.array(cip['waste'])+np.array(state['cip_buffer'])+sum((np.array(v) for v in cip['films'].values()),start=np.zeros(4))
    items=rows(folder/'items.jsonl')
    in_custody=sum((np.array(i['packet']) for i in items if i['custody'] in ('queue','robot')),start=np.zeros(4))
    stocks+=in_custody
    delivered=sum((np.array(i['packet']) for i in items if i['custody'] in ('shipped','rejected')),start=np.zeros(4))
    outgoing=delivered+np.array(cip['external_waste'])+np.array([p['phaseProductM'],0.,p['phaseProductE'],0.])
    outgoing+=np.array(state.get('recorded_spill',[0.,0.,0.,0.]))
    source=sum(p[k+s] for k in ('hot','cold') for s in ('SourceHeat','AmbientHeat','PumpWork','Mechanical'))+p['waterPumpWork']+p['waterMechanical']+p['phasePumpWork']
    b=summary['balance'];expected=initial+np.array(b['incoming'])-outgoing[:3]
    expected[2]+=source+b['process_ambient_j'];residual=stocks[:3]-expected
    scale=np.array([max(1.,initial[0]+b['incoming'][0])]*2+[max(1.,abs(initial[2])+abs(b['incoming'][2])+abs(source)+abs(b['process_ambient_j']))])
    checks={'initial_reconstruction':bool(np.allclose(initial,b['initial'],atol=1e-7,rtol=0)),
        'stock_reconstruction':bool(np.allclose(stocks[:3],b['inventory'],atol=1e-7,rtol=0)),
        'custody_reconstruction':bool(np.allclose(in_custody,state['downstream'],atol=1e-7,rtol=0)),
        'no_unrecorded_output':bool(np.allclose(outgoing[:3],b['outgoing'],atol=1e-6,rtol=0)),
        'boundary_energy':abs(source-b['modelica_boundary_j'])<1e-6,
        'conservation':bool(np.all(abs(residual)/scale<=[1e-6,1e-6,1e-5]))}
    return {'passed':all(checks.values()),'checks':checks,'independent_residual':residual.tolist(),'relative':(abs(residual)/scale).tolist(),
        'initial':initial.tolist(),'final_inventory':stocks[:3].tolist(),'output':outgoing[:3].tolist(),'source_work_ambient_j':source,
        'assumptions':'Declared initial 25 C process liquid/films, cp 4186, pure-water initial films, zero unrecorded spills. External feed and process ambient are measured boundary counters, not independently calibrated instruments.'}


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    result=audit(a.run)
    with a.output.open('x') as stream:json.dump(result,stream,indent=2)
    print(json.dumps(result,indent=2));return 0 if result['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
