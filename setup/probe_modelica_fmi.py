"""Analytical accuracy, input stepping, reset and optional state replay on actual FMUs."""
import argparse,json,math,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from sim.processnet.fmi import CoSimulation


def probe(path):
    with CoSimulation(path,inputs={'command':1.0},tolerance=1e-10) as model:
        for _ in range(10):model.step(.1)
        first=model.read(['state','integral']);expected=1-math.exp(-2)
        report={'state_error':abs(first['state']-expected),'integral_error':abs(first['integral']-(1-.5*expected)),
                'capabilities':{k:getattr(model.description.coSimulation,k,None) for k in ('canHandleVariableCommunicationStepSize','canGetAndSetFMUstate','canSerializeFMUstate')}}
        for _ in range(10):model.step(.1,{'command':0.0})
        second=model.read(['state','integral']);report['step_input_error']=abs(second['state']-expected*math.exp(-2))
        model.reset({'command':1.0})
        for _ in range(10):model.step(.1)
        report['reset_max_error']=max(abs(model.read(['state','integral'])[k]-first[k]) for k in first)
        if report['capabilities']['canGetAndSetFMUstate']:
            state=model.fmu.getFMUstate();saved_time=model.time
            for _ in range(5):model.step(.1,{'command':0.25})
            future=model.read(['state','integral'])
            model.fmu.setFMUstate(state);model.time=saved_time
            for _ in range(5):model.step(.1,{'command':0.25})
            report['state_replay_error']=max(abs(model.read(['state','integral'])[k]-future[k]) for k in future)
            model.fmu.freeFMUstate(state)
        report['accuracy_passed']=max(report['state_error'],report['integral_error'],report['step_input_error'])<1e-6
        report['reset_passed']=report['reset_max_error']<1e-10
        return report


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
    result={}
    for name,path in [('default','/opt/cps-modelica/build/smoke/FmiProbe.fmu'),('cvode','/opt/cps-modelica/build/smoke_initial/FmiProbeCvode.fmu')]:
        try:result[name]=probe(path)
        except Exception as e:result[name]={'error':repr(e)}
    (a.output/'result.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
    return 0 if result['cvode'].get('accuracy_passed') and result['cvode'].get('reset_passed') else 1


if __name__=='__main__':sys.exit(main())
