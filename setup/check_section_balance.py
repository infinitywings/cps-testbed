"""Section mass balances of a native filling-plant replay (offline; runs no model).

The SLM-1/1b admission had no conservation criterion (lesson of F1 v3). This reader closes two balances on a probe's
published rows (line_res.csv):
  plant:  sum of every plant node's mass plus the mass packaged through the dosing heads, against t = 0;
  mixing: mix1, mix2, recirculation pump, circulation, equalizer, line suction and the two feed pipes, minus the water/stock
          feed transfers in, plus the transfer out to the reactor, against t = 0 (the section F1 v3's drift sat in).
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
from sim.materialflow.line_channels import thermal_line_spec

MIXING=['mix1','mix2','recirculation','circulation','equalizer','suction','waterFeed','stockFeed','toReactor']


def main():
    p=argparse.ArgumentParser();p.add_argument('--probe',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--plant-limit-kg',type=float,default=1e-5);p.add_argument('--mixing-limit-kg',type=float,default=1e-6)
    a=p.parse_args();out=a.output;out.mkdir(parents=True,exist_ok=False)
    plan=json.loads((a.probe/'plan.json').read_text());_,hw=thermal_line_spec(1,cip=True,filling=True,steady_local=plan['steady_local'])
    L='line[1].'
    plant=lambda r:sum(float(r[n+'.mass']) for n in hw['nodes'])+sum(float(r[L+h+'.transferredMass']) for h in ('fillA','fillB'))
    mixing=lambda r:(sum(float(r[L+n+'.mass']) for n in MIXING)-float(r[L+'waterFeed.transferredMass'])
                     -float(r[L+'stockFeed.transferredMass'])+float(r[L+'toReactor.transferredMass']))
    rows=csv.DictReader((a.probe/'line_res.csv').open());first=next(rows);p0,m0=plant(first),mixing(first)
    worst={'plant':(0.,0.),'mixing':(0.,0.)};last=first
    for r in rows:
        t=float(r['time']);last=r
        for k,v in (('plant',plant(r)-p0),('mixing',mixing(r)-m0)):
            if abs(v)>abs(worst[k][0]):worst[k]=(v,t)
    result={'probe':str(a.probe),'last_time_s':float(last['time']),
            'plant_mass_residual_kg':{'worst':worst['plant'][0],'at_s':worst['plant'][1],'final':plant(last)-p0,'limit':a.plant_limit_kg},
            'mixing_mass_residual_kg':{'worst':worst['mixing'][0],'at_s':worst['mixing'][1],'final':mixing(last)-m0,'limit':a.mixing_limit_kg},
            'line_res_sha256':hashlib.sha256((a.probe/'line_res.csv').read_bytes()).hexdigest(),'whole_testbed_qualified':False}
    result['passed']=abs(worst['plant'][0])<=a.plant_limit_kg and abs(worst['mixing'][0])<=a.mixing_limit_kg
    (out/'executed_reader.py').write_bytes(Path(__file__).read_bytes())
    (out/'readback.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))


if __name__=='__main__':main()
