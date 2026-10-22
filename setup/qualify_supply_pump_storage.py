"""Prescribed-input supply-pump stop/restart and conservation regression.

Runs in the isolated Modelica environment. It never trains/searches, changes a
threat model, or overwrites previous attempts. Output includes every 1 s sample
and terminal failures. Factory qualification is a separate subsequent gate.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sim.processnet.model_exchange import ModelExchange
from sim.processnet.plant import initial_inputs


def write(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False), encoding="utf-8")


def commands(t, refill, closed):
    pump = .7
    if 30 <= t < 630 or 810 <= t < 830 or 850 <= t < 870:
        pump = 0.
    elif 750 <= t < 810:
        pump = 1e-5
    valve = 0. if closed and 30 <= t < 630 else .4
    return {"waterInlet": float(refill), "waterPump": pump,
            "waterValves[1]": valve, "waterValves[2]": valve}


def balances(first, state):
    dm = state["waterMass"]-first["waterMass"]
    de = state["waterE"]-first["waterE"]
    incoming_m = state["waterCumInM"]-first["waterCumInM"]
    incoming_e = state["waterCumInE"]-first["waterCumInE"]
    outgoing_m = sum(state[f"waterCumOutM[{i}]"]-first[f"waterCumOutM[{i}]"] for i in range(1, 5))
    outgoing_e = sum(state[f"waterCumOutE[{i}]"]-first[f"waterCumOutE[{i}]"] for i in range(1, 5))
    work = sum(state[k]-first[k] for k in ("waterPumpWork", "waterMechanical"))
    mr = dm-incoming_m+outgoing_m
    er = de-incoming_e+outgoing_e-work
    return {"mass_residual_kg": mr, "energy_residual_j": er,
            "mass_relative": abs(mr)/max(1., first["waterMass"]+abs(incoming_m)),
            "energy_relative": abs(er)/max(1., abs(first["waterE"])+abs(incoming_e)+abs(outgoing_e)+abs(work)),
            "storage_mass_identity_kg": state["waterMass"]-state["supplyTankM"]-state["supplyPumpM"],
            "storage_energy_identity_j": state["waterE"]-state["supplyTankU"]-state["supplyPumpU"]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fmu", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--volume", type=float, default=.0005)
    p.add_argument("--dt", type=float, choices=[.1, .05], default=.1)
    p.add_argument("--closed-during-stop", action="store_true")
    a = p.parse_args()
    if a.volume not in (.00025, .0005, .001):
        raise ValueError("Use a predeclared volume")
    a.output.mkdir(parents=True, exist_ok=False)
    plan = {"fmu_sha256": hashlib.sha256(a.fmu.read_bytes()).hexdigest(),
            "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "volume_m3": a.volume, "dt_s": a.dt, "closed_during_stop": a.closed_during_stop,
            "duration_s": 900, "stop_interval_s": [30, 630], "restart_interval_s": [630, 750],
            "low_speed_interval_s": [750, 810], "repeated_stops_s": [[810, 830], [850, 870]],
            "control_scan_s": .1, "scope": "Prescribed supply component behavior inside full factory FMU, without recipe controllers"}
    write(a.output/"plan.json", plan)
    result = {"passed": False, "completed": False, "plan": plan}
    inputs = initial_inputs()
    inputs.update({"waterValves[4]": 0., "hotValves[4]": 0., "coldValves[4]": 0.,
                   "loadT[4]": 298.15, "wet[4]": 0., "phaseSteam": 0., "phaseDrain": 0.})
    model = None
    state = None
    started = time.monotonic()
    try:
        with ModelExchange(a.fmu, inputs=inputs,
                           tolerance=1e-10, max_step=a.dt) as model, (a.output/"trace.jsonl").open("x", buffering=1) as trace:
            # Volume selects structural equations in MSL and OpenModelica exports
            # it as a calculatedParameter. Read back each separately built FMU;
            # never silently request a parameter change the binary cannot apply.
            actual_volume = model.read(["supplyPumpVolume"])["supplyPumpVolume"]
            if abs(actual_volume-a.volume)>1e-12:
                raise ValueError("Compiled pump volume differs from declared test volume")
            names = [n for n, v in model.variables.items() if v.causality == "output" and v.type == "Real"]
            names += ["supply.pump.N", "supply.pump.port_a.p", "supply.pump.port_b.p", "supply.pumpDrive.position",
                      "supply.filter.port_a.m_flow"]
            first = state = model.read(names)
            result["initial"] = first
            checks = {"initial_pump_mass": abs(first["supplyPumpM"]-1000*a.volume)<1e-10,
                      "initial_temperature": abs(first["supplyPumpT"]-298.15)<1e-8,
                      "initial_total_mass": abs(first["waterMass"]-(100+1000*a.volume))<1e-8}
            maximum = {"mass_relative": 0., "energy_relative": 0., "storage_mass_identity_kg": 0.,
                       "storage_energy_identity_j": 0., "heat_capacity_identity_j": 0.}
            temp_min = temp_max = first["supplyPumpT"]
            restart_flow = []
            stopped_flow = []
            stopped_position = []
            stopped_head_pa = []
            minimum_pump_flow = first["supplyPumpFlow"]
            maximum_filter_continuity = 0.
            refill = False
            held = {}
            scan = round(.1/a.dt)
            for tick in range(round(900/a.dt)):
                t = tick*a.dt
                if tick % scan == 0:
                    if state["waterLevel"] < .7: refill = True
                    if state["waterLevel"] > 1.1: refill = False
                    held = commands(t, refill, a.closed_during_stop)
                model.step(a.dt, held)
                state = model.read(names)
                b = balances(first, state)
                for key in maximum:
                    if key != "heat_capacity_identity_j": maximum[key] = max(maximum[key], abs(b[key]))
                cp_identity = (state["supplyPumpU"]-first["supplyPumpU"])-1000*a.volume*4186*(state["supplyPumpT"]-first["supplyPumpT"])
                maximum["heat_capacity_identity_j"] = max(maximum["heat_capacity_identity_j"], abs(cp_identity))
                temp_min = min(temp_min, state["supplyPumpT"])
                temp_max = max(temp_max, state["supplyPumpT"])
                minimum_pump_flow = min(minimum_pump_flow, state["supplyPumpFlow"])
                maximum_filter_continuity = max(maximum_filter_continuity, abs(state["supplyPumpFlow"]-state["supply.filter.port_a.m_flow"]))
                if 650 <= model.time <= 749: restart_flow.append(state["supplyPumpFlow"])
                if 100 <= model.time <= 629:
                    stopped_flow.append(abs(state["supplyPumpFlow"]))
                    stopped_position.append(state["supply.pumpDrive.position"])
                    stopped_head_pa.append(state["supply.pump.port_b.p"]-state["supply.pump.port_a.p"])
                if (tick+1) % round(1/a.dt) == 0:
                    trace.write(json.dumps({"time_s": model.time, "inputs": held, "physical": state, "balance": b})+"\n")
                if (tick+1) % round(120/a.dt) == 0:
                    print(json.dumps({"sim_s": model.time, "wall_s": time.monotonic()-started}), flush=True)
            checks.update(completed_horizon=abs(model.time-900)<1e-6,
                          finite_medium_temperature=272.15 <= temp_min <= temp_max <= 403.15,
                          supply_mass_conserved=maximum["mass_relative"] <= 1e-6,
                          supply_energy_conserved=maximum["energy_relative"] <= 1e-5,
                          storage_mass_identity=maximum["storage_mass_identity_kg"] <= 1e-8,
                          storage_energy_identity=maximum["storage_energy_identity_j"] <= 1e-6,
                          heat_capacity_consistent=maximum["heat_capacity_identity_j"] <= 1e-5,
                          stopped_actuator=bool(stopped_position) and max(stopped_position)<1e-6,
                          no_reverse_pump_flow=minimum_pump_flow>=-1e-8,
                          filter_pump_continuity=maximum_filter_continuity<=1e-8,
                          restart_flow_restored=bool(restart_flow) and min(restart_flow)>.01)
            # With atmospheric outlets open, the elevated tank can drive gravity
            # flow through a stopped pump. The closed-outlet case supplies the
            # actual zero-flow test; do not conflate rotor stop with zero flow.
            if a.closed_during_stop:
                checks["closed_outlets_zero_flow"] = bool(stopped_flow) and max(stopped_flow)<1e-5
            result.update(completed=True, passed=all(checks.values()), checks=checks, maximum=maximum,
                          temperature_range_k=[temp_min,temp_max], final=state,
                          minimum_restart_flow_kg_s=min(restart_flow), maximum_stopped_flow_kg_s=max(stopped_flow),
                          minimum_pump_flow_kg_s=minimum_pump_flow,maximum_filter_continuity_kg_s=maximum_filter_continuity,
                          stopped_pump_pressure_rise_range_pa=[min(stopped_head_pa),max(stopped_head_pa)])
    except BaseException as exc:
        result.update(error=repr(exc), traceback=traceback.format_exc(),
                      last_time_s=model.time if model else None, last_state=state)
    result["wall_s"] = time.monotonic()-started
    write(a.output/"result.json", result)
    print(json.dumps({k:v for k,v in result.items() if k not in ("initial","final","last_state")}), flush=True)
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
