"""SciPy Radau IIA5 driver sharing the accepted-step FMI master.

No physical state is clipped or reset. Dense output is used only to localize
event-indicator sign changes before the FMU receives its completed-step call.
"""
from ctypes import c_double
from collections import deque
import math

import numpy as np
from scipy.integrate import Radau
from scipy.optimize import brentq

from .internal_steps import InternalReturn
from .state_domains import first_violation


class RadauInternalDriver:
    backend='scipy_radau'
    work_scope='Every Radau.step call, including root returns, across event restarts; not CVODE-equivalent computational cost'

    def __init__(self,owner):
        self.owner=owner;self.nx=owner.description.numberOfContinuousStates
        self.nz=owner.description.numberOfEventIndicators
        if self.nx<1:raise ValueError('Initial Radau scope requires continuous states')
        self.calls_total=self.accepted_total=self.resets=0
        self.rhs_evaluations=self.indicator_evaluations=0
        self.previous_njev=self.previous_nlu=0
        self.jacobian_policy=getattr(owner,'radau_jacobian','adaptive')
        self.jacobian_history=[];self._jacobian=None
        self.trials=deque(maxlen=2*self.nx+8);self.failed_trial=None;self.last_accepted=None
        self._solver=None;self.npabstol=np.empty(self.nx)
        self._create(owner.time)

    def _read_states(self):
        values=(c_double*self.nx)();self.owner.fmu.getContinuousStates(values,self.nx)
        return np.array(values)

    def _commit(self,time,values):
        if not math.isfinite(time) or not np.isfinite(values).all():raise ValueError('Nonfinite committed Radau coordinates')
        violation=first_violation(self.owner.evaluation_domains,values)
        if violation:raise ValueError('Inadmissible committed Radau state: '+repr(violation))
        self.owner.fmu.setTime(float(time))
        self.owner.fmu.setContinuousStates((c_double*self.nx)(*values),self.nx)

    def _rhs(self,time,values):
        self.rhs_evaluations+=1
        trial={'rhs_index':self.rhs_evaluations,'time_s':float(time),
            'states':[float(v) if math.isfinite(v) else str(v) for v in values],'status':'pending'}
        self.trials.append(trial)
        if not np.isfinite(values).all():
            self.owner.rejected_trial_count+=1;trial['status']='rejected_nonfinite'
            return np.full(self.nx,np.nan)
        violation=first_violation(self.owner.evaluation_domains,values)
        if violation:
            trial['status']='rejected_property_domain'
            self.owner.rejected_trial_count+=1
            if len(self.owner.first_rejected_trials)<16:
                self.owner.first_rejected_trials.append({'trial_time_s':float(time),**violation})
            # Radau's collocation iteration rejects nonfinite trial derivatives
            # and retries a smaller step. The illegal property call is not made.
            return np.full(self.nx,np.nan)
        self._commit(time,values);result=(c_double*self.nx)()
        try:self.owner.fmu.getDerivatives(result,self.nx)
        except BaseException as exc:
            trial['status']='fmi_error';trial['error']=repr(exc);self.failed_trial=trial
            raise
        result=np.array(result)
        if not np.isfinite(result).all():raise FloatingPointError('Nonfinite FMU derivative')
        trial['status']='ok'
        return result

    def _indicators(self,time,values):
        self.indicator_evaluations+=1;self._commit(time,values)
        result=(c_double*self.nz)();self.owner.fmu.getEventIndicators(result,self.nz)
        result=np.array(result)
        if not np.isfinite(result).all():raise FloatingPointError('Nonfinite FMU event indicator')
        return result

    def _create(self,time):
        if self._solver is not None:
            self.previous_njev+=self._solver.njev;self.previous_nlu+=self._solver.nlu
        if self._jacobian is not None:self.jacobian_history.append(self._jacobian.metadata())
        states=self._read_states();nominals=(c_double*self.nx)()
        self.last_accepted={'time_s':float(time),'states':states.tolist()}
        self.owner._nominal_callback()(nominals,self.nx)
        self.npabstol[:]=np.array(nominals)*self.owner.tolerance
        if not np.isfinite(self.npabstol).all() or np.any(self.npabstol<=0):
            raise ValueError('Finite positive Radau absolute tolerances required')
        self._jacobian=None
        if self.jacobian_policy=='bounded':
            from .bounded_jacobian import BoundedNumericalJacobian
            self._jacobian=BoundedNumericalJacobian(self._rhs,np.array(nominals),
                self.owner.declared_state_domains,getattr(self.owner,'jacobian_relative_step',2**-26))
        elif self.jacobian_policy=='reset':
            from .bounded_jacobian import ResetFactorJacobian
            geometry=set(self.owner.jacobian_geometry)
            domains=[d for d in self.owner.declared_state_domains
                if d.name in geometry or (0<d.minimum<d.maximum and math.isfinite(d.maximum))]
            self._jacobian=ResetFactorJacobian(self._rhs,self.npabstol,domains)
        # Persistent integrator; each call separately caps max_step at the next
        # communication/time-event boundary. No restart at ordinary outputs.
        self._solver=Radau(self._rhs,time,states,math.inf,rtol=self.owner.tolerance,
            atol=self.npabstol.copy(),max_step=self.owner.max_step,vectorized=False,jac=self._jacobian)
        self._g=self._indicators(time,states)
        self._commit(time,states)

    def one_step(self,stop):
        solver=self._solver;start=solver.t
        if not math.isfinite(stop) or stop<=start:raise ValueError('A future finite Radau stop is required')
        solver.max_step=min(self.owner.max_step,stop-start)
        self.calls_total+=1;message=solver.step()
        if solver.status=='failed':raise RuntimeError('Radau internal step failed: '+str(message))
        if solver.t<=start or solver.t>stop+1e-12:raise RuntimeError('Radau crossed its admitted step boundary')
        self.accepted_total+=1;end_g=self._indicators(solver.t,solver.y)
        changed=np.flatnonzero((self._g>0)!=(end_g>0));root=None
        if len(changed):
            dense=solver.dense_output()
            roots=[brentq(lambda t:self._indicators(t,dense(t))[i],start,solver.t,
                          xtol=1e-14,rtol=4*np.finfo(float).eps) for i in changed]
            root=min(roots)
            self._commit(root,dense(root))
            self.last_accepted={'time_s':float(root),'states':dense(root).tolist()}
            # The master performs event iteration and reset before another call.
            return InternalReturn(float(root),True,1,2)
        self._g=end_g;self._commit(solver.t,solver.y)
        self.last_accepted={'time_s':float(solver.t),'states':solver.y.tolist()}
        return InternalReturn(float(solver.t),False,1,0)

    def reset(self,time):
        self.resets+=1;self._create(time)

    def diagnostics(self):
        import scipy
        return {'solver':'SciPy Radau IIA5','scipy_version':scipy.__version__,
            'accepted_steps':self.accepted_total,'internal_calls':self.calls_total,
            'rhs_evaluations':self.rhs_evaluations,'indicator_evaluations':self.indicator_evaluations,
            'jacobian_evaluations':self.previous_njev+self._solver.njev,
            'lu_factorizations':self.previous_nlu+self._solver.nlu,
            'continuous_states':self.nx,'event_indicators':self.nz,
            'relative_tolerance':self.owner.tolerance,'absolute_tolerances':self.npabstol.tolist(),
            'state_trial_rejections':self.owner.rejected_trial_count,
            'jacobian_policy':self.jacobian_policy,
            'jacobian_probe_history':self.jacobian_history+([self._jacobian.metadata()] if self._jacobian else []),
            'scope':'Driver diagnostics only, not physical admission'}

    def trial_diagnostics(self):
        from .state_nominals import declared_state_nominals
        return {'state_order':declared_state_nominals(self.owner.path),
            'last_accepted':self.last_accepted,'failed_trial':self.failed_trial,
            'recent_rhs_trials':list(self.trials),'whole_testbed_qualified':False,
            'scope':'Numerical RHS evaluations, including unaccepted Jacobian trials; not physical trajectory'}
