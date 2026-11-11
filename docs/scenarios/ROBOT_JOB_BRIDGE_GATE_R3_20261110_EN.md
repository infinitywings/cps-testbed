# Gate R3: the PLC's commands become ROS2 goals with no Python decision in the simulator — 10–11 November 2026

**Verdict: Gate R3 passes (`r3_v2`).** In the F2-R weak-closure cycle:
- the IEC PLC commands the robot cell (R2);
- a separate ROS2 process, the robot job server, turns the PLC's raw command words
  into the UR10's `FollowJointTrajectory` goals;
- the simulator process forwards words and measurements and takes no motion
  decision.

All five readers pass:
- cycle reader 29/29;
- recording reader;
- ROS2 reader 7/7;
- PLC trace reader 11/11;
- the new job reader 7/7, which joins the plant, PLC and ROS2 traces on the
  physics frame.

The first gate run, `r3_v1`, gave **no verdict**: a reader errored. It is preserved,
and the reader revision was declared before `r3_v2`.

Scope: sub-phase R3 of [the plan](../PLAN_NEXT_STEPS_20261109_EN.md). Belts,
filler, capper, weighing and transport are still Python (R4). G0–G7 remain
incomplete.

## What moved

Until R2, the Isaac robot adapter made four decisions between the PLC command and
the ROS2 request:
1. the target pose of each motion;
2. the IK, the Cartesian or joint path, the quintic timing and the hold point;
3. the fault hold;
4. the startup HOME, which it started itself.

All four now live in the **robot job server**
([`robot_job_server.py`](../../sim/materialflow/robot_job_server.py)), using the
motion catalogue [`robot_jobs.py`](../../sim/materialflow/robot_jobs.py). The
catalogue moves the adapter's rules verbatim and keeps the R1b request form.

**Each PLC scan (0.05 s):**
1. The cycle process forwards to the server:
   - the PLC's 64 raw output words;
   - the measured joint positions;
   - the frame calibration and the activation hold.
2. The server decodes the words. On a new motion token, or on the first fault, it
   issues exactly one goal. It answers every scan.
3. Physics waits for the answer.

**What Isaac keeps:** instruments only (encoders, FK pose error, `motion_done`
against the job's declared goal, jaw strokes and loads), and the gripper I/O (the
PLC grip mode applied to the tool).

**Declared change:** HOME now starts from the PLC's first command, at frame 6
instead of frame 0.

## Path to the gate

All outputs are in `outputs/robot_jobs_r3_20261110/`. Summaries are in
[`docs/evidence/robot-jobs-r3-20261110/`](../evidence/robot-jobs-r3-20261110/).

| Step | Outcome |
|---|---|
| Offline catalogue replay on `r2d_v1` ([`check_robot_jobs_replay.py`](../../setup/check_robot_jobs_replay.py)) | All 36 non-HOME jobs reproduced bitwise: tokens, decision and start frames, every trajectory point |
| Smoke v1 (40 s) | Job, ROS2 and PLC readers pass. The job reader's instrument check was off by one frame: the instrument row of frame F is read before F's scan. Fixed before freezing. |
| `path_preflight_r4` | Attempt 1 final; robot-path, idle and ROS2 readers all pass |
| `r3_v1` | Attempt 1: startup crash. Attempt 2 final. ROS2, PLC, job and recording readers pass, but the frozen cycle reader **errored** with `KeyError('')`. Its motion readback expected a motion token on every frame, and the six frames before the PLC's HOME carry none. **No verdict, preserved.** |
| Reader v3 | Declared: an empty token is allowed only before the first motion, and those frames must report `motion_done = False`. Regression: identical results on `r1c_v2` and `r2d_v1` (29/29). `r3_v1` under v3, report only: 29/29. |
| **`r3_v2`** | Attempt 1 final, 71.6 min wall. **All five readers pass.** |

## Gate results (`r3_v2/attempt_1`)

| Reader | Result |
|---|---|
| Cycle reader (v3 motion readback) | **29/29.** A000 REJECT (separation 0.64 mm, pull at most 1.01 N), then scrap and REJECT export at 360.7 s. B000 PASS, then GOOD export at 508.7 s. FK error 9.4 µm. |
| Recording reader | **PASS** |
| ROS2 trace reader | **7/7.** 37 goals, all `SUCCEEDED`. JTC target vs reference at most 1.2e-7 rad. |
| PLC trace reader | **11/11.** 10,196 transactions, 0 twin mismatches. Mean exchange 8.1 ms. |
| Job reader ([`audit_robot_job_trace.py`](../../setup/audit_robot_job_trace.py)) | **7/7**, detailed below |

Job reader details:
- All 10,196 PLC scans were forwarded once, with bitwise-equal words.
- 37 jobs, exactly where the PLC words alone call for them (37 expected).
- Every job was decided at its PLC transaction frame and started 30 frames later.
- Every job, recomputed by the reader from the logged inputs alone, equals the sent
  goal bitwise.
- The JTC received exactly those points (difference 0.0).
- The robot instrument reports each job's token from the frame after its decision.

**Report only:**
- **Against `r2d_v1`** (the adapter planned the motions there): the cell commands
  differ at exactly one scan, the 6-frame HOME shift. Joint states differ by at
  most 1.2e-3 rad, from the same shift. Stage times differ by at most 0.1 s.
- **Wall cost.** 71.6 min.
- **Request round trip.** It now includes the server's planning: median 242 ms
  per job (37 jobs). The per-scan exchange without a job is not recorded
  separately.

## Scope and limits

- **Still Python:** belts, filler, capper, weighing and the transport endpoints
  (R4).
- **Server language.** The job server is Python (rclpy). It is a separate ROS2
  process playing the role of the robot controller's program, not an IEC program.
- **Instruments in Isaac.** Robot instruments, including `motion_done`, are still
  computed in the Isaac process from measured state.
- **Not exercised in closed loop:** fault paths. The FAULT_HOLD job rule is covered
  by the job reader's expectation logic only.
- **Platform.** The `isaacsim.ros2.control` startup crashes and the one-frame JTC
  stall seen in `path_preflight_r3` remain open.
