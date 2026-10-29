"""Small explicit FMI 2 co-simulation wrapper; clock and restart semantics stay visible."""
from pathlib import Path
import json
import math
import tempfile


class CoSimulation:
    def __init__(self,path,inputs=None,parameters=None,tolerance=1e-8,debug=False,runtime_flags=None):
        from fmpy import read_model_description,extract
        from fmpy.fmi2 import FMU2Slave
        self.path=Path(path).resolve();self.description=read_model_description(str(self.path),validate=True)
        cs=self.description.coSimulation
        if self.description.fmiVersion!='2.0' or cs is None:raise ValueError('FMI 2.0 CoSimulation required')
        self.variables={v.name:v for v in self.description.modelVariables}
        self.directory=tempfile.TemporaryDirectory(prefix='cps-fmu-')
        extract(str(self.path),unzipdir=self.directory.name)
        flag_file=Path(self.directory.name)/'resources'/(cs.modelIdentifier+'_flags.json')
        self.runtime_flags=json.loads(flag_file.read_text()) if flag_file.exists() else {}
        if runtime_flags:
            if set(runtime_flags)-{'nls','lv'}:raise ValueError('Unsupported runtime override')
            self.runtime_flags.update(runtime_flags);flag_file.write_text(json.dumps(self.runtime_flags))
        self.fmu=FMU2Slave(guid=self.description.guid,unzipDirectory=self.directory.name,modelIdentifier=cs.modelIdentifier,instanceName='cps_process')
        self._initialized=False;self._failed=False
        self.input_values={}
        self.initial_inputs=dict(inputs or {});self.initial_parameters=dict(parameters or {})
        self.fmu.instantiate(loggingOn=debug);self.time=0.0;self.tolerance=tolerance
        categories=[c.name for c in self.description.logCategories]
        selected=categories if debug else [n for n in categories if n in ('logStatusWarning','logStatusError','logStatusFatal')]
        if selected:self.fmu.setDebugLogging(loggingOn=True,categories=selected)
        try:self._initialize(inputs or {},parameters or {})
        except Exception:
            self._failed=True;self.close();raise

    def _initialize(self,inputs,parameters):
        self.fmu.setupExperiment(startTime=0.0,tolerance=self.tolerance)
        self.set(parameters,causalities={'parameter'})
        self.set(inputs)
        self.fmu.enterInitializationMode()
        self.set(inputs)
        self.fmu.exitInitializationMode();self.time=0.0;self._initialized=True

    def set(self,values,causalities=None):
        allowed={'input'} if causalities is None else causalities
        references=[];numbers=[];changes={}
        for name,value in values.items():
            variable=self.variables[name]
            if variable.causality not in allowed or variable.type!='Real':raise ValueError('Not an admitted Real input/parameter: '+name)
            if not math.isfinite(value):raise ValueError('Non-finite FMU input')
            if variable.causality=='input' and self._initialized and self.input_values.get(name)==float(value):continue
            references.append(variable.valueReference);numbers.append(float(value))
            if variable.causality=='input':changes[name]=float(value)
        if references:
            try:self.fmu.setReal(references,numbers)
            except Exception:self._failed=True;raise
            self.input_values.update(changes)

    def read(self,names):
        if any(self.variables[n].type!='Real' for n in names):raise ValueError('Only Real variables supported by this typed port')
        try:values=self.fmu.getReal([self.variables[n].valueReference for n in names])
        except Exception:self._failed=True;raise
        if not all(math.isfinite(v) for v in values):raise FloatingPointError('Non-finite FMU output')
        return dict(zip(names,values))

    def step(self,dt,inputs=None):
        if not math.isfinite(dt) or dt<=0:raise ValueError('Invalid communication interval')
        if inputs:self.set(inputs)
        try:self.fmu.doStep(currentCommunicationPoint=self.time,communicationStepSize=dt)
        except Exception:self._failed=True;raise
        self.time+=dt

    def reset(self,inputs=None,parameters=None):
        self._initialized=False;self.fmu.reset();self._failed=False
        self._initialize({**self.initial_inputs,**(inputs or {})},{**self.initial_parameters,**(parameters or {})})

    def close(self):
        if self.fmu is not None:
            try:
                if self._initialized and not self._failed:self.fmu.terminate()
            finally:
                self.fmu.freeInstance();self.fmu=None;self.directory.cleanup()

    def __enter__(self):return self
    def __exit__(self,*_):self.close()
