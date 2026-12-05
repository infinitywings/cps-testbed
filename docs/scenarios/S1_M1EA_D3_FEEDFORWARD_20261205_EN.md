# Goal 2 M1e-a, D3: ROS 2 arm velocity feedforward (revision 14) for the unload-carry slip (5 December 2026)

Status: **declared before any code change and before any run.** Development evidence only (Tier B,
`--development-unadmitted`). This note admits nothing and changes no frozen identity; the S1 tuple (G0 freeze, D3: no
feedforward) is unchanged. Results are appended below after the runs. Parent report:
[M1e-a smoke](S1_M1EA_SMOKE_20261204_EN.md) (D3 item, smoke_v7). Native precedent:
[S0-2N Amendment 3](S0_2_FILLED_GRIP_20261203_EN.md).

## 1. The D3 unload-carry slip (diagnosis from stored smoke_v7 data, read-only)

### Measured

On the M1e-a coupled run smoke_v7 (D1 path: `plc_plant`, dose coupling, PLC job bridge, ROS 2 on the Isaac stack):

- **In-tool motion.** Every filled body slips along the carrier x axis (the ledge axis) during the unload carry,
  in the `U_DEPART` and `U_OUT_HOVER` phases: 9.6 to 14.8 mm against the 1 mm bound, on all 10 judged unload
  carries, ending 4.3 to 9.9 mm from where the grip started. The load carry stays at 0.45 to 0.82 mm.
- **The reader is not the cause.** `setup/audit_filled_grip.py` (lines 136 to 159) uses identical windows and
  free-carry conditions for the load and the unload carry.
- **PhysX carrier velocity against the position rate.** Over the free-carry frames, in the carrier frame, the
  RMS difference between the finite-difference rate of the recorded carrier position (120 Hz) and the PhysX carrier
  velocity is (mean over carries, x / y / z, mm/s):

  | Carry | Phase | RMS difference | Largest |
  |---|---|---|---|
  | load | `PICK_CLEAR` | 6.5 / 8.4 / 16.0 | 21 / 20 / 62 |
  | load | `Q_HOVER` | 10.6 / 143.0 / 29.6 | 54 / 269 / 70 |
  | unload | `U_DEPART` | **96.1** / 12.8 / 16.5 | **176** / 44 / 39 |
  | unload | `U_OUT_HOVER` | **57.9** / 147.7 / 53.3 | 145 / 372 / 200 |

  The x component is large only on the unload carry, the only carry with fast motion along the ledge axis
  (peak finite-difference carrier speed along x: 0.17 m/s in `U_DEPART`, 0.12 m/s in `U_OUT_HOVER`, at most
  0.007 m/s on the load carry). Motion along y is across the jaws and is held by the clamp normal force.
- **Jaw friction ratio** |F_t|/|F_n| on the jaws in `U_DEPART` and `U_OUT_HOVER`: median 0.59, largest about 0.69,
  that is, at the friction limit. On the load carry it is 0.1 to 0.3.
- **Controller configuration.** On the ROS 2 path `arm_controller` is claimed with `command_interfaces: [position]`
  (`sim/materialflow/ros2_arm.py`, YAML line 29). The drives receive position targets only, so their velocity target
  stays zero and the joint damping term opposes the commanded motion every step.
- **The native path is protected.** S0-2N Amendment 3 (`--arm-velocity-feedforward`,
  `native_robot_loading.py` lines 219 to 225) sets each arm drive's velocity target to the reference trajectory rate.
  That branch is skipped when `self.ros2` is set (lines 209 to 214). On the native path, S0-2N smoke v2 (no
  feedforward) showed the same order of slip (1.9, 4.1 and 11.1 mm); smoke v3 with the feedforward gave 0.014, 0.045
  and 0.050 mm.
- **The existing flag is silent on ROS 2.** `--arm-velocity-feedforward` with `--robot-control ros2_control` sets
  `manifest.arm_velocity_feedforward` and the robot's attribute, but the ROS 2 branch returns before applying it, so
  the run records a feedforward it does not have. Recorded here as a finding; revision 14 refuses the combination
  instead of changing that flag's meaning.

### Inferred, not yet shown by an intervention

