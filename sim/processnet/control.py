"""Scan controllers and independent latched protection, with inspectable signals."""
from dataclasses import dataclass
import math


def finite(*values):
    if not all(math.isfinite(x) for x in values):raise ValueError('Non-finite control input')


@dataclass(frozen=True)
class PIConfig:
    kp: float
    ki: float
    minimum: float=0.0
    maximum: float=1.0
    rate_per_s: float=1.0
    bias: float=0.0

    def __post_init__(self):
        finite(self.kp,self.ki,self.minimum,self.maximum,self.rate_per_s,self.bias)
        if self.ki<0 or self.maximum<=self.minimum or self.rate_per_s<=0:raise ValueError('Invalid PI configuration')


class PI:
    def __init__(self,config,initial=0.0):
        self.config=config;self.integral=0.0;self.output=initial;self.mode='manual'
        if not config.minimum<=initial<=config.maximum:raise ValueError('Initial output outside bounds')

    def scan(self,setpoint,measured,dt,mode='auto',manual=0.0):
        c=self.config;finite(setpoint,measured,dt,manual)
        if dt<=0 or mode not in ('auto','manual','hold'):raise ValueError('Invalid scan')
        error=setpoint-measured
        if mode=='manual':
            requested=manual;self.integral=self.output-c.bias-c.kp*error
        elif mode=='hold':
            requested=self.output;self.integral=self.output-c.bias-c.kp*error
        else:
            if self.mode!='auto':self.integral=self.output-c.bias-c.kp*error
            trial=self.integral+c.ki*error*dt
            candidate=c.bias+c.kp*error+trial
            # Conditional integration prevents pushing farther into saturation.
            if not(candidate>c.maximum and error*c.ki>0 or candidate<c.minimum and error*c.ki<0):self.integral=trial
            requested=c.bias+c.kp*error+self.integral
        clipped=max(c.minimum,min(c.maximum,requested))
        applied=max(self.output-c.rate_per_s*dt,min(self.output+c.rate_per_s*dt,clipped))
        record={'sp':setpoint,'pv':measured,'error':error,'integral':self.integral,'mode':mode,
                'unlimited_output':requested,'bounded_output':clipped,'rate_limited_output':applied,
                'saturated':clipped!=requested,'rate_limited':applied!=clipped}
        self.output=applied;self.mode=mode
        return applied,record


@dataclass(frozen=True)
class ProtectionRule:
    signal: str
    low: float | None=None
    high: float | None=None
    delay_s: float=0.0

    def __post_init__(self):
        if self.low is None and self.high is None:raise ValueError('Missing protection limit')
        finite(self.delay_s,*[x for x in (self.low,self.high) if x is not None])
        if self.delay_s<0 or self.low is not None and self.high is not None and self.low>=self.high:raise ValueError('Invalid protection rule')


class LatchedProtection:
    """Uses its own declared sensor mapping, not the process controller's PV map."""
    def __init__(self,rules,safe_outputs,reset_clear_s=1.0):
        if reset_clear_s<0:raise ValueError('Negative reset dwell')
        self.rules=list(rules);self.safe_outputs=dict(safe_outputs);self.reset_clear_s=reset_clear_s
        self.active_for={r.signal:0.0 for r in self.rules};self.latched=False;self.causes=[];self.clear_for=0.0

    def scan(self,safety_measurements,command,dt,reset=False):
        finite(dt)
        if dt<=0:raise ValueError('Invalid protection clock')
        unsafe=[]
        for r in self.rules:
            value=safety_measurements[r.signal]
            bad=not math.isfinite(value) or r.low is not None and value<r.low or r.high is not None and value>r.high
            self.active_for[r.signal]=self.active_for[r.signal]+dt if bad else 0.0
            if bad:unsafe.append(r.signal)
            if bad and self.active_for[r.signal]+1e-12>=r.delay_s:
                self.latched=True
                if r.signal not in self.causes:self.causes.append(r.signal)
        self.clear_for=0.0 if unsafe else self.clear_for+dt
        accepted=bool(self.latched and reset and not unsafe and self.clear_for+1e-12>=self.reset_clear_s)
        if accepted:self.latched=False;self.causes=[]
        result=dict(command)
        if self.latched:result.update(self.safe_outputs)
        return result,{'latched':self.latched,'active_causes':unsafe,'latched_causes':list(self.causes),
                       'reset_requested':bool(reset),'reset_accepted':accepted,'clear_for_s':self.clear_for}
