"""FMI master with one notification per accepted CVODE return.

CV_ONE_STEP avoids hiding accepted steps inside CV_NORMAL. Stop times prevent
committing an FMU step beyond the next communication/input boundary. The work
limit counts every native one-step call across event restarts, not each call's
independent CVODE limit.
"""
from ctypes import POINTER, byref, c_int, c_long, c_void_p
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class InternalReturn:
    time: float
    state_event: bool
    accepted_steps: int
    flag: int


class CVodeInternalDriver:
    backend='cvode_one_step'
    work_scope='Every CV_ONE_STEP call, including root returns, across event restarts'
    def __init__(self, solver):
        from fmpy.sundials import realtype
        from fmpy.sundials.libraries import sundials_cvode
        self.solver=solver;self.realtype=realtype
        self.calls_total=0;self.accepted_total=0;self.resets=0
        self._set_stop=sundials_cvode.CVodeSetStopTime
        self._set_stop.argtypes=[c_void_p,realtype];self._set_stop.restype=c_int
        self._clear_stop=sundials_cvode.CVodeClearStopTime
        self._clear_stop.argtypes=[c_void_p];self._clear_stop.restype=c_int
        self._get_steps=sundials_cvode.CVodeGetNumSteps
        self._get_steps.argtypes=[c_void_p,POINTER(c_long)];self._get_steps.restype=c_int

    @staticmethod
    def _ok(code,name):
        if code!=0:raise RuntimeError(f'{name} failed: {code}')

    def _steps(self):
        value=c_long();self._ok(self._get_steps(self.solver.cvode_mem,byref(value)),'CVodeGetNumSteps')
        return value.value

    def one_step(self, stop):
        from fmpy.sundials import CVode,CVodeGetRootInfo
        s=self.solver
        self._ok(self._set_stop(s.cvode_mem,stop),'CVodeSetStopTime')
        if not s.discrete:s.get_x(s.px,s.nx)
        before=self._steps();returned=self.realtype(0.)
        self.calls_total+=1
        flag=CVode(s.cvode_mem,stop,s.x,byref(returned),2)  # CV_ONE_STEP
        delta=self._steps()-before
        if delta<0:raise RuntimeError('CVODE step counter reset outside the event protocol')
        self.accepted_total+=delta
        if flag not in (0,1,2):
            raise RuntimeError(f'CVODE internal step failed: flag={flag}, detail={s.error_info!r}')
        # CVODE has already localized a state event before CV_ROOT_RETURN.
        if flag==2:
            roots=(c_int*s.nz)()
            self._ok(CVodeGetRootInfo(s.cvode_mem,roots),'CVodeGetRootInfo')
        s.set_time(returned.value)
        if not s.discrete:s.set_x(s.px,s.nx)
        return InternalReturn(returned.value,flag==2,delta,flag)

    def reset(self,time):
        from fmpy.sundials import CVodeReInit,CVodeSVtolerances
        s=self.solver
        if not s.discrete:
            s.get_x(s.px,s.nx);s.get_nominals(s.pabstol,s.nx)
            s.npabstol[:]*=s.reltol
        self._ok(CVodeReInit(s.cvode_mem,time,s.x),'CVodeReInit')
        self._ok(CVodeSVtolerances(s.cvode_mem,s.reltol,s.abstol),'CVodeSVtolerances')
        self._ok(self._clear_stop(s.cvode_mem),'CVodeClearStopTime')
        self.resets+=1


class InternalStepMaster:
    def __init__(self,owner,driver,limit):
        if type(limit) is not int or not 1<=limit<=1000000:
            raise ValueError('Finite integer internal-call limit required')
        self.owner=owner;self.driver=driver;self.limit=limit
        self.notifications_total=0;self.last_request=None
        self.progress_hook=None

    def advance(self,dt):
        owner=self.owner;target=owner.time+dt
        spent=events=notifications=accepted=0
        self.last_request={'start_s':owner.time,'target_s':target,'completed':False}
        try:
            while True:
                if events>=10000:raise RuntimeError('Excessive events in internal-step interval')
                if owner.next_event_time<owner.time-1e-12:raise RuntimeError('FMU scheduled an event in the past')
                stop=min(target,owner.next_event_time)
                returned=None;step_event=False
                if stop>owner.time:
                    if spent>=self.limit:raise RuntimeError('Total internal-call budget exhausted in communication interval')
                    spent+=1;previous=owner.time
                    returned=self.driver.one_step(stop)
                    if (not math.isfinite(returned.time) or returned.time<previous or
                            returned.time>stop+1e-12):
                        raise RuntimeError('Internal solver crossed an admitted clock boundary')
                    if returned.time==previous and not returned.state_event:
                        raise RuntimeError('Internal solver returned without advancing or localizing an event')
                    owner.time=returned.time;accepted+=returned.accepted_steps
                    # Driver set actual time/states before this callback. No
                    # notification is sent for a failed or rejected native call.
                    if owner.description.modelExchange.needsCompletedIntegratorStep:
                        step_event,terminate=owner.fmu.completedIntegratorStep()
                        self.notifications_total+=1;notifications+=1
                        if terminate:raise RuntimeError('FMU requested termination at an accepted internal step')
                time_event=math.isfinite(owner.next_event_time) and abs(owner.time-owner.next_event_time)<=1e-12
                if (returned is not None and returned.state_event) or step_event or time_event:
                    owner.fmu.enterEventMode();owner._iterate();self.driver.reset(owner.time)
                    owner.events+=1;events+=1
                if self.progress_hook and spent and spent%1000==0:
                    self.progress_hook({'time_s':owner.time,'calls_in_request':spent,'notifications_in_request':notifications,
                        'solver_calls_total':self.driver.calls_total,'accepted_steps_total':self.driver.accepted_total,
                        'notifications_total':self.notifications_total,'scope':'Accepted internal progress only; not a complete public output'})
                if owner.time>=target:
                    self.last_request['completed']=True;return
                if returned is None and not time_event:
                    raise RuntimeError('No progress toward the communication boundary')
        finally:
            self.last_request.update(end_s=owner.time,native_calls=spent,accepted_steps=accepted,
                notifications=notifications,events=events,work_limit=self.limit)

    def metadata(self):
        return {'mode':'accepted_internal_steps','native_calls_total':self.driver.calls_total,
            'native_accepted_steps_total':self.driver.accepted_total,
            'completed_notifications_total':self.notifications_total,'solver_resets':self.driver.resets,
            'work_limit_per_communication_request':self.limit,
            'backend':getattr(self.driver,'backend','test_driver'),
            'work_scope':getattr(self.driver,'work_scope','Every internal solver call across event restarts'),
            'last_request':self.last_request}
