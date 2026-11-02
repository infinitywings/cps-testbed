"""Disclose physical differences between two native line runs over their common accepted prefix.

Offline reader; runs no model. Metric groups and limits match
setup/audit_native_line_readback.py. Exceeding a limit discloses a physics
change between model identities; it is not a numerical pass/fail of either run.
"""
import argparse
import hashlib
import json
from pathlib import Path
from setup.audit_native_line_readback import load,indexed
from sim.materialflow.line_channels import source_line_spec

LIMITS={'mass_kg':1e-5,'tracer_kg':1e-10,'energy_J':5,'pressure_Pa':5,'flow_kg_s':1e-4}


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('--baseline',type=Path,required=True);p.add_argument('--candidate',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output;out.mkdir(parents=True,exist_ok=False);(out/'executed_reader.py').write_bytes(Path(__file__).read_bytes())
    paths=[a.baseline/'line_res.csv',a.candidate/'line_res.csv'];hashes={str(x):sha(x) for x in paths}
    base=indexed(load(paths[0]));cand=indexed(load(paths[1]));_,hardware=source_line_spec()
    lines=[f'line[1].{n}' for n in ['waterFeed','stockFeed','toReactor','toBuffer','toReceiver']]
    metrics={'mass_kg':[n+'.mass' for n in hardware['nodes']]+[n+'.transferredMass' for n in lines],
        'tracer_kg':[n+'.tracerMass' for n in hardware['nodes']]+[n+'.transferredTracer' for n in lines],
        'energy_J':[n+'.energy' for n in hardware['nodes']]+[n+'.work' for n in hardware['pumps']]+
            [n+'.mechanicalExchange' for n in hardware['nodes'] if n not in hardware['pumps']]+[n+'.transferredEnthalpy' for n in lines],
        'pressure_Pa':['water.pressure','stock.pressure'],'flow_kg_s':[n+'.massFlow' for n in lines]}
    common=sorted(base.keys()&cand.keys());maxima={};worst={}
    for key,names in metrics.items():
        diffs=[(abs(cand[t][n]-base[t][n]),t,n) for t in common for n in names]
        value,tick,name=max(diffs);maxima[key]=value;worst[key]={'time_s':tick/10,'channel':name,'baseline':base[tick][name],'candidate':cand[tick][name]}
    report={'common_times':len(common),'common_end_s':common[-1]/10 if common else None,'maxima':maxima,'worst':worst,'limits':LIMITS,
        'within_frozen_limits':{k:maxima[k]<=v for k,v in LIMITS.items()},
        'scope':'Physics-change disclosure between two model identities over their common accepted prefix; not admission of either',
        'input_sha256':hashes,'input_bytes_unchanged':all(sha(Path(k))==v for k,v in hashes.items()),'whole_testbed_qualified':False}
    (out/'readback.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n');print(json.dumps(report,indent=2))
    raise SystemExit(not report['input_bytes_unchanged'])


if __name__=='__main__':main()
