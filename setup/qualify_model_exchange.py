"""Compile and run an analytic/event fixture against the actual ME master."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sim.processnet.model_exchange import ModelExchange


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(); out = args.output.resolve(); out.mkdir(parents=True, exist_ok=False)
    source = '''model MasterFixture
      input Real command(start=1);
      output Real state(start=0,fixed=true);
      output Real integral(start=0,fixed=true);
      output Real clockTime;
      discrete Real switches(start=0,fixed=true);
      discrete Real crossings(start=0,fixed=true);
    equation
      der(state)=(command-state)/0.5;
      der(integral)=state;
      clockTime=time;
      when sample(0.25,0.25) then switches=pre(switches)+1; end when;
      when state>0.5 then crossings=pre(crossings)+1; end when;
    end MasterFixture;'''
    (out/'fixture.mo').write_text(source)
    work = Path('/opt/cps-modelica/build')/out.name; work.mkdir(exist_ok=False)
    script = f'loadFile({json.dumps(str(out/"fixture.mo"))});\nbuildModelFMU(MasterFixture,version="2.0",fmuType="me",platforms={{"static"}});\ngetErrorString();'
    (out/'build.mos').write_text(script)
    result = subprocess.run(['omc', str(out/'build.mos')], cwd=work, capture_output=True, text=True)
    (out/'compiler.log').write_text(result.stdout+result.stderr)
    fmu = work/'MasterFixture.fmu'
    if not fmu.exists(): raise RuntimeError('Fixture did not compile')
    rows = []
    with ModelExchange(fmu, inputs={'command': 1.}, tolerance=1e-10, max_step=.05) as model:
        for replay in range(2):
            for tick in range(20): model.step(.1, {'command': 1. if tick < 10 else 0.})
            row = model.read(['state', 'integral', 'clockTime', 'switches', 'crossings'])
            row['events'] = model.events; rows.append(row)
            if replay == 0: model.reset()
    expected_state = (1-math.exp(-2))*math.exp(-2)
    expected_integral = 1-.5*(1-math.exp(-2))+.5*(1-math.exp(-2))**2
    checks = {'state': abs(rows[0]['state']-expected_state)<1e-7,
              'integral': abs(rows[0]['integral']-expected_integral)<1e-7,
              'time_events': rows[0]['switches']==8.,
              'state_event': rows[0]['crossings']==1.,
              'clock': abs(rows[0]['clockTime']-2.)<1e-12,
              'reset_replay': max(abs(rows[0][k]-rows[1][k]) for k in rows[0])<1e-10}
    report = {'passed': all(checks.values()), 'checks': checks, 'runs': rows,
              'fmu_sha256': hashlib.sha256(fmu.read_bytes()).hexdigest()}
    (out/'result.json').write_text(json.dumps(report, indent=2)); print(json.dumps(report, indent=2))
    return 0 if report['passed'] else 1


if __name__ == '__main__': raise SystemExit(main())