The unload-carry slip has the S0-2N smoke v2 mechanism: position-only drive targets let the damping term brake the
joint velocity state every step, the PhysX carrier velocity departs from the position rate along the ledge axis, the
jaw friction needed to carry the body along saturates, and the body slides on the ledges. The intervention test is
the diagnostic smoke below: the same carry with the drive velocity target set to the reference rate.

## 2. Mechanism check on the installed `isaacsim.ros2.control` (read-only, before any change)

Inspected in `C:\cps-envs\robot-platform` (pixi env, `isaacsim/exts/isaacsim.ros2.control`, version 0.1.6): the
Python sources, the docs and the printable strings of the Jazzy backend `isaacsim.ros2.control.jazzy.dll`.

1. **The URDF exports a velocity command interface.** `urdf_synth.hardware_block_to_xml` writes `position`,
   `velocity` and `effort` command interfaces for every driven joint; smoke_v7's `robot.urdf` has six of each. The
   comment there says the active interface "is selected at runtime via perform_command_mode_switch".
2. **The hardware interface does not take position and velocity together.** The backend's
   `prepare_command_mode_switch` carries the diagnostic "joint '%s' would activate %d command interfaces at once;
   only one command interface per joint is supported". It also writes drive gains per command mode on the physics
   pre-step ("command-mode drive gains"), and `write` has separate `write_position_targets`,
   `write_velocity_targets` and `write_effort` paths. A JointTrajectoryController claiming
   `command_interfaces: [position, velocity]` would therefore be refused at activation; a velocity-only claim would
   switch the drive to velocity mode (different gains), which is not feedforward. This is read from the binary's
   strings, not executed; it is enough to reject the `[position, velocity]` form without spending an Isaac start on it.
3. **The controller's own velocity reference.** `robot_motion_client.py` and `robot_jobs.py` send positions only,
   one point per physics frame (quintic samples of the path, `time_from_start` = i·dt). With positions only, the
   JTC's spline interpolation is linear between points, so its internal reference velocity is the piecewise-constant
   point difference; it is never sent to the hardware on a position-only claim.
4. **Timing.** smoke_v7's `ros2_control_trace` shows that the position target read after step `f` equals the sent
   point `f − start` (largest difference 1.2e-7 rad over 93,676 moving frames; 1e-3 rad at a one-frame shift). The
   CM writes in the post-step, so the target in effect during step `f` is point `f − 1 − start`.

So the `[position, velocity]` YAML form is not available, and revision 14 takes the alternative minimal path.

## 3. Revision 14 (declared before it is applied)

**`native_robot_cycle.py --ros2-arm-velocity-feedforward` (opt-in, development only).**

- On the ROS 2 path, before each physics step, the Isaac adapter sets each arm joint drive's **velocity target**
  to the rate of the reference trajectory the JointTrajectoryController is following: the S0-2N Amendment 3 formula
  (derivative of the quintic time scaling times the active path-segment difference, divided by the motion duration),
  evaluated at the same sample index as the position target in effect during that step (`next_frame − 1 − start`,
  item 2.4). It is zero before the start stamp, after the last sample, while frozen (fault hold) and while no motion
  of the current token has been sent.
- The JointTrajectoryController keeps sole ownership of the **position targets**; the YAML stays
  `command_interfaces: [position]`, byte for byte. Paths, timing, gains, the job server, the PLC and the motion
  client are unchanged.
- **Record (rehearsal of the mechanism).** With the flag, the adapter writes `ros2_velocity_feedforward.jsonl.gz`
  per frame: the sample index, the commanded velocity target, and the drive velocity targets and joint velocities
  read back after the step. The smoke checks from it that nothing in the hardware interface overwrote the
  velocity target (readback equals command within 1e-6 rad/s on every frame).
- **Refusals.** The flag is refused without `--robot-control ros2_control`, together with `--arm-velocity-feedforward`,
  and under any plan with an `s1_campaign` section (an S1 plan must declare it first; the S1 pins are not changed).
- **Manifest and result.** `ros2_arm_velocity_feedforward: true` only when set. Without the flag the driver,
  the adapter and every output are unchanged (one attribute test on `False`).
- **Tests (offline).** The YAML written with and without the flag is the frozen text; the rate function against a
  finite difference of the quintic samples; zero outside a motion, before the start stamp and while frozen; the
  index alignment; the refusals and the opt-in wiring in the driver source.

