"""Independent readback of prescribed-input pump storage qualification traces."""
import argparse
import hashlib
import json
import math
from pathlib import Path


CASES = {
    "open_nominal": (.0005, .1, False), "closed_nominal": (.0005, .1, True),
    "open_refined": (.0005, .05, False), "closed_refined": (.0005, .05, True),
    "closed_quarter": (.00025, .1, True), "closed_one": (.001, .1, True),
}


def audit(root):
    results = {}
    summaries = {}
    traces = {}
    for name, (volume, dt, closed) in CASES.items():
        folder = root/name
        r = json.loads((folder/"result.json").read_text())
        rows = [json.loads(line) for line in (folder/"trace.jsonl").read_text().splitlines()]
        p = r["plan"]
        if (p["volume_m3"], p["dt_s"], p["closed_during_stop"]) != (volume, dt, closed):
            raise ValueError("Case identity mismatch: "+name)
        if not r["passed"] or not r["completed"] or not all(r["checks"].values()):
            raise ValueError("Unqualified case: "+name)
        first = r["initial"]
        if abs(first["supplyPumpM"]-1000*volume)>1e-10 or abs(first["waterMass"]-(100+1000*volume))>1e-8:
            raise ValueError("Initial storage inventory mismatch")
        maximum = [0., 0.]
        for i, row in enumerate(rows, 1):
            if abs(row["time_s"]-i)>1e-6: raise ValueError("Trace time/coverage mismatch")
            s = row["physical"]
            if not all(math.isfinite(v) for v in s.values()): raise ValueError("Nonfinite physical state")
            expected_mass = first["waterMass"]+s["waterCumInM"]-sum(s[f"waterCumOutM[{j}]"] for j in range(1,5))
            expected_energy = (first["waterE"]+s["waterCumInE"]+s["waterPumpWork"]+s["waterMechanical"]
                               -sum(s[f"waterCumOutE[{j}]"] for j in range(1,5)))
            mass_scale = max(1.,first["waterMass"]+abs(s["waterCumInM"]))
            energy_scale = max(1.,abs(first["waterE"])+abs(s["waterCumInE"])
                               +sum(abs(s[f"waterCumOutE[{j}]"]) for j in range(1,5))
                               +abs(s["waterPumpWork"]+s["waterMechanical"]))
            maximum = [max(maximum[0],abs(s["waterMass"]-expected_mass)/mass_scale),
                       max(maximum[1],abs(s["waterE"]-expected_energy)/energy_scale)]
            if not 272.15 <= s["supplyPumpT"] <= 403.15: raise ValueError("Medium domain")
            if abs(s["waterMass"]-s["supplyTankM"]-s["supplyPumpM"])>1e-8: raise ValueError("Missing pump mass")
            if abs(s["waterE"]-s["supplyTankU"]-s["supplyPumpU"])>1e-6: raise ValueError("Missing pump energy")
            if s["supplyPumpFlow"] < -1e-8 or abs(s["supplyPumpFlow"]-s["supply.filter.port_a.m_flow"])>1e-8:
                raise ValueError("Reverse flow or filter continuity failure")
            if abs((s["supplyPumpU"]-first["supplyPumpU"])-1000*volume*4186*(s["supplyPumpT"]-first["supplyPumpT"]))>1e-5:
                raise ValueError("Pump heat capacity inconsistent with volume")
            if 100 <= row["time_s"] <= 629:
                if row["inputs"]["waterPump"]!=0. or s["supply.pumpDrive.position"]>1e-6: raise ValueError("Pump stop not executed")
                if closed and abs(s["supplyPumpFlow"])>=1e-5: raise ValueError("No zero-flow coverage")
            if 650 <= row["time_s"] <= 749 and s["supplyPumpFlow"]<=.01: raise ValueError("Restart failed")
        if len(rows)!=900 or maximum[0]>1e-6 or maximum[1]>1e-5: raise ValueError("Coverage/conservation failed")
        results[name] = {"passed":True, "independent_max_relative":maximum,
                         "result_sha256":hashlib.sha256((folder/"result.json").read_bytes()).hexdigest(),
                         "trace_sha256":hashlib.sha256((folder/"trace.jsonl").read_bytes()).hexdigest(),
                         "fmu_sha256":p["fmu_sha256"],"script_sha256":p["script_sha256"]}
        summaries[name] = r
        traces[name] = rows
    # Compare integral endpoints and pump-temperature rise; SI denominator floors
    # avoid meaningless relative errors for quantities close to zero.
    scales = {"waterCumInM":1.,"waterCumOutM[1]":1.,"waterCumOutM[2]":1.,
              "waterPumpWork":1.,"waterMass":1.,"waterE":1.,"supplyPumpFlow":.01}
    comparisons = {}
    for mode in ("open","closed"):
        a, b = summaries[mode+"_nominal"], summaries[mode+"_refined"]
        if a["plan"]["fmu_sha256"]!=b["plan"]["fmu_sha256"]: raise ValueError("Refinement changed FMU")
        differences = {k:abs(a["final"][k]-b["final"][k])/max(floor,abs(a["final"][k]),abs(b["final"][k])) for k,floor in scales.items()}
        ar = max(r["physical"]["supplyPumpT"] for r in traces[mode+"_nominal"])-298.15
        br = max(r["physical"]["supplyPumpT"] for r in traces[mode+"_refined"])-298.15
        differences["peak_pump_temperature_rise"] = abs(ar-br)/max(.1,abs(ar),abs(br))
        comparisons[mode] = {"passed":all(v<=.01 for v in differences.values()), "relative_differences":differences}
    return {"passed":all(r["passed"] for r in comparisons.values()), "cases":results,
            "timestep_comparisons":comparisons,
            "scope":"Supply component qualification only; full factory and detector gates remain required"}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory",type=Path)
    p.add_argument("--output",type=Path,required=True)
    a = p.parse_args()
    result = audit(a.directory)
    with a.output.open("x",encoding="utf-8") as stream: json.dump(result,stream,indent=2)
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result["passed"] else 1)
