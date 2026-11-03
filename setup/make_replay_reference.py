"""Generate the offline fixed-programme reference of a closed-loop run from its consumed command transactions.

The controller decided the commands live; the reference replays exactly those payloads at exactly their consume
times on the same plant, offline. Agreement then checks the native I/O path, not the controller.
"""
import argparse
import hashlib
import json
from pathlib import Path


def number(v):return repr(float(v))


def main():
    p=argparse.ArgumentParser();p.add_argument('--case',type=Path,required=True);p.add_argument('--package',required=True)
    p.add_argument('--plant',default='CPSWetThermal.ThermalLineInput');p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    result=json.loads((a.case/'result.json').read_text());plan=json.loads((a.case/'plan.json').read_text())
    from sim.materialflow.line_channels import thermal_line_spec
    names=list(thermal_line_spec(plan['n_lines'],cip=plan.get('cip',False),filling=plan.get('filling',False))[0]['payload'])
    tx=sorted(result['transactions'].values(),key=lambda t:t['epoch'])
    if [t['epoch'] for t in tx]!=list(range(1,len(tx)+1)) or any(t['status']!='consumed' for t in tx):raise ValueError('Transactions must be consumed and contiguous')
    times=[t['receipt']['consumed_at_s'] for t in tx]
    terms=[]
    for name in names:
        changes=[];last=0.
        for t,when in zip(tx,times):
            v=float(t['payload'][name])
            if v!=last:changes.append((when,v));last=v
        # Nested from the earliest change outward, so the latest change wins.
        expr='0'
        for when,v in changes:expr=f'(if time>={number(when)} then {number(v)} else {expr})'
        terms.append(expr)
    body=',\n      '.join(terms)
    model=f"""within ;
package {a.package} "Generated replay reference of {a.case.name}; commands = its consumed transactions"
  model Reference
    {a.plant} plant(nLines={plan['n_lines']});
    parameter Real epochTimes[{len(times)}]={{{','.join(number(x) for x in times)}}};
  equation
    plant.requested={{
      {body}}};
    plant.requestedEpoch=sum(if time>=epochTimes[k] then 1 else 0 for k in 1:{len(times)});
    plant.commitRequest=mod(plant.requestedEpoch,2)>.5;
  end Reference;
end {a.package};
"""
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(model)
    print(json.dumps({'transactions':len(tx),'commands':len(names),'output':str(a.output),'sha256':hashlib.sha256(model.encode()).hexdigest()}))


if __name__=='__main__':main()