## 4. Diagnostic smoke (declared before running)

**Entry point.** No existing ROS 2 entry does one filled load and unload carry quickly: the M1e-a launcher runs the
whole coupled plant at about 2.8 simulated seconds per wall minute. The smallest variant is the S0-2N smoke setup
moved to the ROS 2 path, with the M1e-a grip-load instruments instead of the drop recovery. New launcher
`setup/launch_d3ff_20261205.ps1`, steps `run` and `audit`, under the machine-wide runtime lock:

| Item | Value |
| --- | --- |
| Wrapper | `setup/run_ros2_robot_cycle.py --ros2-stack isaac --max-attempts 2` (a second attempt only after a startup failure with neither `result.json` nor `failure.json`) |
| Plan | `configs/design/robot_packaging_commissioning_v3.json` (same robot transfer profile, package, capper and physics rate as the M1e-a dev1 plan; legacy wet FMU) |
| Control | `--cell-control python`, `--robot-jobs adapter`, ROS 2 control (set by the wrapper) |
| Case, orders | `nominal`, `--order-count 1` (A000, GOOD route: the unload carry is the M1e-a one, `U_DEPART`, `U_OUT_HOVER`, `U_OUT_LOW` to the outbound receiver) |
| Profiles | `q502_retention_v9`, `robot_unloading_v3`, `grip_hold_lock_v2`, `grip_load_instruments_v1`, `--surface-rest-off`, `--scrap-tray-exchange` |
| Horizon | `--maximum-sim-s 600 --maximum-wall-s 9000`, `--record-period-s 0`, `--development-unadmitted` |
| Series | `ff_on_v1`: with `--ros2-arm-velocity-feedforward`. `ff_off_v1`: the matched control without it |

Differences from D1, declared: Python cell control and the in-process adapter instead of the PLC and the job bridge
(`robot_jobs.py` holds the same rules, moved verbatim), and the legacy wet FMU instead of the native line. The carry
itself (tool, grip lock, transfer and unload profiles, physics rate, ROS 2 controller) is the D1 one.

The control (`ff_off_v1`) runs only if the wall budget allows (about 2 h for both). Its horizon may be shortened to
end at least 20 s of simulated time after `ff_on_v1`'s A000 unload carry ended; the value is written here before it
runs. If the control does not run, smoke_v7 (10 unload carries on D1) stands as the reference without feedforward.

**Readers.** `setup/audit_filled_grip.py` (instruments mode) on each series, plus a diagnostic script (committed with
the evidence) for the per-phase quantities of section 1 and the feedforward record.

**Pass criteria for revision 14** (all on `ff_on_v1`, judged on every free-carry frame of A000):

1. **In-tool motion** below 1 mm on both carries (`body_in_tool_motion_bound`), and in particular on the unload carry.
2. **Friction ratio:** median |F_t|/|F_n| on the jaws in `U_DEPART` and `U_OUT_HOVER` at most 0.4 (smoke_v7: 0.59).
3. **Velocity consistency:** RMS difference between the finite-difference carrier rate and the PhysX carrier
   velocity along carrier x at most 25 mm/s in `U_DEPART` and in `U_OUT_HOVER` (smoke_v7: 96.1 and 57.9).
4. **Mechanism rehearsal:** the velocity-target readback equals the command within 1e-6 rad/s on every frame, the
   commanded target is nonzero in every motion, and the position target still equals the controller reference as on
   smoke_v7 (within 1e-6 rad).
5. **No regression:** no `failure.json`, lid contact bound and lid-floor checks pass.

**Report only:** ledge share blocks below 0.8, the S0-2N side-friction share, joint tracking error, motion end times
against `ff_off_v1`, and any other failing check of the reader with its cause.

If `ff_on_v1` fails, the failure is kept, the series ends, and the next step is diagnosed from its data before any
further run. Revision 14 is not proposed for the coupled run unless criteria 1 to 4 pass.

## 5. Implementation and reader rehearsal (before the runs)

