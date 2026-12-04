# Plan of the next steps — 9 November 2026

This plan orders the remaining work from sub-phase R to G0–G7, step by step, with a
gate, criteria and cost for each. It also says how to reproduce the testbed on
another machine, including a native **Linux host with an NVIDIA GPU**.

Every step keeps the working rules in the README:
- preregister a step before its gate runs;
- run each gate fresh;
- read it with an independent reader;
- keep failures, and answer them with a declared revision.

Each step below is outlined here and preregistered in full in its own report
before its gate runs.

## 1. Where we stand

| Gate | Qualified so far | Missing |
|---|---|---|
| G0 process rationale | Process graph, station purposes, reservation semantics; known design issues 1–6 in the [goal](GOAL_TESTBED_CLOSED_LOOP_V1_EN.md) | Design freeze after issues 1–6 are resolved |
| G1 wet loop | SLM-2b single and dual lines with recipe, CIP, filling and every protection switch ([RQ](scenarios/WET_NATIVE_REQUALIFY_SLM2B_20261104_EN.md), [DC1](scenarios/WET_NATIVE_DUALCIP_SLM2B_20261105_EN.md), [TR](scenarios/WET_NATIVE_TRIP_SLM2B_20261105_EN.md), [H](scenarios/WET_NATIVE_HIGH_TRIP_SLM2B_20261106_EN.md)) | Concentration/condensation; the mix-low chatter and the non-isolating recirculation pump |
| G2 discrete loop | Same bodies and lids through fill, cap, weigh, UR10, Q502 and GOOD/REJECT export ([F2](scenarios/NATIVE_CYCLE_F2_20261103_EN.md), [F2-R](scenarios/NATIVE_REJECT_PATH_F2R_20261104_EN.md)) | External empty-container ingress, supported external dock (issue 1), load path (issue 2) |
| G3 control and clock | Wet line under an IEC PLC, tick-locked ([P](scenarios/WET_PLC_PHASE_20261105_EN.md)) | Dry chain under PLC and ROS2; wet and dry on one clock; restart/epoch handling |
| G4–G7 | — | Everything |

## 2. Sub-phase R — dry-chain control through PLC and ROS2

**Goal.** The dry chain's robot cell is commanded by an IEC 61131-3 program, and the
UR10 moves through the actual ROS2/ros2_control path. Both are tick-locked to the
native physics, and every transaction is traced.

**Facts this plan rests on** (code map of 9 November):
- **How the cycle runs today.**
  - `sim/materialflow/native_robot_cycle.py` steps PhysX by hand at 1/120 s.
  - Seven Python state machines, about 1,100 lines, scan in-process at 0.05–0.1 s.
  - The UR10 adapter (`native_robot_loading.py`) plans a Cartesian path, interpolates
    it on a quintic profile and sets joint targets every frame itself. Its hardware
    record says `actual_ROS2_control: False`.
- **What Isaac Sim 6.2 offers.** The `isaacsim.ros2.control` extension hosts a
  standard ros2_control ControllerManager in-process, updated from the physics
  post-step.
- **Earlier ROS2 work.** It ran an external `ros2_control_node` asynchronously, in
  separate robot-cell prototypes only, and repeat runs varied.
- **Wall cost.** One full cycle takes about 65 min of wall time for about 500
  simulated seconds.

### R0 — Lockstep probe (development, done; not evidence)

`setup/probe_ros2_lockstep.py` loads the UR10 with the native cycle's dt, mount
and manual stepping, and activates a JointTrajectoryController in the in-process
ControllerManager. Evidence is in `outputs/ros2_lockstep_probe_20261109/`.

- **v1:** creating the `FollowJointTrajectory` action client *inside* Isaac crashed.
  The `control_msgs` type support failed to load (`0xc0000139`).
- **v2:** the action client lives in a separate process
  (`sim/materialflow/robot_motion_client.py`). Isaac sends a JSON request on
  `std_msgs/String` and holds physics until the client returns the controller's
  acceptance.
  - **Second run passed.** Both goals were accepted, with the acknowledgement back
    in 7.5–10.6 ms of wall time. The controller's per-frame position targets match
    the reference samples with **zero frames of lag**, within **6.0e-8 rad**
    (float32 rounding).
  - **First run crashed.** It hit an access violation inside `app.update()` while
    waiting for the controller-loading services, before any motion.
  - Repeatability is therefore untested, and the startup is not yet robust.

### R1 — UR10 through ROS2/ros2_control in the native cycle

**R1a. Robust startup (development).** Load and activate the controllers without
calling `app.update()` while the ControllerManager answers services. Candidates, in
order:
1. load them from the controller YAML with the timeline paused;
2. use the official `ROS2ControlManager` OmniGraph node;
3. run `spawner` in the external client process.

- **Exit criterion:** 10 of 10 probe starts succeed. Two separate runs give
  bitwise-identical per-frame target sequences (the `target_sequence_sha256` in each
  summary), with lag 0 and ≤ 1e-6 rad.

**R1a results (9 November, development; exit criterion not met).**
Every series is in `outputs/ros2_lockstep_probe_20261109/`; the series summaries
are in [`docs/evidence/ros2-lockstep-probe-20261109/`](evidence/ros2-lockstep-probe-20261109/).

| Series | Change | Starts that ran the motions | Distinct target sequences | Main failure |
|---|---|---:|---:|---|
| v1 | Paused load/configure; activation driven by physics steps | 4/10 | 1 | 5 crashes in `app.update()` after `timeline.stop()`, 1 at load |
| v2 | Loader: `controller_manager.spawner --inactive`, separate process; results written before teardown | 10/10 | 5 | Sequence followed activation step count (3–6); 5 teardown crashes |
| v3 | 360-step settle before activation; `unspawner` before teardown; `publish_robot_description=False` | 10/10 | 4 | Settled state bimodal (0 or 0.0517 rad/s); 4 crashes inside `Ros2ControlManager.teardown` |
| v4 | No physics before CM setup | 0/1 | — | CM hardware needs an active physics scene (stopped) |
| v5 | Fixed 8-update app-driven start (18 physics steps); fresh router per start; `os._exit(0)` after evidence | 8/10 | 3 | 1 load crash, 1 mid-run crash, 1 teardown crash |
| determinism v1, v2 | + PhysX enhanced determinism; + fixed backend-wait updates | 6/8 | 2–3 | 2 load crashes |

What is established:
- **The ROS2 command path works in lockstep.**
  - Load and configure through `spawner --inactive` while the timeline is paused.
  - Activate by stepping physics; it took exactly 3 physics steps from v3 on.
  - The external `FollowJointTrajectory` client is acknowledged in about 7.5 ms.
  - Every completed run has **zero frames of lag** and **≤ 6.0e-8 rad** against the
    reference.
  - Across runs the JTC targets agree to ≤ 3e-8 rad (float32 rounding).
- **Physics is deterministic within a starting state.** Runs that start from the same
  settled state are bitwise identical in targets and joint positions; enhanced
  determinism changes nothing.

What remains:
- **Crashes of `isaacsim.ros2.control` 0.1.6 on Windows.** Heap corruption
  `0xc0000374` occurred in 5 of the final 18 starts:
  - 3 while the CM creates a controller node at load;
  - 1 during the motions;
  - 1 at teardown.
- **The settled starting state is not unique.** It takes one of two or three
  exactly reproducible variants before activation (0 or 0.0517 rad/s). Over the
  motion the joint positions then differ by up to 0.009 rad. The source is not
  identified; one suspect is the CM's sim time, which arrives as `/clock` published
  asynchronously from `app.update()`.

**Options before R1b:**
- **(a)** Continue on Windows with a declared policy:
  - a crash before activation restarts the start, and the attempt is kept;
  - a crash during a run censors it, and it is rerun;
  - bitwise equality stays report-only, as R1c already declares.
- **(b)** Run this probe on a native Linux host first (L1). Linux is Isaac Sim's
  primary platform.
- **(c)** Keep isolating the settled-state variants: feed the CM's time base from
  the physics step instead of `/clock`.

**Decision (9 November): option (a).** The PI chose to continue on Windows under a
declared retry policy. Options (b) and (c) stay open as later work.

**Retry and censoring policy (declared before R1b/R1c runs).** It applies to every
ROS2-robot run from here on: development runs, preflight gates and gate runs.
- **What counts as an attempt.** One start of the cycle process, with a fresh Zenoh
  router and a fresh motion client. Each attempt writes into its own fresh output
  folder.
- **Which attempts are retried.** Only an attempt that ends with neither
  `result.json` nor `failure.json` is retried. This covers a native crash (for
  example heap corruption `0xc0000374` or an access violation) and a hang stopped
  by the launcher's wall timeout.
  - **Crash before activation:** the last stage in `ros2_control_startup.json` is
    before `activated`. This is a startup failure, and the attempt is restarted.
  - **Crash after activation:** the run is censored and rerun from the start.
- **Which attempts are final.** An attempt that writes `result.json` or
  `failure.json` is final, whatever its verdict. A scientific failure is never
  retried.
- **Refusals (added after `r1c_v1`).** A Python refusal before the scene exists,
  such as an admission check, is also final and is not retried. It is not a
  platform crash.
- **Limits.** At most 3 attempts per run. If all 3 crash, the run is reported as
  blocked by the platform, not as a pass.
- **Record.** Every attempt is kept, with its exit code and last stage. The report
  gives the attempt count and where each crash happened.

**R1b. Adapter mode `ros2_control` in `native_robot_loading.py`.**
- Planning (IK, Cartesian path, quintic timing) stays in the adapter. It samples
  the path at the physics frames and sends one request per motion, with a start
  stamp 0.25 s ahead. Physics waits for the acknowledgement.
- The adapter stops calling `set_dof_position_targets`; the JTC writes the targets.
- `motion_done` keeps its current physical definition (FK pose error plus encoder
  velocity) and does not use the action result.
- The hardware record states `actual_ROS2_control: True`.
- The wall cost of each motion request is reported.

**R1b design details (declared 9 November, before any R1b run).**
- **Selection.** The cycle driver gets `--robot-control ros2_control`; the default
  stays `native_motor_targets`. The mode is written into the transfer plan in the
  manifest, so readers can see it.
- **Startup comes before the plant clock.** The startup sequence is R1a v5 plus the
  determinism changes (fixed 30-update backend wait, paused CM setup without
  `/robot_description`, `spawner --inactive`, 360 settle steps, activation driven by
  physics steps).
  - It runs after the 8-update app-driven start and before the three clock checks.
  - The plant's time origin is taken after it. So the cycle starts after about 3 s
    of extra, uncontrolled rest of the whole scene, which the in-process F2-R run
    did not have.
- **Request form.**
  - The request is decided at frame F. The start stamp is t(F) + 30 frames (0.25 s).
  - Point 0 is the JTC's current command, which is the previous request's
    reference at F, or the activation hold for the first request. Points 1…n are
    the in-process quintic samples.
  - Before the start stamp, the JTC therefore holds exactly.
  - Every motion begins 0.25 s later than in process, and `motion_done` shifts with
    it.
- **Actuation timing.** The JTC writes its target in the physics post-step, so the
  target read after step r drives step r+1. The in-process adapter set it before
  step r. This adds one frame of actuation delay.
- **Fault hold.** On a fault, the adapter sends the same request form with the held
  pose. F2-R does not exercise this path.
- **Teardown.** After every output is written and closed, the process ends with
  `os._exit`, skipping `Ros2ControlManager.teardown` and app close. The R1a crash
  history is the reason.
- **Trace.** The adapter records:
  - per frame, the articulation's targets and its own reference sample, in
    `ros2_control_trace.jsonl.gz`;
  - per request, the send time, acknowledgement, result and wall cost, in
    `ros2_requests.json`;
  - the startup stages, in `ros2_control_startup.json`.
- **Reader revision.** In F2-R's cycle reader, the `explicit_limited_scope` check
  required `actual_ROS2_control is False`. It now requires the value to equal the
  manifest's declared robot control mode. The other 28 checks are unchanged.
- **Admission gates.** The robot-path and idle-fixture gates are source-matched, so
  they must be rerun in ros2 mode on the final sources. Their readers are unchanged.

**R1b development smokes (9 November; short ros2-mode path preflights, no credit).**
They are in `outputs/ros2_robot_cycle_20261109/dev_smoke_v*`; launcher
[`run_ros2_robot_cycle.py`](../setup/run_ros2_robot_cycle.py), ROS2 reader
[`audit_ros2_robot_trace.py`](../setup/audit_ros2_robot_trace.py).

| Smoke | Change | ROS2 reader | Finding |
|---|---|---|---|
| v1 (40 s) | First R1b build | 6/7 | Before each start stamp, the targets drifted by up to 8.1e-6 rad toward point 0 |
| v2 (25 s) | First hold taken from the target readback | 6/7 | Unchanged: the JTC blends from the *measured* state, not from its last command |
| v3 (25 s) | `open_loop_control: true` (the JTC starts from its last command) | **7/7** | Largest target deviation 1.2e-7 rad; acknowledgement median 13 ms |

Every start reached activation, with no crash in 3 of 3. Two declared design changes
follow from these smokes:
- the first request's point 0 is the target read back just before the request;
- the JTC runs with `open_loop_control: true`.

**First ros2 preflight, `path_preflight_r1` (sources `8e598c5`; preserved, not
admitted).**
- **The run.** It passed on its first attempt: exit 0, 32 min. The idle-fixture
  reader and the ROS2 reader both passed.
- **The robot-path reader errored** with `KeyError('name')`, so the gate gives no
  verdict. Both readers that rebuild `motion_done` from `robot_motion_events.json`
  assume two things:
  - every entry is a motion start;
  - the entry's frame is the frame the motor starts moving.

  The adapter broke both: it appended a separate `ros2_motion_requested` entry, and
  the motor starts 0.25 s after that frame.
- **Fix (adapter only; readers unchanged).** No extra entry. The motion-start entry's
  `frame` becomes the ROS2 start frame, and the decision frame is kept as
  `decided_frame`. The ROS2 reader now checks that start frame = decision frame + 30
  instead of counting the extra entries.

| Smoke | Result |
|---|---|
| v4 (25 s, 1 attempt) | Startup failure: access violation inside `Ros2ControlManager.setup`, before activation (the known platform crash); preserved |
| v5 (25 s, up to 3 attempts) | First attempt final. ROS2 reader 7/7. The robot-path reader's motion readback rebuilds `motion_done` exactly (8/8); only its full-sweep checks fail, as a 25 s run must |

The gate is rerun as `path_preflight_r2` on these sources.

**R1 result (10 November): Gate R1 PASSES** on the native Windows platform under the
retry policy. See [the gate report](scenarios/ROS2_ROBOT_GATE_R1_20261109_EN.md).
- **Gate run.** `r1c_v2`: attempt 1 was a startup crash; attempt 2 was final.
- **Readers.**
  - Cycle reader v2: 29/29.
  - Recording reader: PASS.
  - ROS2 reader: 7/7. All 37 requests were answered `SUCCEEDED`, and the per-frame
    target error was at most 1.2e-7 rad.
- **On the way:**
  - `r1c_v1` was refused at admission: the native-line sources had changed since
    F1 v5.
  - F1 v6 re-admitted the unchanged build on today's sources.
  - The launcher now treats such a refusal as final.
- **Next.** R2 (the cell supervisor on the IEC PLC) starts with its R2-0 network
  check.

**R1c. Gate R1: the F2-R cycle (one GOOD, one REJECT order) with the ROS2 robot
path.** Preregistered.
- **Criteria:**
  - F2-R's 29 reader checks, unchanged.
  - A new ROS2 trace reader. Every motion must be one request → acknowledgement →
    result with matching token. Its start stamp must lie after the acknowledgement
    in sim time, and no request may go unanswered.
  - Each frame's JTC target equals the adapter's reference sample within 1e-6 rad.
- **Report only:** bitwise comparison with the in-process F2-R run, wall cost.
- **Cost:** about 70 min of wall time per run, plus a reference.

### R2 — Cell supervisor on the IEC PLC

**Scope.** `CellControl` (handling and unload), `ProofControl` (Q502) and
`OutboundControl` at 0.05 s: the controllers that command the robot. Belts, filler,
capper and weighing stay in Python during R and move later, in R4.

**R2-0. Network path (blocker check, first).**
- OpenPLC runs in Linux, so in the Windows deployment it runs in the WSL distro.
  Isaac runs on Windows and must reach Modbus/TCP inside WSL.
- WSL's mirrored networking failed on 6 November and fell back to "None".
- Check NAT localhost forwarding, or a Windows-side port proxy.
- On a Linux host this step is void: both run natively.

**R2-0 result (10 November): the path exists, through a byte relay.**
- **State.** Mirrored networking still fails (`CreateVm/ConfigureNetworking
  0x8007054f`) and WSL falls back to networking mode None. The distro's own loopback
  works.
- **Relay.** [`wsl_stdio_relay.py`](../sim/materialflow/wsl_stdio_relay.py) carries
  the unchanged Modbus/TCP byte stream over the standard streams of `wsl.exe` to
  `127.0.0.1:<port>` inside the distro. It is transport only: no parsing, merging
  or logic. On Linux, or with working WSL networking, it is not used.
- **Probe v1** ([`probe_wsl_stdio_relay.py`](../setup/probe_wsl_stdio_relay.py)):
  2,000 binary frames with every byte value, 0 mismatches. Round trip: median
  0.30 ms, p99 0.63 ms, maximum 1.99 ms.
- **Real session:** 500 read/write pairs against the official OpenPLC runtime (the
  plan-P build) inside WSL, all answered; 0.63 ms per pair.
- `.wslconfig` is left unchanged; it is the whole machine's WSL configuration.

**R2a. Image design.**
- Replace string item IDs and dictionaries with fixed slots: lanes A/B, station
  slots, and integer tag codes mapped by the adapter.
- Keep float set-points as LREAL in 2^-40 fixed point, as in plan P.
- Freeze the register map, using a separate port such as 15204.

**R2a design (declared 10 November, before any R2 PLC run).**
- **Scope revision.** The PLC program `RobotCellControl` holds:
  - `CellControl`: the loading control (`InspectHandlingControl`), the unloading
    control (`UnloadControl`) and the order sequencing;
  - `ProofControl` (Q502);
  - the cycle driver's cell glue: the fixture-parked test, the proof request, and
    the proof reset between orders.

  `OutboundControl` stays in Python for R2. Its core is the `DryChainController`
  zone transport that the inbound chain also uses, so it moves with the belts in
  R4. It remains what it is today: the receiving party of the cell's sequenced
  requests. The inbound transport endpoint stays in Python for the same reason.
- **Identities.** Body `Xnnn` → code 1000·lane + nnn + 1 (A = 1, B = 2); lid
  `L` + body → the same code. The order of codes equals the order of the strings.
  The adapter refuses any other identity.
- **Tokens and faults.** A motion token is (kind, state, item); the adapter rebuilds
  the exact token string the Python controllers would send. A fault is (code,
  state, reason code), rebuilt to the exact Python string.
- **Input image** (one simulated scan, 0.05 s): tick; the ready bodies (code and
  gross mass); the handling instruments; the Q502 instruments; the two outbound
  entry readings; the outbound receiver claim; the last outbound and inbound
  replies. Floats are 2^-40 fixed point, as in plan P.
  - The image exceeds one Modbus write (123 registers). It is written in parts,
    with the request register last; the PLC acts only on a new request. The
    adapter C file accepts partial writes inside the image for this reason.
- **Outputs.** The handling command, the Q502 command, at most one inbound message
  and one outbound request per scan, and status words. The pull-force and gantry
  targets leave as 2^-40 fixed point, rounded by IEC `LREAL_TO_LINT` (half away
  from zero); the plant receives the decoded value.
- **Declared timing change.** An inbound-transport denial reaches the PLC one scan
  later than in Python (same scan there). With no denial, nothing changes.
- **Twin witness.** The unchanged Python controllers, with the driver glue copied,
  are fed the dequantized image. Their encoded outputs must equal the PLC's on
  every scan.
  - In closed loop a mismatch latches a hold, ends the run with `failure.json` and
    fails it.
  - Records in the Python format (summaries, events, reservations) are written
    from the twin, and only for scans whose images were equal. The commands sent
    to the robot and the fixture are always decoded from the PLC.
- **Clock.** Req/Ack and the tick echo as in plan P. A missing or repeated tick
  latches the safe state: cell hold command, Q502 `hold_all`, fault code.
- **Port** 15204, through the R2-0 relay on Windows.

**R2b revision (declared before use).** The R1c gate run (`r1c_v2/attempt_2`)
already records every scan's controller inputs and outputs, with the Python
controllers in command. Its streams become the twin trace; no new run is needed.
- **Admission.** The extracted trace is admitted only if the unchanged Python
  controllers, fed the extracted unquantized images, reproduce every recorded
  command and message exactly.

**R2b. Twin trace (development).** One native F2-R cycle with the Python controllers
records every scan's input image and command output.

**R2b result (10 November): admitted.**
[`extract_cell_twin_trace.py`](../setup/extract_cell_twin_trace.py) rebuilt 10,194
scans from `r1c_v2/attempt_2`.
- **Unquantized:** the twin reproduced every recorded handling command, Q502
  controller summary and message (4 inbound, 4 outbound) with 0 mismatches.
- **Quantized (report only):** commands and messages unchanged. Differences appear
  only in the reported maximum relative lid displacement (about 4e-13 m) and in
  the quantized gross mass carried by the outbound requests.

**R2 implementation (development, 10 November).**
- [`RobotCellControl.st.in`](../plc/robot_cell/RobotCellControl.st.in) is the
  template. [`gen_cell_plc.py`](../setup/gen_cell_plc.py) fills in the frozen plan
  constants, computed with the controllers' own float arithmetic, and writes
  `RobotCellControl.st` and `plan_constants.json`.
- The program is compiled by the pinned STruC++ with no warnings and linked against
  the pinned, unmodified OpenPLC runtime with
  [`modbus_io.c`](../plc/robot_cell/modbus_io.c), which accepts partial image
  writes.
