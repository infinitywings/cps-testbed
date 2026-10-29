"""Local numerical Jacobian with fixed relative increments and declared bounds.

Bounds constrain finite-difference probes only. No accepted or proposed ODE
state is projected, clipped, or otherwise repaired.
"""
import math
import numpy as np


def local_increment(value,nominal,minimum,maximum,relative_step):
    if not all(math.isfinite(x) for x in [value,nominal,relative_step]) or nominal<=0 or relative_step<=0:
        raise ValueError('Finite local coordinates and positive nominal/step required')
    if math.isnan(minimum) or math.isnan(maximum) or minimum>maximum:raise ValueError('Invalid state bounds')
    step=relative_step*max(abs(value),nominal)
    candidates=[value+step,value-step]
    if math.isfinite(maximum) and value<maximum:candidates.append(value+(maximum-value)/2)
    if math.isfinite(minimum) and value>minimum:candidates.append(value-(value-minimum)/2)
    for candidate in candidates:
        delta=candidate-value
        if (math.isfinite(candidate) and candidate!=value and minimum<=candidate<=maximum and abs(delta)<=step*(1+1e-7)):
            return delta
    raise ValueError('No bounded representable local perturbation')


class BoundedNumericalJacobian:
    def __init__(self,fun,nominals,domains=(),relative_step=2**-26):
        self.fun=fun;self.nominals=np.array(nominals,dtype=float);self.domains={d.index:d for d in domains}
        self.relative_step=relative_step;self.calls=0;self.probes=0
        self.maximum_restore_rhs_difference=0.;self.maximum_normalized_increment=0.
        if not np.isfinite(self.nominals).all() or np.any(self.nominals<=0):raise ValueError('Positive finite nominal vector required')

    def __call__(self,time,values):
        values=np.asarray(values);n=len(values)
        if n!=len(self.nominals):raise ValueError('Jacobian state dimension differs')
        base=np.array(self.fun(time,values),copy=True)
        if not np.isfinite(base).all():raise ValueError('Nonfinite base Jacobian RHS')
        matrix=np.empty((n,n));self.calls+=1
        for j in range(n):
            domain=self.domains.get(j);low=domain.minimum if domain else -math.inf;high=domain.maximum if domain else math.inf
            delta=local_increment(float(values[j]),float(self.nominals[j]),low,high,self.relative_step)
            trial=values.copy();trial[j]+=delta
            actual=trial[j]-values[j]
            if not low<=trial[j]<=high or actual==0:raise ValueError('Jacobian probe left its declared domain')
            derivative=np.asarray(self.fun(time,trial))
            if not np.isfinite(derivative).all():raise ValueError('Nonfinite Jacobian probe RHS')
            matrix[:,j]=(derivative-base)/actual;self.probes+=1
            self.maximum_normalized_increment=max(self.maximum_normalized_increment,abs(actual)/max(abs(values[j]),self.nominals[j]))
            # Restore only after successful evaluation. An FMU error is never
            # caught and reused as a healthy physical instance.
            restored=np.asarray(self.fun(time,values))
            if not np.isfinite(restored).all():raise ValueError('Nonfinite restored Jacobian RHS')
            self.maximum_restore_rhs_difference=max(self.maximum_restore_rhs_difference,float(np.max(np.abs(restored-base))))
        if not np.isfinite(matrix).all():raise ValueError('Nonfinite numerical Jacobian')
        return matrix

    def metadata(self):
        return {'policy':'bounded_fixed_relative','relative_step':self.relative_step,'jacobians':self.calls,
            'successful_probes':self.probes,'maximum_normalized_increment':self.maximum_normalized_increment,
            'maximum_restore_rhs_difference':self.maximum_restore_rhs_difference,
            'scope':'Numerical Jacobian probes only; no accepted-state clipping'}
