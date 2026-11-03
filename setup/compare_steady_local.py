"""SLM-1 admission check (RKA preregistration of 3 November 2026; offline, runs no model).

S1 cost: the SLM-1 replay probe's per-tick owner wall must not show the FILL-STIFF regime.
S2 slow-physics equivalence: the SLM-1 probe and the original F1 v2 run received the identical native transactions on the
identical ticks, so their published rows are compared tick by tick on the slow quantities that the recipe, filler and
audit use. Pressures are reported only: removing pipe inertance is meant to change the fast pressure transients.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import numpy as np
from setup.analyze_filling_stiffness import tick_walls

STOCK_FRACTION=2e-6
MASSES=['water.raw.mass','stock.raw.mass']+[f'line[1].{n}.mass' for n in ['mix1','mix2','reactor','buffer','receiver','waste']]
TRANSFERS=[f'line[1].{n}.transferredMass' for n in ['waterFeed','stockFeed','toReactor','toBuffer','toReceiver','toWaste','fillA','fillB']]
TEMPERATURES=['reactorTemperature[1]','hot.reservoirTemperature','cold.reservoirTemperature']
SHARES=[f'line[1].{n}' for n in ['mix1','mix2','reactor','buffer','receiver']]
BOUNDS={'mass_kg':.01,'transfer_kg':.005,'temperature_K':.05,'share':.003}
QUIET=(2380.,2400.);SLOW=(2410.,2450.);FILL=(2405.,2620.)


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def rows(path):
    with open(path,newline='') as f:return {round(float(r['time']),1):r for r in csv.DictReader(f)}


def main():
    p=argparse.ArgumentParser();p.add_argument('--probe',type=Path,required=True);p.add_argument('--case',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args();out=a.output;out.mkdir(parents=True,exist_ok=False)
    (out/'executed_reader.py').write_bytes(Path(__file__).read_bytes())
    inputs=[a.probe/'line_res.csv',a.probe/'owner/io_events.jsonl',a.probe/'result.json',a.case/'line_res.csv']
    hashes={str(x):sha(x) for x in inputs}
    walls=tick_walls(a.probe/'owner/io_events.jsonl')
    mean=lambda lo,hi:float(np.mean([w for t,w in walls.items() if lo<t<=hi])) if any(lo<t<=hi for t in walls) else None
    quiet,slow,fill=mean(*QUIET),mean(*SLOW),mean(*FILL);result=json.loads((a.probe/'result.json').read_text())
    s1={'mean_tick_wall_2380_2400_s':quiet,'mean_tick_wall_2410_2450_s':slow,'mean_tick_wall_2405_2620_s':fill,
        'boundary_reached':result.get('boundary_reached'),'probe_wall_s':result.get('wall_s')}
    s1['passed']=bool(result.get('boundary_reached') and quiet and slow and fill and slow<=3*quiet and fill<=.05)
    sl,ref=rows(a.probe/'line_res.csv'),rows(a.case/'line_res.csv');times=sorted(set(sl)&set(ref))
    def worst(names,f=lambda r,n:float(r[n])):
        out={}
        for n in names:
            d=[abs(f(sl[t],n)-f(ref[t],n)) for t in times];i=int(np.argmax(d));out[n]={'max_abs':d[i],'at_s':times[i]}
        return out
    share=lambda r,n:float(r[n+'.tracerMass'])/float(r[n+'.mass'])/STOCK_FRACTION
    s2={'common_ticks':len(times),'first_s':times[0],'last_s':times[-1],'bounds':BOUNDS,
        'mass_kg':worst(MASSES),'transfer_kg':worst(TRANSFERS),'temperature_K':worst(TEMPERATURES),'share':worst(SHARES,share),
        'report_only_pressure_Pa':worst(['water.pressure','stock.pressure'])}
    s2['passed']=bool(times and times[-1]>=2600 and all(v['max_abs']<=BOUNDS[k] for k in BOUNDS for v in s2[k].values()))
    report={'S1_cost':s1,'S2_slow_equivalence':s2,'admitted':s1['passed'] and s2['passed'],
        'rule':'S1: probe reaches its horizon, mean tick wall 2410-2450 <= 3x 2380-2400 and mean 2405-2620 <= 0.05 s; '
            'S2: over >= 2600 s of common ticks, max |SLM-1 - original| <= 0.01 kg vessel/raw mass, 0.005 kg integrated transfer, '
            '0.05 K temperature, 0.003 recipe share (tracer fraction / 2e-6); pressures report only',
        'scope':'Admission of the SLM-1 model identity for F1 v3; not a gate run, not re-qualification of earlier gates',
        'input_sha256':hashes,'whole_testbed_qualified':False}
    report['inputs_unchanged']=all(sha(Path(k))==v for k,v in hashes.items())
    (out/'readback.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(json.dumps({'S1':s1,'S2_passed':s2['passed'],'admitted':report['admitted']},indent=2))
    for k in BOUNDS:
        n,v=max(s2[k].items(),key=lambda x:x[1]['max_abs']);print(k,'worst',n,'%.3g at %.1f s'%(v['max_abs'],v['at_s']))
    for n,v in s2['report_only_pressure_Pa'].items():print('pressure',n,'%.3g at %.1f s'%(v['max_abs'],v['at_s']))


if __name__=='__main__':main()
