"""Interactive FMI 2 Model Exchange master using FMPy's SUNDIALS CVODE.

Inputs are zero-order held between communication boundaries. Every changed
input is a declared input event, followed by discrete iteration and solver
restart. State/time events follow FMPy's reference simulateME event protocol.
"""
from pathlib import Path
import math
import tempfile

from .fmi import CoSimulation
from .state_domains import evaluation_domains, first_violation


class ModelExchange(CoSimulation):
    def __init__(self, path, inputs=None, parameters=None, tolerance=1e-8,
                 debug=False, max_step=.1, nominal_source='runtime',
                 integration_mode='legacy',internal_step_limit=10000,
                 radau_jacobian='adaptive',jacobian_relative_step=2**-26,jacobian_geometry=None):
        if integration_mode not in ('legacy','internal','radau'):
            raise ValueError('Explicit legacy, internal CVODE or Radau integration mode required')
        if type(internal_step_limit) is not int or not 1<=internal_step_limit<=1000000:
            raise ValueError('Finite integer internal work limit required')
        self.integration_mode=integration_mode;self.internal_step_limit=internal_step_limit
        if radau_jacobian not in ('adaptive','bounded','reset'):raise ValueError('Explicit Radau Jacobian policy required')
        if integration_mode!='radau' and radau_jacobian!='adaptive':raise ValueError('Radau Jacobian policy requires Radau integration')
        if not math.isfinite(jacobian_relative_step) or jacobian_relative_step<=0:raise ValueError('Positive finite Jacobian step required')
        self.radau_jacobian=radau_jacobian;self.jacobian_relative_step=jacobian_relative_step
        self.jacobian_geometry=dict(jacobian_geometry or {});self.jacobian_geometry_limits=[]
        self.internal_driver=None;self.internal_master=None
        from fmpy import read_model_description, extract
        from fmpy.fmi2 import FMU2Model
        self.path = Path(path).resolve()
        self.description = read_model_description(str(self.path), validate=True)
        me = self.description.modelExchange
        if self.description.fmiVersion != '2.0' or me is None:
            raise ValueError('FMI 2.0 ModelExchange required')
        if not math.isfinite(tolerance) or tolerance <= 0 or max_step <= 0:
            raise ValueError('Positive solver tolerance and maximum step required')
        self.variables = {v.name: v for v in self.description.modelVariables}
        self.evaluation_domains = evaluation_domains(self.path)
        if integration_mode=='radau' and radau_jacobian in ('bounded','reset'):
            from .state_domains import state_domains
            self.declared_state_domains=state_domains(self.path)
        self.directory = tempfile.TemporaryDirectory(prefix='cps-fmu-me-')
        extract(str(self.path), unzipdir=self.directory.name)
        self.fmu = FMU2Model(guid=self.description.guid,
            unzipDirectory=self.directory.name, modelIdentifier=me.modelIdentifier,
            instanceName='cps_process_me')
        self._initialized = False
        self._failed = False
        self.solver = None
        self.input_values = {}
        self.initial_inputs = dict(inputs or {})
        self.initial_parameters = dict(parameters or {})
        self.tolerance = tolerance
        self.max_step = max_step
        if nominal_source not in ('runtime','xml'):raise ValueError('Explicit runtime or static XML nominal policy required')
        self.nominal_source = nominal_source
        self.time = 0.
        self.events = 0
        self.fmu.instantiate(loggingOn=debug)
        categories = [c.name for c in self.description.logCategories]
        selected = categories if debug else [n for n in categories if n in
            ('logStatusWarning', 'logStatusError', 'logStatusFatal')]
        if selected:
            self.fmu.setDebugLogging(loggingOn=True, categories=selected)
        try:
            self._initialize(self.initial_inputs, self.initial_parameters)
        except Exception:
            self._failed = True
            self.close()
            raise

    def _iterate(self):
        for _ in range(100):
            needed, terminate, _, _, defined, time = self.fmu.newDiscreteStates()
            if terminate:
                raise RuntimeError('FMU requested termination during event iteration')
            self.next_event_time = time if defined else math.inf
            if not needed:
                self.fmu.enterContinuousTimeMode()
                return
        raise RuntimeError('FMI event iteration did not converge')

    def _initialize(self, inputs, parameters):
        self.rejected_trial_count = 0
        self.first_rejected_trials = []
        self.time = 0.
        self.fmu.setupExperiment(startTime=0., tolerance=self.tolerance)
        super().set(parameters, causalities={'parameter'})
        super().set(inputs)
        self.fmu.enterInitializationMode()
        super().set(inputs)
        self.fmu.exitInitializationMode()
        self._iterate()
        self._initialized = True
        if self.integration_mode=='radau':
            if self.radau_jacobian in ('bounded','reset'):self._jacobian_geometry_domains()
            from .radau_driver import RadauInternalDriver
            from .internal_steps import InternalStepMaster
            self.internal_driver=RadauInternalDriver(self)
            self.solver=self.internal_driver
            self.internal_master=InternalStepMaster(self,self.internal_driver,self.internal_step_limit)
            return

        from fmpy.sundials import CVodeSolver, NV_DATA_S

        class HeldInput:
            def apply(self, _): pass

        owner = self

        class CheckedSolver(CVodeSolver):
            def f(self, *args):
                try:
                    violation = first_violation(owner.evaluation_domains, NV_DATA_S(args[1]))
                    if violation:
                        owner.rejected_trial_count += 1
                        if len(owner.first_rejected_trials) < 16:
                            owner.first_rejected_trials.append({'trial_time_s': float(args[0]), **violation})
                        # CVODE retries an illegal trial with a smaller internal
                        # step. The FMU has not been called or moved into error
                        # state, and no trial value is changed or clipped.
                        return 1
                    return super().f(*args)
                except BaseException as e:
                    self.callback_error = e
                    return -1

            def g(self, *args):
                try: return super().g(*args)
                except BaseException as e:
                    self.callback_error = e
                    return -1

        self.solver = CheckedSolver(
            nx=self.description.numberOfContinuousStates,
            nz=self.description.numberOfEventIndicators,
            get_x=self.fmu.getContinuousStates, set_x=self.fmu.setContinuousStates,
            get_dx=self.fmu.getDerivatives, get_z=self.fmu.getEventIndicators,
            get_nominals=self._nominal_callback(),
            set_time=self.fmu.setTime, input=HeldInput(), startTime=0.,
            maxStep=self.max_step, relativeTolerance=self.tolerance,
            maxNumSteps=10000)
        if self.integration_mode=='internal':
            from .internal_steps import CVodeInternalDriver,InternalStepMaster
            self.internal_driver=CVodeInternalDriver(self.solver)
            self.internal_master=InternalStepMaster(self,self.internal_driver,self.internal_step_limit)

    def _restart_solver(self):
        if self.integration_mode in ('internal','radau'):self.internal_driver.reset(self.time)
        else:self.solver.reset(self.time)

    def _jacobian_geometry_domains(self):
        from .state_domains import StateDomain
        from .state_nominals import declared_state_nominals
        states={s['name']:s for s in declared_state_nominals(self.path)}
        domains={d.index:d for d in self.declared_state_domains}
        for name,parameter in self.jacobian_geometry.items():
            state=states[name];variable=self.variables[parameter]
            if (state['unit']!='m' or variable.type!='Real' or getattr(variable,'unit',None)!='m' or
                    variable.causality not in ('parameter','calculatedParameter')):
                raise ValueError('Explicit fixed level/height geometry metadata required')
            height=self.fmu.getReal([variable.valueReference])[0]
            old=domains.get(state['index']);lower=max(0.,old.minimum) if old else 0.
            upper=min(height,old.maximum) if old else height
            if not math.isfinite(upper) or upper<=lower:raise ValueError('Invalid declared vessel height')
            domains[state['index']]=StateDomain(state['index'],name,lower,upper)
            self.jacobian_geometry_limits.append({'state':name,'height_parameter':parameter,'height_m':height,
                'probe_minimum_m':lower,'probe_maximum_m':upper})
        self.declared_state_domains=tuple(domains[i] for i in sorted(domains))

    def _nominal_callback(self):
        if self.nominal_source=='runtime':return self.fmu.getNominalsOfContinuousStates
        from .state_nominals import declared_state_nominals
        self.declared_nominals=declared_state_nominals(self.path)
        if len(self.declared_nominals)!=self.description.numberOfContinuousStates:
            raise ValueError('Declared state scales do not match the FMI state dimension')
        # Explicit opt-in for this fixed-state source experiment. This is a
        # numerical allocation policy, not an FMU-state or installed-runtime edit.
        def fill(values,size):
            if size!=len(self.declared_nominals):raise ValueError('State-scale callback dimension differs')
            for i,state in enumerate(self.declared_nominals):values[i]=state['nominal']
        return fill

    def set(self, values, causalities=None):
        changed = any(self.input_values.get(n) != v for n, v in values.items())
        if self._initialized and causalities is not None:
            raise ValueError('Parameters can only change during initialization')
        # Validate the complete batch before entering event mode.
        for name, value in values.items():
            variable = self.variables[name]
            if variable.type != 'Real' or variable.causality not in (causalities or {'input'}):
                raise ValueError('Not an admitted Real input/parameter: ' + name)
            if not math.isfinite(value): raise ValueError('Non-finite input')
        if not changed: return
        if self._initialized: self.fmu.enterEventMode()
        super().set(values, causalities)
        if self._initialized:
            self._iterate()
            self._restart_solver()
            self.events += 1

    def step(self, dt, inputs=None):
        if not math.isfinite(dt) or dt <= 0: raise ValueError('Invalid interval')
        try:
            if inputs: self.set(inputs)
            if self.integration_mode in ('internal','radau'):return self.internal_master.advance(dt)
            target = self.time + dt
            if abs(target-self.next_event_time) <= 1e-12:
                target = self.next_event_time
            for _ in range(10000):
                stop = min(target, self.next_event_time)
                if stop < self.time - 1e-10:
                    raise RuntimeError('FMU scheduled an event in the past')
                if stop > self.time + 1e-12:
                    state_event, _, self.time = self.solver.step(self.time, stop)
                    if abs(self.time-stop) <= 1e-12:
                        self.time = stop
                    self.fmu.setTime(self.time)
                else:
                    state_event = False
                step_event = False
                if self.description.modelExchange.needsCompletedIntegratorStep:
                    step_event, terminate = self.fmu.completedIntegratorStep()
                    if terminate: raise RuntimeError('FMU requested termination')
                time_event = abs(self.time - self.next_event_time) <= 1e-10
                if state_event or step_event or time_event:
                    self.fmu.enterEventMode()
                    self._iterate()
                    self.solver.reset(self.time)
                    self.events += 1
                if self.time >= target - 1e-12: return
            raise RuntimeError('Excessive events in communication interval')
        except Exception:
            self._failed = True
            raise

    def reset(self, inputs=None, parameters=None):
        self.internal_master=None;self.internal_driver=None
        self.solver = None
        self._initialized = False
        self.fmu.reset()
        self._failed = False
        self.input_values.clear()
        self.events = 0
        self._initialize({**self.initial_inputs, **(inputs or {})},
                         {**self.initial_parameters, **(parameters or {})})

    def close(self):
        self.internal_master=None;self.internal_driver=None
        self.solver = None
        super().close()
