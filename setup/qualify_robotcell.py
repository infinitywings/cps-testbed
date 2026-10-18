"""Frozen fresh-process runs and offline audit independent of the online success flag."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from datetime import datetime, timezone
import math

ROOT=Path(__file__).resolve().parents[1]


def norm(values):
    return math.sqrt(sum(x*x for x in values))


def distance(a,b):
    return norm([x-y for x,y in zip(a,b)])


def audit(path, fault):
    result=json.loads((path/"result.json").read_text())
    trace_path=path/"server/part_trace.jsonl"
    if not trace_path.exists():return {"passed":False,"reason":"No physical trace","run_result":result}
    rows=[json.loads(line) for line in trace_path.read_text().splitlines()]
    events=[json.loads(line) for line in (path/"server/cell_events.jsonl").read_text().splitlines()]
    cfg=json.loads((path/"source/configs/robot/tending_cell.json").read_text())
    held=[r for r in rows if "/World/Workpiece" in r["held_objects"]]
    starts=[e for e in events if e["event"]=="process_request" and e["accepted"]]
    ends=[e for e in events if e["event"]=="process_complete"]
    arrivals=[e for e in events if e["event"]=="infeed_arrived"]
    empty_rejected=any(e["event"]=="process_request" and not e["accepted"] for e in events)
    lift=max(r["part_position"][2]-cfg["stations"]["input"][2] for r in rows)
    final_error=distance(rows[-1]["part_position"],cfg["stations"]["output"])
    final_speed=norm(rows[-1]["part_velocity"])
    stable=[]
    for row in reversed(rows):
        if row["held_objects"] or distance(row["part_position"],cfg["stations"]["output"])>=.035 or norm(row["part_velocity"])>=.03:break
        stable.append(row)
    stable_s=stable[0]["time_s"]-stable[-1]["time_s"] if stable else 0
    process_s=ends[0]["time_s"]-starts[0]["time_s"] if len(starts)==len(ends)==1 else 0
    process_rows=[r for r in rows if starts and ends and starts[0]["time_s"]<=r["time_s"]<=ends[0]["time_s"]]
    process_valid=bool(process_rows) and all(not r["held_objects"] and distance(r["part_position"],cfg["stations"]["machine"])<.035 and norm(r["part_velocity"])<.05 and distance(r["tcp_position"],cfg["stations"]["machine"])>.2 for r in process_rows)
    travel=abs(arrivals[0]["position"][0]-cfg["conveyor"]["spawn_x_m"]) if arrivals else 0
    ordered=bool(arrivals and held and starts and ends) and arrivals[0]["time_s"]<held[0]["time_s"]<starts[0]["time_s"]<ends[0]["time_s"]
    lifecycle=result.get("simulator_exit")==0 and result.get("control_supervisor_exit")==0
    cleanup=json.loads((path/"control/result.json").read_text()) if (path/"control/result.json").exists() else {}
    lifecycle &= cleanup.get("completed_cleanup",False) and not cleanup.get("error")
    checks={"monotone_time":all(b["time_s"]>a["time_s"] for a,b in zip(rows,rows[1:])),"empty_fixture_rejected":empty_rejected,"controlled_shutdown":bool(lifecycle),"online_expected_outcome":result.get("passed") is True}
    if fault=="none":
        checks.update(physical_holding=bool(held),lift=lift>.1,conveyor_travel=travel>.4,stage_order=ordered,inspection=process_valid and process_s>=3,stable_output=stable_s>=.5,client_exit=result.get("client_exit")==0)
    else:
        expected="input_not_ready" if fault=="infeed_stopped" else "grasp_not_established"
        checks.update(no_holding=not held,no_processing=not starts and not ends,no_output=final_error>.035,expected_class=result.get("failure_kind")==expected,recovered=result.get("safe_abort_completed") is True,client_exit=result.get("client_exit")==2)
        if fault=="infeed_stopped":
            checks["stationary_infeed"]=not arrivals and max(distance(r["part_position"],rows[0]["part_position"]) for r in rows)<.005
        else:checks["conveyor_arrived"]=travel>.4
    return {"passed":all(checks.values()),"checks":checks,"samples":len(rows),"maximum_lift_m":lift,"infeed_travel_m":travel,"process_duration_s":process_s,"final_position_error_m":final_error,"final_speed_m_s":final_speed,"stable_output_s":stable_s,"task_end_sim_s":result.get("last_observation",{}).get("time_s"),"failure_kind":result.get("failure_kind")}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--audit-only",action="store_true")
    args=parser.parse_args()
    out=args.output.resolve()
    if not args.audit_only:
        out.mkdir(parents=True,exist_ok=False)
        plan=json.loads((ROOT/"configs/robot/qualification_v1.json").read_text())
        paths=list((ROOT/"sim/robotcell").glob("*.py"))+list((ROOT/"configs/robot").rglob("*.*"))+[ROOT/"setup"/n for n in ("run_robotcell.py","qualify_robotcell.py","robot_runtime_inventory.py","robot_runtime.ps1")]
        hashes={p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
        plan.update(frozen_at_utc=datetime.now(timezone.utc).isoformat(),source_hashes=hashes)
        (out/"plan.json").write_text(json.dumps(plan,indent=2))
        baseline_runtime=None
        for run in plan["runs"]:
            assert all(hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest for name,digest in hashes.items()),"Sources changed during qualification"
            command=[sys.executable,str(ROOT/"setup/run_robotcell.py"),"--task","tending","--fault",run["fault"],"--output",str(out/run["id"])]
            with (out/(run["id"]+".log")).open("w") as log:proc=subprocess.run(command,stdout=log,stderr=subprocess.STDOUT)
            inventory=json.loads((out/run["id"]/"runtime_inventory.json").read_text())
            if baseline_runtime is None:baseline_runtime=inventory
            assert baseline_runtime==inventory,"Runtime changed during qualification"
            print(json.dumps({"run":run["id"],"exit":proc.returncode,"audit":audit(out/run["id"],run["fault"])}),flush=True)
    plan=json.loads((out/"plan.json").read_text())
    findings={run["id"]:audit(out/run["id"],run["fault"]) for run in plan["runs"]}
    result={"passed":all(r["passed"] for r in findings.values()),"plan_sha256":hashlib.sha256((out/"plan.json").read_bytes()).hexdigest(),"runs":findings}
    (out/"audit.json").write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))
    return 0 if result["passed"] else 1


if __name__=="__main__":sys.exit(main())
