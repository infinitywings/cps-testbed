"""Freeze exact FMI implementation evidence from the hash-bound source artifact."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile


def main():
    p=argparse.ArgumentParser();p.add_argument('fmu',type=Path);p.add_argument('--sha256',required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    digest=hashlib.sha256(a.fmu.read_bytes()).hexdigest()
    if digest!=a.sha256:raise ValueError('Frozen FMU differs')
    a.output.mkdir(parents=True,exist_ok=False);members=[]
    def save(name,data):
        (a.output/name).write_bytes(data);members.append({'path':name,'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data)})
    with zipfile.ZipFile(a.fmu) as archive:
        source=archive.read('sources/fmi-export/fmu2_model_interface.c').decode().splitlines()
        for name in ['internalGetNominalsOfContinuousStates','fmi2SetupExperiment','internalEventUpdate']:
            start=next(i for i,line in enumerate(source) if line.startswith('fmi2Status '+name+'('))
            end=next(i for i in range(start+1,len(source)) if source[i]=='}')
            save(name+'.c.txt',('\n'.join(source[start:end+1])+'\n').encode())
        events=archive.read('sources/ProcessNet_05evt.c').decode().splitlines()
        start=next(i for i,line in enumerate(events) if line.startswith('int ProcessNet_function_ZeroCrossings('))
        end=next(i for i in range(start+1,len(events)) if events[i]=='}')
        save('event_indicators.c.txt',('\n'.join(events[start:end+1])+'\n').encode())
        save('modelDescription.xml',archive.read('modelDescription.xml'))
        save('ProcessNet_init_fmu.c',archive.read('sources/ProcessNet_init_fmu.c'))
    save('executed_reader.py',Path(__file__).read_bytes())
    result={'fmu_sha256':digest,'members':members,'whole_testbed_qualified':False,
        'scope':'Static artifact implementation evidence; not an integration qualification or unique root-cause proof'}
    (a.output/'readback.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({'members':len(members),'sha256':digest}))


if __name__=='__main__':main()
