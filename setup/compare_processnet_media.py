"""Matched prescribed-load circuit characterization; no recipe-controller retuning."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from sim.processnet.model_exchange import ModelExchange
from sim.processnet.plant import initial_inputs
from setup.probe_processnet_network import audit


def main():
    p=argparse.ArgumentParser();p.add_argument('--fmu',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--seconds',type=float,default=720);p.add_argument('--dt',type=float,default=.2);p.add_argument('--tolerance',type=float,default=1e-10)
    p.add_argument('--parameters',type=Path)
    p.add_argument('--warmup',action='store_true',help='300s fixed source-power preparation from the original valid initialization')
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);started=time.monotonic();result={'completed':False}
    segments=[(25.,1.,0.,0.,.8),(55.,1.,1.,0.,.8),(55.,0.,0.,1.,.8),
              (60.,1.,1.,1.,.6),(30.,1.,0.,1.,1.),(25.,0.,0.,0.,.8)]
    parameters=json.loads(a.parameters.read_text()) if a.parameters else {}
    control_scan=.2;scan_ticks=round(control_scan/a.dt)
    if scan_ticks<1 or abs(scan_ticks*a.dt-control_scan)>1e-10:raise ValueError('Communication dt must divide the fixed .2s control scan')
    (a.output/'plan.json').write_text(json.dumps({'segments_120s':segments,'control_scan_s':control_scan,'warmup_s':300 if a.warmup else 0,'parameters':parameters,'fmu_sha256':hashlib.sha256(a.fmu.read_bytes()).hexdigest(),'dt':a.dt,'tolerance':a.tolerance},indent=2))
    model=None;state=None
    try:
        with ModelExchange(a.fmu,inputs=initial_inputs(),parameters=parameters,tolerance=a.tolerance,max_step=a.dt) as model, (a.output/'trace.jsonl').open('w',buffering=1) as stream, (a.output/'commands.jsonl').open('w',buffering=1) as commands:
            outputs=[n for n,v in model.variables.items() if v.causality=='output' and v.type=='Real']
            first=state=model.read(outputs)
            result['initial']=first
            refill=False
            for tick in range(round(a.seconds/a.dt)):
                t=tick*a.dt;local_t=max(0,t-(300 if a.warmup else 0));temp,ha,hb,cold,pump=segments[min(5,int(local_t//120))]
                if tick%scan_ticks==0:
                    if state['waterLevel']<.7:refill=True
                    if state['waterLevel']>1.1:refill=False
                x={'waterInlet':float(refill),'waterValves[1]':ha,'waterValves[2]':hb,'waterPump':pump,
                   'hotSource':.5 if ha+hb else 0.,'coldSource':.6 if cold else 0.,'hotPump':pump,'coldPump':pump}
                for i in (1,2,3):x.update({f'loadT[{i}]':temp+273.15,f'wet[{i}]':1. if i<3 else 0.,
                    f'hotValves[{i}]':ha if i==1 else hb if i==2 else 0.,f'coldValves[{i}]':cold if i<3 else 0.})
                if a.warmup and t<300:
                    x=initial_inputs();x.update(hotSource=float(t<130),coldSource=float(t<210),waterPump=.8)
                if tick%scan_ticks==0:commands.write(json.dumps({'time_s':t,'inputs':x})+'\n')
                model.step(a.dt,x);state=model.read(outputs)
                if (tick+1)%round(1/a.dt)==0:
                    stream.write(json.dumps({'time_s':(tick+1)*a.dt,'outputs':state,'audit':audit(first,state)})+'\n')
                if tick%round(120/a.dt)==0:print(json.dumps({'sim_s':t,'wall_s':time.monotonic()-started}),flush=True)
            result.update(completed=True,final=state,audit=audit(first,state))
    except Exception as e:result.update(error=repr(e),last=state,time_s=model.time if model else None)
    result['wall_s']=time.monotonic()-started;(a.output/'result.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
    return 0 if result['completed'] else 1


if __name__=='__main__':raise SystemExit(main())
