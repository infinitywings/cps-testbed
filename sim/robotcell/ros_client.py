"""External ROS2 process. Commands standard FollowJointTrajectory and checks actual feedback."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from sim.robotcell.trajectory import admit_trajectory


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=ROOT / "configs/robot/ur10_cell.json")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--rmw", default="rmw_zenoh_cpp")
    args = parser.parse_args()
    spec = json.loads(args.config.read_text())
    os.environ.update(ROS_DOMAIN_ID=str(spec["ros_domain_id"]), RMW_IMPLEMENTATION=args.rmw, ROS_DISTRO="jazzy")
    import rclpy
    from rclpy.action import ActionClient
    from rclpy.qos import qos_profile_sensor_data
    from control_msgs.action import FollowJointTrajectory
    from sensor_msgs.msg import JointState
    from rosgraph_msgs.msg import Clock
    from trajectory_msgs.msg import JointTrajectoryPoint

    args.output.mkdir(parents=True, exist_ok=False)
    rclpy.init()
    node = rclpy.create_node("cps_nominal_robot_client")
    latest, trace, clocks = {}, [], []
    def observe(message):
        latest.update(zip(message.name, message.position))
        trace.append({"stamp_s": message.header.stamp.sec + message.header.stamp.nanosec * 1e-9,
                      "names": list(message.name), "positions": list(message.position), "velocities": list(message.velocity)})
    node.create_subscription(JointState, f'/{spec["ros_namespace"]}/joint_states', observe, qos_profile_sensor_data)
    node.create_subscription(Clock, "/clock", lambda m: clocks.append(m.clock.sec + m.clock.nanosec * 1e-9), 10)
    client = ActionClient(node, FollowJointTrajectory, f'/{spec["ros_namespace"]}/arm_controller/follow_joint_trajectory')
    result = {"passed": False, "goals": [], "negative_control": None, "scope": "ROS2 joint-control integration, not grasp/production qualification"}
    def wait(predicate, timeout=60):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and not predicate():
            rclpy.spin_once(node, timeout_sec=0.05)
        if not predicate():
            raise TimeoutError("ROS2 condition timed out")
    def send(names, positions, duration):
        goal = FollowJointTrajectory.Goal()
        goal.trajectory.joint_names = list(names)
        point = JointTrajectoryPoint()
        point.positions = list(positions)
        point.time_from_start.sec = int(duration)
        point.time_from_start.nanosec = round((duration - int(duration)) * 1e9)
        goal.trajectory.points = [point]
        future = client.send_goal_async(goal)
        wait(future.done)
        handle = future.result()
        if not handle.accepted:
            return {"accepted": False}
        future = handle.get_result_async()
        wait(future.done)
        response = future.result()
        return {"accepted": True, "status": response.status, "error_code": response.result.error_code, "error_string": response.result.error_string}
    try:
        wait(lambda: client.server_is_ready() and all(name in latest for name in spec["joints"]) and len(clocks) > 2, 120)
        for goal in spec["nominal_goals"]:
            initial = [latest[name] for name in spec["joints"]]
            admit_trajectory(spec["joints"], [{"positions": goal["positions"], "time_from_start_s": goal["duration_s"]}], initial, spec)
            response = send(spec["joints"], goal["positions"], goal["duration_s"])
            wait(lambda: max(abs(latest[n] - target) for n, target in zip(spec["joints"], goal["positions"])) <= spec["joint_tolerance_rad"], 15)
            response.update(name=goal["name"], measured=[latest[n] for n in spec["joints"]], target=goal["positions"],
                            maximum_error_rad=max(abs(latest[n] - q) for n, q in zip(spec["joints"], goal["positions"])))
            result["goals"].append(response)
            if not response.get("accepted") or response.get("error_code") != 0:
                raise RuntimeError(f"Trajectory failed: {response}")
        # Send a deliberate invalid-joint goal to the real controller (not a mock).
        invalid_names = list(spec["joints"])
        invalid_names[0] = "nonexistent_joint"
        negative = send(invalid_names, spec["nominal_goals"][-1]["positions"], 1.0)
        negative["passed"] = not negative["accepted"] or negative.get("error_code", 0) != 0
        result["negative_control"] = negative
        result["clock_monotone"] = all(b >= a for a, b in zip(clocks, clocks[1:]))
        result["joint_state_messages"] = len(trace)
        result["clock_messages"] = len(clocks)
        result["passed"] = negative["passed"] and result["clock_monotone"] and len(trace) > 20
    except Exception as exc:
        result["error"] = repr(exc)
    finally:
        (args.output / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        with (args.output / "joint_states.jsonl").open("w", encoding="utf-8") as stream:
            for row in trace:
                stream.write(json.dumps(row) + "\n")
        (args.output / "clock.json").write_text(json.dumps(clocks))
        node.destroy_node()
        rclpy.shutdown()
    print(json.dumps(result, indent=2), flush=True)
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