- **Revision 14 applied** as declared: `sim/materialflow/arm_feedforward.py` (pure), the adapter hooks in
  `native_robot_loading.py` and the flag, refusals, manifest and result fields in `native_robot_cycle.py`. Offline
  tests `tests/test_m1ea_ros2_feedforward.py` (12) pass; the related suites (`s1_`, `m1e`, `w5`, `robot`, `ros2`, and
  every test reading the cycle driver or the adapter) pass, with the tests that need stored `outputs/` runs skipped
  in this worktree.
- **Probe.** `setup/launch_d3ff_20261205.ps1 -Step probe` with a stub `isaacsim` reached the stub for both series:
  every admission check passes, `ff_on_v1`'s manifest has `ros2_arm_velocity_feedforward: true` and snapshots
  `arm_feedforward.py`, `ff_off_v1`'s has neither. The flag without ROS 2 control and the flag with
  `--arm-velocity-feedforward` are refused.
- **Reader rehearsal.** `setup/diag_d3_feedforward.py` re-read smoke_v7 (read-only) and reproduces section 1:
  in-tool motion equal to `audit_filled_grip`'s per carry (largest difference 3.6e-15 mm); RMS carrier-rate
  difference along x 96.1 mm/s (`U_DEPART`) and 57.9 mm/s (`U_OUT_HOVER`); friction-ratio median of medians 0.59
  (`U_DEPART`). Disclosed with the rehearsal: in `U_OUT_HOVER` smoke_v7's median is already 0.39, so criterion 2
  discriminates on `U_DEPART` only. No threshold is changed. Readback:
  `docs/evidence/s1-m1ea-d3-20261205/diag_smoke_v7.json`.

## 6. Interim reading of `ff_on_v1` and declaration of the control (written while `ff_on_v1` runs, before `ff_off_v1`)

`ff_on_v1` acquired the runtime lock at about 05:31 and ran at about 7.5 simulated seconds per wall minute. At
310 s simulated its single carried body had finished both carries. An early peek (a copy of the running attempt with
only complete stream lines, under the session scratch folder, not evidence) gave the numbers below; the final values
come from the finished attempt in section 7.

- **Deviation, disclosed.** The order was carried from filler B: the body is `B000`, not `A000` as written in
  section 4. The route is the GOOD one (`U_Q_CLEAR`, `U_DEPART`, `U_OUT_HOVER`, `U_OUT_LOW` to the outbound
  receiver), so the unload carry is the D1 one. Load carry frames 23657 to 25278, unload carry 34025 to 36312
  (ends at 302.6 s simulated).
- **Criteria 1 to 3 (peek).** In-tool motion 0.046 mm (load) and 0.050 mm (unload); smoke_v7 had 9.6 to 14.9 mm on
  every unload carry. Friction-ratio median 0.088 (`U_DEPART`) and 0.080 (`U_OUT_HOVER`); RMS carrier-rate
  difference along x 1.0 and 2.0 mm/s. The ledge-share check passes.
- **Criterion 4 fails as declared.** The velocity target read back after each step is 0.0 on every frame while the
  command reaches 1.57 rad/s: the largest readback error equals the largest command. The failure is kept. Diagnosis
  from the run's own data: the readback is taken after the physics step, when the `IsaacSimSystem` write of the
  post-step has already replaced the articulation's targets for the next step (its strings name
  `write_position_targets` and "reading current targets ... commands dropped this step"; the plugin's source is not
  available, so the exact write is inferred). The target set in the pre-step is therefore not observable through
  this readback, and the declared check cannot show whether it acted during the step. It is a defect of the
  rehearsal check, not evidence that the feedforward works.
- **What the run shows instead (report only, added here after the failure).** If the PD drive sees a zero velocity
  target, its damping term opposes the motion and the PhysX joint velocity departs from the encoder's
  finite-difference velocity; with an effective feedforward it does not. New reader function
  `joint_velocity_consistency` in `setup/diag_d3_feedforward.py` (RMS of PhysX minus encoder joint velocity on moving
  frames, |encoder v| > 0.02 rad/s, per joint, per motion group), rehearsed on smoke_v7 (read-only):

  | Group | smoke_v7, no feedforward (joints 0, 1, 2, 3, 5; rad/s) | `ff_on_v1` peek |
  | --- | --- | --- |
  | approach (`HOME`, `PICK_*`) | 0.244, 0.217, 0.143, 0.111, 0.207 | 0.017, 0.020, 0.008, 0.006, 0.016 |
  | load carry and retract | 0.206, 0.092, 0.093, 0.106, 0.222 | 0.005, 0.010, 0.005, 0.010, 0.004 |
  | unload carry and retract | 0.211, 0.163, 0.109, 0.109, 0.238 | 0.005, 0.006, 0.002, 0.008, 0.004 |

  This is consistent with the feedforward acting during the step, but smoke_v7 is not a matched control: it ran
  the coupled D1 plant (PLC, job bridge, native line), not this smoke configuration.

