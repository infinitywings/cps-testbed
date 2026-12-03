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
   below 0.25 of the reported gross mass for 0.1 s moves the loading control to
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

## Scope and limits

- **Declared modelling limits.** The liquid is rigid mass in the body: no slosh and no
  spill on impact. The walls and jaws are rigid. The 120 Hz contact oscillation above is
  a solver property; the impulse criterion accepts it and the 1 mm bound limits it.
- **Not claimed:** drops outside the tray corridor; a protective stop; PLC wiring of the
  recovery (S0-6, S2); sustained operation (S1); any whole-testbed gate.