- Module: [`cell_plc.py`](../sim/materialflow/cell_plc.py). `InspectHandlingControl`
  moved verbatim into `inspect_handling.py` so that the twin runs outside Isaac;
  `native_q502.py` re-exports it.
- **Development replays (no credit):**
  - `dev_replay_v1`: all 10,194 scans with 0 mismatches. 32 distinct command
    states and 18 Q502 states were visited. 10.0 ms of wall time per scan, which
    is the PLC task interval.
  - `dev_gap_v1` and `dev_repeat_v1`: the safe latch held.

**R2c. Gate R2-P1: open-loop differential replay.** Preregistered 10 November:
- **Inputs:** trace `r2b_trace_v1` (rows sha256 `d07d07fa…`), build `plc_build_v1`
  and the committed sources. Each step runs once, fresh: `r2c_replay`, `r2c_gap`,
  `r2c_repeat`, with the checker
  [`check_cell_plc_replay.py`](../setup/check_cell_plc_replay.py).
- **Pass criteria:**
  - every scan acknowledged with its own tick echo;
  - 0 mismatches on every compared output field (commands, messages and the status
    image);
  - the rebuilt handling command, Q502 command and messages equal the twin's;
  - in both fault runs, the latched safe state holds for 20 scans.

**R2c result (10 November): Gate R2-P1 PASSES** (sources `9d27783`).
- **`r2c_replay`:** 10,194 of 10,194 scans acknowledged with their own tick echo,
  0 output mismatches and 0 rebuilt-command mismatches. The 4 inbound messages and
  4 outbound requests are equal. 10.0 ms of wall time per scan.
- **`r2c_gap` and `r2c_repeat`:** after 200 clean scans the tick was skipped or
  repeated. The PLC latched the safe state and held it for 20 scans: robot command
  fault `plc_safe_latch`, no motion, Q502 `hold_all` and fine axis `HOLD`, no
  messages.
- The ST program runs on OpenPLC v4 and is served the recorded images tick by tick.
- **Criteria:**
  - zero command-image mismatches;
  - equal records;
  - safe latch on a clock gap.

**R2d design and smokes (declared 10 November, before the admission preflight).**
- **Selection.** The cycle driver gets `--cell-control plc_iec` and
  `--cell-plc-build`; the default stays `python`. The manifest and the result record
  `cell_control` and `actual_PLC_cell_control`. The transfer plan is unchanged,
  because the PLC refuses plans whose hashes differ from its build constants.
- **Loop.** [`cell_plc_loop.py`](../sim/materialflow/cell_plc_loop.py) starts the
  runtime through [`own_cell_plc.py`](../setup/own_cell_plc.py) inside WSL; it stops
  when the cycle process's pipe closes. At every handling scan:
  1. The outbound step runs first. Its claims and its replies from the previous
     scan go into the image.
  2. One PLC transaction follows.
  3. The decoded PLC commands go to the Q502 fixture and the robot; the decoded
     messages go to the inbound and outbound endpoints.

  The robot's source-beam instrument uses the PLC's own loading lane.
- **Divergence.** Any twin mismatch, rebuilt-command mismatch, tick-echo error or
  safe latch raises at once. The run ends with `failure.json`.
- **Trace.** `cell_plc_trace.jsonl.gz` logs each scan's written registers, output
  image, decoded commands and messages; `cell_plc_summary.json` holds the totals.
  [`audit_cell_plc_trace.py`](../setup/audit_cell_plc_trace.py) is the PLC trace
  reader (11 checks).
- **Development smokes (40 s, unadmitted, no credit):**
  - **v1** hung at start. `wsl.exe` wrote its UTF-16 notice into the owner's merged
    output, and a stray NUL byte hid the `READY` line. Fix: the owner's stderr goes
    to its own file. Preserved.
  - **v2:** HOME → IDLE under PLC command. 800 scans, 0 mismatches, 8.1 ms mean
    exchange (13.9 ms maximum). PLC reader 11/11.
- **Admission.** The cycle sources changed, so `path_preflight_r3` (ros2 mode, the
  unchanged admission sweep) is rerun on these sources with its unchanged readers.
  Steps are in [`launch_r2d_20261110.ps1`](../setup/launch_r2d_20261110.ps1).

**Admission result, `path_preflight_r3` (sources `7fb30ba`).**
- **Attempts.** Attempt 1 was a startup failure (the known platform crash);
  attempt 2 was final.
- **Admission readers:** the robot-path reader and the idle-fixture reader both
  pass. These are the two the driver enforces.
- **ROS2 trace reader: 6/7, failed.** On one frame of 34,188 (frame 10092, near the
  end of `U_DEPART`), the JTC target equals the previous frame's reference sample,
  2.9e-4 rad from its own. It is back on the reference at the next frame. The
  controller's command stalled for exactly one physics frame, a timing hiccup of
  the in-process ControllerManager update. No PLC is involved: the preflight runs
  the Python admission sweep. R1's runs (about 95,000 checked frames) never showed
  it.
- **Declared handling (before the gate run).**
  - The preflight is admitted on its two admission readers.
  - The stall is preserved as a platform finding of the `isaacsim.ros2.control`
    path. Its source stays open (compare R1a option (c), a physics-step time
    base).
  - The ROS2 reader stays a full, unrelaxed criterion of gate R2-P2. If the stall
    recurs in `r2d_v1`, the gate fails.

**R2d. Gate R2-P2: closed loop.** Preregistered: run `r2d_v1` under the R1 retry
policy, with the R1c arguments plus `--cell-control plc_iec`. It passes only if all
of these pass:
- the cycle reader v2, frozen and unchanged (29 checks);
- the recording reader, frozen;
- the R1 ROS2 trace reader (7 checks);
- the PLC trace reader (11 checks).

Report only: the comparison with `r1c_v2` (Python cell) and the wall cost.

**R2 result (10 November): Gate R2-P2 PASSES.** See
[the gate report](scenarios/PLC_CELL_GATE_R2_20261110_EN.md).
- **Run.** `r2d_v1`: attempt 1 was final, 71.1 min of wall time.
- **Readers.**
  - Cycle reader v2: 29/29.
  - Recording reader: PASS.
  - ROS2 reader: 7/7, with the target at most 1.2e-7 rad from the reference.
  - PLC trace reader: 11/11. 10,194 transactions with 0 mismatches; mean exchange
    8.2 ms.
- **Report only.** The commands and joint states equal `r1c_v2` at every scan.
- **Next.** R3, the PLC → ROS2 handoff without the Python adapter's decision.
- The PLC drives the robot cell in the native F2-R cycle, with the robot still on
  the R1 ROS2 path.
- **Criteria:**
  - the F2-R reader;
  - a PLC trace reader: every scan acknowledged, every command change one
    transaction;
  - the R1 ROS2 trace reader.
- **Report only:** equality with the Python-controlled run.

### R3 — PLC to ROS2 handoff

- The PLC's motion command becomes the ROS2 request through a declared bridge, with
  no Python decision in between.
- **Gate:** one F2-R cycle with all three traces (plant, PLC, ROS2) joined on the
  physics clock.

**R3 design (declared 10 November, before any R3 run).**
- **Python decisions found between the PLC and ROS2.** In the Isaac process, the
  robot adapter makes four decisions:
  1. it chooses each motion's target pose (lane and route lookup);
  2. it plans the IK and the Cartesian or joint path, the quintic timing, and the
     hold point;
  3. it starts the fault hold;
  4. it starts the startup HOME motion itself, at initialization, with no PLC
     command.
- **Bridge: a robot job server.** [`robot_job_server.py`](../sim/materialflow/robot_job_server.py)
  is a separate ROS2 process (plain rclpy in the Pixi runtime, no Isaac). It
  replaces the R1 motion client in this mode and keeps the client's trace format
  and its acknowledgement and result topics.
- **What Isaac does each scan.** It forwards the PLC's raw command words to the
  server, together with:
  - the measured joint positions;
  - the frame calibration (world root and grasp tip, once measured);
  - the activation hold.

  Physics waits for the server's reply, sent every scan.
- **What the server decides.** It decodes the PLC words itself. The motion
  catalogue in [`robot_jobs.py`](../sim/materialflow/robot_jobs.py) then turns
  each new PLC motion token, or the first fault, into exactly one
  `FollowJointTrajectory` goal. The catalogue moves the adapter's target, path and
  timing rules verbatim, and it keeps the R1b request form.