**Control declared.** Because criterion 4 failed, the series would end here (section 4). The diagnosis above cannot
attribute the change to revision 14 without a run that differs only in the flag, so the matched control is the
diagnostic step, declared now and run once: `ff_off_v1`, the same launcher and arguments without
`-Feedforward`, with `-MaxSimS 340` (37 s after `ff_on_v1`'s unload carry ended; section 4 allows at least 20 s).
It queues on the runtime lock behind `ff_on_v1`. Its readers are the same as `ff_on_v1`'s. Expected if revision 14
is the cause: the PhysX-minus-encoder joint-velocity RMS near the smoke_v7 values (above 0.05 rad/s on the moving
joints) and an unload in-tool motion above 1 mm. If the control instead also shows small values, the change comes
from the smoke configuration and revision 14 is not shown. Criterion 4 stays failed whatever the control shows; a
corrected mechanism check (reading the target in the pre-step, after it is set) would be a new declared check
before any further run. `ff_on_v1` keeps its full 600 s horizon.

## 7. Outcome (both runs finished; readers on the stored attempts)

**Runs.** `ff_on_v1`: one attempt, 66.8 wall minutes, exit 0, `ORDERS_COMPLETE` with the component endpoint met at
488.7 s simulated (before the 600 s cap), no `failure.json`. `ff_off_v1`: one attempt, queued on the runtime lock
behind `ff_on_v1`, 43.2 wall minutes, stopped at the declared 340 s horizon with the order already complete
(`ORDERS_COMPLETE`, no fault, no `failure.json`); its exit code is 1 only because the component endpoint's stability
window was not reached before the shortened horizon. Both carried `B000` on the GOOD route (section 6). Load carry
frames 23657 to 25278 in both; unload carry 34025 to 36312 (on) and 34031 to 36318 (off).

| Quantity (free-carry frames of `B000`) | `ff_on_v1` | `ff_off_v1` (control) | smoke_v7 (D1, no feedforward) |
| --- | --- | --- | --- |
| In-tool motion, load carry (mm) | 0.046 | 0.859 | 0.45 to 0.82 |
| In-tool motion, unload carry (mm) | 0.050 | 11.57 | 9.6 to 14.9 |
| Net x motion in `U_DEPART` / `U_OUT_HOVER` (mm) | -0.001 / 0.004 | 3.51 / 5.01 | |
| Friction-ratio median, `U_DEPART` / `U_OUT_HOVER` | 0.088 / 0.080 | 0.595 / 0.359 | 0.59 / 0.39 |
| RMS carrier rate minus PhysX velocity along x, `U_DEPART` / `U_OUT_HOVER` (mm/s) | 1.0 / 2.0 | 96.7 / 58.2 | 96.1 / 57.9 |
| PhysX minus encoder joint velocity RMS, unload (joints 0, 1, 2, 3, 5; rad/s) | 0.005, 0.006, 0.002, 0.008, 0.004 | 0.213, 0.165, 0.109, 0.108, 0.242 | 0.211, 0.163, 0.109, 0.109, 0.238 |
| Same, approach (`HOME`, `PICK_*`) | 0.017, 0.020, 0.008, 0.006, 0.016 | 0.640, 0.398, 0.273, 0.146, 0.789 | 0.244, 0.217, 0.143, 0.111, 0.207 |
| `audit_filled_grip` | passed (all 14 checks) | failed: `body_in_tool_motion_bound`, `ledge_block_impulse_share_and_mean` (12 of 651 blocks) | failed |
| Ledge share per frame, min to max | 0.94 to 1.12 | -0.00005 to 2.77 | |
| Side-friction weight fraction, min to max | -0.13 to 0.07 | -0.50 to 0.85 | |
| Largest position target minus controller reference (rad) | 1.2e-7 | 1.2e-7 | 1.2e-7 |
| Tool-lid contact, lids on floor | 0 N, none | 0 N, none | |

**Verdict on the declared criteria (`ff_on_v1`).**

1. In-tool motion below 1 mm on both carries: **passes** (0.046 and 0.050 mm).
2. Friction-ratio median at most 0.4 in `U_DEPART` and `U_OUT_HOVER`: **passes** (0.088 and 0.080).
3. RMS rate difference at most 25 mm/s in both phases: **passes** (1.0 and 2.0 mm/s).
4. Mechanism rehearsal: **fails as declared** and stays failed. The velocity-target readback is 0.0 on every frame
   (largest readback error 1.569 rad/s, equal to the largest command), for the reason in section 6. The other two
   parts hold: every one of the 19 motions has a nonzero command (smallest peaks 0.008 and 0.011 rad/s, in the
   contact moves `PICK_CONTACT` and `U_Q_CONTACT`; `HOME:startup` 3.8e-6 rad/s), and the position target equals the
   controller reference within 1.2e-7 rad.
5. No regression: **passes** (no `failure.json`, lid contact bound and lid-floor checks pass).

**Attribution.** The matched control differs only in the flag and reproduces smoke_v7's D3 signature: the unload
slip (11.6 mm), the `U_DEPART` friction ratio (0.595) and the rate differences (96.7 and 58.2 mm/s), and the
drive's velocity deficit in every motion group. With the flag all of these vanish. The effect is therefore
revision 14's, and the feedforward acts during the physics step even though the post-step readback shows 0.0.
Section 1's inference (the slip is driven by the PhysX velocity of the PD-damped tool lagging the kinematic
carrier rate along the ledge axis) is now supported by an intervention on this configuration.

