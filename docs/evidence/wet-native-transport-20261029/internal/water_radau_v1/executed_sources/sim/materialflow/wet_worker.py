"""Single persistent FMI owner for conservative accepted-buffer dosing ports."""
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback
from sim.processnet.model_exchange import ModelExchange

FIELDS=('bufferMass','hoseMass','cupMass','storedMass','storedTracer','storedEnergy',
        'valvePosition','nozzleFlow','nozzleFraction','nozzleEnthalpy','nozzleDensity',
        'outletMass','outletTracer','outletEnergy','inletMass','inletTracer','inletEnergy','mechanicalExchange')


class WetDosing:
    def __init__(self,path,expected,dt=.1):
        if hashlib.sha256(Path(path).read_bytes()).hexdigest()!=expected:raise ValueError('Dosing FMU hash mismatch')
        self.dt=dt;self.names=[L+'.'+n for L in ('A','B') for n in FIELDS]
        self.inputs={'commandA':0.,'commandB':0.,'inflowA':0.,'inflowB':0.,
                     'temperatureA':303.15,'temperatureB':303.15,'fractionA':.6e-6,'fractionB':1.2e-6}
        self.model=ModelExchange(path,inputs=self.inputs,tolerance=1e-10,max_step=min(.02,dt))
        self.root_counts=[0]*self.model.description.numberOfEventIndicators
        original_step=self.model.solver.step
        def counted_step(t,stop):
            answer=original_step(t,stop)
            for j,value in enumerate(answer[1]):
                if value:self.root_counts[j]+=1
            return answer
        self.model.solver.step=counted_step
        self.initial=self.read()

    def read(self):
        values=self.model.read(self.names)
        return {'time':self.model.time,'dt':self.dt,'solver_events':self.model.events,'root_counts':self.root_counts.copy(),
                **{L:{n:values[L+'.'+n] for n in FIELDS} for L in ('A','B')}}

    def step(self,commands,incoming=None):
        if set(commands)!={'A','B'} or any(not 0<=v<=1 for v in commands.values()):raise ValueError('Explicit bounded two-lane valve commands required')
        self.inputs.update(commandA=commands['A'],commandB=commands['B'])
        self.inputs.update(inflowA=0.,inflowB=0.)
        # Incoming rates/temperature/fraction are explicit physical boundary ports.
        # The producer must debit the exact same packet; this worker never refills itself.
        if incoming:
            for L,row in incoming.items():
                if L not in ('A','B') or set(row)!={'kg_s','temperature_K','fraction'}:raise ValueError('Invalid upstream port')
                if not(0<=row['kg_s']<=.05 and 293<=row['temperature_K']<=313 and 0<=row['fraction']<=1e-4):raise ValueError('Upstream port outside candidate envelope')
                self.inputs.update({f'inflow{L}':row['kg_s'],f'temperature{L}':row['temperature_K'],f'fraction{L}':row['fraction']})
        self.model.step(self.dt,self.inputs);return self.read()

    def close(self):self.model.close()


def main():
    protocol=os.fdopen(os.dup(sys.stdout.fileno()),'w',buffering=1)
    os.dup2(sys.stderr.fileno(),sys.stdout.fileno());wet=None;last=0;cached=None
    try:
        for line in sys.stdin:
            request=json.loads(line);seq=request['sequence'];op=request['operation'];payload=request['payload']
            if cached and seq==last:
                if cached[0]!=request:raise ValueError('Altered request replay')
                response=cached[1]
            else:
                if seq!=last+1:raise ValueError('Out-of-order wet transaction')
                try:
                    result=None
                    if op=='initialize':
                        if wet:raise ValueError('Already initialized')
                        wet=WetDosing(payload['fmu'],payload['sha256'],payload['dt']);result=wet.initial
                    elif not wet:raise ValueError('Not initialized')
                    elif op=='step':wet.step(payload['commands'],payload.get('incoming'))
                    elif op!='close':raise ValueError('Unknown wet transaction')
                    response={'sequence':seq,'ok':True,'result':result,'snapshot':wet.read()}
                except Exception as exc:
                    traceback.print_exc();response={'sequence':seq,'ok':False,'error':repr(exc)}
                last=seq;cached=(copy.deepcopy(request),response)
            protocol.write(json.dumps(response,allow_nan=False)+'\n')
            if op=='close' or not response['ok']:break
    finally:
        if wet:wet.close()
        protocol.close()


if __name__=='__main__':main()
