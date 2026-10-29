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
    def __init__(self,path,expected,model_name,dt=.1,tolerance=1e-9,max_step=.02,max_internal_steps=20000):
        if hashlib.sha256(Path(path).read_bytes()).hexdigest()!=expected:raise ValueError('Source FMU hash differs')
        if dt!=.1 or tolerance!=1e-9 or max_step!=.02:raise ValueError('Initial source-control numerical contract is frozen')
        self.max_internal_steps=validate_step_budget(max_internal_steps);self.dt=dt
        self.model=ModelExchange(path,inputs={},parameters={},tolerance=tolerance,max_step=max_step)
        try:
            if self.model.description.modelName!=model_name:raise ValueError('Exported model differs')
            missing=set(FIELDS)-self.model.variables.keys()
            if missing:raise ValueError('Missing physical source outputs: '+repr(sorted(missing)))
            from fmpy.sundials import CVodeSetMaxNumSteps
            self.budget_setter_code=CVodeSetMaxNumSteps(self.model.solver.cvode_mem,self.max_internal_steps)
            if self.budget_setter_code!=0:raise RuntimeError('CVODE work budget was not applied')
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
            'maximum_cvode_steps_per_output':self.max_internal_steps,'budget_setter_return_code':self.budget_setter_code,
            'solver':'existing ModelExchange.CheckedSolver / fmpy.sundials.CVodeSolver',
            'state_trial_rejections':self.model.rejected_trial_count,'events':self.model.events,
            'scope':'FMI source diagnostic only; no whole-factory qualification'}

    def close(self):self.model.close()