**Not shown.** The coupled D1 configuration (PLC cell control, job bridge, native line), more than one carry, and
filler A. Criterion 4 as declared is not met, so section 4's rule holds: revision 14 is not yet proposed for the
coupled run. What remains is a mechanism check that can observe the target during the step, declared before use:
read `get_dof_velocity_targets` in the pre-step immediately after `set_dof_velocity_targets` (and, as a second
witness, keep the joint-velocity consistency of this section with a declared bound, for example at most 0.03 rad/s
on every moving joint). Evidence: `docs/evidence/s1-m1ea-d3-20261205/ff_on_v1/` and `.../ff_off_v1/`
(`filled_grip_readback.json`, `diag_d3_feedforward.json`, `run_summary.json`); raw streams stay under the ignored
`outputs/d3ff_20261205/`.

## 8. Criterion 4' and the confirmation smoke `ff_on_v2` (declared before any change or run)

Criterion 4 failed as declared on `ff_on_v1` (section 7) and stays failed on record; nothing below re-judges it.
Criterion 4' is a new mechanism check, declared here before its readback is implemented and before `ff_on_v2` runs.

**Readback (diagnostic only).** In the revision-14 pre-step hook, immediately after `set_dof_velocity_targets`, the
adapter reads `get_dof_velocity_targets` for the arm joints and stores it with the command; the per-frame record
`ros2_velocity_feedforward.jsonl.gz` gains `velocity_target_pre_step`. The post-step `velocity_target` stays in the
record unchanged (criterion 4's quantity, expected 0.0 again). The read sets nothing: commands, position targets,
gains and every default are unchanged, and nothing runs without `--ros2-arm-velocity-feedforward`.

**Criterion 4'** (on `ff_on_v2`; all parts must hold):

- **4'a, pre-step readback.** On every recorded frame, |`velocity_target_pre_step` - command| at most 1e-6 rad/s per
  arm joint (float32 storage of commands up to 1.6 rad/s rounds by about 2e-7). Every motion has a nonzero command,
  and the position target equals the controller reference within 1e-6 rad (as criterion 4).
- **4'b, joint-velocity consistency.** RMS of PhysX minus encoder joint velocity (reader `joint_velocity_consistency`,
  section 6) at most **0.03 rad/s** on every moving joint in each motion group (approach, load, unload). Justification
  from section 7, fixed now: `ff_on_v1`'s largest value is 0.020 rad/s (approach, joint 1); the matched control's
  smallest is 0.105 rad/s (load, joint 3) and smoke_v7's 0.093. 0.03 lies 1.5 times above the largest feedforward
  value and 3.5 times below the smallest value without it.

