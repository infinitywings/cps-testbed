# Plan S0-1N: native boundary sink and dock back-pressure

Declared 1 December 2026, before any S0-1N code is run. Part of the current goal (design
freeze, [ROADMAP](../../ROADMAP.md)); GitHub issue
[#6](https://github.com/infinitywings/plantarena/issues/6). The controller side was
implemented and unit-tested on 25 November
([PLAN_NEXT_STEPS, S0-1 code result](../PLAN_NEXT_STEPS_20261109_EN.md)).

## What is missing

`OutboundControl` (profile `outbound_receiving_v4`) already decides when a body has rested
60 s on the last dock zone, issues a collection request, records it as shipped only once
no zone image shows it, and refuses a robot reservation with `dock_full` when all four
storage zones of a route hold a body. Three things are not native yet:

1. nothing in the Isaac cycle removes a collected body;
2. a `dock_full` refusal faults the robot cell instead of holding it;
3. no native run has shown the sink or the back-pressure.

## Design

### Removal at the boundary

- **Where.** In the native cycle driver (`sim/materialflow/native_robot_cycle.py`), on
  the Python cell-control path, right after `OutboundControl.step` at a handling scan,
  between physics steps, never inside one.
- **What.** For each collection request not yet acted on:
  - **Checks first.** The body's physical custody owner must be the route's last zone
    (`GOOD_07` / `REJECT_07`) and the body must be fully inside it. Otherwise the run
    faults with `boundary_removal_precondition`.
  - **Leaving the model.** The body is moved through the body view to its own parking
    slot outside the testbed, beyond the end of the dock (1 m apart, at deck height). Its
    velocities are zeroed, its PhysX simulation is disabled through the view
    (`set_enabled_rigid_bodies(False)`, the per-actor disable-simulation flag), and its
    prims are made invisible.
  - **Lids.** A GOOD body leaves with its seated lid, which is moved with the same rigid
    transform and disabled the same way. A REJECT body has no lid (it is in the scrap
    tray).
  - **No stage edits.** No prim is deleted and no view is rebuilt, so view indices stay
    valid.
- **Custody.** A new `PhysicalCustody.observe_boundary_exit` moves the body from the last
  zone to `BOUNDARY_SINK`, with a witness from the outbound contact observer
  (`last_zone`, `collection_requested` and `fully_inside` all true). Only the last zone
  can be exited this way.
- **Records.** A removal record (tick, body, route, zone, lid, pose and support force from
  the last zone before removal, parking slot), in `boundary_removals.json` and the
  result.
- **Streams.** The outbound witness stream no longer carries a removed body: it is outside
  the testbed, and its parked pose is not a motion. The trace keeps every body's actual
  pose.
- **Only Python cell control.** The run refuses a boundary-collection profile under
  `plc_iec`, `plc_dry` or `plc_plant`: the dry-line PLC has no collection yet (S0-6).

### Back-pressure: the cell holds instead of faulting

- **New unloading profile** `robot_unloading_v3.json`: v2 unchanged, with
  `outbound_profile` set to v4 and two keys, `dock_full_retry_s` (2 s) and
  `dock_full_max_hold_s` (1,200 s).
- **Rule** (`UnloadControl`, opt-in by those keys):
  - A `reserve_original_body` refused with `dock_full` keeps the cell in `U_BIND`. The
    robot holds the body, which stays supported by Q502.
  - The reservation is requested again every 2 s. Each new request restarts the binding
    timeout.
  - The cell faults (`dock_full_hold_timeout`) only after 1,200 s of continuous refusal.
  - Any other refusal faults as before.
  - Without the keys, the controller is unchanged.

### Collection pause schedule

- **New option** `--boundary-backpressure-hold-s H`. Collection is paused from the start.
  After the first `dock_full` refusal it stays paused for H more seconds of simulation,
  then resumes for the rest of the run.
- **Run end.** With boundary collection, the run ends only after at least `order_count`
  bodies have been shipped (and the existing endpoint).

## Development before the preregistered runs (disclosed, not evidence)

- Unit tests: the retry rule, the custody exit, and the reader's helpers.
- A development smoke run under `--development-unadmitted`. It carries no credit and may
  change the code.
- Then the code freezes, and the source-matched admission gates are rerun (idle fixture
  and unloaded robot-path preflights, with their readers), because the driver changed.

### Development record (1 December)

- **Code.**
  - `unloading.py`: dock_full hold-and-retry.
  - `transfers.py`: `PhysicalCustody.observe_boundary_exit`.
  - `native_robot_cycle.py`: the removal hook, the pause schedule, the run end and the
    result fields.
  - `configs/design/robot_unloading_v3.json`.
  - `audit_robot_cycle.py`: the dock_full refusal revision.
  - The new reader `setup/audit_boundary_sink.py`.
- **Unit tests.** `tests/test_materialflow_boundary_native.py`, 8 tests:
  - v3 equals v2 plus the sink;
  - a refusal holds and retries after 2 s;
  - 100 refusals do not time out the binding;
  - the hold limit faults;
  - other refusals and v2 still fault;
  - custody exit only from the last zone and only with a witness showing the body inside.
- **Cycle-reader regression.** On the stored F2-R v1 run (no boundary collection), the
  revised `audit_robot_cycle.py` and HEAD's write identical readbacks except the readers'
  own file hashes, and both pass. The revised reader's hash is new. The two sub-readers
  differ only in line endings: `git archive` exported LF, and the working copy has CRLF.

### Development smoke run (`smoke_v1`, `--development-unadmitted`, not evidence)

Configuration: weak_closure, Python cell control, 2 orders, collection enabled from the
start. It ran 639.3 s of simulation in 83 min, with exit 0, no falls or overlaps, and
the endpoint met 1 s after the second shipment.

- **A000 (REJECT).**
  - Rested exactly 60.0 s on `REJECT_07`, fully inside; the zone carried its full weight
    (10.967 N of 10.967 N).
  - Removed at 494.95 s to a parking slot 1 m beyond the dock end, then recorded as
    shipped one scan (0.05 s) later.
- **B000 (GOOD).** Removed at 638.25 s together with its seated lid `LB000`, by the same
  translation.

**Readers on the smoke run.**
- **Boundary reader.** Every check the smoke run can exercise passes: completion,
  export ⇔ shipment, supported receipt on every zone transit, removal only from the last
  zone after the rest, no other exit, shipped only after absence, parked without contact.
  The 6-per-route and pause/back-pressure checks fail, as they must without a pause or
  12 orders.
- **Cycle reader, first pass.** It failed in three places besides the development flag:
  - the body-motion bound;
  - the packaging sub-reader's motion bound, custody replay, final support and lid-step
    checks.

  All of them are the same fact: the earlier readers assume a closed body census, where
  no body ever leaves the model. That was the design rule before S0-1.

**Declared reader revision (before any preregistered run).** Only for runs whose
outbound profile has `boundary_collection`. A body that left the model through a
witnessed boundary exit (`result.boundary_removals` and a custody `exit` witness) is
treated as follows:
- **`audit_native_filling.py`:**
  - its macro-step motion is not judged after its exit tick;
  - the custody replay replays its `observe_boundary_exit`, with the exit witness's
    geometry inside a last zone and its tick equal to the removal tick;
  - it is not part of the final-support check.
- **`audit_native_packaging.py`:** its seated lid's step is not judged after the exit.
- **`audit_robot_cycle.py`:** its rows are not judged after the exit tick.

The boundary reader judges these bodies instead: pose inside the last zone and support
before removal, then parked without contact after it.

**After the revision.**
- **Smoke run.** The cycle reader fails only on `admitted_not_development_run`; every
  packaging and filling check passes.
- **Regression on F2-R v1.** Identical readbacks except the readers' own hashes, and
  both pass.

The S0-1N sources are frozen at the commit that adds this section. The admission
preflight and the acceptance run follow from
[`launch_s01n_v1.ps1`](../evidence/s01n-20261201/launch_s01n_v1.ps1).

### Launch v1 failure and v1b (1 December, before any acceptance physics)

- **v1 preflight.** `path_preflight_v1`, the unloaded robot-path preflight on the frozen
  sources, ran to completion (exit 0).
- **v1 failed at start-up.** The launch script did not set `PYTHONPATH`, so both
  admission readers stopped at import (`No module named 'setup'`). The acceptance run
  `acceptance_v1` then aborted before Isaac started, because no gate file existed. No
  acceptance physics ran. The logs are kept.
- **v1b** ([`launch_s01n_v1b.ps1`](../evidence/s01n-20261201/launch_s01n_v1b.ps1)) is the
  same launch with `PYTHONPATH` set:
  - it reruns both admission readers on `path_preflight_v1` (`*_v1b_*readback.json`);
  - then the preregistered acceptance run, unchanged, in a fresh folder
    `acceptance_v1b`;
  - then both verdict readers.

### Acceptance v1b: FAIL upstream of the dock (1 December)

- **Admission.** On `path_preflight_v1`, both admission readers pass (idle fixture and
  robot path).
- **Where it stopped.** `acceptance_v1b` stopped at 823.4 s with
  `unexpected_or_indeterminate_Q502_proof`. Before that: 4 exports (A000 and A001 REJECT,
  B000 and B001 GOOD), no shipment yet, no `dock_full` refusal yet, no falls or overlaps.
  Both verdict readers fail on the incomplete run.
- **Cause: an early lid break on A002**, the third lane-A body, which earlier cycles
  (at most 2 orders per lane) never ran.
  - Its deliberately weakened fastener (`weak_closure`) formed at 294.07 s.
  - The capper finished normally at 297.8 s.
  - The fastener broke at 299.48 s, as A002 left the capper. A000 and A001 kept theirs
    until the Q502 pull test, the expected REJECT path.
  - The loose lid `LA002` stayed on the body: at the run end it sits 0.039 m above the
    body centre, the seated height.
  - Q502 judged the lid `lid_tag_missing_or_outside_fixture_domain`: verdict
    INDETERMINATE, cell held, run stopped.
- **Diagnosis.** Not the sink: the dock, the hold and the removal never acted. A weak
  closure can fail in transport, and Q502 then has no REJECT path for a loose lid. This
  is an upstream design gap (S2 "bad closure").
- **Status.** The S0-1N acceptance criteria are unchanged; the next step waits on a
  declared choice.

### Declared revision v2 (before any v2 run)

- **Q502 v9.** The PI chose to fix Q502 first:
  [Q502 v9](Q502_LOOSE_LID_20261201_EN.md) rejects a loose lid that has slid up to the
  skirt clearance, instead of holding it INDETERMINATE.
- **What v2 is.** The preregistered acceptance run below, unchanged except
  `--inspection-profile configs/design/q502_retention_v9.json`:
  - a fresh admission preflight (`path_preflight_v2`, also with v9) and its two readers;
  - `acceptance_v2`;
  - both verdict readers.

  All from [`launch_s01n_v2.ps1`](../evidence/s01n-20261201/launch_s01n_v2.ps1).
- **Unchanged.** The criteria. The v1b verdict stands.

### Acceptance v2: FAIL, the cell stalled at the pickup (1 December)

- **Admission.** `path_preflight_v2` exit 0; both admission readers pass.
- **Run.** `acceptance_v2` ran the full 21,600 s wall budget (13:53 to 19:54) and stopped
  at 2872.8 s of simulation (exit 1, no fault, no falls, no overlaps).
- **What it did.**
  - 5 bodies were picked, inspected by Q502 and exported with support: A000, A001, A002 as
    REJECT and B000, B001 as GOOD.
  - Upstream ingress continued until 2308 s.
  - No body was shipped. No `dock_full` refusal occurred: at most 3 bodies per route
    reached storage, and a refusal needs 4.
- **Where it stopped.**
  - After placing A002 at `REJECT_00` (910.8 s), the robot never picked B002 from
    `PICK_B`; the cell stayed idle for the remaining 1960 s.
  - B002 had arrived on `PICK_B` at 656.4 s already 2.79 mm off the pickup centre in y.
    The pick image needs at most 2 mm, so the pick never became ready. At the run end the
    offset was 3.24 mm.
- **Cause: lateral creep of resting bodies.** B002's offset grew while it waited on
  `ACC2_B`: 0.465 mm at 364.4 s, 2.511 mm at 652.4 s, a steady 7.1 µm/s with no
  conveyor motion. Bodies waiting in the `EXT` zones crept up to 41.9 mm (A005, B005).
- **Readers.**
  - **Cycle reader: fails 4 checks.**
    - Three of them, `original_both_lane_order_set`, `reported_orders_and_actual_exports_agree`
      and `conservative_fill_closure_and_global_custody`, fail because the run is
      incomplete.
    - `same_original_lid_through_export` fails only on A002, for 2186 frames from tick
      475435. This is the v9 loose lid: it stays on its body 1.1 mm off-centre, outside
      the seated domain that the check requires.
  - **Boundary reader: errors.** `boundary_removals.json` is written only at the first
    removal, and there was none.
- **Q502 v9 qualification data** (for [Q502 v9](Q502_LOOSE_LID_20261201_EN.md)).
  - 5 jobs: A000, A001 and A002 REJECT (`lid_relative_separation`, maximum relative
    displacement 0.558, 0.525 and 1.094 mm); B000 and B001 PASS (0.042 and 0.041 mm).
  - Exactly one `lid_outside_seated_domain` flag: A002/LA002 at tick 494040, offset
    1.497 mm, followed by REJECT and scrap recovery. No INDETERMINATE.
  - The cycle reader's Q502 proof check (`independent_every_body_Q502_proof`) passes.

### Resting-creep diagnosis (component probe, 1 December)

[`native_rest_creep_probe.py`](../../sim/materialflow/native_rest_creep_probe.py) rebuilds
the line's decks and bodies in an empty stage:
- the same body, deck, material, contact offsets and solver settings as the line;
- 12 cells: STAGE, ACC and PICK decks × lanes y = −0.35 and −0.75 × empty or 1 kg contents;
- each variant changes one setting; bodies rest for 120 s on stopped decks.

Outputs are in `outputs/s01n_20261201/creep_probe_v1` and `creep_probe_v1b`.

| Variant | Max creep over 120 s |
|---|---|
| baseline (line settings: TGS, kinematic deck with `PhysxSurfaceVelocityAPI` at zero velocity, bodies never sleep) | 0.82 mm |
| zero velocity written once / CCD off / stabilization on / default contact offsets | 0.82 mm (unchanged) |
| no surface-velocity API on the decks | 0 |
| static decks | 0 |
| bodies allowed to sleep | 0 |
| PGS solver | 0 |
| `surfaceVelocityEnabled` switched off at run time (`disabled_at_rest`) | 60 nm (one float32 step, once) |

- **Rates.** Every baseline rate is one float32 position step per physics step: 3.58 µm/s
  at |y| = 0.35 m and 7.15 µm/s at |y| = 0.75 m. The x rates double with each doubling of
  the coordinate. B002's 7.1 µm/s on `ACC2_B` (y = −0.75) is the same rate.
- **Restart.** `disabled_then_restart` re-enables the API at 0.05 m/s for 1 s after the
  rest. Every body is carried 49.6–50.2 mm of the expected 50 mm (at least 99.2 %).
- **Conclusion.** The creep is an artifact of a zero-velocity surface API on a kinematic
  deck under TGS with bodies that never sleep. It is not friction and not a controller
  command.

### Declared revision v3 (before any v3 run)

- **Fix: stopped decks switch the API off.**
  - New opt-in flag `--surface-rest-off`
    ([`surface_rest.py`](../../sim/materialflow/surface_rest.py)).
  - Before every physics step, each `PhysxSurfaceVelocityAPI` prim on the stage is
    switched off when its commanded linear and angular surface velocity is exactly zero,
    and on otherwise. This covers line decks, the capper support, the lid rails and the
    outbound decks.
  - Unchanged: every commanded velocity, the solver, sleep, CCD, offsets and all control
    logic. Without the flag the cycle behaves exactly as before.
- **Writer: removals file always written.** With a boundary-collection profile,
  `boundary_removals.json` is always written at the run end, empty if nothing was
  removed.
- **Reader revision: v9 flagged lids.**
  - `same_original_lid_through_export` in `audit_robot_cycle.py` changes for one case
    only: a REJECT body whose Q502 v9 job raised `lid_outside_seated_domain`.
  - Over the carry window, its lid must stay on its own body: upright, the body's top
    edge at the lid underside within the seat tolerance, and the lid centre within the
    profile's `maximum_recoverable_lid_offset_y_m` laterally.
  - Every other body keeps the seated rule. Profiles without the v9 key are unchanged.
- **Tests.** [`tests/test_s01n_v3.py`](../../tests/test_s01n_v3.py), 7 tests:
  - the enable rule;
  - the opt-in wiring and the removals-file write;
  - A002's 1.5 mm lid is on its body but not seated;
  - 1.7 mm, a lifted lid and a tilted lid fail;
  - the flag set needs both the v9 key and the event.
- **Regression.** The revised cycle reader runs again on `smoke_v1` (the readback must
  be identical) and on `acceptance_v2`.
  - **First draft (disclosed).** The reader looked up `Q502_proof_plan`, but the cycle
    writes `q502_proof_plan`, so the rule never activated. On `acceptance_v2` it left
    the verdict unchanged.
  - **Fix.** The key is corrected, and a seventh test ties the reader's key to the key
    the cycle writes.
  - **`smoke_v1`.** The readback is identical apart from the reader's own hash.
  - **`acceptance_v2`, corrected reader.**
    - A direct scan with the corrected rule finds A002's lid on its body in every frame
      of its carry window (789.1–810.6 s).
    - The full reader rerun was still in progress when v3 was frozen; its readback is
      recorded below when it completes.
- **Wiring smoke (`smoke_v3`, `--development-unadmitted`, not evidence).**
  - Configuration: weak_closure, 2 orders, `--surface-rest-off`, 300 s of simulation.
    It ran the source just before the wall-guard change.
  - Results: exit 0, no falls or overlaps, 238 deck enable switches.
  - Timing matches v2: first capping at 97.3 s, first picks at 162.1 s.
  - A000 got a Q502 REJECT, and `boundary_removals.json` was written although nothing
    was removed.
- **What v3 is.** The preregistered acceptance run below, with Q502 v9 and
  `--surface-rest-off`:
  - a fresh admission preflight (`path_preflight_v3`, with the same flags) and its two
    readers;
  - `acceptance_v3`;
  - both verdict readers.

  All from [`launch_s01n_v3.ps1`](../evidence/s01n-20261201/launch_s01n_v3.ps1).
- **Wall budget raised to 30,000 s.**
  - v2 ran at 7.5 s of wall time per simulated second, so the 21,600 s wall limit allowed
    only about 2870 s of simulation, short of the preregistered 3600 s.
  - The wall limit is a resource budget, not a criterion. With 30,000 s, the 3600 s
    simulation limit binds.
  - The cycle's guard on `--maximum-wall-s` rises from 21,600 to 36,000 s for this.
- **Unchanged.** The criteria. The v2 verdict stands.

## Preregistered acceptance run (S0-1N v1)

**Configuration.**
- Case `weak_closure`, so lane A goes to REJECT and lane B to GOOD.
- Python cell control, the default commissioning plan, `--order-count 12`.
- `--unload-profile robot_unloading_v3.json`, `--boundary-backpressure-hold-s 60`.
- `--maximum-sim-s 3600`, `--maximum-wall-s 21600`, fresh output, the new admission gates.

**Verdict.** The run passes when both readers pass.

1. **The cycle reader** `setup/audit_robot_cycle.py` passes.
   - **Declared revision.** When the run's outbound profile has `boundary_collection`,
     refused `reserve_original_body` replies with reason `dock_full` may precede a body's
     accepted reserve/commit pair. They must be in sequence and must not interleave with
     the pair. Every other reply must still be accepted.
   - Without boundary collection, the reader is unchanged. A regression on stored cycle
     runs must give identical readbacks.
2. **The new boundary reader** `setup/audit_boundary_sink.py` passes all of:
   - **6 per route.** At least 6 bodies shipped on GOOD and 6 on REJECT. Every
     delivered body is shipped, and every shipped body was exported first.
   - **Support on every zone transit.** Every shipped body has a physical receipt on
     each zone from the export receiver (index 3) to the last zone (index 7), each with
     receiving support of at least 0.8 of its weight (the observer's own criterion,
     re-checked from the witness metrics).
   - **No removal before the last zone.** For every removal:
     - the body's custody owner was the route's last zone;
     - its pre-removal pose was fully inside that zone;
     - the last zone carried at least 0.8 of its weight;
     - it had rested at least 60 s (request tick minus rest-start tick).
     No body disappears from any other zone: every outbound body is accounted for in a
     zone or in the boundary sink at every scan.
   - **Shipped after absence.** Each shipped tick comes after its removal tick, and at
     the shipped scan no zone image shows the body.
   - **Back-pressure with collection paused.**
     - Collection was paused before any request.
     - At least one `dock_full` refusal occurred while paused, at a scan where all four
       storage zones of that route physically held a body.
     - The cell did not fault, and the refused body was later reserved on the same route
       and exported.
     - No reservation for that route was accepted while its dock was full.
     - Collection resumed at least 60 s after the first refusal.
   - **Removed bodies stay out.** After removal, each removed body (and its lid) is at
     its parking slot, beyond the dock end, with no contact force.

**Report only:**
- wall and simulated time;
- shipped bodies per hour;
- the hold duration;
- dock occupancy over time;
- the cycle chart against `gc_v3`.

## Scope

The boundary sink and the dock back-pressure on the native Isaac cycle under Python cell
control. Not claimed:
- PLC wiring of the collection or the hold (S0-6, S2);
- sustained-operation capacity (S1);
- the filled grip (S0-2);
- any whole-testbed gate.
