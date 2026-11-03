"""Persistent owner of the native production-and-filling plant for the Isaac discrete chain (plan F2).

The same OpenModelica FillingLineInput that F1 qualifies headless is served here to the Isaac packaging driver through
the JSON-lines transaction protocol of the legacy dosing worker. Upstream, the recipe soft-PLC runs the production
programme; the plant then advances alone (no packages exist yet) until the receiver holds the declared join inventory.
From the join on, every Isaac control scan sets the two dosing-head commands, the recipe PLC scans as usual, any
change becomes one native transaction and the plant advances exactly one 0.1 s tick. Reported time is native time
minus the join time, so the Isaac clock and the plant clock are one clock with a recorded offset.

Lane snapshots keep the dosing worker's field names: outlet* are the head's integrated transfer (mass, tracer,
enthalpy), stored* is the whole plant on lane A (zero on lane B; the plant is one stock), inlet* are zero (closed
plant), mechanicalExchange is the declared energy exchange since the join.
"""
import asyncio
import copy
import csv
import json
import os
from pathlib import Path
import sys
import traceback

from sim.materialflow.line_channels import thermal_line_spec
from sim.materialflow.recipe_plc import RecipePLC
from sim.processnet.native_io import NativeIOOwner

LANES={'A':'a','B':'b'}
# sim.materialflow.wet_worker.FIELDS, repeated so this worker does not import the FMI stack.
FIELDS=('bufferMass','hoseMass','cupMass','storedMass','storedTracer','storedEnergy',
        'valvePosition','nozzleFlow','nozzleFraction','nozzleEnthalpy','nozzleDensity',
        'outletMass','outletTracer','outletEnergy','inletMass','inletTracer','inletEnergy','mechanicalExchange')


