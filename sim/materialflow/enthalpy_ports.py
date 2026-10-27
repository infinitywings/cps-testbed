"""Typed physical inlet to a separately compiled conservative dosing owner.

Water/passive-T are physical species. B-feed share and quality/origin labels
cannot be substituted for passive-T mass. No source stock or acceptance is
invented here: the caller still owns the finite debited physical boundary.
"""
from dataclasses import dataclass
import hashlib
import math
from pathlib import Path
from sim.processnet.model_exchange import ModelExchange
from sim.materialflow.wet_worker import FIELDS


@dataclass(frozen=True)
class LiquidInlet:
    kg_s: float
    enthalpy_J_kg: float
    passive_fraction: float

    def __post_init__(self):
        for value in (self.kg_s,self.enthalpy_J_kg,self.passive_fraction):
            if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):raise ValueError('Finite physical inlet quantities required')
        if not 0<=self.kg_s<=.05:raise ValueError('Rate outside declared dosing envelope')
        if not 80000<=self.enthalpy_J_kg<=175000:raise ValueError('Specific enthalpy outside candidate liquid envelope')
        if not 0<=self.passive_fraction<=1e-4:raise ValueError('Physical passive-T fraction required, not B-feed share')


class EnthalpyDosing:
    def __init__(self,path,expected,dt=.1):
        if hashlib.sha256(Path(path).read_bytes()).hexdigest()!=expected:raise ValueError('Enthalpy dosing FMU hash mismatch')
        if not math.isfinite(dt) or not 0<dt<=.1:raise ValueError('Declared finite coupling step required')
        self.dt=dt;self.fields=FIELDS+('mappedInletTemperature','receivingInletPressure','receivingInletEnthalpy')
        self.names=[L+'.'+name for L in ('A','B') for name in self.fields]
        self.inputs={'commandA':0.,'commandB':0.,'inflowA':0.,'inflowB':0.,
                     'enthalpyA':125580.,'enthalpyB':125580.,'fractionA':.6e-6,'fractionB':1.2e-6}
        self.model=ModelExchange(path,inputs=self.inputs,tolerance=1e-10,max_step=min(.02,dt))
        try:self.initial=self.read()
        except BaseException:self.close();raise

    def read(self):
        values=self.model.read(self.names)
        return {'time':self.model.time,'dt':self.dt,'solver_events':self.model.events,
                **{L:{name:values[L+'.'+name] for name in self.fields} for L in ('A','B')}}

    def step(self,commands,incoming=None):
        if set(commands)!={'A','B'} or any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or not 0<=v<=1 for v in commands.values()):raise ValueError('Explicit finite two-lane valve commands required')
        incoming={} if incoming is None else incoming
        if not isinstance(incoming,dict) or set(incoming)-{'A','B'} or any(not isinstance(v,LiquidInlet) for v in incoming.values()):raise ValueError('Typed physical inlet packets required')
        self.inputs.update(commandA=commands['A'],commandB=commands['B'],inflowA=0.,inflowB=0.)
        for L,row in incoming.items():
            self.inputs.update({f'inflow{L}':row.kg_s,f'enthalpy{L}':row.enthalpy_J_kg,f'fraction{L}':row.passive_fraction})
        self.model.step(self.dt,self.inputs);return self.read()

    def close(self):self.model.close()