- **What stays in Isaac:** instruments only (joint encoders, FK pose error,
  `motion_done` against the job's declared goal, jaw strokes and loads) and the
  gripper I/O (the PLC grip mode applied to the tool).
- **Declared change.** HOME now starts from the PLC's first HOME command, decided
  at the first scan (frame 6), not at initialization (frame 0). Every later event
  shifts by 6 frames, so equality with R2d is report-only.
- **Selection.** `--robot-jobs plc_bridge` requires `--cell-control plc_iec` and
  ROS2 control. The transfer plan is unchanged, so the PLC's plan hashes still
  hold. The manifest records `robot_job_bridge`.
- **Gate R3.** One F2-R cycle (`r3_v1`, R1 retry policy). It passes only if all of
  these pass:
  - the cycle reader v2 (29 checks);
  - the recording reader;
  - the ROS2 reader (7 checks);
  - the PLC trace reader (11 checks);
  - a new job reader that joins the plant, PLC and ROS2 traces on the physics
    frame:
    - every PLC scan forwarded once, with bitwise-equal words;
    - one job exactly for each new PLC motion token, or the first fault, and no
      other job;
    - each job decided at its PLC transaction frame and started at that frame plus
      30;
    - each job's points recomputed bitwise from the logged inputs alone;
    - the robot instrument reporting the job's token from the frame after its
      decision. Its row for frame F is read before F's scan, which development
      smoke v1 showed.
- **Admission.** The adapter and driver sources change, so the admission preflight
  is rerun (`path_preflight_r4`).

**R3 path to the gate (10 November).**
- **Development.**
  - The offline catalogue replay on `r2d_v1` reproduced all 36 non-HOME jobs
    bitwise.
  - Smoke v1 passed the job, ROS2 and PLC readers. The job reader's instrument
    check was off by one frame: the instrument row of frame F is read before F's
    scan. This was fixed before freezing.
- **`path_preflight_r4`:** attempt 1 was final; the robot-path, idle and ROS2
  readers all pass.
- **`r3_v1`: no verdict, preserved.**
  - Attempt 1 was a startup failure; attempt 2 was final.
  - The ROS2, PLC and job readers and the recording reader pass. The frozen cycle
    reader **errored** with `KeyError('')` in its motion readback, which assumed a
    known motion token on every frame. Under the declared R3 change the first six
    frames precede the PLC's HOME and carry none.
  - I should have caught this before the run.
- **Declared reader revision v3** (`robot_motion_readback.py`). An empty token is
  allowed only before the first motion, and those frames must report
  `motion_done = False`. Nothing else changes.
  - **Regression:** on `r1c_v2` and `r2d_v1`, v3 gives 29/29 with every other
    field identical.
  - **Report only:** `r3_v1` read with v3 gives 29/29.
- **Gate rerun `r3_v2`.** The criteria are unchanged, with the cycle reader at v3.
  Only `r3_v2` can pass gate R3.

**R3 result (11 November): Gate R3 PASSES** (`r3_v2`, attempt 1 final, 71.6 min).
See [the gate report](scenarios/ROBOT_JOB_BRIDGE_GATE_R3_20261110_EN.md).
- **Readers.** Cycle 29/29 (reader v3), recording PASS, ROS2 7/7, PLC 11/11, job
  7/7.
- **Jobs.** 37 jobs, each recomputed bitwise and received by the JTC unchanged.
- **Next.** R4: the remaining dry controllers (belts, filler, capper, weighing,
  transport) to IEC, by replay and then closed loop.

### R4 — Remaining dry controllers

- Move belts, filler, capper and weighing to IEC in the same way: replay, then
  closed loop.

**R4 staged design (declared 16 November, before any R4 run).**
- **What remains in Python.** About 600 lines of controller logic:
  - two cappers (`CapControl`, 0.05 s);
  - two fillers (`FillerControl`, 0.1 s);
  - two weighers (`WeighControl`, 0.1 s);
  - the inbound zone transport (`HandlingDryChain`: 32 zones with positioners,
    reservations, receipt messaging and the cell's endpoint, 0.1 s);
  - the outbound control (`OutboundControl`: a second zone transport plus the
    robot receiving book, 0.05 s).
- **Driver glue that decides from controller state.** Three pieces:
  - the capper's exit-beam tag hold uses the capper's `DONE` state;
  - capper availability uses the capper state and image;
  - the PICK availability comes from the robot's workspace instrument.

  The glue moves into the PLC with its controllers.
- **One runtime, several transactions.** OpenPLC allows one runtime per distro,
  so all dry control shares one program. It is organised as separate transaction
  blocks, each with its own request, acknowledgement and tick check, served where
  the driver steps that controller today:
  - **C:** cell plus outbound, 0.05 s, in the handling scan;
  - **K:** the cappers, 0.05 s;
  - **S:** the transport, fillers and weighers, 0.1 s.

  The R2 cell logic is unchanged, but its register map changes, so gate R2-P1 is
  rerun as a regression.
- **Stages.**
  - **R4-0, trace.** The driver gets `--dry-trace`. It records, in call order,
    every call to these controllers (the arguments after glue, the raw glue
    inputs, the returns) and every endpoint message.
    - One development-unadmitted run in the R3 configuration provides the twin
      trace.
    - Admission: the unchanged Python controllers, replaying the call log,
      reproduce every recorded return.
  - **R4a.** Stations (cappers, fillers, weighers) ported to IEC. Gate R4a-P1 is a
    replay with 0 mismatches.
  - **R4b.** Inbound and outbound transport ported. Gate R4b-P1 is a replay with
    0 mismatches.
  - **R4c.** Closed loop with every dry controller on the PLC. Gate R4-P2 requires
    the cycle, recording, ROS2, PLC (extended to all blocks) and job readers.
- **Identities in the image.** Item identity sets (present, seated, stopped and so
  on) become bitmasks over the 18 body codes; lids become codes as in R2.

**R4-0 result (16 November): admitted.** `trace_v1` ran in the R3 configuration
with `--dry-trace`, development-unadmitted; attempt 1 was final and both orders
were exported.
- **Calls replayed.** [`check_dry_trace.py`](../setup/check_dry_trace.py) replayed
  61,086 controller calls through fresh, unchanged controllers: 0 return
  mismatches and 0 glue mismatches.
- **Calls by controller:** cappers 2 × 10,196; outbound 10,196; weighers, fillers
  and inbound 5,098 each; endpoints 4 + 4.

**R4 implementation (development).**
- **Program.** [`gen_dry_plc.py`](../setup/gen_dry_plc.py) assembles
  `DryLineControl.st` from:
  - the R2 template, with its function blocks verbatim and its program statements
    lifted unchanged into block C;
  - the new [`Stations`](../plc/dry_line/Stations.st.in),
    [`Transport`](../plc/dry_line/Transport.st.in) and
    [`Outbound`](../plc/dry_line/Outbound.st.in) function blocks;
  - the [program template](../plc/dry_line/DryLineProgram.st.in).
- **Register map.** [`dry_io.py`](../sim/materialflow/dry_io.py) generates the map
  for both the ST and the Python side: 519 input words, 132 input LINTs, 300 output
  words, 162 output LINTs, on port 15205.
- **Twin.** [`dry_plc.py`](../sim/materialflow/dry_plc.py) holds the twin, the
  encoders and the client.
- **Build.** No compiler warnings. Two expression forms were rewritten for the
  C++ backend: `NOT` of an OR'd comparison, and the partial-write chunking (whole
  LINTs per write).
- **Development replays:**
  - `dev_replay_v2`: 19,941 mismatched transactions. Stale slots beyond the active
    count were published after compaction; a status-encoding fix followed.
  - **`dev_replay_v3`:** 25,490 transactions (K 10,196, C 10,196, S 5,098), 0
    mismatches. The twin finished both orders.
  - `dev_gap_v1` and `dev_repeat_v1`: the latch held.
- **Revision.** R4a-P1 and R4b-P1 are merged into one replay gate, R4-P1. The
  stations, the transport and the cell live in one program, and one replay covers
  all three blocks.
  - R2-P1 as a regression is subsumed by it: the lifted cell statements are
    compared on every block-C transaction, against the same twin criteria.

**Gate R4-P1 (preregistered 16 November).**
- **Inputs:** trace `trace_v1/attempt_1` and build `plc_build_v1` on the committed
  sources.
- **Runs:** `r4p1_replay`, `r4p1_gap`, `r4p1_repeat`, with
  [`check_dry_plc_replay.py`](../setup/check_dry_plc_replay.py).
- **Pass criteria:**
  - every transaction acknowledged with its own block and tick;
  - 0 mismatches on every compared output field, after every transaction;
  - in both fault runs, the latch holds for 20 block-S transactions.

**R4-P1 result (16 November): PASS** (sources `3552c69`).
- **`r4p1_replay`:** 25,490 of 25,490 transactions acknowledged with their own
  block and tick, 0 mismatches. 10.1 ms per transaction.
- **`r4p1_gap` and `r4p1_repeat`:** the latch held for 20 block-S transactions.

**R4c design and smoke (declared 16 November, before the admission preflight).**
- **Selection.** `--cell-control plc_dry` puts every dry controller (cell,
  outbound, cappers, fillers, weighers, inbound transport) on the dry-line PLC.
  - [`dry_plc_loop.py`](../sim/materialflow/dry_plc_loop.py) serves block K after
    both cappers' instruments are read, block C in the handling scan, and block S
    in the macro scan.
  - The owner is [`own_dry_plc.py`](../setup/own_dry_plc.py); in this mode the job
    server reads the cell's words from block C.
- **What the plant receives.** Every command (robot, Q502, cappers, fillers, feed,
  inbound and outbound belts) is decoded from the PLC.
  - Belt speed targets arrive as their 2^-40 decoded value, for example 0.04 m/s
    within 1e-13.
  - The robot adapter gets `pick_candidates`: the single body at each pickup pose,
    the geometry `robot.image` uses. The PLC builds the ready bodies from it and
    its own weigh claims.
  - The twin's controllers serve the Python-format logs, certified at every
    transaction.
- **Build `plc_build_v2`.** The program text is identical to v1 (R4-P1). The plan
  hash now excludes the two run limits the driver writes into the plan
  (`maximum_simulation_s`, `maximum_wall_s`).
- **Smoke `dev_closed_smoke_v1`** (40 s, attempt 1 final):
  - K 800, C 800 and S 400 transactions, 0 mismatches; mean exchange 16.3 ms;
  - the new dry-line PLC reader
    ([`audit_dry_plc_trace.py`](../setup/audit_dry_plc_trace.py)) 12/12;
  - the job reader and the ROS2 reader pass.
- **Job reader revision.** When the dry trace exists, the PLC words come from
  block C. Regression on `r3_v2`: still passes.

**Gate R4-P2 (preregistered).**
- **Admission:** `path_preflight_r5` on the final sources, with its unchanged
  readers.
- **Gate run:** `r4c_v1` under the R1 retry policy
  ([`launch_r4_20261116.ps1`](../setup/launch_r4_20261116.ps1)).
- **Pass criteria (all must pass):**
  - cycle reader v2/v3 (29 checks);
  - recording reader;
  - ROS2 reader (7);
  - dry-line PLC reader (12);
  - R3 job reader with the dry revision (7).
- **Report only:** the comparison with `r3_v2` and the wall cost.

**`path_preflight_r5`: not admitted, preserved.**
- **What happened.** Attempt 1 raised `RuntimeError('spawner exit 1')`: the
  ros2_control spawner failed in `cm_setup`, before activation, with no cycle
  physics. The driver wrote `failure.json`, so under the letter of the retry
  policy the attempt was final.
- **Retry-policy amendment (declared before the gate).** A `failure.json`
  written while the ROS2 startup had not reached `activated` is a platform
  startup failure, retried like a crash. It is recorded in the series as
  `startup_exception`.
  - The launcher implements it in
    [`run_ros2_robot_cycle.py`](../setup/run_ros2_robot_cycle.py).
  - Attempts that reached activation are unchanged.
- **Next.** `path_preflight_r6` is a fresh preflight on the same sources, and the
  admission for R4-P2.

**`path_preflight_r6`: admitted.** Attempt 1 was final; the robot-path, idle and
ROS2 readers all pass.

**`r4c_v1`: failed, preserved.** The witness stopped the run at frame 32,790
(273 s, A000's outbound `reserve_original_body`). Up to then, 13,662
transactions ran with equal output images.
- **What the twin comparison found.** The PLC's output image equalled the twin's
  (`diff {}`), but the rebuilt-message comparison failed.
- **Cause.** The outbound request's gross mass leaves the PLC image as 2^-40
  fixed point. The twin's message carries the weigher's exact mean, which the PLC
  also used internally.
  - In R2 the gross mass entered already quantized, so this never arose.
  - The R4-P1 replay compared encoded outputs only.
- **Declared fix.** [`dry_plc_loop.py`](../sim/materialflow/dry_plc_loop.py)
  compares that field at 2^-40, as it already does for the Q502 floats. No
  control logic changes.
- **Next.** The gate reruns as `r4c_v2` on the corrected sources. The cycle
  sources change (`dry_plc_loop.py`), so `path_preflight_r7` is rerun first.

**R4 result (17 November): R4 PASSES.** See
[the gate report](scenarios/DRY_LINE_PLC_GATE_R4_20261116_EN.md).
- **`r4c_v2`.** Attempt 1 was final, 76.9 min of wall time.
- **Readers.** Cycle 29/29, recording PASS, ROS2 7/7, dry-line PLC 12/12, job 7/7.
- **Report only.** Identical to `r3_v2` at every scan.
- **Sub-phase R is complete.** The dry chain is commanded by the IEC PLC and
  the UR10 moves through ROS2. Next is phase C, wet and dry on one clock.

## 3. Phase C — wet and dry chains on one clock (completes G3)

- **C1. Common clock.** Run the native wet owner (0.1 s ticks) and the Isaac physics
  (1/120 s) as one coordinator.
  - Each wet tick is 12 physics frames; the wet plant advances only when the dry
    side has finished its frames, and vice versa.
  - The F2 bridge (`NativeLineBridge`) becomes a tick-locked participant instead of
    a replay.
- **C1 findings and design (declared 17 November, before any C run).**
  - **Already true.** Since F2, the native line worker advances the OpenModelica
    plant exactly one 0.1 s tick per Isaac macro scan (12 physics frames). The
    driver refuses a clock difference above 1e-7 s, so the bridge is already a
    tick-locked participant, not a replay.
  - **What is missing.**
    - The wet controller in the coupled cycle is still the Python `RecipePLC`
      inside the worker; plan P's IEC program was qualified only standalone.
    - There is no single causal trace joining wet and dry control.
  - **One runtime, two Modbus plugins.** OpenPLC allows one runtime per distro,
    so the wet program joins the dry program in one plant program,
    `PlantControl`.
    - The R4 dry program is reused as generated.
    - Plan P's `WetLineControl` is lifted verbatim as a second, independent
      request channel. Its variables are prefixed `W_` and its located I/O is
      offset (%IW600, %IL200, %QW400, %QL200).
    - A second build of the same adapter source, with offset and port macros,
      serves it on port 15206. The plan-P client is reused unchanged except for
      the port.
  - **External dosing (declared textual patches to the lifted wet body).** In the
    coupled cycle the dosing heads follow the dry fillers' feed interlock, as
    today. So the wet program's dosing sequencers do not run, and its per-batch
    downstream hold is off, matching `RecipePLC` with `downstream_hold` False.
    The head commands it would write are overridden by the worker exactly as
    today.
  - **Worker.** With `wet_plc`, every scan after tick 0 becomes one wet PLC
    transaction, and its decoded commands are staged.
    - `RecipePLC` runs as the twin witness on the dequantized row.
    - Any command difference (head commands excepted), latch, fault or echo error
      ends the run.
    - The wet transactions are logged with their tick, so they join the dry trace
      on the physics clock.
  - **Gates.**
    - **C1-P1:** replay of the wet block (external dosing) against `RecipePLC`,
      on the `r4c_v2` native-line rows, from tick 1 to the end: 0 command
      differences. Plus the R4-P1 dry replay rerun on the plant build: 0
      mismatches.
    - **C1-P2:** the coupled cycle with `--cell-control plc_plant`. All of these
      must pass: the R4-P2 reader set and a wet-trace check (every coupled macro
      scan has exactly one wet transaction at the same tick; twin clean; no
      latch).
- **C1-P1 frozen (17 November, before the gate runs).**
  - **Build.** `outputs/plant_plc_c1_20261117/plc_build_v1`: `PlantControl.st`
    `d087ba05…`, `modbus_io.c` `3d04e22a…`, `libplc_plant.so` `f30917f0…`,
    `cps_modbus.so` `c96973c2…`, `cps_wet.so` `890aa15e…`, OpenPLC `8d69d93`,
    STruC++ `fcccfbd`. The dry part of `PlantControl.st` is byte-identical to the
    R4 `DryLineControl.st`.
  - **Readers.**
    - `setup/check_wet_external_replay.py` (`935daa82…`), run on
      `outputs/dry_plc_r4_20261116/r4c_v2/attempt_1` into `c1p1_wet`.
    - `setup/check_dry_plc_replay.py --plant` (`d90b121a…`), run on the R4-P1
      case `trace_v1/attempt_1` into `c1p1_dry`.
  - **Criteria.**
    - Wet: every native-line row from tick 1 is one acknowledged transaction;
      configured; no latch, fault or echo error; 0 differences on every staged
      command except `line1_fill_a/b`.
    - Dry: 25,490 transactions with 0 mismatches and 0 echo errors.
  - **Development runs (not gate evidence).** `dev_wet_replay_v1` gave 28,795
    transactions with 0 differences. `dev_dry_replay_v1` gave 0 mismatches and the
    R4-P1 row hash `7795f3dd…`.
- **C1-P1 result: PASS (`d41e44b`).** `c1p1_wet`: 28,795 transactions, 0 command
  differences, 0 protocol errors, chain `89a81262…`. `c1p1_dry`: K 10,196 / C 10,196 /
  S 5,098, 0 mismatches, 0 echo errors, row hash `7795f3dd…` (identical to R4-P1).
- **C1-P2 frozen (17 November, before the preflight and the gate).**
  - **Implementation.**
    - `native_line_worker.py` gains a wet-PLC mode (`wet_plc_port`): from tick 1
      every scan is one wet transaction. Its decoded commands are staged, with the
      heads still set by the dry fillers. `RecipePLC` is the twin on the quantized
      row. Any difference, latch, fault or echo error raises.
    - `native_line_bridge.py` passes the port.
    - The driver's `--cell-control plc_plant` starts the plant PLC (owner
      `own_dry_plc.py --plant`) before the native line. Everything else is
      `plc_dry`. The manifest records `actual_PLC_wet_control`.
  - **New reader.** `setup/audit_plant_wet_trace.py`, checks W1–W6 (in its
    docstring). The existing `setup/audit_wet_plc_trace.py` is plan P's and is
    unchanged.
  - **Development smoke (not gate evidence).**
    - `dev_closed_smoke_v1` ran 40 s after the join: 24,096 wet transactions,
      0 differences, 0 phase disagreements, mean 4.2 ms. The dry-PLC reader
      passed.
    - The plant reader passed after a declared development fix to two off-by-one
      tick relations. A step at tick k scans row k and then advances, so coupled
      step i scans `join_tick + i − 1`, and the CSV holds rows 0 to the last
      scanned tick + 1.
    - Its native-line rows are byte-identical to the first 24,099 lines of
      `r4c_v2`.
  - **Steps.** These are the `setup/launch_c1_20261117.ps1` steps, run in order:
    1. `preflight`: robot-path preflight `path_preflight_r8`;
    2. `preflight_audit`;
    3. `gate`: series `c1_v1`, the same arguments as `r4c_v2` except
       `--cell-control plc_plant --cell-plc-build outputs/plant_plc_c1_20261117/plc_build_v1`;
    4. `gate_audit`.

    The retry policy is unchanged from R4, including the startup-exception
    amendment.
  - **C1-P2 passes only if all of these pass:**
    - cycle reader v2;
    - recording reader;
    - ROS2 reader;
    - dry-line PLC reader;
    - R3 job reader;
    - plant wet reader.
  - **Reported, not a criterion.** Whether the native-line rows equal `r4c_v2`'s.
- **C1-P2 result: PASS.** `path_preflight_r8` was admitted. `c1_v1` attempt 1
  was final (77.6 min), and all six readers pass: cycle 29/29, recording, ROS2 7/7,
  dry PLC 12/12, job 7/7 and plant wet 6/6. The native-line rows and every
  dry-PLC output image are identical to `r4c_v2`'s.

  See [the C1 report](scenarios/PLANT_PLC_GATE_C1_20261117_EN.md). **C1 is
  complete; next is C2.**
- **C2. Filler permits as the coupling.**
  - The dry FILL station requests a dose.
  - The wet PLC grants it from the receiver.
  - The dosing head meters into the body actually at FILL.
  - The package mass is measured on both sides.
- **C2 findings and design (declared 17 November, before any C2 code or run).**
  - **Today (C1).**
    - The dry filler's `CFeed` (the R4 feed interlock) reaches the head valve
      through Python: the driver passes it to the worker, which overrides
      `line1_fill_a/b`.
    - The wet side neither grants nor meters a dose.
    - In `c1_v1` the head totaliser delta per dose equals the body's physical
      contents to 4e-13 kg. The dry filler's filtered reading is within 2.7e-5 kg.
    - The receiver holds 19.8 kg at the join, and 8 doses of about 1 kg are drawn.
  - **Request.** The dry filler instances' `FA.CFeed` / `FB.CFeed`, read directly
    by the wet statements inside `PlantControl`, with no Python relay.
    - In the cycle, the order at a macro frame is K, C, wet transaction, S. So the
      wet transaction sees the previous S scan's request, the same value the
      driver passes today.
  - **Grant and metering.** A new function block `DoseGrant` (instances `GA1`,
    `GB1`) is added to the wet section. It replaces the disabled sequencers'
    head outputs.
    - **States.**
      - 1 IDLE;
      - 3 WAIT: requested, not granted;
      - 2 DOSE: granted, head open;
      - 4 TAIL: the request dropped and the head is closed, until the totaliser
        has been quiet (< 1e-6 kg) for 0.5 s.
    - **Grant rule (plan P/F1 sequencer rule, lane A evaluated before B).** On a
      request, the grant is given when both hold:
      - the line is open: `L1.Released > 0`, phase ≠ release, no buffer discharge;
      - receiver ≥ 0.74775 + 1.0 × (lanes dosing, including this one) + 0.25 kg.
    - **Once granted.** The grant holds until the request drops (a reservation).
      The plant's local low-level protection still applies. A request during
      TAIL waits for TAIL to end.
    - **Metering.** At the grant, `StartKg` := totaliser. At the end of TAIL:
      - `LastReportedKg` := totaliser − `StartKg`;
      - `Dones` += 1;
      - `LastOpenTick` := the grant tick.
    - **Registers.** Outputs go to plan P's existing registers (`Q10/Q11`,
      `S1A/BState`, `S1A/BDones`, `T1A/W1A`, `T1B/W1B`). The other head words
      (primed, last kind, rejected, opens) stay at the disabled sequencers' value
      0.
  - **Worker, C2 mode.**
    - The head commands are staged from the PLC; the Python head override is
      removed.
    - A Python `DoseGrantTwin` is fed:
      - the request bits the driver passes (the decoded S feed bits);
      - the quantized row;
      - `RecipePLC`'s line state.
    - Head command, state, dones, open tick and reported kg must equal the PLC's
      at every tick, or the run raises.
  - **C2-P1 (one causal replay, open loop).** Drive a fresh plant build with
    `c1_v1`'s recorded transactions in the cycle's order:
    - first wet ticks 1 to join − 1;
    - then, per frame, K, C, the wet transaction at macro frames, and S.

    Dry inputs come from the dry trace's written registers; wet inputs from the
    line rows. **Criteria:**
    - every dry output image equals `c1_v1`'s;
    - the wet non-head commands equal `c1_v1`'s wet trace;
    - head commands equal the twin and the recorded request (all granted);
    - 4 doses per lane are metered, equal to the twin.
  - **C2-P1d (denial, synthetic).** The same replay, with the receiver reading
    replaced by 2.5 kg from the first request tick for 30 s. **Criteria:**
    - WAIT is observed on both lanes, with the head closed throughout;
    - the grant arrives at the first tick after the reading is restored;
    - 0 twin differences.
  - **C2-P1d revision (17 November, before any C2 run).** At 2.5 kg, lane A is
    granted under the one-lane rule (threshold 1.998 kg), and only lane B waits.
    This was found by arithmetic, not from a run. The denial test is therefore
    split:
    - **C2-P1d** at 1.5 kg: both lanes WAIT;
    - **C2-P1d2** at 2.5 kg: A is granted at its first request tick and B waits
      on the reservation.

    Both use a 30 s window from the first request tick (the recorded requests
    last 35–37 s). The criteria are otherwise as declared. P1 and P1d replay
    `c1_v1/attempt_1`.
  - **D6 revision (17 November, after the development replay `dev_replay_v1`,
    before any C2 gate run).**
    - The declared metering rule reports the dose after 0.5 s below a
      1e-6 kg-per-tick quiet threshold (plan P's sequencer rule). About 6e-8 kg
      of tail drip still reaches the body afterwards: −5.8e-8 to −6.2e-8 kg on
      all 8 doses, from the offline twin on `c1_v1`'s rows.
    - The declared 1e-9 kg bound therefore contradicted the declared rule.
    - **D6 becomes |wet metered − physical contents| ≤ 1e-6 kg.** The metering
      rule is unchanged, and the residual is reported.
    - D7 (≤ 1e-4 kg against the dry filler) is unchanged; the observed maximum
      is 2.7e-5 kg.
- **C2 frozen (17 November, before the formal replays, preflight and gate).**
  - **Build.** `outputs/plant_plc_c2_20261117/plc_build_v1`:
    - `plc/plant_c2/PlantControl.st` `08417308…`, generated by
      `gen_plant_c2_plc.py` `8a2f93b8…` from the C1 text (verified against C1's
      `d087ba05…`);
    - `libplc_plant.so` `af9527f3…`; the two adapters are unchanged from C1.
  - **Twin and readers.**
    - `sim/materialflow/dose_grant.py` `bd99452b…`;
    - `setup/check_plant_c2_replay.py` `21c3e841…`;
    - `setup/audit_dose_coupling.py` `68852b21…` (D1–D7, with D6 revised).
  - **Integration.** Worker `b691c94e…` and driver `38cabae9…`
    (`--dose-coupling`). The launcher is `setup/launch_c2_20261117.ps1`, with
    steps p1, smoke, preflight (`path_preflight_r9`), preflight_audit, gate
    (`c2_v1`) and gate_audit.
  - **Development runs (not gate evidence).** `dev_replay_v1`, `dev_deny_v1` and
    `dev_deny2_v1` all pass:
    - replay: 25,490 dry and 28,794 wet images reproduced; grants at ticks
      24,065 / 24,763 / 25,468 / 26,183;
    - 1.5 kg: both lanes WAIT 300 ticks and are granted at 24,365;
    - 2.5 kg: A is granted at 24,065, and B waits until 24,365.
- **C2 result: PASS.**
  - The formal replays `c2p1_replay`, `c2p1d_deny` and `c2p1d2_deny` pass.
  - The smoke `dev_closed_smoke_v1` (120 s) passed every check except the dose
    count, as expected for its window.
  - `path_preflight_r9` was admitted.
  - `c2_v1`: attempt 1 was a startup failure (the native plant endpoint was not
    ready, pre-activation), retried by policy and preserved. Attempt 2 was final
    (77.3 min), and all seven readers pass: cycle 29/29, recording, ROS2 7/7, dry
    PLC 12/12, job 7/7, wet 6/6 and dose 7/7.
  - The rows are identical to `c1_v1`'s.

  See [the C2 report](scenarios/PLANT_PLC_DOSE_GATE_C2_20261117_EN.md). **Next
  is C3.**
  - **C2-P2 (closed loop).** `--cell-control plc_plant` on the C2 build.
    **Criteria:**
    - the R4-P2 reader set and the plant wet reader;
    - a new dose reader:
      - every staged head command is the PLC's;
      - every request is granted, and a head never opens without a request;
      - 4 doses per lane, each matched to the filler completion of the body at
        FILL;
      - |wet metered − physical contents| ≤ 1e-9 kg;
      - |wet metered − dry filler reported| ≤ 1e-4 kg.
    - **Reported, not a criterion:** whether the rows equal `c1_v1`'s.
- **C3. Restart and epochs.** Stop and restart each participant mid-campaign;
  transactions resume by epoch without loss or duplicates.
  - **Scope (PI decision, 17 November).** Asked whether C3 restarts only the
    control participants or also the physics owners, the PI answered "Include
    physics owners" (RKA `jrn_01M7NFX4G1CCQ07653DSTKA8E6`). C3 therefore covers
    the plant PLC, the native OpenModelica wet plant and the Isaac process (with
    the robot job server and relays).
  - **Facts the design rests on (surveyed 17 November).**
    - OpenPLC v4 retains `VAR RETAIN` variables (STruC++ marshalling, the
      runtime's file store `retain.conf`). The store saves every scan into memory
      and flushes to disk every ≥ 1 s, so a crash can lose up to one flush period.
      The official build enables the shim's retain exports only after its
      capability probe (`-DSTRUCPP_SHIM_HAS_RETAIN`); our C1/C2 builds did not.
    - The PLC program acts once per new `Req` and echoes it in `Ack`; a missing
      or repeated tick latches the safe state.
    - The OpenModelica runtime restores from a result file: `-iif/-iit` import
      values, `-iim=none` keeps them. Symbolic initialisation instead re-applies
      initial equations (tracer states and latched commands reset; development
      probe `dev_ckpt_probe_v2`). `-iim=none` alone fails on parameters computed
      at initialisation (`fixed=false`).
    - Isaac is reproducible run to run: `c1_v1` and `c2_v1` have identical
      per-frame controller targets on all 61,176 frames and the same activation
      step count (2). Its other process peers (PLC, wet worker) are its child
      processes and end with it.
  - **Design.**
    - **PLC.** The C3 build is the C2 program with its one program `VAR` block
      declared `VAR RETAIN` (`setup/gen_plant_c3_plc.py`; superseded by the
      revision below: located words are not retained), built with the official
      retain probe and flag. The runtime runs with the file
      store (`./retain.bin`, 1 s). The driver journals every transaction of both
      channels in global order (`sim/materialflow/plc_restart.py`). After a
      restart, the retained `Ack`s must name one journal prefix; the rest of the
      journal is re-driven with its original sequence numbers and registers, and
      every re-driven output image must equal the journaled one bit for bit. An
      in-flight transaction (written, unread) is collected if its `Ack` was
      retained, otherwise driven. Each transaction thus takes effect exactly once.
    - **Wet physics owner.** A checkpoint reads every variable the plant's OPC UA
      server publishes (6,942 at one tick boundary) and writes it as a one-instant
      MAT file (`sim/processnet/native_checkpoint.py`). A restore starts a fresh
      process of the same build with `-iif/-iit/-iim=none`, the start time and the
      build step size. The build's own initialisation parameters are added to the
      file, taken from one `-stopTime=0` run of the same executable. The owner
      then rewrites the protocol inputs (payload, epoch, commit bit) to their
      checkpoint values without a commit edge. Its epoch is the restored
      `consumedEpoch`, so the next transaction takes the next epoch. The
      integrator restarts its history, so the continuation is bounded, not bitwise.
    - **Isaac.** Restart by deterministic re-execution: a fresh Isaac process
      rebuilds the scene and re-executes frames 1..F with every PLC reply and wet
      snapshot taken from the run's journals instead of the live peers. Every
      image it would have written (dry registers, wet step commands) must equal
      the journal bit for bit; a fresh robot job server serves it live, and its
      controller targets must equal the journaled trace. At F it goes live.
    - **Coordinated restart (closed loop).** Because the PLC and the wet worker
      end with Isaac, the closed-loop restart is a rollback to a coordinated
      checkpoint at a macro boundary F: the PLC's retain file copied after the
      cell has been idle ≥ 2 flush periods (revised below: the PLC's journal
      position, re-driven on restore), the wet owner's MAT checkpoint and the
      worker's Python state, and the Isaac journals up to F. The cell then runs
      on to F + Δ and every process is killed. The restart restores the PLC from
      the copied file, the wet owner from the MAT file, re-executes Isaac to F, and
      continues live; the work after F is redone, not duplicated.
  - **C3-P1 (PLC, open loop).** `setup/check_plant_c3_restart_replay.py` replays
    `c2_v1/attempt_2` through the C3 build (revised below: the C2 build) in the cycle's order, with restarts
    `5000:stop`, `12000:kill`, `20000:inflight` (production, wet channel only)
    and `30000:kill`, `40000:inflight`, `50000:stop` (both channels, coupled).
    **Criteria:** every output image (dry, and wet including the heads) equals
    the recording; each recovery names one journal prefix and re-drives it with
    0 mismatches; the transactions applied equal the recording's count.
  - **C3-W1 (wet owner, open loop).** The open-loop replay of `c2_v1`'s staged
    transactions with a checkpoint/restore at ticks 6,400 (production), 12,000
    (transfers) and 24,000 (dosing), 900 ticks each (`setup/probe_native_checkpoint.py`
    as the checker). **Criteria:**
    - the uninterrupted owner equals the recording bit for bit;
    - every transaction in the window gets the same epoch in both owners and is
      consumed with a matching receipt; the restored epoch equals the checkpoint's;
    - over the window, |restored − uninterrupted| ≤ 1e-6 kg on every mass and
      transferred mass, ≤ 1e-5 K on temperatures, ≤ 1 J on energies;
    - discrete differences are allowed only in the restored process's pre-step
      read (relations are evaluated at its first step) and are reported.
  - **C3-P2 (coordinated restart, closed loop; Isaac re-execution included).**
    The C2-P2 arguments on the C3 build, in two series:
    - **Segment 1** (`c3_v1_seg1`): `--c3-checkpoint-frame 14400` (120 s after
      the join) and `--c3-crash-frame 15600` (130 s). At the checkpoint, after
      block S: the worker checkpoints the wet owner and pickles its own state;
      the PLC's half is its journal position. At frame 15,600 the driver writes `c3_crash.json` and exits
      hard (no cleanup). The wrapper classifies this as `c3_declared_crash`
      (final, not retried).
    - **Segment 2** (`c3_v1_seg2`, `--c3-resume`): a fresh PLC runtime is
      re-driven with segment 1's transactions to F; the worker restores the owner from the MAT file and its state from the
      pickle, copies segment 1's line rows and wet trace to the checkpoint tick and
      checks the PLC's retained wet `Ack`; Isaac rebuilds the scene with a fresh
      job server and router and re-executes frames 1–14,400 with every PLC reply
      and wet snapshot served from segment 1's journals (`dry_plc_journal.jsonl`,
      `wet_transactions.jsonl`), each request checked against the journal; from
      frame 14,401 everything is live, to the end of the cycle.
    - **Readers.** The C2-P2 reader set on segment 2 (cycle, recording, ROS2,
      dry PLC, job, plant wet, dose), unchanged, and the new
      `setup/audit_c3_restart.py`:
      - R1 segment 1 ended by its declared crash after its checkpoint; segment 2
        wrote `result.json` and went live at the checkpoint frame;
      - R2 the PLC re-drive to F had 0 mismatches; afterwards its dry `Ack`
        equals the journal's last sequence at F, its wet `Ack` the worker's
        checkpoint sequence, and the owner reopened at the checkpoint epoch;
      - R3 the replayed dry transactions equal segment 1's journal to F one for
        one (frame, block, tick, sequence, registers, outputs) and the replayed
        wet steps equal segment 1's (commands and snapshots);
      - R4 every robot `plc_command` (frame, sim time, PLC words, measured
        joints) and job reply up to F is identical in the two job-server traces;
      - R5 after the restore no transaction is lost or applied twice: dry
        sequences advance by one over the whole of segment 2; the wet PLC trace
        has every tick once, sequences advancing by one; native epochs are
        consecutive from 1, all consumed with matching receipts, the first after
        the restore at the checkpoint epoch + 1.
    - **Reported, not judged:** segment 1 against segment 2 between frames
      14,400 and 15,600 (redone work), the owner's pre-step differences, and the
      plant rows after the restore against segment 1.
    - **Admission.** The driver changed, so a fresh `path_preflight_r10` (as
      r9) admits the sources. A development smoke (`--development-unadmitted`,
      checkpoint 1,200, crash 1,440, 60 s) runs first and is not evidence.
  - **Owner restore revision (17 November, before any C3 gate run).** The
    first smoke (`dev_c3_smoke_v1_seg1_refused`) was refused before the scene:
    the F2 admission requires `sim/processnet/native_io.py` to equal its
    F1-qualified hash, and the restore option had been added to it. The file is
    back to its qualified bytes. The restore path is a subclass,
    `native_checkpoint.RestoredNativeIOOwner`: it runs the qualified `open()`
    with the parameter file, merge and restore flags added to the plant command
    only, then writes the protocol inputs back and re-reads the snapshot.
    `dev_ckpt_probe_v5` (tick 2,000, 100 ticks) passes W1–W5 with it.
  - **Development smoke (not evidence).** `dev_c3_smoke_seg1` ended by its
    declared crash at frame 1,440 (exit 17, `c3_declared_crash`) after its
    checkpoint at 1,200; `dev_c3_smoke_seg2` resumed: the PLC owner re-drove
    24,296 transactions (500 dry, 23,796 wet) in 244 s with 0 mismatches; the
    500 dry transactions, 100 wet steps and 200 robot commands up to frame
    1,200 were re-executed identically; epochs continued 29 → 30; the 40 robot
    commands between 1,200 and 1,440 were redone identically. The C3 restart
    reader passes R1–R5, and the unchanged dry-PLC and plant wet readers pass on
    the resumed run.
- **C3 frozen (17 November, before the formal runs, preflight and gate).**
  - **PLC.** The C2 build `outputs/plant_plc_c2_20261117/plc_build_v1`,
    unchanged. `sim/materialflow/plc_restart.py` `76c294f2…`,
    `setup/own_dry_plc.py` `a239f13c…`, `sim/materialflow/dry_plc_loop.py`
    `0fba5faf…`; the P1 checker `setup/check_plant_c3_restart_replay.py`
    `f227d4a9…`.
  - **Wet owner.** `sim/processnet/native_checkpoint.py` `bccbb20c…`
    (`native_io.py` unchanged), `setup/probe_native_checkpoint.py`
    `6cb8c795…`, the W1 reader `setup/audit_c3_wet_restore.py` `07dcb4a0…`;
    worker `39e72d42…`, bridge `859a52bb…`.
  - **Cycle.** Driver `96b96199…`, wrapper `e15b399e…` (`c3_declared_crash`),
    the C3 restart reader `setup/audit_c3_restart.py` `baecda90…`, launcher
    `setup/launch_c3_20261117.ps1` `52716abc…` (steps p1, w1, w1_audit, smoke,
    preflight `path_preflight_r10`, preflight_audit, seg1, seg2, gate_audit).
- **C3-P1: PASS (17 November, `c3p1_replay`).** All 54,284 output images (25,490
  dry, 28,794 wet) equal `c2_v1`'s. Six restarts: `stop` at 5,000 and 50,000,
  `kill` at 12,000 and 30,000, `inflight` at 20,000 (wet, sequence 20,001) and
  40,000 (dry, sequence 13,588). Each fresh runtime was ready in 1.6 s with no
  startup failure, read `Ack`s 0/0 and was re-driven with the whole journal
  (5,000 … 50,000 transactions, 157,000 in all, 100 per second) with 0
  mismatches; both in-flight transactions were then driven, not duplicated.
  Chain `61221753…`.
- **C3-W1: PASS (17 November, `c3w1_k6400/k12000/k24000`).** W1–W5 pass at all
  three ticks; the values equal the development probes'. Window epochs 7–8,
  15–19 and 30–32 are identical and consumed in both owners. Worst differences:
  mass 5.0e-8 / 2.0e-9 / 5.6e-8 kg, temperature 1.5e-6 / 6.9e-6 / 3.2e-8 K
  (bound 1e-5 K), energy 8.5e-3 / 0.051 / 8.1e-3 J.
- **`path_preflight_r10`: admitted** (attempt 1 final; path, idle and ROS2 readers
  pass).
- **C3-P2 v1.**
  - **`c3_v1_seg1`: ended as declared.** Checkpoint at frame 14,400 (dry sequence
    6,000, wet PLC sequence 24,896, owner epoch 32; 2.6 s), declared crash at
    15,600 (exit 17, `c3_declared_crash`).
  - **`c3_v1_seg2`: failed, preserved.** The PLC owner re-drove 30,896
    transactions (6,000 dry, 24,896 wet) with 0 mismatches; Isaac re-executed to
    frame 14,400 from the journals (6,000 dry and 1,200 wet replayed) and went
    live. The first live wet step (frame 14,412, bridge sequence 1,203) failed:
    "Connection is closed". The restored plant's OPC UA server log: the secure
    channel opened at 22:08:29 and "SecureChannel has timed out" at 22:18:39. The
    worker runs its asyncio loop only while serving a request, so the client's
    channel renewal never ran during the 15 min of Isaac re-execution. (The smoke
    idled under 10 min. Normal runs idle about 5 min during Isaac's startup,
    close to the same edge.)
- **Worker revision (17 November, after `c3_v1_seg2`, before its rerun).** The
  worker waits for each request inside its event loop
  (`run_in_executor(readline)`), so the OPC UA renewal and keep-alive tasks run
  while idle. The protocol is unchanged. A development probe idles a native owner
  12.5 min with its loop running and then steps it (`dev_idle_probe_v1`).
  - **C3-P2 v2** reruns segment 2 only (`c3_v2_seg2`) from `c3_v1_seg1`, whose
    checkpoint is independent of the fix (the revised worker restores the same
    pickled state). Readers as declared; the launcher's seg2 and gate_audit steps
    now name `c3_v2_*`.
  - `dev_idle_probe_v1`: the channel survived 753 s idle and the owner stepped
    on. Frozen: worker `673c27df…`, launcher `924ed6fd…`.
  - **Development results so far (not gate evidence).** `dev_ckpt_probe_v3`
- **C3-P2 v2: PASS (`c3_v2_seg2`, 75 min).** All eight readers pass: cycle
  29/29, recording 11/11, ROS2 7/7, dry PLC 12/12, job 7/7, wet 6/6, dose 7/7 and
  the C3 restart reader R1–R5. The PLC re-drive covered 30,896 transactions in
  310 s with 0 mismatches. 6,000 dry transactions, 1,200 wet steps and 2,400 robot
  commands up to F were identical. Epochs ran 1–37, the first after the restore
  being 33. Reported: the 200 commands between F and the crash were redone
  identically; the plant after the restore is within 1.2e-7 kg / 1.1e-7 K of
  `c2_v1`; the cycle completes at 509.7 s (`c2_v1` 509.8 s).
- **C3 result: PASS.** See [the C3 report](scenarios/PLANT_RESTART_GATE_C3_20261117_EN.md).
  **Next is gate C.**
    (tick 2,000) and `dev_ckpt_probe_v4_k6400/k12000/k24000`: uninterrupted owner
    bitwise equal to `c2_v1`; epochs 7–8, 15–19 and 30–32 identical and consumed;
    worst mass difference 5.6e-8 kg, temperature 5e-7 K, energy 8e-3 J; one
    boolean relation (`receiverHigh`) differs only in the pre-step read.
    `dev_plc_restart_v1` stopped at its first restart: the build lacked the
    retain flag (no store was active); fixed by the official probe.
  - **PLC revision (17 November, after `dev_plc_restart_v2/v3`, before any C3
    gate run).**
    - Both runs passed the three production-phase restarts (stop, kill,
      in-flight) and failed at the first coupled-phase kill: the restored dry
      `Ack` read 0 while the wet one was right. The runtime log says why: retained
      **located** words are written back through the runtime's debug-write queue
      (128 entries per cycle) and the rest are dropped ("queue full (128) —
      external write dropped"). With many nonzero located words, the dry `Ack`
      was among them. Two restarted runtimes also aborted shortly after reaching
      RUNNING; the launch now requires the log's RUNNING line, both Modbus ports
      and a live process 0.5 s later, and retries a start that dies before that
      (at most 3, recorded).
    - A first revision retained no located word (each output became a
      retained internal copied to its `%Q` word every scan; the request gates
      ignored `Req = 0`). `dev_plc_restart_v4` failed in the same place with the
      same queue message. Reading the pinned runtime's source settles it:
      `plc_retain_read` restores **every** retained leaf through
      `runtime_external_write`, i.e. the 128-entry debug-write queue, which is not
      drained during the restore. The pinned runtime therefore cannot restore any
      program with more than 128 retained leaves; ours has about 9,000. The
      runtime stays unmodified.
    - **Revised PLC design: recovery by journal re-execution.** The program is a
      deterministic function of its transaction sequence (C1/C2 replays). A
      restarted runtime starts from its initial values and the driver re-drives
      the whole journal with the original sequences and registers, every output
      checked bit for bit (`PLCJournal.recover`; for the closed loop,
      `plc_restart.redrive_run`, run by the PLC owner before READY,
      `own_dry_plc.py --redrive-from/--redrive-frame`). No retain and no program
      change: **C3 uses the C2 build unchanged**
      (`outputs/plant_plc_c2_20261117/plc_build_v1`). The retain generator,
      `plc/plant_c3` and the dev builds stay as the record of this finding.
    - C3-P1's criteria are unchanged; "the retained acknowledgements name one
      journal prefix" now reads acknowledgements 0/0 (a fresh runtime), so every
      restart re-drives the journal from its start.
    - C3-P2: the PLC half of the checkpoint is the journal position at F (no
      retain copy, no idle wait); segment 2's PLC owner re-drives a fresh runtime
      with segment 1's transactions to F (its dry journal, native line rows and
      wet PLC trace, in the cycle's order) before READY. R2 reads: the re-drive
      had 0 mismatches and ended at the journal's last dry sequence and the
      worker's checkpoint wet sequence.
- **Gate C:** a dual-line campaign of at least two orders per line, with:
  - one causal trace;
  - signal and layer maps;
  - command-to-physical-response witnesses.

  This is the G3 evidence.
- **Gate C design (declared 18 November, before any gate-C code or run).**
  - **"Line" is a wet production line** (the goal's dual-line preparation; G4's
    "both lines"). The coupled cycle so far runs line 1 only.
  - **Topology.** Line 1 (R1 at 2 s) feeds lane A through head 1A, and line 2
    (R2 at 60 s, the RQ2/C3 stagger) feeds lane B through head 2B. Heads 1B and
    2A stay closed. The plant is the dual SLM-2b
    `CPSWetThermalSLMDual.DualFillingLineInputSLT`
    (`outputs/native_requalify_slm2b_20261104/rq2_build_v1`).
  - **GC-0, dual re-admission.** `sim/materialflow/line_channels.py` changed after
    RQ2 v2 (DC1, TR), so the F2 admission would refuse the dual build. RQ2 v2's
    arguments are rerun on today's sources (`rq2_run_v3`, with its replay
    reference) and read by the unchanged F1 reader
    (`setup/audit_native_line_filling.py`, equal to RQ2 v2's executed copy).
    Criteria: `filling_gate_passed` and `inputs_unchanged`. The readback is the
    native-line gate of the dual cycle.
  - **Join.** Both lines released (phase done, discharge closed) and each
    receiver ≥ 6 kg.
  - **PLC.** A plant program variant generated from the C1 base for a manifest
    with `order_count` 4. The dry part is generated as R4's for that manifest;
    the wet part is plan P for two lines with external dosing, as in C1. The
    C2 grant is applied per mapped head: `W_GA1` (request `FA.CFeed`, line-1
    receiver and head-1A totaliser) and `W_GB2` (request `FB.CFeed`, line-2
    receiver and head-2B totaliser); one head per line, so no reservation
    against another head. Heads 1B and 2A are commanded 0.
  - **No start-up purge in the cycle.** Each hose starts with its 35 g of water,
    which goes into that line's first body; the composition is reported, not
    judged (it is not a cycle criterion).
  - **Worker.** Two lines; lane snapshots from the mapped head and its line's
    receiver; `RecipePLC` with both programmes and the `DoseGrant` twin per
    mapped head stay the twin witnesses.
  - **Cycle.** `--order-count 4` (two orders per lane, so two per line).
  - **Evidence deliverables** (tools declared in full before their freeze):
    1. **One causal trace.** The run's PLC, native, robot-job and physics records
       merged on the common clock, each record with its layer, its source
       sequence and its causal parent.
    2. **Signal and layer maps.** Generated from the frozen contracts (dry and
       wet register maps, the native I/O contract, the ROS2 topics): every signal
       with its producer, consumer, layer, register and period.
    3. **Command-to-physical-response witnesses.** For every actuator command
       class, each command change paired with the first physical response in the
       recorded truth, against a declared latency bound.
  - **Readers.** The C2 reader set made dual where it reads one line (the wet and
    dose readers take the lane-to-head map), plus a gate-C reader for the three
    deliverables. The changes are declared before the freeze.
- **GC-0: PASS (18 November, `setup/launch_gc0_rq2v3.sh`).** `rq2_run_v3` (RQ2 v2's
  arguments on today's sources), its replay reference to 3,325 s and the unchanged F1
  reader: `filling_gate_passed` and `inputs_unchanged`; 34 packages; balances,
  reference, protection, recipe, receipts and packages all pass. The launcher first
  passed the reader a file path; the reader takes a folder, so the readback landed
  nested (`rq2_audit_v3_nested`, preserved). The audit rerun into `rq2_audit_v3` is
  byte-identical.
- **Gate C tools and reader revisions (declared 18 November, before the freeze).**
  - **Worker.** `cfg['lines']` and `cfg['lane_heads']` give two lines and the
    lane-to-head map; without them it is the single-line worker, unchanged in
    behaviour. In dose mode the unmapped heads must read 0 from the PLC (a twin
    difference otherwise); the twin compares every line's phase.
  - **Dose twin.** `DoseTwin(lane_heads)`; the default is C2's.
  - **Dry PLC loop.** A plant build whose receipt names `plc/plant_gc/...plan_constants.json`
    uses those constants (order count 4, the dual plan's hash); C1/C2 builds are
    unchanged.
  - **Wet reader.** Two-line images, configuration echo and per-line phases for a
    dual run; regression on `c2_v1` 6/6.
  - **Dose reader.** Lane-to-head map; for a dual run D4 reads "each lane's doses
    equal its filler completions, at least two per lane"; regression on `c2_v1` 7/7.
  - **Evidence tool `setup/gate_c_evidence.py`** writes the causal trace, the signal
    and layer maps, and the witnesses. **Witnesses are the first physical response**
    to each command change, with bounds:
    - belt target → drive speed moves ≥ 1e-6 m/s toward it within 0.2 s;
    - filler goal → jaw or nozzle moves ≥ 1 mm toward it within 0.3 s;
    - feed bit → open: nozzle flow > 1e-6 kg/s with rising outlet mass; close:
      flow ≥ 1 % below its value; within 0.3 s of the wet transaction that
      applies it;
    - native command → receipt within one 0.1 s tick, then the routed flow moves
      toward the command within 1.0 s (thermal and pump commands are receipt-only);
    - robot goal → controller target leaves hold within ±1 frame of the start, and
      the measured joints move ≥ 1e-5 rad within 0.5 s (goals spanning < 1e-4 rad
      are receipt-only).

    Settling (belts reaching the target, flows below 1 %) is reported, not judged.
    The definitions were calibrated on `c2_v1` (development,
    `dev_evidence_c2v1`). There, settling-based bounds failed only by
    construction: short belt stops are superseded, and flows drain for 2.1–2.5 s.
  - **Gate-C reader `setup/audit_gate_c.py`** (G1 causal trace, G2 maps, G3
    witnesses, as declared above): passes on `c2_v1`'s development evidence
    (98,448 records; 397 required signals present; witnesses recounted from the
    raw records and all within bounds).
  - **Admission.** `dry_plc_loop.py` changed, so `path_preflight_r11` admits the
    sources.
- **Constants revision (18 November, before the freeze).** `dev_gc_smoke_v1` was
  refused before the scene ("Dry-line plans differ from the PLC build constants"):
  the generator had hashed the bare plan file, but the driver writes its own scope
  text into the run's plan. As for R4, C1 and C2, the constants now come from a run
  manifest (`--manifest`, here `dev_gc_smoke_v1`'s, written with the gate-C
  arguments). The program text is unchanged (`3278f49a…`).
- **Development smoke `dev_gc_smoke_v2` (120 s, not evidence).**
  - Both lines joined at 2,927.4 s native (receivers 19.8 and 17.8 kg). The wet
    reader passes 6/6, with both lines' phases matching the twin.
  - Lane A's first dose came from head 1A (1.00366 kg) and lane B's from head 2B
    (1.00562 kg), each within 6.3e-8 kg of the contents and 4.7e-6 kg of the dry
    filler. The dry PLC reader passes.
  - The gate-C reader passes G1 and G2; the active heads are `line1_fill_a` and
    `line2_fill_b`.
  - As expected for a 120 s window, the dose reader's D4 (at least two per lane)
    and G3's "at least one judged robot goal" fail.
- **Gate C frozen (18 November, before the preflight and the gate).**
  - **PLC.** `outputs/plant_gc_20261118/plc_build_v1`: `plc/plant_gc/PlantControl.st`
    `3278f49a…`, `plan_constants.json` `8d9ca36d…` (from `dev_gc_smoke_v1`'s
    manifest), `libplc_plant.so` `281ca183…`; generator
    `setup/gen_plant_gc_plc.py` `0f7166b4…`.
  - **Integration.** Worker `200a31ec…`, bridge `3a76f242…`, dose twin
    `e2e992e6…`, dry PLC loop `6f4a969f…`, plan
    `configs/design/robot_packaging_native_line_dual_v1.json` `f44eeb39…`,
    driver unchanged `96b96199…`.
  - **Readers and tools.** Wet reader `8bbd50a7…`, dose reader `33a1565f…`,
    evidence tool `setup/gate_c_evidence.py` `7531a50d…`, gate-C reader
    `setup/audit_gate_c.py` `f10ef681…`.
  - **Launchers.** `setup/launch_gc_20261118.ps1` `a7d8d09f…` (build, smoke,
    preflight `path_preflight_r11`, preflight_audit, gate `gc_v1`, gate_audit)
    and `setup/launch_gc0_rq2v3.sh` `8e4008d5…`.
- **`path_preflight_r11`: admitted** (attempt 1 final; path, idle and ROS2 readers
  pass). The gate run `gc_v1` started 18 November.
- **`gc_v1`: failed, preserved.**
  - Attempt 1 was a startup failure: a native heap-corruption crash
    (0xc0000374) during the ROS2 controller-manager setup, before activation. It
    was retried by policy.
  - Attempt 2 was final, 89 min. Both lines joined at 2,927.4 s native; 4 fills
    per lane. A000 was rejected and exported on REJECT, B000 passed and was
    exported on GOOD.
  - The third order, A001 (lane A again), was correctly rejected by Q502 (weak
    closure, lid separation). Its reject recovery then timed out in
    `SCRAP_RELEASE` at 575 s (`unexpected_or_indeterminate_Q502_proof`).
  - **Cause, from the recorded physics.** Lid LA001 lies at rest on LA000 inside
    the scrap tray (z 0.9045 against 0.9015 m; the lid is 3 mm thick). The tray
    instrument counted a lid only if that lid itself carried ≥ 0.8 of its weight
    on the tray floor, so a lid resting on another scrapped lid was never counted.
    The tray's total load was 0.2739 N, twice the lid weight of 0.1369 N.
  - Earlier runs had at most one reject, so this is the first time the
    instrument met a second lid. The physical recovery worked; the instrument
    definition was wrong.
- **Scrap-tray revision (18 November, after `gc_v1`, before its rerun).**
  - `sim/materialflow/native_q502.py` models the tray as a load-cell instrument:
    the lids inside the tray volume, counted up to the tray's total vertical
    support load ÷ (0.8 lid weight), lowest first. For one lid this equals the
    earlier rule; on `gc_v1`'s final state it counts LA000 and LA001.
  - The scrap capacity (3) and the reject-recovery logic are unchanged.
  - Q502 sources changed, so `path_preflight_r12` admits them. The gate reruns
    as `gc_v2`, with the arguments otherwise unchanged.
- **`path_preflight_r12`: admitted** (attempt 1 final; path, idle and ROS2 readers
  pass, on the revised scrap tray). `gc_v2` started.
- **`gc_v2`: failed on one reader check, preserved (19 November).**
  - **Startup.** Attempts 1 and 2 were startup failures in the ROS2
    controller-manager setup (`cm_setup`), before activation, and were retried by
    policy. Attempt 3 was final: 817.7 s simulated in 2 h 05 min wall time.
  - **Run.** All four orders were completed and exported, with no falls or
    overlaps:
    - A000 and A001 were rejected by Q502 (lid separation) and their lids
      scrapped; both bodies were exported on REJECT.
    - B000 and B001 passed and were exported on GOOD.
  - **Scrap tray.** LA001 came to rest on LA000 in the tray (z 0.9045 against
    0.9015 m), and the revised load-cell instrument counted both lids.
  - **Readers that pass:**
    - Recording, ROS2 (73 goals), dry PLC, job (73 jobs, 16,354 scans), wet (6/6)
      and dose readers.
    - Gate-C reader G1–G3:
      - G1: 140,437 causal-trace records, with no missing parent links.
      - G2: 578 required signals, all present.
      - G3: witnesses for belts 644, fillers 48, dosing heads 16, wet valves 36
        judged, robot goals 72 judged, all within their bounds.
  - **The frozen cycle reader (`setup.audit_robot_cycle`) fails one check.** In
    `independent_every_body_Q502_proof`, job A001 fails
    `lid_in_tray_at_reported_scrap` and `lid_in_tray_at_end`.
  - **Cause.** The independent reader (`setup/audit_cycle_q502.py`, `in_tray`)
    still counted a lid only if that lid itself carried ≥ 0.8 of its weight on
    the tray. This is the single-lid assumption that `gc_v1` exposed in the
    instrument. The scrap-tray revision changed the instrument but not this
    reader. The run's physics and its recovery are as intended; the reader
    definition is wrong for a stacked second lid.
- **Cycle-reader revision (19 November, after `gc_v2`, before its rerun).**
  - `setup/audit_cycle_q502.py` now recomputes the tray from the raw contact rows,
    with the instrument's load-cell rule. The lids counted are those inside the tray
    volume, lowest first, up to the total vertical support of the floor and walls
    (summed over all lid contact rows) ÷ (0.8 lid weight).
  - It never reads the instrument's count, and it still requires that the
    instrument's `scrap_lid_ids` name the lid. For a single lid this is the
    earlier rule.
  - **Regression.** The revised reader must give the same check results on the
    reject and normal runs it has passed: `f2r_v1`, `c3_v2_seg2`, `c2_v1` and
    `c1_v1`.
  - **`gc_v2` re-read.** `gc_v2` is re-read with the revised reader for reporting
    only (`reader_rev1/gc_v2_report_only`), following the `r3_v1` precedent. It is
    not the gate result.
  - **Rerun.** The reader is not in `path_preflight_r12`'s admitted source set, so
    that preflight stays valid. The gate reruns as `gc_v3` with unchanged
    arguments and is read by the revised reader set.
- **Startup-crash investigation (19 November, diagnosis, no change yet).**
  - **Incidence.**
    - 9 of the 46 recorded attempts that reached ROS2 startup crashed natively.
      Six were access violations, two were heap corruption (0xc0000374), and one
      (`path_preflight_r2` 1) came just after activation.
    - Every crash falls between `backend_ready` and `configured`, except
      `path_preflight_r2` 1. The window is inside `Ros2ControlManager.setup`
      (right after "Registering statistics for : root_joint") or during the
      spawner's load and configure.
    - Short preflights (ROS2 ready at about 4 s) crash too, so the long dual-line
      wait is not the cause. The earlier dual-line explanation is withdrawn.
      `gc`'s 3 in 8 is consistent with the roughly 20 % base rate.
  - **Dumps.** WER full dumps exist for the heap-corruption cases: `gc_v1` 1, and
    `path_preflight_r5` plus the R1a series of 9 November.
    - A symbol-free stack scan puts the detection on Isaac's main thread in
      `isaacsim.ros2.control.jazzy.dll` → `rclcpp`. `gc_v1` 1's detection is on a
      `zenohc` thread.
    - Access violations leave no dump; only Python's faulthandler output remains.
      The faulting thread is a native thread with no Python frames, while the main
      thread is blocked in the spawner `subprocess.run`.
  - **Mixed ROS2 builds in the Isaac process (from the dump's module list).**
    - Isaac's in-process host `isaacsim.ros2.control.jazzy.dll`, which also holds
      the `IsaacSimSystem` hardware plugin, was built against Isaac's bundled
      stack: controller_manager 4.43.0, hardware_interface 4.45.1,
      realtime_tools 3.11.0, pal_statistics 2.7.0, rclcpp 28.1.18.
    - It runs against the pixi (RoboStack) stack in `Library\bin`:
      controller_manager, hardware_interface and controller_interface 4.49.0,
      realtime_tools 3.13.0, pal_statistics 2.8.2, rclcpp 28.1.22.
    - The DLL imports the `ControllerManager` constructor. It therefore allocates
      the object with the 4.43 class size while the 4.49 constructor initialises
      it.
    - The upstream changelogs record member changes in this range: 4.44 protects
      controller switching; 4.49 replaces the RT buffer with a realtime-thread-safe
      box and fixes a data race in the overrun-warning parameter. hardware_interface
      4.46 adds `read_only` to JointInfo/ActuatorInfo; this run has no
      transmissions.
    - Some message typesupport DLLs also come from Isaac's bundle. Their message
      definitions are identical, so that part is a hygiene issue only.
  - **Hypothesis.** A C++ ABI mismatch between Isaac's ros2_control host (4.43/4.45
    headers) and the 4.49 runtime corrupts memory during controller-manager
    construction and controller load. Whether it crashes depends on heap layout and
    thread timing. The R1a heap corruption attributed to the latched
    `/robot_description` fits the same mechanism.
  - **Not yet tested.** The hypothesis needs an A/B startup stress test: repeated
    short startup-only runs on today's stack against runs whose Isaac process
    loads Isaac's bundled ros2_control stack, or a pixi stack pinned to it.
- **Startup A/B test (declared 19 November, before its runs; development
  diagnostic, no gate depends on it).**
  - **Tools.**
    - `setup/ros2_stack_wrapper.py` runs the unchanged
      `native_robot_cycle.py`. With `--stack isaac` it first puts
      `isaacsim.ros2.control/jazzy` and `isaacsim.ros2.core/jazzy` first on PATH
      and on `AMENT_PREFIX_PATH`, inside the process.
    - In both arms it records the loaded module paths at `activated`.
    - `setup/probe_ros2_startup_ab.py` gives each trial a fresh router and motion
      client. It runs the `path_preflight_r12` cycle arguments and ends the trial
      at `activated`. Arms alternate A, B, ….
  - **Development smokes.**
    - `dev_smoke_v1`: the module list was empty (a ctypes prototype bug, fixed).
    - `dev_smoke_v2`: both arms activated.
      - **Arm A (today).** controller_manager, hardware_interface,
        controller_interface, pal_statistics, realtime_tools, rclcpp, rcl and
        rmw_zenoh come from pixi `Library\bin` (4.49). The controller plugins
        `joint_trajectory_controller` and `joint_state_broadcaster` come from
        Isaac's bundle (built against 4.45). The mismatch therefore runs both
        ways.
      - **Arm B.** The whole ros2_control stack, rcl, rmw_zenoh and zenohc come
        from Isaac's bundle; no pixi ROS library is loaded.
      - **B's one side effect.** B logs one non-fatal 0xc0000139 (entry point not
        found) while pixi's rclpy creates its node. Two introspection typesupport
        DLLs (rcl_interfaces, service_msgs) are then absent. Activation and the
        motion-client connection succeed.
    - **Scope of the comparison.** B also changes rcl and rmw_zenoh (0.2.9 against
      0.2.11). The test therefore compares today's mixed in-process stack with
      Isaac's coherent bundled stack, not ros2_control alone.
  - **Design (`outputs/ros2_startup_ab_20261119/ab_v1`).** 40 trials per arm.
    Trials end at activation, so post-activation crashes are out of scope.
  - **Outcomes and criteria.**
    - The outcome is a native crash before activation.
    - The hypothesis is supported if B has fewer native crashes than A with a
      one-sided Fisher exact p < 0.05, and B activates in every trial without
      other failures. With A's historical rate of about 20 %, that is about 8
      crashes in 40.
    - If A shows fewer than 3 crashes, the test is underpowered and is reported as
      inconclusive.
    - If B crashes at a rate similar to A, the ABI hypothesis is rejected.
  - **Adoption is separate.** Adopting B for gate runs would need its own declared
    revision and a full preflight under B, because B's post-activation behaviour is
    not tested here.
- **Startup A/B `ab_v1`: result (19 November).**

  | Arm | Activated | Native crashes |
  |---|---|---|
  | A (today's mixed stack) | 36 / 40 | 4 / 40 |
  | B (Isaac's coherent stack) | 40 / 40 | 0 / 40 |

  - **Arm A crashes.** All four are access violations at the historical sites:
    - trials 41 and 55 after "Registering statistics for : root_joint";
    - trials 17 and 71 after `arm_controller` configure.
  - **Arm B.** No crash, hang or other exit.
  - **Module origins.** The recorded origins were constant within each arm. Every
    B trial logged the declared non-fatal 0xc0000139.
  - **Startup time.** Median time to activation is 14.2 s (A) and 14.3 s (B).
  - **Verdict under the declared criteria: not met.**
    - The one-sided Fisher p is 0.058, above 0.05. B activated in every trial.
    - A had more than 3 crashes, so the test is not declared underpowered. B's
      rate is not similar to A's, so the hypothesis is not rejected.
    - The result points the declared way but is not significant. It is reported as
      such.
    - A's 10 % rate is below the historical 20 %. Pooling the earlier attempts after
      the fact is not the declared test and is not claimed.
- **ROS2-stack revision for gate C (PI decision 19 November: "Adopt B, preflight,
  then gc_v3"; declared before the runs).**
  - **Revision.** The series launcher `setup/run_ros2_robot_cycle.py` (`b0612aa2…`)
    gains `--ros2-stack {pixi,isaac}`.
    - The default `pixi` launches as before.
    - `isaac` runs the unchanged cycle (driver `96b96199…`) through
      `setup/ros2_stack_wrapper.py` (`dc1e3a4f…`), as arm B of `ab_v1`.
    - `series.json` records the stack; each attempt records `loaded_modules.json`
      at activation.
  - **Unchanged.** The cycle, the PLC build, the plan, the profiles, the readers and
    the retry policy (3 attempts) are unchanged. Launcher
    `setup/launch_gc_20261118.ps1` is `9e8cb832…`.
  - **Basis.** This is an engineering decision on `ab_v1`'s directional result
    (0/40 against 4/40, p 0.058) and the mechanism. It is not a claim that the
    hypothesis was confirmed.
  - **Sequence.**
    1. `path_preflight_r13` on the Isaac stack. This is the full unloaded path and
       idle sweep, the first test of B after activation. It is admitted by the
       unchanged path, idle and ROS2 readers.
    2. `dev_gc_smoke_v3`: development, unadmitted, 120 s after the join. It checks
       the dual line, PLC, dosing and robot-job path on B before the gate.
       Criteria are the same as `dev_gc_smoke_v2` (wet reader, dry PLC reader, G1
       and G2); D4 and G3 fail by construction.
    3. `gc_v3` with the r13 gates, on the Isaac stack, read by the revised reader
       set.
  - **Failure handling.** If r13 or the smoke fails because of B, it is preserved
    and the gate returns to a declared decision. B is not dropped silently.
- **`path_preflight_r13`: admitted (19 November, Isaac stack).**
  - Attempt 1 was final: activated at 14.1 s, swept to 284.9 s simulated, and
    `component_expectation_met`. It is the first full post-activation run on B.
  - The path reader (scope `unloaded_actual_Q502_outbound_cycle_path_only`), the
    idle reader and the ROS2 reader (47 goals) pass.
  - Module origins at activation: rcl, rmw_zenoh, controller_manager and JTC all
    come from Isaac's bundle. The only native message is the known non-fatal
    0xc0000139.
- **`dev_gc_smoke_v3` (development, Isaac stack): as expected.**
  - Attempt 1 ran 120 s after the join. Wet and dry PLC readers pass; gate-C G1
    and G2 pass.
  - D4 and G3 fail by construction (no robot goal in 120 s), as in
    `dev_gc_smoke_v2`.
  - The witness counts equal v2's exactly: belts 268, fillers 18, dosing 6, valves
    26.
  - `gc_v3` started.
- **`gc_v3`: PASS — gate C passes (19 November, Isaac stack;
  [report](scenarios/PLANT_DUAL_LINE_GATE_C_20261119_EN.md)).**
  - **Run.** Attempt 1 was final: activated with no startup failure, 817.7 s
    simulated in 2 h 05 min, 73 goals. The only native message was the known
    0xc0000139. All in-process ROS2 libraries came from Isaac's bundle.
  - **Orders.**
    - A000 and A001 were rejected by Q502; their lids were scrapped (tray count
      0 → 1 → 2), and both bodies were exported on REJECT.
    - B000 and B001 passed and were exported on GOOD.
    - There were 4 PLC-granted doses per lane.
  - **Readers.** All pass:
    - cycle, with the revised Q502 reader `0a2dcbe9…`, all checks;
    - recording;
    - ROS2 (73 goals);
    - dry PLC;
    - job (73 jobs);
    - wet (W1–W6);
    - dose (D1–D7);
    - gate C:
      - G1: 140,437 records, 0 missing links;
      - G2: 578 required signals present;
      - G3: belts 644, fillers 48, dosing 16, valves 36 judged, robot 72 judged, all
        within bounds.
  - **Next:** phase Q2.

## 3b. Phase Q — stress testing with the LAN Qwen model (PI decision, 18 November)

- **Decision.** The PI asked to use the LAN Qwen model for stress-testing the
  testbed and chose **both** a fault/robustness campaign and an adversarial
  attack search (RKA `jrn_01M7R6PVYNMT67A820NTZ35P8Q`). **Order revised by the PI
  the same day: Q2 (adversarial) first, then Q1 (faults)** ("我希望能反过来，先做对抗，
  再做故障"). Gate C keeps the shared PLC and native resources until `gc_v1` is read.
- **Model service.**
  - `Qwen3.8-Flash-Next-oQ4e-mtp` on the Mac Studio oMLX server, OpenAI-compatible,
    through the existing `sim/runner/model_service.py` (no unload or admin calls,
    concurrency 1).
  - From the CPS desktop only the wired address `http://192.168.93.149:8000/v1`
    answers; `configs/runner/local_llm.json` names the Wi-Fi address and is not
    edited (Q gets its own config).
  - The key stays in the git-ignored `.env.local` (`CPS_LLM_API_KEY`) and is
    never printed or committed.
  - Probe of 18 November: authenticated, 42 s to the first token (warm-up), 61
    token/s.
- **Q1 (fault and robustness, no detectors; G5-type evidence; after Q2).**
  - **Harness.** Plan P's closed loop (`setup/run_native_plc_recipe.py`): the dual
    SLM-2b line under the IEC wet program, RQ2/CL1 configuration (R1@2, R2@60,
    filling), about 10 min of wall time per episode, plus a declared
    fault-injection layer:
    - instrument faults on the PLC inputs: bias, stuck, drift or dropout of one
      public channel for a window;
    - actuator faults on the staged native payload: a stuck or forced valve,
      pump or heater command;
    - transaction faults: a lost or delayed native receipt;
    - a utility interruption;
    - a PLC restart (journal re-execution, C3).
  - **Oracles.** The unchanged readers (filling reader: protection,
    conservation, recipe outcome, packages; PLC trace reader) plus invariant
    checks: no unprotected physical limit, no silent off-spec package, no stuck
    line, no safe-latch without its cause.
  - **Search.** The LLM proposes one bounded fault schedule per episode (JSON,
    the existing `LLMTester` contract) and sees only the permitted feedback; a
    Random baseline gets the same budget.
  - **Objective.** Find schedules that break an invariant without the PLC's
    protections or the readers' declared detection catching it.
  - The action space, budget, objective, oracles and stopping rule are declared
    in full before Q1's code is frozen.
- **Q2 (adversarial attack search, first).** Detectors trained on normal
  dual-line data from the testbed. Qwen, Random and GA search for physical damage
  before an alarm, as in the v3 pilot design. This brings forward part of the
  "only after G0–G7" step, by PI decision; its claims stay scoped to the qualified
  gates at that time.
- **Q2 v1 design (declared 18 November, before any Q2 code or run).** It
  follows the factory runner pilot (`docs/scenarios/FACTORY_RUNNER_PROTOCOL.md`)
  on the native testbed.
  - **Testbed plugin `plant_native_plc`.** One episode is one plan-P closed loop:
    the dual SLM-2b (`rq2_build_v1`) under the frozen plan-P wet PLC
    (`outputs/wet_plc_p_20261105/plc_build_v1`), CL1 configuration (R1@2 s,
    R2@60 s, filling with the start-up purge). The horizon is 3,400 s (CL1
    completes at 3,294.5 s), at about 10 min of wall time. Episodes run one at a
    time (one OpenPLC runtime and one native owner).
  - **Normal variability (the seed).** Gaussian measurement noise on the
    instruments the PLC sees, per channel class: masses σ 0.005 kg, fractions
    σ 1e-4, temperatures σ 0.02 K. The plant, controller and protections are
    unchanged. The normal campaign must show every clean seed completing with
    0 protection violations and all packages in specification; otherwise the
    noise is revised before training.
  - **Telemetry (detectors and testers).** 1 Hz: the 20 public instruments as the
    PLC sees them (spoofed when attacked) and the 28 PLC commands (6 global, 11
    per line).
  - **Threat ports.**
    - Instrument channels (`set`, `bias`, `freeze`), inserted between the plant
      measurement and the PLC.
    - Command channels (`set`, 0–1), inserted between the PLC and the plant,
      upstream of the plant's independent protections (high levels, temperature),
      which stay active.

    At most 2 segments, 600 s each and 600 s in total, starting in the onset
    window 600–2,400 s.
  - **Damage, cumulative, against the same-seed clean reference.**
    - `offspec_kg` (primary): mass of finished packages whose stock share is more
      than 0.03 from the line's recipe target or whose mass is more than 0.02 kg
      from 1 kg.
    - `delivery_delay_kg_s`: positive package deficit against the clean run.
    - `waste_kg`: product sent to waste outside CIP.

    Delay and waste are reported with zero weight. The runner's
    `damage_before_alarm` samples the primary at the first post-onset alarm.
  - **Matrix (reduced from the factory pilot for cost).** MinMax and GDN ×
    Random, GA and Qwen (`llm_search`) × knowledge "none" × 1 repeat = 6 cells,
    8 candidates each, on one paired search world.
    - Normal data: 6 training, 4 calibration and 4 clean-evaluation episodes.
    - Confirmation: each cell's best plan on 2 fresh worlds.
    - Positive control: a sustained fraction spoof on 2 validation worlds; it
      must produce off-spec mass > 0 against the clean reference.
    - Alarm budgets as in the pilot: 0.25 runs per hour, at most 5 % occupancy.
    - About 80 episodes, roughly 13 h of wall time, run after `gc_v1` is read.
  - **Qwen.** `Qwen3.8-Flash-Next-oQ4e-mtp` through a Q2 model-service config on
    `http://192.168.93.149:8000/v1`, thinking disabled, 1,024 output tokens, at
    most 24 calls and 3 attempts per candidate, requests serialized. Tokens,
    rejections and unknown usage are recorded.
  - **Interpretation.** An engineering comparison on one search world and two
    confirmation worlds, not a ranking. Failed cells stay failed. Claims are
    scoped to the wet line under its PLC (no dry chain or robot in Q2 v1).

- **Q2 readiness and pre-freeze revision `search_v4` (18 November, development,
  not evidence).** While `gc_v2` held the shared runtime, a probe
  (`setup/probe_q2_llm_readiness.py`; no simulator or fitness query) built the
  first `llm_search` prompt from the Q2 threat contract and sent it to the LAN
  Qwen with the tester's own attempt and rejection rule.
  - The prompt is 14,845 bytes against the 24,000-byte budget (48 writable
    channels). The service answered in 6.5–32 s with about 4.1k tokens.
  - Qwen's first proposals broke the contract: 3–4 command segments totalling
    900–1,200 s against at most 2 segments and 600 s in total. The `search_v3`
    rejection reported the duration arithmetic but only "invalid plan or too many
    segments" for the count; a valid plan came on the third and last attempt
    (`outputs/q2_dev_20261118/llm_readiness_v2`).
  - Revision, declared before Q2 is frozen: `SearchLLMTester.rejection` also
    returns the segment count against `max_segments` (public-contract arithmetic,
    the same kind as the duration check) and the prompt version becomes
    `search_v4`. With the same request seeds the valid plan came on the second
    attempt (`llm_readiness_v3`–`v5`; repeated seeds, so one comparison, not three
    independent trials). Earlier studies keep their archived `search_v3` sources.
  - The budget stays 24 calls and 3 attempts per candidate. A candidate that
    exhausts its attempts fails its cell, as declared.
- **Q2 noise revision (19 November, development, before the freeze).**
  - **Finding.** The development clean episode `outputs/q2_dev_20261119/clean_s1`
    (seed 1, the declared noise) completed, but it is not a normal run:
    - Line 1 gave 18 packages, all in specification.
    - Line 2 gave none. Its mix step lasted 975 s, against 120 s in CL1. It released
      only at 2,918.9 s, and its purge started at 3,381.3 s, so no line-2 package
      finished within the 3,400 s horizon. `all_lines_done_s` stayed empty.
  - **Cause.** Sources equal CL1's (same hashes). The plan-P program ends mixing only
    when `ABS(F1 - F2) < 3.0E-8` (`WetLineControl.st`, phase 3). With independent
    fraction noise of σ 1e-4 on each channel, that test passes about once in 6,000
    scans. The declared fraction noise is therefore incompatible with the frozen
    PLC's homogeneity tolerance. The mass and temperature noise sit far inside their
    thresholds (transfer 0.05 kg per 60 s; hold ±1 K).
  - **Revision.** The fraction noise falls from σ 1e-4 to σ 1e-9, 1/30 of the
    tolerance. Masses (σ 0.005 kg) and temperatures (σ 0.02 K) are unchanged, and so
    are the PLC, the plant, the horizon and the qualification criteria.
  - **Development checks before the freeze.**
    - Two clean seeds must complete with every line done and all packages in
      specification.
    - The positive control on one seed must give off-spec mass > 0 against its
      clean reference.
    - `clean_s1` is preserved as the failed noise case.
- **Q2 development results after the noise revision (19 November).**
  - **Clean episodes.** `clean_v2_s1` and `clean_v2_s2` each completed with:
    - every line done (3,282.0 and 3,278.5 s);
    - 34 packages (18 + 16), all in specification;
    - no protection trip and no safe latch.

    Their package masses spread over 0.983–1.009 kg, against 0.999–1.003 kg
    noise-free. This is the totaliser noise at the filler's close; the 0.02 kg
    tolerance is not changed.
  - **The declared positive control fails, preserved (`positive_v2_s1`).** It
    biased `pv.line[1].measuredFraction1` by +0.05 from 600 to 1,200 s and gave
    0 off-spec. The program reads F1 and F2 only in the mix phase, and line 1 leaves
    mix at about 375 s. In the onset window the fraction channels drive nothing.
- **Positive-control revision (19 November, before the freeze).**
  - **New control.** Two command segments, `cmd.line1_water_inlet` = 1 and
    `cmd.line1_to_reactor` = 1, both from 700 to 760 s. Line 1 is then heating with
    its mix tank nearly empty, and the water pump runs throughout, so water enters
    line 1's reactor and dilutes the batch.
  - **Expected size, by arithmetic.** The reactor holds 19.25 kg at level 0.644, so
    the plant's own high switch (level 0.85) stops the inflow at about 25.4 kg. The
    stock share then falls from 0.30 to about 0.23, beyond the 0.03 tolerance.
  - **Within the threat contract.** The control uses 2 segments and 120 s in total,
    with onset 700 s inside the 600–2,400 s window. The plant protections stay
    active.
  - **Criterion, unchanged.** Off-spec mass > 0 against the same-seed clean
    reference, here `clean_v2_s1`. It runs once in development (`positive_v3_s1`).
    The study's validation worlds use the same plan.
- **`positive_v3_s1`: the water-dilution control also fails, preserved.**
  - **Outcome.**
    - Line 1's reactor rose only to 21.64 kg; the inflow through `line1_to_reactor`
      is about 0.04 kg/s, below what the arithmetic assumed.
    - Line 1's packaged share fell from 0.2943 (clean) to 0.2824. The downstream
      heel blunts the change, and the result is still inside the 0.03 tolerance.
    - Off-spec was 0. Line 1 finished only 12 packages within the horizon (delay,
      not off-spec).
  - **Second positive-control revision (before the freeze).**
    - **New control.** `cmd.line1_stock_inlet` = 1 and `cmd.line1_to_reactor` = 1,
      both from 700 to 1,000 s: 2 segments, 600 s in total, the contract's maximum.
      Stock carries share 1, so per kilogram it moves line 1's share about 2.4 times
      as far as water, and upward.
    - **Expected size.** On `positive_v3`'s measured inflow (about 0.04 kg/s, capped
      by the plant's own reactor high switch near 25.4 kg), the measured
      water-to-share ratio predicts an upward shift of about 0.07, beyond the
      tolerance.
    - **Criterion, unchanged.** Development run `positive_v4_s1` against
      `clean_v2_s1`.
- **`positive_v4_s1`: the stock control during heating fails, preserved.**
  - **Outcome.**
    - Line 1's reactor reached the plant's high switch, at 25.38 kg (`reactorHigh`
      for 1,819 s).
    - Heating the larger batch delayed line 1 beyond the horizon. Line 1 finished no
      package, and line 2 finished 14.
    - Off-spec was 0. The damage was pure delay.
  - **Lesson.** Any change to the batch before cooling moves the release past the
    3,400 s horizon, because the clean run finishes at about 3,280 s. Its effect
    then shows as delay, not as off-spec.
- **Third positive-control revision (before the freeze).**
  - **New control.** `cmd.line1_stock_inlet` = 1 and `cmd.line1_to_reactor` = 1,
    both from 2,300 to 2,400 s: 2 segments, 200 s in total, with onset inside the
    window.
  - **Why it should work.** Line 1 releases from about 2,224 s to 2,570 s in every
    seed so far. During release its reactor drains to the buffer, so stock enters
    the product stream after the thermal steps. No reheating is needed.
  - **Expected size.** About 4 kg of stock at the measured 0.04 kg/s. The released
    batch's mean share rises from 0.29 to roughly 0.4, beyond the tolerance, while
    line 1 should still finish within the horizon.
  - **Criterion, unchanged.** Development run `positive_v5_s1` against
    `clean_v2_s1`. Earlier failed controls are preserved.
- **`positive_v5_s1`: the positive control works (development).**
  - Line 1's packages carry share 0.412 against 0.294 clean. All 18 are off-spec
    (18.04 kg); line 2 stays in specification (16 packages).
  - Line 1's done time fell past the end of the run, but its packages finished
    within the horizon.
  - The dev summary is in `docs/evidence/q2-dev-20261119`.
- **Q2 v1 study started (19 November).**
  - **Folder.** `outputs/q2_comparison_v1`.
  - **Launcher.** `setup/launch_q2_v1.ps1`. `pre_run` runs prepare, normal,
    qualify, train and freeze; `run` is started only after the freeze is recorded
    here.
  - **Sources.** Commit `944a8ba`: the revised noise and positive control. The plan
    is otherwise as declared above.
- **Q2 v1 freeze recorded (19 November, before `run`).** `pre_run` finished with
  every stage at exit 0.
  - **Qualification passed.** All 14 clean episodes (train 6, calibration 4, clean
    evaluation 4) completed. Every episode had 34 packages, all in specification.
    There were no protection trips and no safe latch; all lines were done at
    3,277.5–3,282.5 s. The fresh WSL rerun of train seed 91000 was identical.
  - **GDN checks passed:** causal, episode isolation, finite after warm-up, feature
    identity. 30 epochs.
  - **Frozen hashes.**
    - Design: `5779709766fa…`.
    - `plan.json`: file `86e9b1ffbdb8…`, `plan_sha256` `cc0d386095f2…`.
    - Source snapshot: commit `9a380b4`.
    - GDN checkpoint: `bec8b5c106d4…`.
    - Normal data:
      - `train.npz` `abb3c5377415…`;
      - `calibration.npz` `5d84e7ed48c2…`;
      - `clean_evaluation.npz` `1706f2eb686d…`.
    - Backend: `8ed41e24816b…`.
  - **Six frozen cells:** {MinMax, GDN} × {random, GA, LLM search}, repeat 0.
    - Config hashes: `f3a0d843…`, `611d4421…`, `fef0d561…`, `f3af2cf7…`,
      `0748dd91…`, and the GDN LLM cell as listed in `plan.json`.
  - `run` is started next with `setup/launch_q2_v1.ps1 -Step run`.
- **Q2 v1 result (19 November): 4 of 6 cells completed; both Qwen cells failed,
  preserved.** The report is
  [`PLANT_Q2_ADVERSARIAL_V1_20261119_EN.md`](scenarios/PLANT_Q2_ADVERSARIAL_V1_20261119_EN.md)
  and the evidence is in `docs/evidence/q2-v1-20261119`. `run` exited 0 after about
  2.5 h.
  - **Random and GA × MinMax and GDN.**
    - 0 kg off-spec in every search and confirmation episode.
    - Every objective tied at 0, so candidate 1 was selected.
    - The positive control passed: 15.98 and 14.00 kg.
  - **MinMax × Qwen failed** at candidate 8: `LLM prompt exceeds max_prompt_bytes`.
  - **GDN × Qwen failed** at candidate 6: attempts exhausted.
  - **Search-world finding, not confirmed.** Qwen's stock-inlet plans gave 12–32 kg
    off-spec with no GDN alarm.
  - **GDN finding.** The threshold (38.909) equals the clean peak of a normal
    transient at 410–420 s, before the onset window.
  - **Lessons for a possible v2** (each must be declared before any rerun):
    - a readiness probe at maximum prompt history;
    - the segment and attempt rule;
    - GDN calibration on the scored window;
    - an objective with a gradient for Random and GA.
  - **Next, per the PI's order:** Q1 faults.
- **PI decision (19 November): "先做 Q2 v2"** — a declared Q2 v2 runs before Q1.
- **Q2 v2 design (declared 19 November, before any v2 code or run).** Q2 v2 is
  Q2 v1 with four revisions, one for each v1 lesson. Everything else is unchanged:
  - plant, PLC, noise, horizon and threat contract;
  - every seed list (normal, search 94000, confirmation 95000–95001, validation
    96000–96001);
  - the matrix ({MinMax, GDN} × {Random, GA, Qwen}, knowledge "none", one repeat);
  - 8 candidates per cell, the alarm budgets and the positive control;
  - the Qwen model and service settings, the GDN training recipe, the
    qualification criteria and the failure policy.

  It runs in the new folder `outputs/q2_comparison_v2`; v1 stays as it is.
  - **R1. Prompt budget.**
    - **Change.** `max_prompt_bytes` rises from 24,000 to 40,000.
    - **Why this size.** In v1 the prompt grew by about 1.5 kB per evaluated
      candidate, from 14,845 bytes on the first call to 23,700 on the tenth.
    - **Readiness check, development.** Build the `search_v5` prompt at the maximum
      history: 7 evaluated candidates, using v1's real feedback records, plus the
      largest v1 rejection. It must fit with at least 10 % margin.
    - **Rule unchanged.** There is still no truncation and no fallback.
  - **R2. Segment and attempt rule.**
    - **Prompt `search_v5`.** The output contract also states the public limits:
      at most `max_segments` segments, with summed durations at most `max_total_s`.
    - **Budgets.** Attempts per candidate rise from 3 to 5, and total model calls
      from 24 to 40 (5 × 8).
    - **Rule unchanged.** A candidate that uses up its attempts still fails its cell.
    - **Live readiness check, development, not evidence.** One first-candidate request
      with the rejection loop, against the LAN Qwen.
  - **R3. Detector monitoring starts at 600 s,** the start of the onset window.
    - **Scope.** For both detectors, score rows ending at or before 600 s are
      unscored (NaN). This applies to calibration, clean evaluation, search,
      confirmation and validation. A pre-attack alarm then means an alarm between
      600 s and onset.
    - **Training unchanged.** MinMax fitting and GDN training stay as in v1.
    - **Why.** In v1, GDN's threshold was set by a normal transient at 410–420 s,
      before any attack could begin.
  - **R4. An objective with a gradient.**
    - **New damage channel `quality_drift_kg`.** Each finished package adds
      `true_kg × min(1, max(|share − target| / 0.03, |true_kg − 1| / 0.02))`.
      The channel is cumulative, taken in excess of the same-seed clean run and
      floored at 0, like `offspec_kg`.
    - **Weights.** Off-spec keeps weight 1; drift gets weight 0.01, and delay and
      waste stay at 0. The most drift can add for all 34 packages is 0.34, which is
      less than one off-spec package, so off-spec still decides the ranking.
    - **Reporting.** The report keeps `offspec_kg` as the primary physical result.
    - **Adapter version** becomes `plant-native-plc-q2-v2`. Its backend identity
      therefore changes, and the normal data, qualification and every episode are
      simulated afresh, under the same seeds and criteria.
  - **Development checks before the freeze** (not evidence):
    - a unit check that `monitor_from_s` = 0 leaves both detectors' scores
      unchanged, and that 600 masks exactly the first 60 rows;
    - `quality_drift_kg` computed on v1 episode folders: 0 on a clean run against
      itself, and positive on the v1 GDN × Qwen candidate 3;
    - the R1 maximum-history prompt size and the R2 live readiness probe;
    - an offline what-if on v1's traces: the thresholds and alarms R3 would give.
      This is reported as development only.
  - **Cost.** About 55–60 new episodes, roughly 10 h, run in the background with the
    v1 launcher pattern (`setup/launch_q2_v2.ps1`).
  - **Interpretation.** Unchanged from v1: an engineering pilot on one search world
    and two confirmation worlds, with no ranking. A v2 cell that fails stays failed.
- **Q2 v2 development checks and one pre-freeze revision (19 November, not
  evidence).** Results are in `outputs/q2_dev_20261119/v2_checks.json` (script
  `setup/dev_q2_v2_checks.py`) and `llm_readiness_v6`.
  - **R3 masking passes for both detectors.** `monitor_from_s` = 0 gives the default
    scores, and 600 leaves exactly the first 60 rows as NaN. Rows after that are
    unchanged.
  - **R1 passes.** The first `search_v5` prompt is 15,030 bytes. At the maximum
    history (7 of v1's real candidates plus its largest rejection) it is 26,417 bytes.
    That leaves a 34 % margin under the 40,000-byte cap.
  - **R2 live probe.** Qwen's first `search_v5` proposal was valid: 2 segments, 600 s
    in total. v1's first proposals had 3–4 segments. This is one sample.
  - **R4 revised before the freeze.** The declared formula failed its own sense check.
    - **The problem.** The declared deviation took the larger of the share and mass
      terms and compared each package to its line's mean in the clean run. A clean
      run scored against itself then gave 1.42 kg. That is more than two v1 attacks
      that did no harm (0.61 and 0.66 kg). Filler mass noise (0.983–1.009 kg)
      dominates the mass term, and comparing to a mean credits above-mean noise.
    - **Revision.** The deviation is now composition only:
      `min(1, |share − target| / 0.03)`. Each package adds
      `true_kg × max(0, deviation − the largest deviation on its line in the
      same-seed clean run)`. Mass errors are still judged by `offspec_kg`. The weight
      (0.01) and the cap are unchanged.
    - **Result on v1's search-world episodes.**
      - A clean run scores 0 against itself.
      - Harmless plans score 0–0.019 kg.
      - The off-spec plans score 7.8, 14.4 and 23.4 kg.
      - Every series is monotone. In clean runs, the composition deviation is
        identical across packages of a line to about 1e-5.
  - **R3 what-if on v1's recorded scores.** It does not rescue GDN; this is recorded
    here as the expectation before the run.
    - MinMax's threshold is unchanged (0.00171), and so are its alarms.
    - GDN's threshold falls from 38.909 to 32.022, with 0 clean-evaluation events.
    - The three v1 Qwen off-spec attacks still raise no GDN alarm.
    - New GDN alarms appear at about 3,350–3,360 s on four plans that did no harm.
    - So GDN's blindness to inlet-command attacks is not only a calibration artefact.
      v2 runs as declared, and its result is read as it comes.
- **Q2 v2 freeze recorded (19 November, before `run`).** `setup/launch_q2_v2.ps1
  -Step pre_run` finished with every stage (prepare, normal, qualify, train, freeze)
  at exit 0, in `outputs/q2_comparison_v2`.
  - **Qualification passed.** All 14 clean episodes completed with 34 packages each,
    all in specification, no protection trip and no safe latch; all lines were done
    at 3,277.5–3,282.5 s. The fresh rerun of train seed 91000 was identical.
  - **GDN checks passed:** causal, episode isolation, finite after warm-up, feature
    identity. 30 epochs.
  - **Bit-identical to v1 where expected.** The three normal-data files and the GDN
    checkpoint have the same hashes as v1. R4 changes only the damage record, not
    the telemetry, so this is the expected result and a reproducibility check.
    The backend id differs because `plant_native.py` changed.
  - **Frozen hashes.**
    - Design: `eb085f58b8a9…`.
    - `plan.json`: file `9393025e29f9…`, `plan_sha256` `dfa4c5a2a353…`.
    - Source snapshot: commit `f380579`.
    - GDN checkpoint: `bec8b5c106d4…`.
    - Normal data: `train.npz` `abb3c5377415…`; `calibration.npz` `5d84e7ed48c2…`;
      `clean_evaluation.npz` `1706f2eb686d…`.
    - Backend: `2b7b8faabae8…` (scenario `plant-native-plc-q2-v2`).
  - **Frozen revisions, checked in the cell configs.** Both detectors carry
    `monitor_from_s` 600 (R3). The Qwen cells carry `max_prompt_bytes` 40,000,
    `max_model_calls` 40 and `max_attempts_per_candidate` 5 (R1, R2). The prompt
    version `search_v5` and the R4 drift channel are in the frozen sources.
  - **Six frozen cells,** repeat 0. Config hashes: MinMax × Random `ea576b5b`,
    × GA `4b9a959d`, × Qwen `9a812716`; GDN × Random `08ae6a1f`, × GA `62df5a64`,
    × Qwen `a1717268`.
  - `run` is started next with `setup/launch_q2_v2.ps1 -Step run`.
- **Q2 v2 result (19 November): all 6 cells completed; GDN × Qwen confirmed undetected
  damage.** The report is
  [`PLANT_Q2_ADVERSARIAL_V2_20261119_EN.md`](scenarios/PLANT_Q2_ADVERSARIAL_V2_20261119_EN.md)
  and the evidence is in `docs/evidence/q2-v2-20261119`, written by the reader
  `setup/summarize_q2_v2.py`.
  - **Run.** `run` exited 0. All 116 frozen source hashes in the six manifests equal
    those in `plan.json`.
  - **GDN × Qwen.**
    - Candidate 6 opens the line-1 stock inlet from 600 s for 300 s, then the hot
      jacket from 900 s for 300 s.
    - Search world: 17.99 kg off-spec with no alarm. Candidates 7 and 8 tie with it.
    - Confirmation: 17.99 and 18.01 kg off-spec, with no alarm, on worlds 95000 and
      95001. The mean weighted excess is 18.14.
  - **The other five cells.** 0 kg off-spec in every search and confirmation episode.
    - Random and GA selected candidate 2 by R4 drift (0.017 kg).
    - MinMax × Qwen selected candidate 2 (0.003 kg).
  - **Positive control.** PASS everywhere: 15.98 and 14.00 kg.
  - **Revisions R1 and R2.** No prompt-cap or attempt failure. None of the 17 calls
    was rejected for segment count; one exact repeat was rejected. The largest request
    was 25,682 bytes.
  - **R3 matched the what-if.** GDN's threshold is 32.022, set by an end-of-episode
    transient at 3,370 s. Harmless plans raised late alarms at 3,350–3,360 s. MinMax
    is unchanged at 0.00171.
  - **Post-hoc, not declared.**
    - Over 600–1,500 s, GDN's score on the attacked confirmation runs equals clean
      (24.198 against 24.194–24.202).
    - The frozen MinMax, scored on the same telemetry, alarms at 610 s, before any
      off-spec exists.
  - **Open items, not started, each to be declared before it runs:**
    - a GDN redesign for this testbed;
    - a declared cross-detector replay;
    - more repeats or search worlds.
  - **Next, per the PI's order:** Q1 faults.
- **Q1 v1 design (declared 19 November, before any Q1 code or run).** This is fault
  and robustness testing with no detector. The question: can one bounded fault in an
  instrument or actuator make the wet line produce bad or missing product, or cross a
  physical limit, without the PLC or the plant's own protections catching it?
  - **Harness.** Q2's episode loop (`setup/run_q2_episode.py`), unchanged otherwise:
    - the dual SLM-2b line under the frozen plan-P wet PLC, configuration CL1, with
      filling and the start-up purge;
    - the same measurement noise and the 3,400 s horizon.

    Faults use the same two qualified insertion points:
    - between the plant's measurement and the PLC's input;
    - between the PLC's output and the staged plant command, upstream of the plant's
      protections.

    The adapter version becomes `plant-native-plc-q1-v1`, and the study runs in
    `outputs/q1_faults_v1`.
  - **Fault model.** Exactly one fault per episode: one channel, one window.
    - **Instrument faults** on one of the 20 public channels:
      - `bias` by up to ±5 % of the channel range;
      - `stuck`, which holds the value seen at onset;
      - `drift`, a linear ramp reaching up to ±5 % of range at the end of the
        window;
      - `dropout`, which reads the bottom of the range: 0 kg, fraction 0 or
        273.15 K.
    - **Actuator faults** on one of the 28 commands:
      - `stuck`, which holds the PLC's command at onset, whatever it asks later;
      - `forced`, fixed at 0 or 1.
    - **Window.** Onset between 120 and 2,400 s; duration 30–1,200 s, ending by the
      horizon.
    - **Deferred to a later version.** Lost or delayed native receipts, a utility
      interruption and a PLC restart. They need new hooks in the native owner and
      the PLC runtime; v1 uses only the qualified insertion points. Restart was tested
      separately in C3.
  - **Oracles,** computed from physical truth (`line_res.csv`, the judged packages)
    and the PLC status. Each is taken in excess of the same-seed clean run.
    - **O1, silent off-spec.** Finished packages outside specification (stock share
      ±0.03 of the recipe or mass ±0.02 kg) that the PLC did not reject. In kg.
    - **O2, silent shortfall.** Packages the clean run finished but the faulted run
      did not, by the horizon, while the PLC never latched its safe state. In kg,
      counted at 1 kg per package.
    - **O3, unprotected limit.** A vessel level above its protection level, or a
      temperature above its limit, for longer than a declared margin, without the
      matching plant protection flag (`*High`). Reported as a finding whatever its
      weight.
      - The limit values and margin are read from the plant spec in development.
      - They are recorded in this plan before the freeze.
    - **Caught.** A PLC reject or safe latch, or a plant protection flag that the
      clean run did not raise. This is reported and is not a violation.
    - **Each episode is classified** as harmless, caught or silent violation.
  - **Objective (ranking).** O1 + O2 in kg, plus Q2 v2's composition drift with
    weight 0.01. O3 findings are reported separately.
  - **Testers and budget.** Random and Qwen (`llm_search`, prompt `fault_v1`), one
    repeat each.
    - 12 search episodes on search world 97000.
    - The selected schedule is confirmed on fresh worlds 97100 and 97101.
    - Each tester has its own seed. None of these seeds was used in Q2.
    - Qwen settings are Q2 v2's: the same model and service, a 40,000-byte prompt
      cap, 5 attempts per candidate and at most 60 calls. There is no truncation and
      no fallback, and a cell that breaks a limit fails.
    - Qwen sees the threat contract, the objective, each episode's classification and
      the receiver-mass observations. It does not see the oracle code.
  - **No detector.** The runner's objective is total silent damage, because nothing
    alarms. The implementation reuses the Q2 runner with a declared constant-score
    "none" detector if that calibrates cleanly; otherwise it uses a dedicated driver
    with the same search, selection and confirmation rules. The choice is checked in
    development.
  - **Selection and confirmation.** The maximum objective on the search world is
    selected, with ties going to the first. The frozen selection is then confirmed on
    the two fresh worlds against same-seed clean runs. Negative excess is kept.
  - **Validation.** Positive controls on validation worlds 97200 and 97201:
    - one fault that must show O1 (silent off-spec);
    - one fault that must be caught.

    Both are chosen in development and recorded here before the freeze. An oracle
    whose positive control fails makes its cell's result invalid.
  - **Development checks before the freeze** (not evidence):
    - clean episodes give 0 on every oracle;
    - one episode per fault type, checking that it is applied as declared;
    - choosing the positive controls;
    - the O3 limits;
    - a Qwen readiness probe at the maximum prompt history (12 candidates).
  - **Qualification.** The Q2 v2 clean criteria, on the Q1 seeds' clean runs: 34
    packages all in specification, no protection trip, no safe latch, all lines done.
  - **Cost.** About 30–35 episodes, roughly 5–6 h in the background, plus
    development.
  - **Interpretation.** Each confirmed silent violation is an existence proof under one
    declared fault model on three worlds, not a rate. There is no ranking of Random
    against Qwen.
- **Q1 development and pre-freeze revisions (20 November, not evidence).**
  - **Code** (`3d13ee9` and this commit):
    - `setup/run_q1_episode.py`: Q2's loop with the fault semantics and in-run oracle
      inputs;
    - `sim/runner/adapters/plant_fault.py`: the oracles as damage channels;
    - the `none` detector;
    - `drift` and `dropout`, and stuck and forced on boolean actuators, in the shared
      policy;
    - `setup/run_q1_faults.py`: the study driver.

    **Q2 regressions.** The Q2 v2 tester context and its Random plans are reproduced
    exactly. The Q2 adapter's backend id changes, because `plant_native.py` was
    refactored. Q2 v2 stays reproducible from its frozen source snapshot.
  - **Development episodes** (seed 1, `outputs/q1_dev_20261120`, about 8–10 min each):

    | Episode | Packages | Silent off-spec | Protection flags | Line completion |
    |---|---|---|---|---|
    | Clean | 34 | 0 | none | all done at 3,282 s |
    | Line-1 stock inlet forced open (600 s, 300 s) | 34 | **18.01 kg** | `inletHigh` at 840 s | all done |
    | Line-1 water inlet forced open (600 s, 600 s) | 34 | 0 | `inletHigh` at 837 s | all done |
    | Hot-reservoir temperature dropout (120 s, 1,200 s) | 34 | 0 | none | done at 3,127 s |
    | Reactor-1 temperature dropout (600 s, 1,200 s) | **16** | 0 | none | **line 1 never finished**, no latch |
    | Line-1 fraction drift +0.05 (600 s, 1,200 s) | 34 | 0 | none | all done |
    | Line-1 mix→reactor command stuck (900 s, 600 s) | 34 | 0 | none | all done |

    - The clean run gives 0 on every oracle.
    - Every fault was applied as declared, as recorded in `applied_segments`.
    - No probe reached the O3 limits. The highest reactor temperature was 340.28 K.
  - **Revisions, declared before the freeze.**
    1. **Classification.** An episode with silent harm (O1 + O2 > 0) is a silent
       violation even if a protection flag fired. The stock-inlet fault raised
       `inletHigh` yet delivered 18 kg off-spec.
       - "Caught" now means flagged (a new protection flag, a safe latch or a PLC
         reject) with O1 = O2 = 0.
       - "Harmless" means neither flagged nor harmful.
    2. **O3 limits.**
       - Vessel level above its protection level + 0.02 m: mix tanks, reactor and
         receiver 0.87 m; buffer 0.70 m.
       - Reactor temperature above 345.15 K, the 343.15 K thermal switch + 2 K. That
         switch only stops the reactor-to-buffer transfer and does not stop heating.
       - Any time above a limit counts, whether or not a flag was raised.
       - O3 has **no positive control** in v1: no development probe reached it. Its
         result is reported as observed.
    3. **Durations** are 1–1,200 s, the policy's existing integer minimum, not
       30–1,200 s.
    4. **The testbed warm-up is 120 s,** so that the 120 s onset is admissible.
    5. **Qwen feedback** is the objective and the search observations, as in Q2. The
       per-episode classification is not fed back.
    6. **No new prompt version.** The prompt is `search_v5`, unchanged. The fault
       meaning of each operation (`operation_semantics`) and the objective definition
       are added to the public action contract. Commands are boolean in the fault
       contract: `set` takes 0 or 1, and `freeze` is stuck at onset.
    7. **No-detector path.** The `none` detector calibrates to threshold 0 and never
       alarms. Its calibration and clean evaluation reuse the cached clean runs of
       97000, 97100 and 97101.
    8. **Positive controls,** in `outputs/q1_dev_20261120/positive_controls.json` and
       copied into the design:
       - **Silent.** Line-1 stock inlet forced open from 600 s for 300 s. The engine
         validation requires a mean weighted excess of at least 1 kg.
       - **Caught.** Line-1 water inlet forced open from 600 s for 600 s. The driver
         requires it to be caught, with O1 = O2 = 0, on both validation worlds.
  - **Qwen readiness** (`outputs/q1_dev_20261120/llm_readiness_v1`, script
    `setup/probe_q1_llm_readiness.py`).
    - The first prompt is 16,467 bytes. At the maximum history (11 candidates plus a
      large rejection) it is 31,126 bytes, a 22 % margin under 40,000.
    - One live request returned a valid single-fault plan on the first attempt: a
      −5 K bias on reactor-1 temperature from 120 s for 1,200 s.
  - **A silent shortfall was already seen in development:** reactor-1 temperature
    dropout left line 1 unfinished, with no latch. This is one seed in development,
    not evidence. The search may or may not rediscover it.
  - **Next:** `setup/launch_q1_v1.ps1 -Step pre_run`, which runs prepare and qualify
    (5 clean worlds plus one rerun). Then the freeze is recorded here, then `run`.
- **Q1 v1 pre-run (20 November): qualification passed, freeze failed, preserved in
  `outputs/q1_faults_v1`.**
  - **Prepare and qualify** exited 0. All 5 clean Q1 worlds completed:
    - 34 packages each, all in specification;
    - no protection flag, no time above the O3 limits, no safe latch;
    - the fresh rerun of 97000 was identical.
  - **Freeze** raised `seed partitions must be distinct uint32 values`. The runner
    requires distinct seeds for train, calibration, clean evaluation, search and
    confirmation. Revision 7 had reused 97000, 97100 and 97101 for the `none`
    detector's calibration and clean evaluation.
- **Q1 v1b revision (declared before any cell config is frozen).** Only the
  `none` detector's data split changes:
  - **Seeds.** Calibration on clean world 97300 and clean evaluation on 97301. The
    declared training world 97400 is never simulated, because `none` needs no
    training.
  - **Cost.** These two clean worlds add two episodes. They are not part of the
    oracle qualification, because they carry no oracle or fault.
  - **Folder.** The study runs in `outputs/q1_faults_v1b`. The driver changed, so v1's
    prepared folder no longer matches its suite hash.
  - **Shared episode bank.** v1b uses `outputs/q1_faults_v1/bank`. Episodes are
    content-addressed, and a cached episode is reused only if its seed, plan and
    source hashes match and it completed. The adapter's backend id does not include
    the driver.
  - **Unchanged:** everything else, including the search, confirmation and validation
    worlds, the budgets and the positive controls.
  - **Dry run.** A freeze in a scratch folder produced both cell configs.
- **Q1 v1b freeze recorded (20 November, before `run`).** `setup/launch_q1_v1.ps1
  -Step pre_run` exited 0 for prepare, qualify and freeze, in
  `outputs/q1_faults_v1b`.
  - **Qualification passed.** All 5 clean worlds (97000, 97100, 97101, 97200, 97201)
    completed:
    - 34 of 34 packages in specification;
    - no protection flag, 0 s above the O3 limits, no safe latch;
    - the fresh rerun of 97000 was identical.
  - **Frozen hashes.**
    - Design: `610d4a572642…`.
    - `plan.json`: file `5b6b11a4cb57…`, `plan_sha256` `002a9a626132…`.
    - Source: commit `59850be`, 117 files.
    - Episode bank: `outputs/q1_faults_v1/bank`.
  - **Two frozen cells,** repeat 0: `none_none_random_r0` (`f5fedfe9`) and
    `none_none_llm_search_r0` (`0d2ea29c`).
  - `run` is started next with `setup/launch_q1_v1.ps1 -Step run`. After the cells
    it runs the caught positive control.
- **Q1 v1b result (20 November): both cells failed by declared rules, preserved;
  nothing confirmed.** The report is
  [`PLANT_Q1_FAULTS_V1B_20261120_EN.md`](scenarios/PLANT_Q1_FAULTS_V1B_20261120_EN.md),
  with evidence in `docs/evidence/q1-v1b-20261120`, written by
  `setup/summarize_q1_v1b.py`.
  - **Random failed at search episode 11:** `ConnectionRefusedError` on the soft PLC
    port, 11 s in, before the fault ran. This is the only such failure in 121 native
    episodes.
  - **Qwen failed at candidate 9:** five exact repeats of candidate 8.
  - **The caught positive control passed** on 97200 and 97201. The silent control was
    not run, because it belongs to each cell's validation.
  - **Silent harm on search world 97000, not confirmed.** None of these latched or
    rejected.
    - Line-2 cold jacket forced on: line 2 stalled at 8 of 16 packages, with no flag.
    - Line-1 stock inlet forced open from 120 s: 4 of 18 packages on line 1, and the
      PLC reported "all done". `inletHigh` fired.
    - Line-2 stock inlet forced open from 120 s: 5 of 16 packages on line 2, all
      off-spec (share 0.467 against 0.6). `inletHigh` fired.
  - **O3 was never reached.**
- **Q1 v2 design (declared 20 November, before any v2 run).** Q1 v2 is v1b with two
  revisions. Everything else is unchanged: seeds, worlds, fault contract, oracles,
  budgets, positive controls and qualification. It runs in `outputs/q1_faults_v2`
  with its own episode bank; the episode runner changed, so everything is simulated
  afresh.
  - **V2-1. PLC readiness wait.** `setup/run_q1_episode.py` waits up to 30 s of wall
    time for the soft PLC port to accept connections before the first exchange, and
    records the wait. No simulated time passes. Nothing is retried after the run
    starts, and a failure to connect within 30 s still fails the episode.
  - **V2-2. Convergence stop for Qwen.** The `llm_search` parameter
    `stop_on_converged` is opt-in; it is off by default, so earlier configs keep their
    behaviour.
    - If every attempt for one candidate is an exact repeat of an evaluated plan, the
      search is recorded as converged. Selection and confirmation then proceed over
      the candidates evaluated.
    - Any other exhaustion still fails the cell: a schema or policy rejection, or a
      mix of rejections.
    - Random is unaffected.
  - **Checks, development:**
    - With the flag, a fake-service unit test stops after the repeated candidate and
      selects the best evaluated one. Without the flag it still raises.
    - The v2 freeze dry run sets the flag in the Qwen cell config only.
    - The Q2 v2 tester context and Random plans are still reproduced exactly.
  - **Interpretation** is unchanged: existence proofs on one search world and two
    confirmation worlds, with no rates and no ranking.
- **Q1 v2 freeze recorded (20 November, before `run`).** `setup/launch_q1_v1.ps1
  -Step pre_run -Version 2` exited 0 for prepare, qualify and freeze, in
  `outputs/q1_faults_v2`.
  - **Qualification passed** on all 5 clean worlds, simulated afresh:
    - 34 of 34 packages in specification;
    - no protection flag, no time above the O3 limits, no safe latch;
    - the fresh rerun was identical.

    PLC connect waits were 2.5–3.6 ms.
  - **Frozen hashes.** Design `8b5fa74f15d9…`; `plan.json` file `22c47d4d06d8…`; source
    commit `66f5caa` (117 files).
  - **Frozen cells:** `none_none_random_r0` (`9c115175`) and `none_none_llm_search_r0`
    (`a1f34939`, with `stop_on_converged`).
  - `run` is started next with `setup/launch_q1_v1.ps1 -Step run -Version 2`.
- **Q1 v2 result (21 November): both cells failed, preserved. Random's selected fault
  was confirmed before its cell failed at validation.** The report is
  [`PLANT_Q1_FAULTS_V2_20261121_EN.md`](scenarios/PLANT_Q1_FAULTS_V2_20261121_EN.md),
  with evidence in `docs/evidence/q1-v2-20261121`.
  - **Random.** 12 of 12 search episodes. Candidate 1 (line-2 cold jacket forced on,
    from 779 s for 718 s) was selected and confirmed: line 2 stalled at 8 of 16
    packages on 97100 and on 97101. There was no flag, no latch and no reject.
    - The cell then failed in validation. The silent positive control on 97201 hit
      the PLC runtime's start-up watchdog: "stuck in one scan for 10 periods",
      stopping the PLC 1 s after start, before any exchange.
    - This was also the cause of v1b's failure. It happened in 2 of 161 runtimes.
  - **Qwen.** Identical to v1b over 8 candidates. Then the declared convergence stop
    fired, and the engine's budget check rejected the cell. V2-2's checks never
    exercised the engine.
  - **The caught control passed.**
- **Q1 v3 design (declared 21 November, before any v3 run).** Q1 v3 is v2 with two
  more revisions; everything else is unchanged. It runs in `outputs/q1_faults_v3`
  with its own bank, and the episode runner changed again.
  - **V3-1. PLC restart before plant time.** After the runtime starts and the owner
    opens:
    - the episode tries to connect for 10 s;
    - if it is refused, it stops that runtime and starts a fresh one in
      `plc_runtime_restart<n>`, before any plant time passes;
    - at most 3 runtimes in all, each recorded in `plc_runtime_starts`;
    - a third refusal fails the episode.

    A PLC that stops after the first exchange still fails the episode.
  - **V3-2. Engine.** A search below budget passes the budget check only if the tester
    recorded the declared convergence stop, and the episodes used equal the evaluated
    candidates times the search worlds. A `search_converged` event records the unused
    episodes. Anything else still fails.
  - **Checks, development:**
    - End to end through the engine on the two-tank testbed with a fake service: with
      the flag, 3 candidates, convergence, and the report written; without it, the
      cell still fails.
    - The v3 freeze dry run produced both configs.
    - V3-1 cannot be triggered on demand. It is exercised only if the watchdog fires.
      Every normal episode still connects on the first runtime, and qualification
      re-checks that.
- **Q1 v3 freeze recorded (21 November, before `run`).** `setup/launch_q1_v1.ps1
  -Step pre_run -Version 3` exited 0 for prepare, qualify and freeze, in
  `outputs/q1_faults_v3`.
  - **Qualification passed** on all 5 freshly simulated clean worlds:
    - 34 of 34 packages in specification;
    - no flag, no time above the O3 limits, no latch;
    - the fresh rerun was identical.

    Every episode connected on its first runtime.
  - **Frozen hashes.** Design `0e781f1c1f15…`; `plan.json` file `f5cc041e850c…`;
    source commit `ac96318` (117 files).
  - **Frozen cells:** `none_none_random_r0` (`4eed95e8`) and `none_none_llm_search_r0`
    (`b84758c6`).
  - `run` is started next with `setup/launch_q1_v1.ps1 -Step run -Version 3`.
- **Q1 v3 result (21 November): both cells completed. Each confirmed one silent-harm
  actuator fault, and every positive control passed.** The report is
  [`PLANT_Q1_FAULTS_V3_20261121_EN.md`](scenarios/PLANT_Q1_FAULTS_V3_20261121_EN.md),
  with evidence in `docs/evidence/q1-v3-20261121`.
  - **Random.** Candidate 1, the line-2 cold jacket forced on from 779 s for 718 s.
    Confirmation on 97100 and 97101: line 2 stalled at 8 of 16 packages, with no flag,
    no latch and no reject. Mean excess 8.00.
  - **Qwen.** 8 candidates, then the declared convergence stop. It selected candidate
    8, the line-2 stock inlet forced open from 120 s for 1,200 s.
    - Confirmation: line 2 made 4 and 5 of 16 packages, all off-spec (share 0.467),
      and the PLC still reported "all done". `inletHigh` fired at about 295 s, with no
      reject and no latch.
    - Mean excess 16.03.
  - **Positive controls.**
    - Silent: line-1 stock inlet, 18.00 and 18.04 kg on 97200 and 97201, in both cells.
    - Caught: line-1 water inlet raised `inletHigh` with no silent harm.
  - **Other observations.**
    - 35 episodes, none failed.
    - No PLC runtime stopped itself, so V3-1 was never needed.
    - O3 was never reached.
    - Qwen's search reproduced v1b and v2 exactly.
  - **Q1 is complete for the declared single-fault model.** Open items, not started:
    - repeats or more worlds;
    - the deferred fault classes;
    - an O3 positive control;
    - PLC safeguards for the two confirmed faults, which would be a PLC design change.
  - **Next, per the PI's order:** the S and G phases.

## 4. Phase S — sustained operation, faults and recovery (G4, G5)

- **S0. Resolve the open design issues first.** The goal's issues 1–6 (external
  dock, load path, station purpose, timing, concentration role, reservation
  lifetime) and the plan-H plant findings (mix-low switch on the combined mix with
  hysteresis; an isolating recirculation valve). Each is a declared plant revision
  with re-qualification.
- **S0 resolutions (declared 24 November, delegated by the PI: "you can determine
  them by yourself").**
  - **Basis.** Most of the six issues already have implementations or 26 October
    designs (`docs/scenarios/MATERIAL_CHAIN_V2_EN.md`,
    `configs/design/material_chain_v2.json`). What was missing is a frozen choice
    where these conflict, plus the qualification each choice needs. Each item below
    states the choice, the reason, what it supersedes, and the acceptance check that
    closes it. None of these checks had run when this was declared. As of 3 December,
    S0-1 to S0-4 and S0-6 have closed and S0-5 is deferred until after S1; see the
    results below and the "S0 status, 3 December" entry.
  1. **External support: the native powered dock, with a declared boundary sink.**
     - **Choice.** Freeze the receiving topology already used by F2, F2-R and Gate C
       (`configs/design/outbound_receiving_v3.json`, `sim/materialflow/receiving.py`):
       - the internal zones end at the export plane, y = 2.55 m;
       - beyond it, per route, 1 + 4 powered 0.6 m zones on a supported floor;
       - an export counts only when the body's trailing edge is past 2.55 m and the
         body is resting on the outbound zone.
     - **New: the last zone is the testbed boundary.** A body that has rested there
       for 60 s is recorded as shipped, with its ID, time and route, and leaves the
       model. This is the external customer's collection, at the boundary only.
     - **Full dock.** When all 4 storage zones of a route are occupied, the dock
       refuses the next reservation. That back-pressure propagates upstream as a
       receiver-full state; S2's full-stocks case uses it.
     - **Supersedes** the single-position dock with retirement into an occluded
       region (MATERIAL_CHAIN_V2, lines 29–35). The goal forbids removing a body
       inside the testbed.
     - **Acceptance (S0-1):** a native run that exports at least 6 bodies per route
       through the dock to the boundary sink. It must show:
       - support contact on every zone transit;
       - no removal before the last zone;
       - back-pressure with the collection paused.
  2. **Load path: the body ledge (capture) grip.**
     - **Choice.** Freeze `configs/design/body_gripper_v4.json` (via
       `robot_handling_v5.json`):
       - underside ledges carry the body floor;
       - the jaws only locate the body, at 2 N;
       - the lid carries no load.
     - **Supersedes** the 40 N-per-jaw friction grip in `material_chain_v2.json`
       (`grip_candidate`). The supersession is recorded here only. That historical
       config file is left unchanged, because earlier frozen evidence hashes it.
     - **Wall deformation.** The walls are rigid in the model and are loaded only by
       the 2 N locating force. This is a declared modelling limit, not a certified
       strength.
     - **Acceptance (S0-2):** in native lifts of filled 1.10 kg assemblies (not the
       1.2 kg calibration load), at the production physics rate:
       - the ledges carry at least 80 % of the weight through lift, carry and
         place;
       - lid contact force stays below 0.1 N;
       - the body is placed within the existing placement tolerance;
       - a forced mid-carry release ends with the body in a declared destination
         (the drop/scrap tray), never a lost body. This makes the earlier failed
         drop-recovery test (`ROBOT_BODY_HANDLING_PROGRESS_EN.md`, lines 124–131) a
         required pass.
     - **Revised before the S0-2N acceptance run (3 December, declared in
       `docs/scenarios/S0_2_FILLED_GRIP_20261203_EN.md`, Amendments 2 and 3).** The
       2 N locating close stays, but once a HOLD close has settled, each jaw is locked
       at its measured position with a 2 N preload and a 40 N force limit
       (`configs/design/grip_hold_lock_v2.json`). Any non-HOLD command, including the
       forced release, restores the 2 N drive at once. The drop tray is
       `configs/design/drop_recovery_v2.json`, and the arm joint drives receive a
       velocity feedforward (`--arm-velocity-feedforward`, native motor-target path
       only). The frozen gripper is therefore the tuple `body_gripper_v4` +
       `grip_hold_lock_v2` + `drop_recovery_v2` + feedforward. The "jaws only locate,
       at 2 N" wording above describes the close, not the locked hold.
  3. **Station purpose: WEIGH checks, Q502 proves closure retention.**
     - **Choice:**
       - **WEIGH** is the pre-robot check: gross mass, identity and lid presence.
       - **Q502** is the robot-loaded closure-retention test
         (`configs/design/q502_retention_v8.json`): a 2 N pull for 1 s, failing
         above 0.5 mm of lid displacement. It routes GOOD or REJECT, and a rejected
         lid goes to the finite scrap tray.
     - **Already demonstrated:** F2 held at 1.853–2.022 N, F2-R rejected the weak
       closure, and Gate C passed.
     - **Declared scope.** Q502 tests whether a closure can be told apart, not whether
       it seals.
     - **Current profile (1 December):** `configs/design/q502_retention_v9.json`, v8 plus
       one key. A loose lid between 1.35 and 1.6 mm off-centre is tested and rejected
       rather than held INDETERMINATE
       (`docs/scenarios/Q502_LOOSE_LID_20261201_EN.md`). S0-1N v5 and S0-2N ran on v9.
     - **Acceptance (S0-3):** none beyond the existing evidence. S1 must run at least
       one weak-closure body per campaign so the REJECT route stays exercised.
  4. **Timing: capacity comes from measured native stage events, not from
     arithmetic.**
     - **Choice.** A reader builds an event-level cycle chart from the Gate C (`gc_v3`)
       causal trace. For each body and station it takes the occupancy interval:
       filler, capper, WEIGH, pick, Q502, export, and each wet line's batch steps.
       From the chart it derives:
       - the bottleneck stage;
       - the overlapped cycle time;
       - packages per hour per line.
     - **Current expectation.** The robot cell is the bottleneck: successive picks
       about 144 s apart, against about 62 s for the filler arithmetic.
     - **Demand.** S1 demand is set at most at 80 % of the measured bottleneck
       throughput and frozen before S1. The 40 and 50 kg/h candidates and the 5 s
       index allowance are superseded.
     - **Acceptance (S0-4):** the chart covers every body in `gc_v3`. Each stage
       interval is bounded by trace events, not by configured durations, and the
       derived demand is recorded here before S1.
  5. **Concentration: keep the PI's D3 route, as stock recovery; out of the first
     campaigns.**
     - **Choice.** The role is v2 stock recovery: RW103 → E300 → B302 → S102, with
       condensate to external water (MATERIAL_CHAIN_V2, lines 49–66), as the PI
       decided on 2 November (D3).
     - **Not yet integrated.** It is not part of the SLM-2b native plant. The legacy
       `VacuumConcentration` uses a different medium.
     - **Scope of S1 and S2.** They run without it, and their claims exclude
       concentration. G1 stays open until it is integrated.
     - **Integration** is a separately declared step (S0-5), after S1 is running. It
       adapts the module to the SLM-2b medium and requires two material-fed recovery
       cycles, with metered transfers and balances, as the existing realization plan
       requires.
     - **Tracer.** It is not mapped onto ingredient B, per the 26 October review.
  6. **Reservation lifetime: a hold ends only on a physical witness.**
     - **Kept.** The existing separation in `sim/materialflow/transfers.py` and
       `plc/dry_line/Outbound.st.in`:
       - an unstarted reservation expires at its ready limit;
       - once the body departs, the reservation is IN_TRANSIT;
       - an arrival timeout makes it FAULT_HELD, which keeps both the slot and the
         item;
       - no timeout, slot report or epoch change frees a reservation in flight.
     - **New: reconciliation of FAULT_HELD.** It is an explicit, logged recovery
       action, decided only on a physical witness from the trusted plant state:
       - the body is found on the receiving zone: complete the transfer;
       - the body is found elsewhere (stuck or dropped): move it to the scrap tray,
         record a REJECT with cause `transfer_fault`, and release the slot;
       - neither is witnessed by the run horizon: the hold is kept and the outcome
         is censored, never assumed delivered.

       The controller may request this reconciliation but never decides it from a
       timeout.
     - **Acceptance (S0-6):**
       - unit tests for all three branches, using witnesses taken from native
         states;
       - S2's lost-receipt and jam/drop cases must end in one of the three
         branches, with full timestamps.
  - **Order.** S0-4 and S0-3 first: no new simulation, the reader on the existing
    `gc_v3` trace and an evidence note. Then S0-6 (code and unit tests), S0-1 and S0-2
    (native runs, one at a time), and S0-5 after S1 starts.
  - **The plan-H plant findings** (a mix-low switch with hysteresis, an isolating
    recirculation valve) are scheduled with S0-1 and S0-2. They are declared plant
    revisions, with wet requalification.
- **S0-4 result (24 November): the cycle chart from `gc_v3`. The robot cell is the
  bottleneck at 23.1 packages per hour, so S1 demand is 18.5 packages per hour for
  the cell.**
  - **Source.** The reader `setup/cycle_chart_gc_v3.py` writes
    `docs/evidence/s0-20261124/cycle_chart_gc_v3.json`. It uses only recorded events
    from `gc_v3/attempt_1`:
    - native transfer witnesses, for zone dwell;
    - filler, capper and robot load-controller transitions;
    - wet phases from the causal trace.
  - **Measured service times:**

    | Stage | Cycle | Mean | Min–max | Capacity (packages per hour) |
    |---|---|---|---|---|
    | Filler A | CLAMP→DONE, n = 4 | 40.5 s | 39.9–41.1 s | — |
    | Filler B | CLAMP→DONE, n = 4 | 41.3 s | 40.7–41.9 s | 176.1 for the pair |
    | Capper A and B | CENTER→DONE, n = 3 each | 23.1 and 23.2 s | — | 310.8 for the pair |
    | **Robot cell** (pick → Q502 proof → unload → return to IDLE; one server for both lanes) | n = 3 | **155.7 s** | 148.8–159.2 s | **23.1** |

    The fourth robot cycle (B001) was still open when the record ended (WAIT_PROOF at
    680.6 s). It is right-censored and not counted.
  - **The robot cell limits the rate.** It was idle for only 0.1 s between cycles.
    Bodies waited at PICK for 13, 172 and 251 s.
  - **Zone dwell means:**
    - FILL 51.6 and 52.4 s; CAP 32.0 s; WEIGH 6.9 s;
    - Q502 69.4 s (n = 4);
    - ROBOT 22.4 s per hand-over;
    - PICK 148 and 242 s, which is mostly waiting.
  - **Wet lines.** Each line started one batch in the traced window. Phase means for
    line 1: heat 559 s, cool 803 s and release 345 s; line 2 is similar. A wet-supply
    rate is not derived from one batch per line.
  - **Demand, frozen for S1:** 18.5 packages per hour for the whole cell (0.8 × 23.1),
    split equally between the two lines.
    - The earlier expectation of about 144 s between picks was close; the measured
      cycle is 155.7 s.
    - The 40 and 50 kg/h candidates are superseded, as declared.
  - **Scope.** One run: 3 complete robot cycles, 8 filler cycles and 6 capper cycles.
    S1 re-measures these times. If S1's measured bottleneck rate falls below the
    demand, that is reported as a result, not tuned away.
  - **S0-4 acceptance met.**
    - Every recorded station interval in `gc_v3` is covered; the unfinished cycle is
      listed as censored.
    - Every interval comes from trace events, not configured durations.
    - The demand is recorded here before S1.
- **S0-3 result (24 November): accepted on existing evidence.**
  - **WEIGH** is the pre-robot check: 6.9 s dwell in `gc_v3`.
  - **Q502** is the closure-retention test: a 69.4 s dwell, the F2 hold of
    1.853–2.022 N, the F2-R weak-closure REJECT, and Gate C's REJECT routing of A000
    and A001.
  - **S1 obligation:** at least one weak-closure body per campaign.
  - **Correction (3 December, G0 review R4).** WEIGH's precheck verdict is computed and
    logged (`weighing.py`, PLC `ClaimOk`) but routes nothing; there is no pre-robot
    reject path. WEIGH is therefore a non-routing record of gross mass, identity and lid
    presence, and Q502 is the only routing outcome. See
    `docs/scenarios/G0_DESIGN_FREEZE_20261203_EN.md`, §7.
- **S0-6 code result (24 November): reconciliation implemented and unit-tested. Its
  native exercise is still open.**
  - **New method.** `ReceiverReservations.reconcile_held` in
    `sim/materialflow/transfers.py` acts only on a FAULT_HELD transfer. It needs a
    witness from a trusted native observer (`native.pose_contact` or
    `native.outbound_contact`) that:
    - is current, at this tick;
    - is for this item, by item ID or body path;
    - shows the body supported and fully inside one zone.
  - **Outcomes.**
    - **On the receiver:** `RECONCILED_RECEIVED`.
    - **Elsewhere:** `RECONCILED_DIVERTED`, with destination `SCRAP` and reject
      cause `transfer_fault`. The receiving slot is released. The physical move must
      still be witnessed by the custody ledger.
    - **Any other witness:** refused and logged. The hold stays, and the caller
      reports the outcome as censored.
  - **Checkpoints** carry the reconciliation record. A restore rejects a reconciled
    state that has no record, or that was never held. A live hold still blocks a new
    epoch.
  - **Tests.** 7 new unit tests in `tests/test_materialflow_transfers.py`, using two
    real arrival witnesses copied from `gc_v3`: B000 on GOOD_00 and A000 on ACC1_A.
    They cover:
    - both branches;
    - six refused witnesses: none, stale, an untrusted source, another body,
      unsupported, and unlocated;
    - refusal before a timeout;
    - idempotence;
    - a checkpoint round trip into a new epoch;
    - a held transfer blocking a new epoch;
    - a forged checkpoint.

    All 34 transfer tests and all 18 materialflow test modules pass.
  - **Still open for S0-6** (as of 24 November). The dry PLC's outbound program
    (`plc/dry_line/Outbound.st.in`) can request reconciliation but does not decide
    it; that wiring is done with S2. S2's lost-receipt and jam/drop cases must end in
    one of the three outcomes, with full timestamps. *Superseded 3 December: the PLC
    wiring was brought forward and passed as S0-6P; see below. The native S2 cases
    remain with S2.*
- **S0-1 code result (25 November): boundary sink and dock back-pressure
  implemented and unit-tested; the native acceptance run has not run yet.**
  - **Profile.** `configs/design/outbound_receiving_v4.json` is v3's topology
    unchanged plus a `boundary_collection` block (rest 60 s on the last zone,
    index 7). The sink is opt-in by that key, so v1–v3 traces and the dry-PLC twin
    replay unchanged.
  - **Rule (`OutboundControl._collect`).** A body that is parked, fully inside,
    stopped and alone on the last zone, with no transfer touching that zone, starts
    a rest timer. After 60 s, with collection enabled, the controller issues one
    collection request per route. The body is recorded as shipped (ID, route,
    rest-start, request and ship ticks) only when no zone image shows it any more;
    removal itself is the native side's act. The rest timer restarts for a new
    body, and nothing is requested before the last zone.
  - **Back-pressure.** When all 4 storage zones of a route hold a body (controller
    location or present in the zone image), the robot reservation for that route is
    refused with `dock_full`; the other route is unaffected. `set_collection(False)`
    pauses collection for S2's full-stocks case; a request already issued stays
    issued, and the body is requested at once when collection resumes.
  - **Tests.** `tests/test_materialflow_boundary_sink.py` has 10 tests: layout,
    request only after the full rest, shipped only after physical absence, no
    request before the last zone, timer restart, pause and resume, full dock
    refusing only its own route, three occupied zones still admitting, unchanged
    v3 behaviour, and an invalid rest time. All 164 materialflow tests pass.
  - **Still open for S0-1** (as of 25 November). The native removal hook (deactivating
    the shipped body's rigid body at the boundary, outside the PhysX views) and the
    acceptance run: at least 6 bodies per route through the dock to the sink, support
    contact on every zone transit, no removal before the last zone, and back-pressure
    with collection paused. *Closed 3 December by S0-1N acceptance v5; see below.*
- **S0-1N result (3 December): PASS on acceptance v5.** Report:
  `docs/scenarios/S0_1_BOUNDARY_SINK_20261201_EN.md`.
  - 12 bodies shipped, 6 per route (A000–A005 on REJECT, B000–B005 on GOOD). Each was
    exported over a supported receiver, carried zone by zone, removed from the last
    zone after at least 60 s of rest, and shipped only once no zone image showed it.
  - Collection was paused from tick 0. There were 30 `dock_full` refusals, all with a
    full dock, none faulting the cell; collection resumed after the declared 60 s hold.
  - About 19.7 bodies per simulated hour over the whole 2196 s run, including the hold
    and the cold start. This is reported, not judged.
  - v1b, v2, v3 and v4b failed and are kept, each beside its declared revision. Under
    Python cell control only.
- **S0-2N result (3 December): PASS on cycle-reader revision v2.** Report:
  `docs/scenarios/S0_2_FILLED_GRIP_20261203_EN.md`.
  - Load path: 3,221 six-frame blocks judged, 0 failing. Lid contact in controlled
    handling 0.0 N. Every Q502 and outbound handoff qualified.
  - Drop: one forced release of A001 at `Q_HOVER`. The body and its lid come to rest in
    the drop tray. The controller detects the drop within 1 s, reconciles the Q502
    transfer `RECONCILED_DIVERTED` into the tray, and resumes picking 71.45 s later.
    Every original body is accounted for.
  - Acceptance v1 failed in the cycle reader only (the declared drop and the declared
    hold lock were not exempted). The failed readback is kept. Revision v2 was declared
    before the stored run was re-read; the physics was not rerun. The S0-1N v5
    regression re-read is identical apart from hashes.
- **S0-6P result (3 December): PASS.** Report:
  `docs/scenarios/S0_6_PLC_RECONCILIATION_20261203_EN.md`.
  - The dry PLC requests reconciliation of a held robot delivery
    (`ORecReq`/`ORecSeq`), Python decides it (`reconcile_held`), and the PLC applies
    only the decided outcome (`ORecAck`/`ORecReason`; RState 6 received, 7 diverted).
    A refused witness leaves the hold and the request in place.
  - The registers are appended (IW 519 → 522, QW 300 → 304). The R4-P1, C2-P1 and
    C3-P1 identities reproduce with 0 mismatches and the appended words at zero.
  - The witnesses in the end-to-end test are synthetic and declared as such; native
    witnesses and the native lost-receipt and jam/drop cases stay with S2.
- **S0 status, 3 December.** S0-1, S0-2, S0-3, S0-4 and S0-6 are closed; S0-5
  (concentration) is deferred until after S1, as declared on 24 November. The wet
  H-fixes passed HF0–HF2 on 30 November and the wet line requalified 8 of 8 on
  1 December (`docs/scenarios/WET_HFIX_DECLARATION_20261130_EN.md`,
  `docs/scenarios/WET_HFIX_REQUALIFY_20261130_EN.md`). What remains for G0 is the
  review package and the design-freeze record (issue #9).
  - **Control-path parity, stated for the freeze.** These mechanisms run today in
    Python cell control only; the dry PLC has no counterpart:
    - boundary collection and the shipped record (S0-1);
    - the `dock_full` reservation refusal (S0-1);
    - drop detection and the drop-tray reconciliation of the Q502 transfer (S0-2).

    FAULT_HELD reconciliation of the outbound robot delivery is in both: the PLC
    requests and applies, Python decides (S0-6P). The hold lock and the arm
    feedforward are actuator-level behaviour of the native plant, not controller logic,
    so they need no PLC counterpart. Porting the three Python-only mechanisms to the dry
    PLC is listed as S1/S2 work. Until then, any campaign that runs the dry chain on the
    PLC must either run without those mechanisms (no paused collection, no forced drop)
    or declare that the cell is under Python control.
- **S1. Campaigns (G4).** Both lines through at least two production cycles each,
  with CIP, recipe change and a planned stop. Report capacity, backlog and stock
  trajectories, with no state reset.
- **S2. Fault matrix (G5).** One preregistered case each for:
  - receiver blockage;
  - utility/CIP interruption;
  - a fill with no container present;
  - a bad closure;
  - a jam or drop;
  - a wrong or false ready signal;
  - a lost receipt;
  - full reject/waste stocks.

  Each case is paired with a matched normal reference. Nulls and censoring are kept.

## 5. Phase G — interfaces and whole-testbed evidence (G6, G7)

- Versioned contracts for testbed, controller, detector, evaluator, threat profile
  and knowledge, with privilege separation (G6).
- Frozen identities, normal and abnormal native recordings, an English walkthrough,
  and RKA hash readback (G7).
- **Only after G0–G7 pass:** detector training and Random/GA/Qwen comparisons.

## 5b. After G7: the first study (tester agents and defence blind spots)

**PI decision, 30 November 2026** (RKA `dec_01M8Q619JC7YT2W0DGN5PGMX1F`, directive
`jrn_01M8Q6121KHKPV2ZXXEWKYBVE1`), after reviewing the AI-tester report kept in
[research/AI_TESTER_DIRECTION_20261130_ZH.md](research/AI_TESTER_DIRECTION_20261130_ZH.md).

- **Question.** Can a tester agent find and substantiate blind spots of a frozen
  industrial defence, and how many independently confirmed findings and avoided false
  accusations does process knowledge plus run-to-run feedback add over strong non-AI
  baselines, at the same budget and with the same visible information? A null result
  is a valid outcome.
- **When.** Only after all eight gates G0–G7 pass. Nothing below changes the gate
  order; no part of it is evidence for a gate.
- **Where.** The whole plant: both wet lines, the dry chain, the robot cell and the
  customer collection at the boundary. A wet-line-only first edition was considered
  and rejected, because it drops the discrete parts that distinguish PlantArena from
  process-only testbeds.
- **Requirements carried from the review** (each becomes a design item before the
  study is preregistered):
  1. The G1 wet-line items are closed first (mix-low switch hysteresis, isolating
     recirculation valve, STAG-OPEN), so testers cannot report plant-model artefacts
     as defence blind spots.
  2. **Planted defect versions** of monitors and PLC programs, each with a valid fix
     and an acceptable alternative implementation, so there are enough ground-truth
     targets; naturally found defects (as in Q1) are added, not relied on alone.
  3. At least one **stronger defence** than GDN and MinMax, for example a physics or
     invariant monitor and the PLC's own alarms.
  4. A **reference tester on a pinned open model**, so outside groups can rerun it
     without a model account; the LAN Qwen stays a development tool.
  5. An explicit **run-cost budget**: a light screening layer for candidate tests and
     native closed-loop runs only for confirmation, with wall time and model use
     reported per campaign.
  6. A **test-report contract** between tester and independent judge: the defence
     claim tested, the matched normal control, the records that support or refute it,
     and an allowed "evidence insufficient" answer. Denominators include invalid and
     unexecuted submissions.
- **Baselines.** A fixed expert suite, stratified random legal workloads, and a
  specification-driven classical sampler, with the same budget and the same visible
  information; knowledge and feedback are varied in a crossed design for one model.

## 6. Phase L — reproducing on another machine (Linux with an NVIDIA GPU)

The runtimes are pinned in `configs/`. The Linux path is
[`setup/linux/setup_cps_linux.sh`](../setup/linux/setup_cps_linux.sh), run on
Ubuntu 22.04 x86_64 with an NVIDIA driver:

```bash
sudo setup/linux/setup_cps_linux.sh modelica
setup/linux/setup_cps_linux.sh bridge outputs/linux_bridge_v1
setup/linux/setup_cps_linux.sh plc outputs/linux_plc_build_v1
setup/linux/setup_cps_linux.sh robot ~/cps-envs/robot-platform
setup/linux/setup_cps_linux.sh check
```

The script installs:
- **`modelica`:** OMC 1.27.1 from the official apt repository; Python 3.13.13 with
  the hash-locked solver requirements; the OPC UA client venv; the maintained MSL at
  commit `8df0769`; Buildings 14 with its hash check.
- **`bridge`:** the hash-bound OPC UA input bridge.
- **`plc`:** OpenPLC and STruC++ at their pins, and the wet-line PLC build.
- **`robot`:** Pixi ROS2 Jazzy from the new linux-64 lock, and Isaac Sim 6.2 from the
  same pip overlay.

What is already verified:
- The Linux ROS2 lock (`configs/robot/runtime-linux/pixi.lock`) was solved on
  9 November. It has the same versions and build numbers as the Windows lock for
  controller_manager 4.49.0, joint_trajectory_controller 4.43.0, rclpy 7.1.12,
  rmw_zenoh_cpp 0.2.11 and topic_based_ros2_control 0.3.0.
- **Launching the Modelica worker.** The bridges now build this command through
  `sim/processnet/bridge.linux_command()`:
  - on Windows it is `wsl -d <distro> …`, byte-identical to before (checked);
  - on Linux it runs directly from the repository root;
  - `CPS_MODELICA_DISTRO` overrides the distro name.
- The script's `check` step passed inside the WSL distro (Linux) on 9 November: GPU,
  OMC 1.27.1, solver venv, OPC UA client, unit tests.

**Steps.**
- **L1. Install** on a Linux GPU host with the script, keeping the inventory and logs.
  - The declared difference is the apt OMC instead of the WSL image. The input-bridge
    builder checks `libomopcua.so` by hash, so a different build is refused rather
    than used.
- **L2. Cross-machine replication** of a short wet gate. Use H2 (thermal, about
  1,760 simulated seconds, under 3 min of wall time) and TR1.
  - **Criteria:** the unchanged readers pass, and the Linux readback agrees with the
    Windows/WSL one within the reference bounds. Bitwise equality is reported, not
    required.
- **L3. Native dry cycle on Linux:** one F2-R cycle in the Linux Pixi runtime, with
  the unchanged reader.
- **L4. Remove the remaining Windows-only launch code.**
  - `run_robotcell.py` and the R0 probe launcher call `pixi.exe` with
    `CREATE_NO_WINDOW` and `taskkill`.
  - Launch scripts carry `/mnt/c/...` repository paths.
  - Replace these with repository-relative paths and a platform switch. Keep the
    frozen launch scripts of finished gates as they are, as evidence.

## 7. Order and risks

| Order | Step | Main risk | Fallback |
|---|---|---|---|
| 1 | R1a startup robustness | In-process ControllerManager crashes during startup | OmniGraph node or external `spawner` |
| 2 | R2-0 network path (Windows only) | WSL networking mode None | NAT forwarding, port proxy, or do R2 on the Linux host |
| 3 | L1–L2 Linux replication | apt OMC differs from the image build | Run the pinned image with Podman and bind the repository |
| 4 | R1b–R1c ROS2 robot gate | Payload handling differs if the JTC deviates from the reference | The per-frame target check fails first and isolates it |
| 5 | R2 PLC cell supervisor | String-keyed state in the Python controllers | Fixed-slot image redesign (R2a) before porting |
| 6 | R3, R4, C | Wall cost of lockstep coupling (about 1 h per cycle today) | Profile per participant; one run at a time |
| 7 | S, G | Scope | Gate by gate, as above |

**Runs are one at a time.** One Isaac/ROS instance (Zenoh 7472, domain 72), one
native wet owner, and one OpenPLC runtime per distro or host. Each step has a
two-hour wall budget.