class NativeLine:
    async def open(self,cfg):
        self.cfg=cfg;self.dt=.1;self.out=Path(cfg['output']);self.out.mkdir(parents=True,exist_ok=False)
        self.spec,self.hw=thermal_line_spec(1,cip=True,filling=True,steady_local=cfg.get('steady_local',False))
        self.public=list(dict.fromkeys(self.hw['public_controller_channels']+['hot.reservoirTemperature','cold.reservoirTemperature']))  # setup/run_native_recipe.public_channels
        self.owner=NativeIOOwner(Path(cfg['build']),self.out/'owner',self.spec,input_bridge=Path(cfg['input_bridge']),request_timeout=cfg.get('step_wall_timeout_s',120))
        self.plc=RecipePLC([(cfg['program'],cfg['start_s'])]);self.payload={k:0. for k in self.spec['payload']};self.tick=0
        await self.owner.open()
        self.stream=(self.out/'line_res.csv').open('x',newline='',buffering=1)
        self.writer=csv.DictWriter(self.stream,fieldnames=self.spec['read_channels']);self.writer.writeheader()
        self.row={k:self.owner.snapshot[k] for k in self.spec['read_channels']};self.writer.writerow(self.row)
        while not self.joinable():
            if self.tick*self.dt>=cfg['maximum_join_s']:raise RuntimeError('Receiver never reached the join inventory')
            await self.advance()
        self.join_tick=self.tick;self.base=self.totals(self.row)
        (self.out/'join.json').write_text(json.dumps({'join_native_time_s':self.row['time'],'join_tick':self.tick,
            'receiver_kg':self.row['line[1].receiver.mass'],'phase':self.plc.lines[0].phase,'rule':cfg['join_receiver_kg']})+'\n')
        return self.read()

    def joinable(self):
        # Same batch-complete rule as F1 v2: join once the batch is released and the buffer discharge has closed.
        return (self.plc.lines[0].phase=='done' and not self.plc.discharge[1]['open']
            and self.row['line[1].measuredReceiverMass']>=self.cfg['join_receiver_kg'])

    async def advance(self,fill=None):
        # Scan at the time of the observed row and apply from it, as setup/run_native_recipe does (F1-qualified timing).
        seen={k:self.row[k] for k in self.public}
        cmd=self.plc.scan(self.tick*self.dt,seen,self.payload) if self.tick else None;cmd=dict(self.payload if cmd is None else cmd)
        if fill is not None:cmd.update({f'line1_fill_{v}':float(fill[L]) for L,v in LANES.items()})
        if cmd!=self.payload:self.payload=cmd;await self.owner.stage(f'native-line-{self.tick}',dict(cmd))
        self.tick+=1;row=await self.owner.advance_to(self.tick*self.dt)
        self.row={k:row[k] for k in self.spec['read_channels']};self.writer.writerow(self.row)

    def totals(self,r):
        hw=self.hw;m=sum(r[x+'.mass'] for x in hw['nodes']);tr=sum(r[x+'.tracerMass'] for x in hw['nodes'])
        e=sum(r[x+'.energy'] for x in hw['nodes'])+sum(r[c+'.storedEnergy'] for c in ['hot','cold'])
        w=sum(r[x+'.work'] for x in hw['pumps'])+sum(r[x+'.mechanicalExchange'] for x in hw['nodes'] if x not in hw['pumps'])
        w+=sum(r[c+'.'+f] for c in ['hot','cold'] for f in ['sourceHeat','pumpWork','ambientHeat','mechanicalExchange'])
        return {'mass':m,'tracer':tr,'energy':e,'exchange':w}

    def read(self):
        r=self.row;tot=self.totals(r);lanes={}
        for L,v in LANES.items():
            h=f'line[1].fill{L}.';plant=L=='A'
            lanes[L]={'bufferMass':r['line[1].receiver.mass'],'hoseMass':r[h+'mass'],'cupMass':0.,
                'storedMass':tot['mass'] if plant else 0.,'storedTracer':tot['tracer'] if plant else 0.,'storedEnergy':tot['energy'] if plant else 0.,
                'valvePosition':r[h+'drive.position'],'nozzleFlow':r[h+'massFlow'],
                'nozzleFraction':r['line[1].receiver.tracerMass']/r['line[1].receiver.mass'],'nozzleEnthalpy':0.,'nozzleDensity':r['line[1].productDensity'],
                'outletMass':r[h+'transferredMass'],'outletTracer':r[h+'transferredTracer'],'outletEnergy':r[h+'transferredEnthalpy'],
                'inletMass':0.,'inletTracer':0.,'inletEnergy':0.,'mechanicalExchange':tot['exchange']-self.base['exchange'] if plant else 0.}
            if set(lanes[L])!=set(FIELDS):raise ValueError('Lane snapshot does not match the dosing contract')
        return {'time':round((self.tick-self.join_tick)*self.dt,10),'native_time_s':r['time'],'dt':self.dt,'solver_events':0,'root_counts':[],**lanes}

    async def step(self,commands):
        if set(commands)!={'A','B'} or any(not 0<=v<=1 for v in commands.values()):raise ValueError('Explicit bounded two-lane valve commands required')
        await self.advance(commands);return self.read()

    async def close(self):
        if getattr(self,'stream',None):self.stream.close()
        result={'transactions':self.owner.transactions,'native_requests':self.owner.native_requests,
            'controller_log':[e for L in self.plc.lines for e in L.log],'final_phase':self.plc.lines[0].phase,
            'join_tick':getattr(self,'join_tick',None),'last_tick':self.tick,'whole_testbed_qualified':False}
        await self.owner.close(graceful=True);result['native_process_exit_code']=self.owner.process.returncode
        (self.out/'result.json').write_text(json.dumps(result,indent=2,allow_nan=False,default=str)+'\n')


def main():
    protocol=os.fdopen(os.dup(sys.stdout.fileno()),'w',buffering=1)
    os.dup2(sys.stderr.fileno(),sys.stdout.fileno());loop=asyncio.new_event_loop();line=None;last=0;cached=None
    try:
        for text in sys.stdin:
            request=json.loads(text);seq=request['sequence'];op=request['operation'];payload=request['payload']
            if cached and seq==last:
                if cached[0]!=request:raise ValueError('Altered request replay')
                response=cached[1]
            else:
                if seq!=last+1:raise ValueError('Out-of-order native-line transaction')
                try:
                    result=None
                    if op=='initialize':
                        if line:raise ValueError('Already initialized')
                        line=NativeLine();result=loop.run_until_complete(line.open(payload))
                    elif not line:raise ValueError('Not initialized')
                    elif op=='step':loop.run_until_complete(line.step(payload['commands']))
                    elif op=='close':loop.run_until_complete(line.close())
                    else:raise ValueError('Unknown native-line transaction')
                    response={'sequence':seq,'ok':True,'result':result,'snapshot':line.read()}
                except Exception as exc:
                    traceback.print_exc();response={'sequence':seq,'ok':False,'error':repr(exc)}
                last=seq;cached=(copy.deepcopy(request),response)
            protocol.write(json.dumps(response,allow_nan=False)+'\n')
            if op=='close' or not response['ok']:break
    finally:
        if line and op!='close':
            try:loop.run_until_complete(line.close())
            except Exception:traceback.print_exc()


if __name__=='__main__':main()
