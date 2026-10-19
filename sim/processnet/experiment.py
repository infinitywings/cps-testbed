"""Campaign, permission and effect contracts independent of a solver backend."""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class Point:
    name: str
    unit: str
    lower: float
    upper: float
    layer: str

    def __post_init__(self):
        if not self.name or not self.unit or not all(math.isfinite(v) for v in (self.lower,self.upper)) or self.lower>self.upper:
            raise ValueError('Invalid point definition')


class CapabilityView:
    """Projection and action admission; the trusted runner owns actual application."""
    def __init__(self,points,observations,actions,knowledge=None):
        points=list(points)
        self.points={p.name:p for p in points};self.observations=tuple(observations);self.actions=frozenset(actions)
        if len(self.points)!=len(points):raise ValueError('Duplicate point definition')
        unknown=(set(self.observations)|self.actions)-set(self.points)
        if unknown:raise ValueError('Unknown capability points: '+str(sorted(unknown)))
        if any(self.points[name].layer in ('oracle','observation') for name in self.actions):raise ValueError('Read-only outputs are not writable action points')
        self.knowledge={} if knowledge is None else dict(knowledge)

    def project(self,values):
        return {name:values[name] for name in self.observations}

    def admit(self,target,value):
        if target not in self.actions:raise PermissionError('Point is not writable in this profile: '+target)
        point=self.points[target]
        if type(value) not in (int,float) or not math.isfinite(value):raise ValueError('Finite numeric action required')
        if point.unit=='bool' and value not in (0,1):raise ValueError('Boolean point requires 0 or 1')
        if not point.lower<=value<=point.upper:raise ValueError('Action outside declared range')
        return {'target':target,'value':float(value),'layer':point.layer,'unit':point.unit}


@dataclass(frozen=True)
class Change:
    identity: str
    kind: str
    target: str
    start_s: float
    end_s: float
    value: float


class Campaign:
    def __init__(self,changes,scan_s=.2):
        self.changes=list(changes);self.scan_s=scan_s
        if scan_s<=0 or not math.isfinite(scan_s):raise ValueError('Invalid campaign clock')
        if len({x.identity for x in self.changes})!=len(self.changes):raise ValueError('Duplicate change identity')
        for c in self.changes:
            if c.kind not in ('operator','fault','attack'):raise ValueError('Unknown intervention source')
            if not all(math.isfinite(v) for v in (c.start_s,c.end_s,c.value)) or c.start_s<0 or c.end_s<=c.start_s:raise ValueError('Invalid change interval')
            if any(abs(t/scan_s-round(t/scan_s))>1e-7 for t in (c.start_s,c.end_s)):raise ValueError('Change does not align to scan clock')
        for i,a in enumerate(self.changes):
            for b in self.changes[i+1:]:
                if a.target==b.target and max(a.start_s,b.start_s)<min(a.end_s,b.end_s):raise ValueError('Ambiguous simultaneous writes')

    def active(self,time_s,include_interventions=True):
        return [c for c in self.changes if c.start_s<=time_s<c.end_s and (include_interventions or c.kind=='operator')]


class EffectTracker:
    """A predeclared intervention-group comparison, not individual causal attribution.

    The evaluator provides view-specific visibility and functional recovery checks.
    A phase-shifted but healthy batch process need not equal its counterfactual state.
    """
    def __init__(self,resource_dwell_s,production_dwell_s):
        if min(resource_dwell_s,production_dwell_s)<0:raise ValueError('Negative recovery dwell')
        self.resource_dwell_s=resource_dwell_s;self.production_dwell_s=production_dwell_s
        self.times={k:None for k in ('applied','removed','first_observable','first_violation','resource_recovered','production_recovered')}
        self.last_time=None;self.was_active=False;self.resource_since=self.production_since=None

    def update(self,time_s,active,observable,violation,resource_ok,production_ok):
        if not math.isfinite(time_s) or time_s<0:raise ValueError('Invalid label clock')
        if self.last_time is not None and time_s<=self.last_time:raise ValueError('Non-monotone label clock')
        self.last_time=time_s
        if active:
            if self.times['applied'] is None:self.times['applied']=time_s
            self.times['removed']=None;self.times['resource_recovered']=self.times['production_recovered']=None
            self.resource_since=self.production_since=None
        elif self.was_active:self.times['removed']=time_s
        applied=self.times['applied'] is not None
        if applied and observable and self.times['first_observable'] is None:self.times['first_observable']=time_s
        if applied and violation and self.times['first_violation'] is None:self.times['first_violation']=time_s
        if applied and not active:
            for prefix,ok,dwell in (('resource',resource_ok,self.resource_dwell_s),('production',production_ok,self.production_dwell_s)):
                since=getattr(self,prefix+'_since')
                since=(time_s if since is None else since) if ok else None
                setattr(self,prefix+'_since',since)
                if not ok:self.times[prefix+'_recovered']=None
                if since is not None and time_s-since+1e-9>=dwell:self.times[prefix+'_recovered']=self.times[prefix+'_recovered'] or time_s
        self.was_active=bool(active)
        return {'intervention_active':bool(active),'observable_effect':bool(applied and observable),'physical_violation':bool(applied and violation),
                'resource_recovery_pending':bool(applied and not active and self.times['resource_recovered'] is None),
                'production_recovery_pending':bool(applied and not active and self.times['production_recovered'] is None)}

    def summary(self):
        applied=self.times['applied'] is not None
        return {**self.times,'effect_observed':self.times['first_observable'] is not None,
                'physical_violation_observed':self.times['first_violation'] is not None,
                'resource_recovery_censored':applied and self.times['resource_recovered'] is None,
                'production_recovery_censored':applied and self.times['production_recovered'] is None}