**`ff_on_v2`.** The same launcher, entry and arguments as `ff_on_v1` (`-Feedforward`), with `-MaxSimS 340` as the
control: the same body (`B000`), both carries (the unload carry ended at 302.6 s on `ff_on_v1`), about 45 wall
minutes. Its exit code is 1 when the endpoint's stability window falls after 340 s, as on `ff_off_v1`; that is not a
failure. It runs once, under the runtime lock. Readers: `setup/audit_filled_grip.py` and
`setup/diag_d3_feedforward.py` (with the pre-step readback added to its feedforward record), the same as before.

**Pass for `ff_on_v2`:** criteria 1, 2, 3 and 5 of section 4 with their thresholds, and criterion 4'. **Report
only:** the post-step readback (criterion 4's quantity), and whether the carries repeat `ff_on_v1` (carry frames,
in-tool motion, rate differences), which would also show that the added read did not change the run.

If `ff_on_v2` passes, the admission of revision 14 for S1 plans and the coupled D1 run is declared in section 9 before
it is implemented; the coupled run itself is not part of this note. If it fails, the failure is kept and the next
step is diagnosed from its data.

### 8.1 Outcome of `ff_on_v2`

One attempt under the runtime lock, 43.8 wall minutes, stopped at the declared 340 s with the order complete
(`ORDERS_COMPLETE`, `B000`, no fault, no `failure.json`; exit code 1 from the endpoint stability window only, as
declared). Readers on the stored attempt: `audit_filled_grip` **passed** (all 14 checks; 651 judged blocks, none
failing) and `diag_d3_feedforward`.

| Criterion | Value | Verdict |
| --- | --- | --- |
| 1. In-tool motion, load / unload carry | 0.046 / 0.050 mm | pass |
| 2. Friction-ratio median, `U_DEPART` / `U_OUT_HOVER` | 0.088 / 0.080 | pass |
| 3. RMS rate difference along x, `U_DEPART` / `U_OUT_HOVER` | 1.0 / 2.0 mm/s | pass |
| 4'a. Pre-step readback minus command, largest over 40,800 frames | 5.9e-8 rad/s (no frame without a readback) | pass |
| 4'a. Every motion has a nonzero command | 19 of 19 (smallest peak 3.8e-6 rad/s, `HOME:startup`) | pass |
| 4'a. Position target minus controller reference, largest | 1.2e-7 rad | pass |
| 4'b. PhysX minus encoder joint-velocity RMS, largest over groups and moving joints | 0.0198 rad/s (approach, joint 1); load 0.0099, unload 0.0081 | pass |
| 5. No `failure.json`; lid contact 0 N; no lid on the floor | as stated | pass |

**Report only.** The post-step readback is again 0.0 on every frame (largest error 1.569 rad/s, criterion 4's
quantity), so criterion 4 stays failed as recorded and its cause is confirmed: the targets hold the command in the
pre-step and are replaced after the step. The run repeats `ff_on_v1` exactly: the same carry frames (23657 to 25278,
34025 to 36312), the same reader values in every printed place, and the handling witness stream through frame 40,799
is byte-identical between the two runs (equal SHA-256), so the added read changed nothing in the simulation.
Evidence: `docs/evidence/s1-m1ea-d3-20261205/ff_on_v2/`.

**Revision 14 passes criteria 1, 2, 3, 5 and 4'.** Its admission is declared in section 9.

## 9. Admission of revision 14 for S1 plans and the coupled D1 run (declared after `ff_on_v2` passed, before any change)

**What refuses it today.**

- *Coupled D1 run (M1e-a).* `setup/launch_m1ea_20261204.ps1` runs `robot_packaging_native_line_hfix_s1_dev1.json`,
  which has no `s1_campaign` section, so it is not an S1 plan and nothing refuses the flag; the launcher simply does
  not pass it. The S1 tuple's D3 decision (S1 prerequisites declaration, D3: "no feedforward on this path") anticipated
  a ROS 2-side revision if the load path failed; revision 14 is that revision.
