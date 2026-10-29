"""Persistent FMI source-scenario owner; no stock refill, state reset or control repair."""
import hashlib
from pathlib import Path

from sim.processnet.model_exchange import ModelExchange
from sim.materialflow.finite_feed_step_budget import validate_step_budget

NODES=tuple('source.'+n for n in ['raw','pump','header','bypass','suction'])+('feed[1]','feed[2]','receiver[1]','receiver[2]')
FIELDS=tuple(n+'.'+f for n in NODES for f in ['mass','tracerMass','energy'])
FIELDS+=tuple(n+'.mechanicalExchange' for n in NODES if n!='source.pump')
FIELDS+=('source.pump.work','source.pressure','source.pump.pressure','source.pump.actualRPM','source.pumpCommand','source.bypass.massFlow')
FIELDS+=tuple(f'feed[{i}].{f}' for i in [1,2] for f in ['command','massFlow','transferredMass','transferredTracer','transferredEnthalpy'])


class WetSourceOwner:
    def __init__(self,path,expected,model_name,dt=.1,tolerance=1e-9,max_step=.02,max_internal_steps=20000,max_order=5,stability_detection=False,nominal_source='runtime',integration_mode='legacy',radau_jacobian='adaptive',jacobian_relative_step=2**-26):
        if hashlib.sha256(Path(path).read_bytes()).hexdigest()!=expected:raise ValueError('Source FMU hash differs')
        if dt!=.1 or tolerance!=1e-9 or max_step!=.02:raise ValueError('Initial source-control numerical contract is frozen')
        self.max_internal_steps=validate_step_budget(max_internal_steps);self.dt=dt
        is_radau=integration_mode=='radau'
        if is_radau and (max_order is not None or stability_detection):raise ValueError('BDF controls do not apply to Radau')
        if not is_radau and (type(max_order) is not int or max_order not in (2,5)):raise ValueError('Only baseline5 or preregistered BDF2 control admitted')
        self.max_order=max_order
        if type(stability_detection) is not bool or (stability_detection and max_order!=5):
            raise ValueError('Stability detection is a separate baseline-order control')
        self.stability_detection=stability_detection
        geometry={n+'.stock.level':n+'.stock.height' for n in ['source.raw','receiver[1]','receiver[2]']} if is_radau and radau_jacobian in ('bounded','reset') else None
        self.model=ModelExchange(path,inputs={},parameters={},tolerance=tolerance,max_step=max_step,nominal_source=nominal_source,
            integration_mode=integration_mode,internal_step_limit=self.max_internal_steps,
            radau_jacobian=radau_jacobian,jacobian_relative_step=jacobian_relative_step,jacobian_geometry=geometry)
        try:
            if self.model.description.modelName!=model_name:raise ValueError('Exported model differs')
            missing=set(FIELDS)-self.model.variables.keys()
            if missing:raise ValueError('Missing physical source outputs: '+repr(sorted(missing)))
            if is_radau:
                self.budget_setter_code=self.order_setter_code=self.stability_setter_code=None
                return
            from fmpy.sundials import CVodeSetMaxNumSteps
            self.budget_setter_code=CVodeSetMaxNumSteps(self.model.solver.cvode_mem,self.max_internal_steps)
            if self.budget_setter_code!=0:raise RuntimeError('CVODE work budget was not applied')
            from ctypes import c_int,c_void_p
            from fmpy.sundials.libraries import sundials_cvode
            setter=sundials_cvode.CVodeSetMaxOrd;setter.argtypes=[c_void_p,c_int];setter.restype=c_int
            self.order_setter_code=setter(self.model.solver.cvode_mem,max_order)
            if self.order_setter_code!=0:raise RuntimeError('CVODE maximum order was not applied')
            setter=sundials_cvode.CVodeSetStabLimDet;setter.argtypes=[c_void_p,c_int];setter.restype=c_int
            self.stability_setter_code=setter(self.model.solver.cvode_mem,int(stability_detection))
            if self.stability_setter_code!=0:raise RuntimeError('CVODE stability detector was not applied')
        except BaseException:
            self.close();raise

    def read(self):return {'time':self.model.time,**self.model.read(FIELDS)}

    def step(self):
        self.model.step(self.dt)
        return self.read()

    def metadata(self):
        import fmpy
        return {'fmi_version':self.model.description.fmiVersion,'model':self.model.description.modelName,
            'continuous_states':self.model.description.numberOfContinuousStates,
            'event_indicators':self.model.description.numberOfEventIndicators,'fmpy_version':fmpy.__version__,
            'observed_relative_tolerance':self.model.tolerance,'maximum_internal_step_s':self.model.max_step,
            'maximum_cvode_steps_per_output':None if self.model.integration_mode=='radau' else self.max_internal_steps,
            'maximum_internal_calls_per_output':self.max_internal_steps,'budget_setter_return_code':self.budget_setter_code,
            'maximum_bdf_order':self.max_order,'order_setter_return_code':self.order_setter_code,
            'stability_limit_detection':self.stability_detection,'stability_setter_return_code':self.stability_setter_code,
            'nominal_source':self.model.nominal_source,
            'integration_mode':self.model.integration_mode,
            'jacobian_geometry_limits':self.model.jacobian_geometry_limits,
            'internal_protocol':self.model.internal_master.metadata() if self.model.internal_master else None,
            'observed_absolute_tolerance_vector':self.model.solver.npabstol.tolist(),
            'solver':'SciPy Radau IIA5' if self.model.integration_mode=='radau' else 'existing ModelExchange.CheckedSolver / fmpy.sundials.CVodeSolver',
            'state_trial_rejections':self.model.rejected_trial_count,'events':self.model.events,
            'scope':'FMI source diagnostic only; no whole-factory qualification'}

    def close(self):self.model.close()
