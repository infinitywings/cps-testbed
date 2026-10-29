"""Freeze installed master/SDK/callback evidence without running a physical model."""
import argparse
import hashlib
import inspect
import json
from pathlib import Path
import zipfile

ROOT=Path(__file__).resolve().parents[1]


def main():
    import fmpy
    import fmpy.sundials
    p=argparse.ArgumentParser();p.add_argument('fmu',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    expected='5639ff5a2244bde2a8ed17a16cfe81f247fea55807fb2f5ee007158d2b078dc9'
    if hashlib.sha256(a.fmu.read_bytes()).hexdigest()!=expected:raise ValueError('Exact source FMU required')
    out=a.output.resolve()
    if not out.is_relative_to(ROOT/'outputs') or out.exists():raise ValueError('Fresh scoped inspection output required')
    out.mkdir(parents=True,exist_ok=False);members=[]
    def save(name,data):
        (out/name).write_bytes(data);members.append({'path':name,'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data)})
    save('fmpy_sundials.py',inspect.getsource(fmpy.sundials).encode())
    save('project_model_exchange.py',(ROOT/'sim/processnet/model_exchange.py').read_bytes())
    save('executed_reader.py',Path(__file__).read_bytes())
    with zipfile.ZipFile(a.fmu) as archive:
        lines=archive.read('sources/fmi-export/fmu2_model_interface.c').decode().splitlines()
        start=next(i for i,line in enumerate(lines) if line.startswith('fmi2Status internal_CompletedIntegratorStep('))
        end=next(i for i in range(start+1,len(lines)) if lines[i]=='}')
        save('internal_CompletedIntegratorStep.c.txt',('\n'.join(lines[start:end+1])+'\n').encode())
    description=fmpy.read_model_description(str(a.fmu),validate=True)
    record={'fmu_sha256':expected,'fmpy_version':fmpy.__version__,
        'observed_needsCompletedIntegratorStep':description.modelExchange.needsCompletedIntegratorStep,
        'continuous_states':description.numberOfContinuousStates,'members':members,
        'scope':'Static installed implementation and capability evidence; no physical run or proven failure causation',
        'whole_testbed_qualified':False}
    (out/'readback.json').write_text(json.dumps(record,indent=2)+'\n')
    print(json.dumps({k:v for k,v in record.items() if k!='members'}))


if __name__=='__main__':main()