- *S1 plans (v1 to v3).* Two refusals. `native_robot_cycle.py` refuses `--ros2-arm-velocity-feedforward` with any S1
  plan (revision 14, section 3). And `s1_campaign.check_s1_plan` requires the plan's `s1_campaign.flags` to have
  exactly the keys of `FLAG_ARGUMENTS` (`surface_rest_off`, `scrap_tray_exchange`, `arm_velocity_feedforward`), so an
  S1 plan cannot even state the flag.

**What changes (opt-in; no frozen identity changes).**

1. **Opt-in plan key** `s1_campaign.flags.ros2_arm_velocity_feedforward` (boolean). `s1_campaign` gains
   `OPTIONAL_FLAG_ARGUMENTS = ('ros2_arm_velocity_feedforward',)`. `check_s1_plan` accepts the flags of
   `FLAG_ARGUMENTS` plus any optional flag, and refuses a non-boolean optional value. `check_profiles` pins an
   optional flag like the others, an absent key pinning it off. `FLAG_ARGUMENTS` itself is unchanged, so plans v1 to
   v3 keep their identity and their behaviour: with any of them the flag is still refused (now by the pin).
2. **Driver.** The blanket refusal under an S1 plan becomes: refused unless the S1 plan pins
   `ros2_arm_velocity_feedforward: true`; a plan that pins it true also refuses a run without the flag (the pin).
   The other refusals (no ROS 2 control; together with `--arm-velocity-feedforward`) are unchanged, so a v4 plan
   must also keep `arm_velocity_feedforward: false`.
3. **S1 plan v4.** New file `configs/design/robot_packaging_native_line_hfix_s1_v4.json`: v3 plus
   `s1_campaign.flags.ros2_arm_velocity_feedforward: true` and new `id`/`lineage`. v3 stays as W5's record. As with
   v2 and v3, a v4 run needs its own cell PLC build generated from a v4 probe manifest; the native-line build and F1
   gates are the v3 ones (the key does not reach the native line).
4. **Coupled D1 run.** `setup/launch_m1ea_20261204.ps1` gains an opt-in `-Feedforward` switch that appends
   `--ros2-arm-velocity-feedforward`; without it the arguments are byte-for-byte the current ones. The PLC build v2
   stays valid: the flag changes no plan key and no PLC constant. A coupled run with it is a new series and a new
   M1e-a revision in the M1e-a smoke doc, declared there before it runs; it is not run here.

**Tests (offline).** The optional key: absent on v1 to v3, the flag refused with each; v4 differs from v3 only in
`id`, `lineage` and the key, passes `check_s1_plan`, admits the flag and refuses its absence; a non-boolean value is
refused; `FLAG_ARGUMENTS` unchanged; the launcher's default argument list unchanged.

### 9.1 Implementation

- `sim/materialflow/s1_campaign.py`: `OPTIONAL_FLAG_ARGUMENTS = ('ros2_arm_velocity_feedforward',)`; `check_s1_plan`
  requires every frozen flag, admits the optional one and refuses a non-boolean value or any other key;
  `check_profiles` pins the optional flag, absent meaning off. `FLAG_ARGUMENTS` is unchanged.
- `sim/materialflow/native_robot_cycle.py`: the S1 refusal now reads the plan's pin (after `check_profiles`).
- `configs/design/robot_packaging_native_line_hfix_s1_v4.json`: v3 plus the pin, new `id` and `lineage`.
- `setup/launch_m1ea_20261204.ps1`: opt-in `-Feedforward`. One addition beyond the declaration above, disclosed: with
  the switch the audit step also runs `setup/diag_d3_feedforward.py` on the coupled attempt (a reader only; it reads
  stored streams and starts nothing), so criteria 1 to 3 and 4' can be judged per carry on that run.
- Tests: `tests/test_m1ea_ros2_feedforward_admission.py` (new) and the updated wiring string in
  `tests/test_m1ea_ros2_feedforward.py`.

Not done here: no coupled run, no v4 PLC build, no S1 run. The D3 decision of the S1 prerequisites declaration ("no
feedforward on this path") is superseded only for a plan that pins the key (v4); v1 to v3 keep it.
