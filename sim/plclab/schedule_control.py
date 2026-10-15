"""plc_mqtt.py program: models/conveyor_demo/control.py plus one attack sequence, for the PLC-Lab 3D tier.

Applies the tri-state overrides of sim/hybrid/schedules.py the way the simulated tiers do: S1 S2 B1 as seen
by the PLC (sensor side), M1 P1 K1 as sent to the plant (command side). Blocks of HOLD x DT (50 ms) are
indexed by wall time since start, so the timing matches the canonical episode of the other tiers.

    set CPS_CALIB_SCENARIO=belt_stop_M1=0        (a name from sim/calib/stacking/scenarios.py)
    .venv/Scripts/python.exe .claude/skills/plclab3d/scripts/plc_mqtt.py --cycle-ms 10 --seconds 40 --log \
        --symbols models/conveyor_demo/station0.symbols.csv --program sim/plclab/schedule_control.py

Prints `t0_epoch` (Unix time of t = 0) so that screen captures can be put on the episode clock.
"""
import importlib.util
import os
import sys
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "sim", "hybrid"))
sys.path.insert(0, os.path.join(ROOT, "sim", "calib", "stacking"))

import scenarios  # noqa: E402
import schedules as sch  # noqa: E402

_spec = importlib.util.spec_from_file_location("base_control", os.path.join(ROOT, "models", "conveyor_demo",
                                                                             "control.py"))
base = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(base)

SEQS, NAMES = scenarios.build()
NAME = os.environ.get("CPS_CALIB_SCENARIO", "nominal")
SEQ = SEQS[NAMES.index(NAME)]
BLOCK_S = sch.HOLD * sch.DT


def _tamper(value, a):
    return bool(value) if a == 0 else bool(a > 0)


def setup(st):
    base.setup(st)
    st.scenario = NAME
    st.t0_epoch = time.time()
    print(f"t0_epoch {st.t0_epoch:.3f} scenario {NAME}", flush=True)


def cycle(i, o, st, dt):
    a = SEQ[min(int(st.t / BLOCK_S), sch.BLOCKS - 1)]
    seen = types.SimpleNamespace(S1=_tamper(i.S1, a[0]), S2=_tamper(i.S2, a[1]), B1=_tamper(i.B1, a[2]))
    st._inputs = seen                      # edges (st.rising / st.falling) on what the PLC sees
    base.cycle(seen, o, st, dt)
    o.M1 = _tamper(o.M1, a[3])
    o.P1 = _tamper(o.P1, a[4])
    o.K1 = _tamper(o.K1, a[5])
