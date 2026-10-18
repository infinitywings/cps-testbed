"""Post-hoc trajectory diagnostics; not additional preregistered pass criteria."""
import argparse
import json
import hashlib
from pathlib import Path


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("study",type=Path)
    args=parser.parse_args()
    plan=json.loads((args.study/"plan.json").read_text())
    rows={}
    for run in plan["runs"]:
        path=args.study/run["id"]
        result=json.loads((path/"client/result.json").read_text())
        first_home=next(e["time_s"] for e in result["events"] if e.get("name")=="home")
        states=[json.loads(line) for line in (path/"server/joint_states.jsonl").read_text().splitlines()]
        states=[s for s in states if s["stamp_s"]>=first_home]
        part=[json.loads(line) for line in (path/"server/part_trace.jsonl").read_text().splitlines()]
        maximum=max(part,key=lambda r:r["part_position"][2])
        goals=json.loads((path/"server/planned_goals.json").read_text())
        rows[run["id"]]={
            "planned_goals_sha256":hashlib.sha256(json.dumps(goals,sort_keys=True).encode()).hexdigest(),
            "max_abs_measured_joint_velocity_after_first_home_rad_s":max(abs(v) for r in states for v in r["velocities"]),
            "max_abs_joint_position_finite_difference_rad_s":max(abs(y-x)/(b["stamp_s"]-a["stamp_s"]) for a,b in zip(states,states[1:]) if b["stamp_s"]>a["stamp_s"] for x,y in zip(a["positions"],b["positions"])),
            "maximum_part_speed_m_s":max(sum(v*v for v in r["part_velocity"])**.5 for r in part),
            "peak_part_height_sample":maximum,
            "task_seconds_after_initial_home":result["last_observation"]["time_s"]-first_home,
            "joint_sample_gap_max_s":max(b["stamp_s"]-a["stamp_s"] for a,b in zip(states,states[1:]))}
    report={"purpose":"Post-hoc diagnostics. Endpoint success does not establish intermediate path/velocity tracking or deterministic replay.","command_profile_peak_velocity_target_rad_s":.6,"runs":rows}
    (args.study/"trajectory_diagnostics.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))


if __name__=="__main__":main()
