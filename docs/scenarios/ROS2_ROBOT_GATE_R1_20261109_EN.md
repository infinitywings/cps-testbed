# Gate R1: the F2-R cycle with the UR10 driven through ROS2 — 9–10 November 2026

**Verdict: Gate R1 passes on the native Windows platform, under the declared retry
policy.** The weak-closure cycle (A000 → REJECT, B000 → GOOD) completed with the
robot arm commanded only through ros2_control:
- the cycle reader passed 29/29;
- the recording reader passed;
- the new ROS2 trace reader passed 7/7.

One platform crash came before activation and was retried as the policy requires.

Scope: sub-phase R1 of [the plan](../PLAN_NEXT_STEPS_20261109_EN.md). The robot
command path is now actual ROS2. The cell supervisor is not yet on the IEC PLC
(that is R2), and G0–G7 remain incomplete.

## What changed (R1b)

The cycle driver gets `--robot-control ros2_control`; the default is unchanged.
Sources:
- [`ros2_arm.py`](../../sim/materialflow/ros2_arm.py);
- [`native_robot_loading.py`](../../sim/materialflow/native_robot_loading.py);
- [`native_robot_cycle.py`](../../sim/materialflow/native_robot_cycle.py).

How the arm is driven:
- **Controller.** The `isaacsim.ros2.control` extension hosts a ControllerManager.
  The physics post-step drives its update, and a JointTrajectoryController writes
  the UR10's position targets.
- **Planning stays in the adapter.** That covers IK, the Cartesian path and quintic
  timing. Each motion is sampled at the physics frames and sent as one JSON request.
- **Transport.** The external motion client
  ([`robot_motion_client.py`](../../sim/materialflow/robot_motion_client.py)) turns
  each request into a `FollowJointTrajectory` goal. Physics waits for the
  acknowledgement.
- **Timing.**
  - The start stamp is 0.25 s ahead.
  - Point 0 is the controller's current command, so the controller holds exactly
    until the start. This needs `open_loop_control: true`; see smokes v1–v3.
  - Because the JTC writes in the post-step, there is one frame of actuation delay
    on top of the 0.25 s.
- **Unchanged.** `motion_done` keeps its physical definition: FK pose error plus
  encoder velocity, never the action result.
- **Startup.** The R1a sequence runs before the plant clock starts.
- **Teardown.** After every output is written, the process ends with `os._exit`.
- **Launcher.** [`run_ros2_robot_cycle.py`](../../setup/run_ros2_robot_cycle.py)
  applies the retry and censoring policy. Each attempt gets a fresh router, a fresh
  client and a fresh folder.

Every design detail and revision was declared in the plan before the run that
depended on it.

## Path to the gate run

All outputs are under `outputs/ros2_robot_cycle_20261109/`. Summaries are in
[`docs/evidence/ros2-robot-gate-r1-20261109/`](../evidence/ros2-robot-gate-r1-20261109/).

| Step | Outcome |
|---|---|
| Smokes v1–v2 (development) | Before each start stamp, the targets drifted by up to 8.1e-6 rad. The JTC started its blend from the measured state. |
| Smoke v3 | `open_loop_control: true`: ROS2 reader 7/7, largest deviation 1.2e-7 rad |
| `path_preflight_r1` (`8e598c5`) | The run was clean, but the robot-path reader errored (`KeyError('name')`) on the adapter's extra event entry. **Preserved, not admitted.** |
| Fix | The motion-start event's `frame` became the ROS2 start frame. The readers are unchanged. |
| Smokes v4, v5 | v4: startup crash inside `Ros2ControlManager.setup`. v5: motion readback 8/8 and ROS2 reader 7/7. |
| `path_preflight_r2` (`5549644`) | Attempt 1 was censored: access violation in `app.update()` right after activation. Attempt 2 was final, and all three readers passed: robot-path, idle fixture, ROS2. |
| `r1c_v1` | **Refused at admission, no physics.** The F2-R driver requires the F1 native-filling gate's line sources unchanged. `line_channels.py` and `recipe_plc.py` had changed for RQ1/TR/DC1. The launcher wrongly retried this refusal three times; it now treats such a refusal as final (`7e6d326`). |
| F1 v6 | The F1 v5 protocol, unchanged, on the same SLM-2b build with today's sources. **PASS:** 18 packages, end 2790.5 s (both as in v5). Reference maximum mass error 2.8e-7 kg. |
| `r1c_v2` (gate run) | Attempt 1 was a startup failure: access violation during `cm_setup`. **Attempt 2 was final** and took 69 min wall. |

Across the 10 ros2-mode cycle starts (5 smokes, 3 preflight attempts, 2 gate attempts; `r1c_v1` never started ROS2), crashes hit 3:
- 2 before activation: in `Ros2ControlManager.setup` and during `cm_setup`;
- 1 after activation, on its first frames.

None hit a run in progress later than that. All three are the `isaacsim.ros2.control`
crash class that R1a found.

## Gate results (`r1c_v2/attempt_2`)

| Criterion | Result |
|---|---|
| Cycle reader v2, frozen (`11100e91…`) | **PASS 29/29.** The scope check now requires `actual_ROS2_control` to match the declared mode; the other 28 checks are unchanged. |
| A000 (lane A, weak fastener) | REJECT for lid separation. Separation 0.64 mm at the verdict; maximum pull 0.99 N ≤ 2.15 N. The lid never fell below 0.8793 m; then scrap, unclamp, REJECT export at 360.6 s. |
| B000 (lane B) | PASS proof, 1.850–2.003 N over 21 hold samples; GOOD export at 508.6 s |
| Other | Robot–fixture contact 0 N; FK error 9.4 µm / 2.6e-5 rad; balance 2.6e-10 kg |
| Recording reader, frozen (`57b52681…`) | **PASS:** 2,549 frames, 0.1–509.7 s |
| ROS2 trace reader | **PASS 7/7** |
| — requests | 37 requests, 37 acknowledged and accepted |
| — results | 37 results, all `SUCCEEDED` (status 4) |
| — timing | Each start stamp lies 0.25 s after its acknowledgement |
| — target tracking | Per-frame target vs reference ≤ **1.2e-7 rad** over 61,164 frames (criterion 1e-6) |
| — client trace | Shows the same request → acknowledgement → result chain for every token |

**Report only:**
- **Acknowledgement wall cost:** median 14.1 ms, maximum 59.9 ms per motion.
- **Wall time:** 69 min, against F2-R v1's 65 min.
- **Comparison with F2-R v1** (in-process targets):
  - The orders came out in the opposite sequence. F2-R v1 picked B000 first
    (178.8 s) and A000 second (323.1 s); R1c picked A000 first (179.6 s) and B000
    second (338.8 s).
  - PICK-to-export durations are similar: A000 181.1 s vs 177.5 s; B000 169.8 s vs
    166.4 s.
  - The 0.25 s request lead plus one frame per motion (37 motions) and the extra
    3 s startup rest shift the event timing. No bitwise comparison is meaningful.

## Scope and limits

- **Platform.** The `isaacsim.ros2.control` 0.1.6 crashes on Windows are not fixed;
  the retry policy only contains them. Every crashed attempt is preserved.
- **Not exercised.** The fault-hold request form is untested; that belongs to
  phase S.
- **Not qualified.** The PLC cell supervisor (R2), the PLC → ROS2 handoff (R3),
  sustained operation, recovery and G0–G7.
- **Admission chain.** The F1 v6 re-admission replaced F1 v5 for this gate only.
  F1 v5 and the earlier gate runs keep their own verdicts.
