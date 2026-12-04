# Plan S0-2N: native filled ledge grip and forced-release drop recovery

Declared 3 December 2026, before any S0-2N code is written or run. Part of the current
goal (design freeze, [ROADMAP](../../ROADMAP.md)); GitHub issue
[#7](https://github.com/infinitywings/plantarena/issues/7). The acceptance text is in
[PLAN_NEXT_STEPS](../PLAN_NEXT_STEPS_20261109_EN.md), S0 item 2 (load path: the body
ledge grip). Parameters: [`drop_recovery_v1.json`](../../configs/design/drop_recovery_v1.json).

## Acceptance as written (S0-2)

In native lifts of filled 1.10 kg assemblies (not the 1.2 kg calibration load), at the
production physics rate:

1. the ledges carry at least 80 % of the weight through lift, carry and place;
2. lid contact force stays below 0.1 N;
3. the body is placed within the existing placement tolerance;
4. a forced mid-carry release ends with the body in a declared destination (the drop
   tray), never a lost body. The failed calibration-stand drop test
   ([ROBOT_BODY_HANDLING_PROGRESS](ROBOT_BODY_HANDLING_PROGRESS_EN.md), §4) becomes a
   required pass.

## What exists, and what is missing

- **Filled lifts exist.** S0-1N `acceptance_v5` lifted 12 filled bodies (1.109–1.118 kg
  of body and liquid, about 1.13 kg with the lid) at 120 Hz with the frozen ledge grip
  (`body_gripper_v4.json`, 2 N locating force). The cycle reader checks jaw action and
  reaction and the grip-load instrument, and the receipt condition at each handoff.
- **Not measured.** Ledge load is not separated from other jaw contact: the stream
  records only the net force of each whole jaw. Tool-to-lid contact is not sensed at all.
- **No drop path.** There is no forced release, no body drop tray, and no controller
  response to a grip loss; the only drop test (a 1.2 kg insert on the calibration stand)
  fell to the floor and failed.

## Design input from `acceptance_v5` (disclosed, read before this declaration)

A read-only scan of the v5 handling stream, over frames with the jaws closed and grip
mode HOLD, gave per carried body and motion:

- **The mean whole-jaw upward normal force is 0.96–1.14 of the body weight** in every
  loaded motion; side friction contributes −0.29 to +0.48 of the weight frame by frame.
- **Single frames alternate.** In some accelerating segments (B bodies in `PICK_CLEAR`
  and `U_OUT_HOVER`, some A bodies in `U_DEPART`) the per-frame normal force alternates
  between about 0 and about 2 of the weight on consecutive frames. On B000 in
  `PICK_CLEAR` the body moves 0.14 mm relative to the tool carrier in phase with it
  (−5.063 to −4.920 mm). This is a period-two contact oscillation of the rigid-body
  solver at 120 Hz; the two-frame impulse equals the weight.

So the criterion is declared on impulse over the 0.05 s control period (6 physics
frames), with a hard bound on body motion in the tool, and the per-frame extremes are
reported, not hidden.

## Design

### Instruments (record only; no physics change)

- **Jaw contact points.** At every physics frame in which a jaw touches a body, the
  cycle records the jaw sensor's point contact data for that pair: force, world point,
  normal and separation. The reader classifies each point as on a ledge (within 1 mm of
  the ledge box in the jaw frame and of the body floor plane) or elsewhere, as the
  calibration-stand reader `setup/audit_body_grip.py` already does, and checks that
  the points sum to the recorded net force (within 1 mN).
- **Lid contacts.** A second contact view over every lid, filtered on the two jaws, the
  tool carrier, the drop tray and the factory floor, records every nonzero lid contact
  each frame.
- **Tray support.** The tray parts are added to each body's contact filters, so the body
  rows carry `DROP_TRAY` support forces.

### The drop tray (`DROP_TRAY`)

- **Where.** A static tray under the pickup-to-Q502 carry corridor: inner x 0.47–0.83 m,
  y −0.22–0.15 m, floor top 0.62 m, walls 0.10 m (rim 0.72 m), on a pedestal. The
  corridor below 0.75 m is empty between the pickup decks (y ≤ −0.32 m) and the Q502
  frame (y ≥ 0.20 m). The rim stays at least 4 cm under every tool pose at pickup and
  Q502.
- **Declared coverage.** Only this corridor. A drop over a pickup deck or on the
  Q502-to-outbound leg is not covered, and the release is injected only inside the
  covered segment.

### Forced release (`--drop-recovery`)

- **When.** Once, on body A001 (the third order), while the controller's state is
  `Q_HOVER` and the arm's own predicted grasp point has passed y = −0.10 m.
- **What.** The jaws are driven OPEN at the actuator, as by an air or power loss. The
  controller still commands HOLD and is not told. The override ends when the controller
  itself commands OPEN. Every override is logged with its tick and pose.

### Controller response (Python cell control)

1. **Detection.** In a loaded carry state (`PICK_CLEAR`, `Q_HOVER`, `Q_LOW`), a grip load
   below 0.25 of the reported gross mass for 0.1 s, while Q502 also carries less than 0.25
   of it, moves the loading control to
   `DROPPED`. It commands the jaws OPEN, starts no new motion (the arm finishes its
   current motion; no protective stop is modelled), and stops reporting the body as held.
2. **Reconciliation.** The body's Q502 transfer (departed at pickup) times out to
   `FAULT_HELD` under its frozen 60 s deadline. The controller then needs a current
   trusted observer witness that the body rests in `DROP_TRAY`. With it, it calls the
   existing S0-6 `reconcile_held(..., divert_to='DROP_TRAY')`. The result is
   `RECONCILED_DIVERTED`, cause `transfer_fault`, and the Q502 slot is released. Without
   a witness within 90 s of detection the cell faults (`dropped_body_not_located`).
3. **Recovery.** The arm returns HOME with the jaws open. The order closes as dropped and
   the cell continues with the next order on the other lane.
- **Physical custody.** The observer records the physical transfer `ROBOT → DROP_TRAY`
  once the body is fully inside the tray volume, carried by the tray at least 0.8 of its
  weight, and slower than 0.01 m/s for 1 s.

## Preregistered acceptance run (S0-2N v1)

**Configuration.** The S0-1N v5 configuration (case `weak_closure`, Python cell control,
commissioning plan v3, Q502 v9, `robot_unloading_v3`, `--surface-rest-off`,
`--scrap-tray-exchange`, the admission gates) with `--order-count 6`, no back-pressure
hold, and `--drop-recovery configs/design/drop_recovery_v1.json`. Fresh preflight
(path sweep including the tray, idle fixture). Orders: A000, B000, A001 (dropped), B001,
A002, B002; endpoint: five exports and A001 at rest in the tray.

**Verdict.** The run passes when the revised cycle reader, the boundary reader and the
new reader `setup/audit_filled_grip.py` all pass.

1. **Load path**, over every free-carry frame of every lifted body (owner ROBOT, jaws
   closed, grip HOLD, no contact other than the two jaws), from lift-off to first contact
   with the receiver:
   - in each 6-frame block, the ledge points carry at least 0.8 of the body's total
     upward contact impulse, and their mean upward force is at least 0.8 of the weight;
   - the body moves at most 1 mm in the tool frame within each carry;
   - the contact points sum to the recorded jaw forces (1 mN).
2. **Lids.** Every tool-to-lid contact force is below 0.1 N in every frame of the run.
3. **Placement.** Every Q502 and outbound placement passes the cycle reader's existing
   handoff checks (Q502 position 0.01 m and acceptance volume; zone containment and
   support on the outbound receiver).
4. **Drop and recovery.**
   - Exactly one forced release, on A001, in `Q_HOVER`, past the declared y; the grip
     load falls below 0.1 of the weight within 1 s.
   - A001 never touches the factory floor or any object other than the tool, the tray and
     its own lid. Within 10 s of the release it rests in the tray (fully inside, tray
     support at least 0.8 of its weight, slower than 0.01 m/s for 1 s) and stays there to
     the end. Its lid ends inside the tray volume and never touches the floor.
   - The controller detects the drop within 1 s of the release. The Q502 transfer is
     reconciled `RECONCILED_DIVERTED` to `DROP_TRAY` on an accepted witness, and physical
     custody records `ROBOT → DROP_TRAY`.
   - The arm returns HOME without unintended contact, and the remaining three orders are
     exported. Every original body is accounted for at the end: exported, shipped, in
     the tray, or in a zone.
5. **Cycle reader, declared revision.** A body whose order closed as dropped, with an
   accepted reconciliation and tray custody, is excluded from the export and four-handoff
   requirements and checked by item 4 instead. Without the drop flag the reader is
   unchanged; regressions on stored runs must give identical readbacks apart from
   hashes.

**Report only:** per-frame ledge share extremes, the side-friction share, peak impact
speed and tray force, the lid's final pose, and the recovery time to the next pick.

## Amendment before any run (3 December)

- **Detection while placing.** As first written, a grip load below 0.25 of the gross in
  `Q_LOW` would also fire when the body is set down on Q502, a normal placement. The
  condition now also requires Q502's own load reading for the body to be below 0.25 of
  the gross. Found while writing the controller, before any S0-2N run.

## Amendment 2, after development smoke v1 and before any acceptance run (3 December)

**Development smoke v1** (`outputs/s02n_20261203/smoke_v1`; two orders, forced release on
A000, unadmitted; not evidence) completed. The drop path worked end to end: release in
`Q_HOVER`, detection 0.9 s later, the body at rest in the tray, `RECONCILED_DIVERTED`,
custody `ROBOT → DROP_TRAY`, no robot-tray contact, and the next order exported. The
filled-grip reader failed four checks. What the stored frames show:

- **The jaw pair floats.** Both `body_gripper_v4` jaws are independent 2 N force-limited
  drives, saturated in HOLD, so the pair has no centring stiffness. During laden moves
  the jaws and body drifted together up to 4 mm across the carrier, one jaw lifted up to
  2.2 mm off the body side, and the body slid up to 4.2 mm along the ledges. Body
  horizontal acceleration peaked at 5.4 m/s² against 3.0 m/s² at the carrier, close to
  the ledge friction limit (μg ≈ 4.9 m/s²). In-tool motion reached 1.9, 4.4 and 8.1 mm
  against the 1 mm bound.
- **Ledge share.** 154 of 690 judged blocks failed, all in the long laden moves
  (`Q_HOVER`, `U_DEPART`, `U_OUT_HOVER`). The unclassified upward points lie exactly on
  the ledge-top plane and the body floor plane, but 1–2.8 mm outside the ledge footprint
  laterally, at the same frames as the float above.
- **Tool–lid contact (1.17 N)** occurred only after the forced release (frames
  24163–24208): the dropped body hung on the opening jaws and its lid touched a jaw. No
  tool–lid contact above 0.02 N occurred in controlled handling.
- **Lid.** The body came to rest on its side with its top at 0.74 m, above the 0.72 m rim.
  Its lid came to rest on the body, overhanging the +Y wall.

**Changes, all declared before any acceptance run:**

1. **Self-locking hold** (`configs/design/grip_hold_lock_v1.json`, new flag
   `--grip-hold-lock`).
   - After a HOLD close has finished its stroke ramp and both measured jaw speeds stay
     below 2 mm/s for 0.1 s, each jaw drive is re-targeted at its own measured position
     plus a 2 N inward preload. It is then held at 20 kN/m, 200 N·s/m and a 40 N limit,
     as a non-back-drivable jaw drive holds where it stalled.
   - Any non-HOLD command, including the actuator-level forced release, restores the v4
     drive at once.
   - The payload stays unconstrained. Gripper geometry, the 2 N closing force, paths and
     plans are unchanged.
2. **Tray v2** (`configs/design/drop_recovery_v2.json`). The floor is lowered from 0.62 to
   0.50 m and the wall raised from 0.10 to 0.22 m. The rim stays at 0.72 m, so the robot
   path clearance is unchanged; the wall now exceeds the body length plus a lid.
3. **Lid bound scope.** The 0.1 N tool–lid bound covers every lid in controlled handling.
   The dropped body's own lid is reported, not bounded, from the forced release on; the
   drop is judged by item 4. The reader's cross-check against the producer's maximum uses
   1e-5 N, not 1e-9 N (float32 against float64).
4. **Unchanged, to be tested by smoke v2.** The load-path criteria, the ledge-point
   classification (1 mm) and the 1 mm in-tool bound stay as written. If a development
   smoke with the lock still fails them, the next change is declared here before any
   acceptance run.

**Reader interpretations, fixed in code before any acceptance run:**

- Blocks are aligned to `frame // 6`, and only complete 6-frame blocks are judged.
- Every lifted body must have at least one judged block.
- A carry is one contiguous run of robot custody, measured from its first free-carry frame.
- "Rests within 10 s and stays" means the 1 s rest is complete by 10 s and holds in every
  later frame.
- The boundary reader runs with `--scope s02n`: the S0-1N-only back-pressure checks are
  listed as not applicable.
- The tray preflight reader (`audit_filled_grip.py --preflight`) gates the acceptance
  launch on zero robot-tray contact.

**Instruments, recorded only:**

- The handling stream carries the dropped item and its lid from the release on.
- The robot-tray sensor uses the collider-checked Q502 robot links. The first attempt
  included a link without a collider, which produced non-finite forces, and is preserved
  as `smoke_v1_fail_tray_sensor`.
- Non-finite sensor matrices stop the run.

**Acceptance run.** It runs as written above, with `drop_recovery_v2.json` and
`--grip-hold-lock configs/design/grip_hold_lock_v1.json`, after a fresh preflight with the
same flags.

## Amendment 3, after development smokes v2 and v3 and before any acceptance run (3 December)

**Development smoke v2** (`outputs/s02n_20261203/smoke_v2`; two orders, `drop_recovery_v2`
with the forced item set to A000, `grip_hold_lock_v1`, unadmitted; not evidence; 565.8 s
simulated, exit 0).

- **Now passing:**
  - Tray v2 receives the body (at rest at z 0.56, peak drop speed 2.64 m/s) and its lid.
  - The lid-scope change works: no tool–lid contact in controlled handling.
  - No robot–tray contact.
- **Still failing:**
  - Ledge share: 184 of 705 judged blocks, all in `Q_HOVER`, `U_DEPART` and
    `U_OUT_HOVER`.
  - In-tool motion: 1.9, 4.1 and 11.1 mm against the 1 mm bound.
  - Accounting: A005 and B005 were still on the upstream conveyors between two stations
    when the two-order run stopped.

What the stored frames show:

- **The v1 lock engaged at one of four HOLD grasps.** The jaws chatter at the step rate
  (5–12 mm/s) while their positions hold within microns, so a speed criterion is almost
  never met.
- **With the lock engaged, the body still slid about 10 mm along the ledges.**
  - The ledge friction alternated sign every step at its limit (about ±3.5 N per jaw).
  - This happened only while the arm moved.
  - The PhysX dof velocities of the wrist joints alternated sign every step, although
    the joint positions tracked their targets within about 1e-5 rad and the
    encoder-difference velocities were smooth. As a result the carrier velocity
    alternated by about ±8 mm/s per step.
  - The arm drives receive position targets only, so their damping term opposes the
    commanded motion every step.

**Changes, declared before smoke v3:**

1. **Hold lock v2** (`configs/design/grip_hold_lock_v2.json`). Same as v1, except that
   stillness is judged on each jaw's measured position range over the 0.1 s settle window
   (below 0.2 mm), not on its instantaneous speed.
2. **Arm velocity feedforward** (new flag `--arm-velocity-feedforward`; native motor-target
   path only; off by default). Each arm joint drive also receives, as its velocity
   target, the rate of the reference trajectory it already follows: the derivative of the
   quintic time scaling times the active path-segment difference. The target is zero
   while frozen and outside a motion. Paths, timing, position targets, drive gains and
   the ros2_control path are unchanged. With the flag off, earlier runs (including S0-1N
   v5) follow the identical code path.
3. **Accounting reader.** A body whose owner is `transit:` is accounted for only when its
   open transfer has not been received and involves no ROBOT endpoint. A body held by the
   robot at the end is still not accounted for.

**Development smoke v3** (`outputs/s02n_20261203/smoke_v3`; as smoke v2 with lock v2 and
`--arm-velocity-feedforward`; unadmitted; not evidence; exit 0).

- **The lock engaged and released at all three HOLD grasps.** These were the A000 pick,
  which ended in the forced release, and the B000 pick and unload.
- **In-tool motion fell to 0.014, 0.045 and 0.050 mm.** Upward side friction on the body
  is about −3 % of its weight, so the body no longer slides.
- **Every check passed except ledge share,** which failed 193 of 717 blocks, again only
  in `Q_HOVER`, `U_DEPART` and `U_OUT_HOVER` (body speed up to 0.32 m/s).
- **The unclassified upward points are not off the ledge.**
  - They lie exactly on the ledge-top plane and the body floor plane, have vertical
    normals, and sit at the ±50 mm ledge corners.
  - Each is displaced about 1 mm from the ledge box and the body outline in the same
    world direction, relative to both the jaw pose and the body pose.
  - Classified against the poses recorded with the previous frame, every point that
    carries more than 5 % of the weight lies within 2.1 µm of the ledge box (up to 2.65 mm
    against the same frame's poses). All 717 blocks then pass, with a minimum share of
    0.98.
  - PhysX computes a step's contact points in its narrow phase, from the poses at the
    start of the step; the recorded poses are those at the end. Part of the smoke v1 and
    v2 "outside the footprint" points is this same artefact.

4. **Load-path reader: start-of-step pairing.**
   - The contact points of frame f are classified against the jaw and body poses
     recorded with frame f−1.
   - A frame without its predecessor is not a free-carry frame.
   - The reader reports the largest distance outside the ledge box among the points it
     classifies as ledge points.
   - The share and mean thresholds (0.8, 0.8), the 1 mm tolerance, the block length and
     the 1 mm in-tool bound are unchanged.
   - This change was designed after seeing the smoke v3 failure. It is justified by the
     solver's data timing and by the residual dropping from millimetres to micrometres;
     no threshold moved.
   - A unit test fixes the semantics.
   - On smoke v3 the reader now passes every check
     (`smoke_v3_filled_grip_readback_a3.json`). The readback with the original pairing is
     preserved as `smoke_v3_filled_grip_readback.json`.
   - `setup/audit_body_grip.py` (S0-0 empty grip) is not changed. Its recorded verdicts
     stand as recorded and are not re-read here.

**Acceptance run.** It runs as written above, with `drop_recovery_v2.json`,
`--grip-hold-lock configs/design/grip_hold_lock_v2.json` and `--arm-velocity-feedforward`
on the fresh preflight and the acceptance run. The feedforward changes arm behaviour for
this configuration only, so the acceptance run's own cycle and boundary readers re-judge
the S0-1N properties (six orders, both routes, removals, custody) under it. A separate
S0-1N rerun is not part of S0-2N.

## Acceptance v1 (3 December): FAIL in the cycle reader, preserved

The preflight and its three readers passed. `acceptance_v1` ran from 17:47 to 20:56 (six
orders, 1,164 s simulated). The filled-grip reader and the boundary reader pass. The cycle
reader fails three of its checks:

- `conservative_fill_closure_and_global_custody`: the packaging and filling sub-checks
  `no_mass_mirror_pose_change_or_sampled_fall`, `dry_geometry_and_all_custody_replay` and
  `no_sampled_lid_teleport` failed;
- `actual_jaw_force_commands`;
- `continuous_original_body_motion`.

**Diagnosis.** A diagnostic pass over the stored primary streams attributed every failing
sample. The diagnostic script is preserved with the readbacks.

- **A001 motion.** 13 frames (60,054–60,125) exceed the 2 mm motion residual, with a
  maximum of 6.4 mm. All of them are A001 after its forced release (start frame 59,988),
  at the impact in the tray.
- **LA001 steps.** 10 sampled lid steps of at least 12 mm, all LA001 after the release.
- **A001 height.** Only A001 has sampled heights below the 0.115 m floor, all of them while
  it lies in the tray.
- **Drop custody.** The filling reader's list of allowed transfers has no
  `ROBOT → DROP_TRAY`.
- **Jaw force under HOLD, locked.** 31,868 HOLD frames carry 40 N, and the tool reports
  itself locked in every one. This is the declared `lock_force_limit_N` of the
  self-locking hold (Amendment 3); the reader still expects the 2 N closing limit.
- **Jaw force during the release.** 120 frames (59,989–60,108) carry the 10 N open limit
  while the controller commands HOLD. This is the declared actuator-level forced release.
- **Other bodies.** No other body or lid fails any of these checks. With the reader's own
  boundary-exit exemptions applied, B000–B002 show no residual.

These are gaps in the reader. The physics and the control ran as declared:
- **Item 5 too narrow.** The cycle-reader revision under item 5 exempted the dropped
  body only from the export and handoff requirements.
- **Hold lock not in the reader.** No reader revision followed the hold lock of
  Amendment 3.
- **Reader not rehearsed.** The cycle reader was not run on the smoke runs, so neither
  gap showed before the 3-hour run.

## Reader revision v2, declared before any re-read (3 December)

This follows the tiered-acceptance rule ([ROADMAP](../../ROADMAP.md), Working rules).
S0-2N is a Tier B sub-phase, and the fault is in the reader only. The fix is therefore a
declared reader revision followed by a re-read of the stored `acceptance_v1`, with no new
physics run. The revision is limited to the declared drop and the declared hold lock:

1. **Dropped body and its lid (`setup/audit_native_filling.py`,
   `setup/audit_native_packaging.py`, `setup/audit_robot_cycle.py`).** This applies to a
   body listed in `dropped_orders` with a `forced_release_start` event.
   - From its release tick it is not judged for sampled height, sampled step, or
     frame-to-frame motion continuity. Its lid is not judged for sampled steps.
   - Its `ROBOT → <drop tray zone>` transfer is an allowed physical transfer in the
     custody replay.
   - The filled-grip reader already judges its fall, its rest in the tray, the lid
     landing and floor contact. The cycle reader's `dropped_orders_reconciled_into_tray`
     judges its reconciliation and custody.
2. **Jaw force expectation (`setup/audit_robot_cycle.py`).**
   - While the controller commands HOLD under a declared hold-lock profile and the tool
     reports `hold_locked`, the expected limit is the profile's `lock_force_limit_N`.
   - Inside the declared forced-release window, the expected limit is
     `jaw_open_force_limit_N`. The window runs from one frame after
     `forced_release_start` to the frame of the controller's own OPEN command.
   - Every other frame keeps the v1 expectation.
3. **No threshold changes.**
4. **Regression.** Without a drop-recovery profile and without a hold lock, every
   changed line is inactive. Re-reading S0-1N `acceptance_v5` with the revised cycle
   reader must reproduce its stored readback, apart from the auditor hashes.

**Verdict.** S0-2N passes when the re-read of `acceptance_v1` passes the revised cycle
reader and the v5 regression is identical. The filled-grip and boundary readbacks stand
as recorded. The v1 cycle readback is kept as
`acceptance_v1_cycle_readback.json`; the re-read writes
`acceptance_v1_cycle_readback_v2.json`.

## Result (3 December): S0-2N PASS on reader revision v2

**Regression.** Re-reading S0-1N `acceptance_v5` with the revised cycle reader reproduces
its stored readback exactly, apart from the auditor hashes. The readback still reads PASS.

**S0-2N `acceptance_v1`.** The stored run now passes the revised cycle reader: every check
is true, including all packaging and filling sub-checks. Over the 139,680 physics frames
the largest motion residual is 0.41 mm. A000, A002, B000, B001 and B002 were physically
exported, and no required handoff is missing. The filled-grip and boundary readbacks
stand as recorded. All readbacks are in
[`docs/evidence/s02n-20261203/acceptance/`](../evidence/s02n-20261203/acceptance/).

| Item | Result |
|---|---|
| 1. Load path | **PASS.** 3,221 six-frame blocks judged (626 per completed body, 91 for A001 before its drop), 0 failing. The ledge points stay within 26 µm of the ledge box (start-of-step poses). The contact points sum to the jaw forces within 2.5 µN, with 0 missing point pairs. |
| 2. Lids | **PASS.** Tool–lid contact in controlled handling: 0.0 N. The 1.10 N maximum over all frames is the dropped lid LA001 after the release, outside the bound's declared scope (Amendment 2). |
| 3. Placement | **PASS.** Every Q502 and outbound handoff is qualified by the cycle reader. |
| 4. Drop and recovery | **PASS.** See below. |
| 5. Cycle reader | **PASS** on revision v2. Revision v1 failed; that readback is preserved. |

**Drop and recovery (item 4).**
- **The release.** Exactly one forced release: A001 in `Q_HOVER`, at frame 59,988.
- **The fall.** Peak fall speed was 2.30 m/s and peak tray support 262.7 N. A001 rests in
  the tray from frame 60,179 and stays there.
- **The lid.** LA001 ends in the tray and never touches the floor.
- **Controller response.**
  - The drop is detected within 1 s.
  - The Q502 transfer is reconciled `RECONCILED_DIVERTED` into the drop tray, and
    custody records `ROBOT → DROP_TRAY`.
  - The robot never touches the tray.
  - The next pick follows 71.45 s after the release.
  - The remaining orders are exported, and every original body is accounted for.
- **Hold lock.** It engaged 11 times.

S0-2N closes issue #7. No whole-testbed gate is claimed.

**Process note.** The v1 → v2 cycle took one re-read rather than a new 3-hour physics
run. Under the tiered-acceptance rule, from now on every reader is rehearsed on a smoke
run before a long native run.

## Scope and limits

- **Declared modelling limits.** The liquid is rigid mass in the body: no slosh and no
  spill on impact. The walls and jaws are rigid. The 120 Hz contact oscillation above is
  a solver property; the impulse criterion accepts it and the 1 mm bound limits it.
- **Not claimed:** drops outside the tray corridor; a protective stop; PLC wiring of the
  recovery (S0-6, S2); sustained operation (S1); any whole-testbed gate.
