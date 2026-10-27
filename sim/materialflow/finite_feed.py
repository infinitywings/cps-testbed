"""One FMI owner for finite accepted sources and pressure-coupled dosing.

This owner exposes observations and public commands. It cannot refill source
stocks or qualify upstream recipes, native contacts, cleaning or the whole plant.
"""
import hashlib
import math
from pathlib import Path

from sim.processnet.model_exchange import ModelExchange
from sim.processnet.fmi import CoSimulation
from sim.materialflow.wet_worker import FIELDS

SOURCE_FIELDS = (
    "storedMass", "storedTracer", "storedEnergy", "stockMass", "stockLevel",
    "hoseMass", "valvePosition", "outletFlow", "outletEnthalpy", "outletFraction",
    "outletMass", "outletTracer", "outletEnergy", "mechanicalExchange",
)
DOSING_FIELDS = FIELDS + ("receivingInletPressure", "receivingInletEnthalpy", "mappedInletTemperature")
INTERFACE_FIELDS = ("interfacePressureError", "interfaceFlowError", "interfaceEnthalpyError")


def commands(source, dosing):
    if not isinstance(source, dict) or not isinstance(dosing, dict) or set(source) != {"A", "B"} or set(dosing) != {"A", "B"}:
        raise ValueError("Explicit source and dosing commands for both lanes required")
    values = {**{f"source{k}": v for k, v in source.items()},
              **{f"command{k}": v for k, v in dosing.items()}}
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
           or not 0 <= v <= 1 for v in values.values()):
        raise ValueError("Finite valve commands in [0,1] required")
    return values


class FiniteFeedDosing:
    def __init__(self, path, expected_sha256, dt, backend="me", tolerance=1e-10):
        if backend not in ("me", "cs"):
            raise ValueError("Explicit FMI Model Exchange or Co-Simulation backend required")
        if isinstance(tolerance, bool) or not isinstance(tolerance, (int, float)) or not math.isfinite(tolerance) or tolerance <= 0:
            raise ValueError("Finite positive solver tolerance required")
        if hashlib.sha256(Path(path).read_bytes()).hexdigest() != expected_sha256:
            raise ValueError("Finite-feed FMU hash mismatch")
        if isinstance(dt, bool) or not isinstance(dt, (int, float)) or not math.isfinite(dt) or not 0 < dt <= .1:
            raise ValueError("Explicit finite communication interval at most .1 s required")
        self.dt = dt
        self.backend = backend
        self.names = [f"{lane}.{group}.{field}" for lane in ("A", "B")
                      for group, fields in (("source", SOURCE_FIELDS), ("dosing", DOSING_FIELDS))
                      for field in fields]
        self.names += [f"{lane}.{field}" for lane in ("A", "B") for field in INTERFACE_FIELDS]
        initial_commands = commands({"A": 0., "B": 0.}, {"A": 0., "B": 0.})
        self.model = (ModelExchange(path, inputs=initial_commands, tolerance=tolerance, max_step=min(.02, dt))
                      if backend == "me" else CoSimulation(path, inputs=initial_commands, tolerance=tolerance))
        try:
            self.initial = self.read()
        except BaseException:
            self.close()
            raise

    def read(self):
        values = self.model.read(self.names)
        return {"time": self.model.time, "dt": self.dt, "solver_events": getattr(self.model, "events", None),
                "fmi_backend": self.backend, "requested_solver_tolerance": self.model.tolerance,
                "observed_solver_tolerance": self.model.tolerance if self.backend == "me" else None,
                "solver_tolerance_source": "Python CVODE constructor" if self.backend == "me" else "Not exposed; verify the FMU native log",
                **{lane: {"source": {f: values[f"{lane}.source.{f}"] for f in SOURCE_FIELDS},
                          "dosing": {f: values[f"{lane}.dosing.{f}"] for f in DOSING_FIELDS},
                          **{f: values[f"{lane}.{f}"] for f in INTERFACE_FIELDS}}
                   for lane in ("A", "B")}}

    def step(self, source, dosing):
        self.model.step(self.dt, commands(source, dosing))
        return self.read()

    def close(self):
        self.model.close()
