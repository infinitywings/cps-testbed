"""One FMI owner for finite accepted sources and pressure-coupled dosing.

This owner exposes observations and public commands. It cannot refill source
stocks or qualify upstream recipes, native contacts, cleaning or the whole plant.
"""
import hashlib
import math
from pathlib import Path

from sim.processnet.model_exchange import ModelExchange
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
    def __init__(self, path, expected_sha256, dt):
        if hashlib.sha256(Path(path).read_bytes()).hexdigest() != expected_sha256:
            raise ValueError("Finite-feed FMU hash mismatch")
        if isinstance(dt, bool) or not isinstance(dt, (int, float)) or not math.isfinite(dt) or not 0 < dt <= .1:
            raise ValueError("Explicit finite communication interval at most .1 s required")
        self.dt = dt
        self.names = [f"{lane}.{group}.{field}" for lane in ("A", "B")
                      for group, fields in (("source", SOURCE_FIELDS), ("dosing", DOSING_FIELDS))
                      for field in fields]
        self.names += [f"{lane}.{field}" for lane in ("A", "B") for field in INTERFACE_FIELDS]
        self.model = ModelExchange(path, inputs=commands({"A": 0., "B": 0.}, {"A": 0., "B": 0.}),
                                   tolerance=1e-10, max_step=min(.02, dt))
        try:
            self.initial = self.read()
        except BaseException:
            self.close()
            raise

    def read(self):
        values = self.model.read(self.names)
        return {"time": self.model.time, "dt": self.dt, "solver_events": self.model.events,
                **{lane: {"source": {f: values[f"{lane}.source.{f}"] for f in SOURCE_FIELDS},
                          "dosing": {f: values[f"{lane}.dosing.{f}"] for f in DOSING_FIELDS},
                          **{f: values[f"{lane}.{f}"] for f in INTERFACE_FIELDS}}
                   for lane in ("A", "B")}}

    def step(self, source, dosing):
        self.model.step(self.dt, commands(source, dosing))
        return self.read()

    def close(self):
        self.model.close()
