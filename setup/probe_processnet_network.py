"""Run actual externally commanded circuit FMU and independently reconstruct ledgers."""
import argparse,hashlib,json,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from sim.processnet.fmi import CoSimulation
from sim.processnet.model_exchange import ModelExchange


def initial_inputs():
    inputs={'waterInlet':0,'waterPump':.8,'waterFilterFactor':1,'hotSource':0,'hotPump':.8,'coldSource':0,'coldPump':.8}
    for i in (1,2,3):
        inputs.update({f'waterValves[{i}]':0,f'hotValves[{i}]':0,f'coldValves[{i}]':0,f'loadT[{i}]':303.15,f'wet[{i}]':1 if i<3 else 0})
    return inputs


def audit(initial,current):
    mass=lambda r:r['waterMass']+r['hotM']+r['coldM']
    energy=lambda r:r['waterE']+r['hotE']+r['coldE']
    out_m=sum(current[f'waterCumOutM[{i}]'] for i in (1,2,3))
    out_e=sum(current[f'waterCumOutE[{i}]']+current[f'hotCumHeat[{i}]']+current[f'coldCumHeat[{i}]'] for i in (1,2,3))
    source_e=current['waterCumInE']+sum(current[kind+suffix] for kind in ('hot','cold') for suffix in ('SourceHeat','AmbientHeat','PumpWork','Mechanical'))+current['waterPumpWork']+current['waterMechanical']
    return {'mass_residual_kg':mass(current)-mass(initial)-current['waterCumInM']+out_m,
            'energy_residual_j':energy(current)-energy(initial)-source_e+out_e,
            'mass_scale_kg':mass(initial)+current['waterCumInM'],'energy_scale_j':abs(energy(initial))+abs(source_e)+abs(out_e)}


def main():
    p=argparse.ArgumentParser();p.add_argument('--fmu',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--seconds',type=float,default=160);p.add_argument('--dt',type=float,default=.1);p.add_argument('--priming-opening',type=float,default=0);p.add_argument('--debug',action='store_true');p.add_argument('--me',action='store_true');a=p.parse_args()
    out=a.output.resolve();out.mkdir(parents=True,exist_ok=False);started=time.monotonic();trace=[]
    initial=initial_inputs();parameters={}
    if a.priming_opening:
        for kind in ('hot','cold'):
            for i in (1,2,3):
                parameters[f'{kind}.valveDrive[{i}].initialPosition']=a.priming_opening
                initial[f'{kind}Valves[{i}]']=a.priming_opening
    summary={'passed':False,'seconds':a.seconds,'communication_dt_s':a.dt,'initial_parameters':parameters,'fmu_sha256':hashlib.sha256(a.fmu.read_bytes()).hexdigest()}
    model=None;state=None
    try:
        cls=ModelExchange if a.me else CoSimulation
        with cls(a.fmu,inputs=initial,parameters=parameters,debug=a.debug) as model, (out/'trace.jsonl').open('w',buffering=1) as stream:
            outputs=[n for n,v in model.variables.items() if v.causality=='output' and v.type=='Real']
            first=model.read(outputs);state=first
            for tick in range(round(a.seconds/a.dt)):
                t=tick*a.dt
                inputs={'waterInlet':1 if state['waterLevel']<.6 else 0,
                        'waterValves[1]':1 if t>=10 else 0,'waterValves[2]':1 if t>=80 else 0,
                        'hotValves[1]':1 if t>=10 else 0,'hotValves[2]':1 if t>=80 else 0,'hotValves[3]':0,
                        'coldValves[1]':0,'coldValves[2]':0,'coldValves[3]':0}
                summary['attempt_s']=model.time
                model.step(a.dt,inputs);state=model.read(outputs)
                if abs(state['clockTime']-model.time)>1e-8:raise RuntimeError('FMU clock mismatch')
                if tick%max(1,round(1/a.dt))==0:
                    row={'time_s':model.time,'outputs':state,'inputs':inputs,'audit':audit(first,state)};trace.append(row);stream.write(json.dumps(row)+'\n')
                if tick%max(1,round(10/a.dt))==0:print(json.dumps({'sim_s':model.time,'wall_s':time.monotonic()-started}),flush=True)
            summary.update(passed=True,final=state,audit=audit(first,state))
    except Exception as e:summary.update(error=repr(e),last_good=state)
    summary['wall_s']=time.monotonic()-started
    (out/'result.json').write_text(json.dumps(summary,indent=2))
    print(json.dumps({k:v for k,v in summary.items() if k!='final'},indent=2))
    return 0 if summary['passed'] else 1


if __name__=='__main__':sys.exit(main())
