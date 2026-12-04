# S1 W1: PLC parity for nominal operation (decision D2)

3 December 2026. Workstream W1 of the
[S1 prerequisites declaration](S1_PREREQUISITES_DECLARATION_20261203_EN.md), decision D2.
It follows the S0-6P precedent ([S0-6P](S0_6_PLC_RECONCILIATION_20261203_EN.md)): the
dry-line PLC (`plc/dry_line/*.st.in` and the R2 cell template
`plc/robot_cell/RobotCellControl.st.in` → `DryLineControl.st`; STruC++ + OpenPLC v4) gains
the three nominal-operation behaviours that until now existed only in Python, its twin
`sim/materialflow/dry_plc.py` encodes them, and every new register word is appended.

All three are **opt-in by the plan key that turns them on in Python**. A manifest without
the key generates the constant `FALSE`, so the committed programs (generated from the
recorded R4, gate-C and R1c manifests, none of which has the keys) compile the new code
but never run it. Their identities must therefore replay unchanged, with the appended
words at zero; the enabled paths are exercised on a separate parity build.

## Design

### 1. `dock_full` refusal (receiving.py:151-153; unloading.py S0-1N hold)

- **Outbound (`Outbound.st.in`, `Message`, Op 1 `reserve_original_body`).** After the
  duplicate check (reason 5) and before the busy check (reason 6), with collection enabled:
  `DockFull(Route)` is true when every storage zone of the route (the last
  `external_storage_slots_per_route` of its 8 zones) holds a body, in the zone image
  (`Present`, once images exist) or in the transport's location table. Then the request is
  refused with the new reason **13 `dock_full`** and `DockRefusals` counts it. This is
  `OutboundControl.dock_full` and its place in `handle`.
- **Unloading (`RobotCellControl.st.in`, Unload FB).** A refusal with reason 13 of an Op-1
  request in `U_BIND` keeps the cell in `U_BIND` (the robot holds the body, still on Q502),
  records the hold start once, and re-requests after `dock_full_retry_s`; any other refusal
  faults as before (code 6). If the continuous hold exceeds `dock_full_max_hold_s`, the cell
  faults with the new code **8 `dock_full_hold_timeout`**. Acceptance clears the hold. This
  is `UnloadControl.step` lines 95-120. Opt-in by `unload_plan.dock_full_retry_s`
  (`robot_unloading_v3.json`).

### 2. Boundary collection (receiving.py `_collect`, `set_collection`)

- **`Outbound.Collect`, called right after `T.Step`.** With a request outstanding on a
  route: once no zone's `Present` mask shows the requested body, it is recorded shipped
  (`NShipped` + 1), its transport location is cleared and the request with it. Otherwise
  the route's last zone is *resting* when its positioner holds the parked item, the
  transport locates that item there, the item is fully supported and stopped, it is the
  only body in the zone and the zone is not busy. A new resting item restarts the timer; a
  zone that stops resting clears it. When collection is not paused and the item has rested
  `rest_s` (60 s, `outbound_receiving_v4.json`), one request is raised for that route.
- **Pause.** The new input word `OColPause` (1 = paused; default 0 = enabled) is read before
  the outbound step (`SetPause`), as `set_collection` is called before `step`. It is an
  external-customer input, written by the native side, not by a controller.
- **Removal.** The physical removal stays the external customer's act. In
  `native_robot_cycle.py` the refusal of the boundary sink is lifted for the dry-line PLC
  modes only (`plc_iec` still refuses); after each block-C scan the driver removes each
  body the PLC requests (`DryPLCLoop.collection_requests()` maps the `OColReq` words to the
  twin's request rows and diverges if they differ), and the back-pressure resume writes
  `OColPause` = 0 instead of calling `set_collection`. The Python path is unchanged. The
  supply and staging parts of that file are W2's and were not touched.
- Opt-in by `outbound_plan.boundary_collection`.

### 3. Q502 v9 loose-lid domain (q502.py, `q502_retention_v9.json`)

In the proof FB's CLAMP step, with lid-referenced alignment:

| Lid-to-body tag offset | PLC behaviour |
|---|---|
| ≤ `maximum_lid_body_tag_offset_y_m` (1.35 mm) | unchanged |
| ≤ `maximum_recoverable_lid_offset_y_m` (1.6 mm) | `OutsideSeated` set; the proof runs. A pull that separates → REJECT `lid_relative_separation`; a hold to the end → **INDETERMINATE reason 9 `retained_lid_outside_seated_domain`**, never PASS |
| beyond, or lid tag missing | INDETERMINATE `lid_tag_missing_or_outside_fixture_domain` (unchanged) |

Opt-in by `q502_proof_plan.maximum_recoverable_lid_offset_y_m`. The generator refuses the
key unless the alignment reference is `lid` and the recoverable bound exceeds the seated
one.

## Register additions

Appended after IW521 and QW303 (S0-6P); every earlier word and LINT keeps its offset.
`dry_io.from_legacy_written` converts written images of 519 (pre-S0-6P), 522 (S0-6P) and
523 words; `legacy_qw` still projects the first 300 output words. In the plant builds the
dry words stay below the wet offsets (IW 600, QW 400).

| Word | Name | Dir | Meaning |
|---|---|---|---|
| IW522 | `OColPause` | in | 1 = external boundary collection paused (default 0) |
| QW304-305 | `OColReq[GOOD, REJECT]` | out | item code of the route's collection request, 0 = none |
| QW306-307 | `OColRest[GOOD, REJECT]` | out | item code resting on the route's last zone (timer running), 0 = none |
| QW308 | `OShipped` | out | bodies recorded shipped |
| QW309 | `OColPaused` | out | 1 when collection is configured and paused |
| QW310 | `ODockRefusals` | out | reservation refusals with reason `dock_full` |
| QW311 | `OUDockHold` | out | 1 while the unload holds in `U_BIND` on `dock_full` |
| QW312 | `OQ502Outside` | out | 1 while the current proof is in the recoverable (outside-seated) domain |

Totals: N_IW 523, N_IL 132, N_QW 313, N_QL 162 (`modbus_io.c`, `build_plant_plc.py`).

New codes, appended: handling reason 13 `dock_full` (`cell_plc.REASONS`), handling fault 8
`dock_full_hold_timeout` (`cell_plc.FAULTS`), proof reason 9
`retained_lid_outside_seated_domain` (`cell_plc.PROOF_REASONS`).

## Acceptance

The launcher [`docs/evidence/s1-w1-20261203/launch_w1_v1.ps1`](../evidence/s1-w1-20261203/launch_w1_v1.ps1)
runs, in this order:

1. The unit tests.
2. The parity build and its six variants. They come first because the runtime checks the
   build receipt against the plc/dry_line files in the working tree.
3. Regeneration of every committed program from its recorded manifest.
4. The R4-P1 identities and the S0-6P end-to-end runs.
5. The plant C2 identities and C3-P1.
6. The plant gate-C build.

Nothing in the launcher runs Isaac Sim, and nothing is a long run.

**Parity build.** It is generated from a declared variant manifest:
[`s1_w1_variant_manifest.json`](../evidence/s1-w1-20261203/s1_w1_variant_manifest.json).
This is R4's manifest with three additions:

- `boundary_collection` from `outbound_receiving_v4.json` (rest 60 s);
- `dock_full_retry_s` 2.0 s from `robot_unloading_v3.json`. `dock_full_max_hold_s` is
  **8 s, declared short** so that the timeout can be reached within the 510 s trace; v3
  has 1200 s;
- `maximum_recoverable_lid_offset_y_m` 0.0016 m from `q502_retention_v9.json`.

The parity program's sha256 is `9f9dea44…`.

`setup/check_s1_w1_parity.py` runs the PLC and the twin side by side, open loop, on the
admitted R4-0 trace (`trace_v1`, 25,490 transactions) and compares every transaction.
Each variant changes only block-C input words, so both sides always see the same inputs.
The interventions are synthetic and declared:

- **Hiding:** the requested body is removed from the zone images after the PLC asks for it.
- **Phantom:** the Present bit of A008, an item the trace never uses, is set on the four
  GOOD storage zones.
- **Shifted tag:** the Q502 body tag Y is moved by a constant during each body's Q502
  window.

## Result (4 December 2026): S1 W1 PASS

- Commit: `bcbdab6`. Run: 3 December 23:27 to 4 December 01:13.
- Log, build receipts, the variant manifest and every summary are in
  [`docs/evidence/s1-w1-20261203/`](../evidence/s1-w1-20261203/).

| Item | Verdict |
|---|---|
| Unit tests | **PASS.** 81 tests OK: receiving, transfers, s06p_registers (11), test_s1_w1_parity (20). Separately, 187 `test_materialflow_*` tests OK. |
| Regenerate | **PASS.** The robot_cell, dry, plant, plant C2 and gate-C programs are byte-equal to the committed ones. See "Program hashes" below. |
| Compile and build | **PASS.** Pinned STruC++ 0.7.0 (`fcccfbd`) and OpenPLC v4 (`8d69d93`), for four builds: dry parity, dry default, plant C2 and plant gate C. |
| Parity: collect | **PASS.** 0 mismatches. A000 starts resting on REJECT_07 at 256,200. The request comes at 292,200, exactly 36,000 ticks (60 s) later. It is hidden from 292,200 and shipped at 292,230, the next C scan. Its location is then 0 and the requests are cleared. There is no GOOD request: B000 stops on GOOD_03, not the last zone. |
| Parity: pause | **PASS.** 0 mismatches. `OColPaused` reads 1 through 299,970. The rest timer runs from 256,200 while paused, but no request is made until the resume at 300,000. Shipped at 300,030. |
| Parity: dock_full | **PASS.** 0 mismatches. The phantom is present from 250,000 to 256,230. B000's reservation is refused (13) at 253,230, and the cell holds in U_BIND from 253,260 with retries every 1,200 ticks. There are 3 refusals in all. The retry at 256,920 is accepted and U_COMMIT follows at 256,950 (hold 3,690 ticks). There is no binding fault. A later `phase_timeout:U_Q_CONTACT` at 262,410 is expected: the recorded images do not follow the shifted unload timing (open loop). |
| Parity: dock_full_timeout | **PASS.** 0 mismatches. 5 refusals. Fault 8 `dock_full_hold_timeout` at 258,180, the first refusal after the 4,800-tick maximum. Never committed. |
| Parity: loose_lid | **PASS.** 0 mismatches. Shifts: A000 +1.4 mm, B000 +0.35 mm. The offset falls in the 1.35–1.6 mm domain, flagged from 129,030. A000 separates: REJECT `lid_relative_separation`, flag 1. B000 retains its lid: **INDETERMINATE reason 9** `retained_lid_outside_seated_domain`, where it was a PASS without the shift. Never PASS. |
| Parity: loose_lid_far | **PASS.** 0 mismatches. Shifts of +1.7 mm and +0.65 mm put the offset beyond 1.6 mm. A000 is INDETERMINATE `lid_tag_missing_or_outside_fixture_domain` at 129,030. Never flagged, never PASS. |
| R4-P1 identity | **PASS.** See "Identity replays" below. |
| S0-6P end to end | **PASS.** The received, diverted and refused variants each give 0 mismatches, and every check passes. |
| Plant C2 / C3-P1 | **PASS.** See "Identity replays" below. |

Identity replays (0 mismatches and appended words all zero in every row):

| Replay | Transactions | Identity | Notes |
|---|---|---|---|
| R4-P1 replay | 25,490 | legacy projection `7795f3dd…` | |
| R4-P1 gap | 1,104 | `dcbbc4c7…` | latch held |
| R4-P1 repeat | 1,104 | `8ce16b66…` | latch held |
| C2-P1 | | chain `91acad…` | |
| C2-P1d | | `2b779e…` | both lanes wait 300 ticks |
| C2-P1d2 | | `b123a5…` | only B waits |
| C3-P1 | 54,284 | `61221753…` | six restarts; every re-drive has 0 mismatches |

Every identity equals the recorded one.

Program hashes:

| Program | sha256 |
|---|---|
| dry | `a63da293…` |
| plant | `df9e64dc…` |
| plant C2 | `3d84b83d…` |
| plant gate C | `a59912cb…` |

What this shows:

- The dry PLC reproduces the Python twin in every transaction on the three D2 behaviours:
  - the dock_full refusal and the unload hold, including its timeout;
  - the 60 s boundary rest, the one request per route, pause and resume, and shipped only
    on physical absence;
  - the v9 recoverable lid domain, which is never PASS.
- With the opt-in keys absent, the existing programs keep their R4, S0-6P, C2 and C3
  identities.

## Notes and disagreements

- **The generator is stricter than q502.py.** `gen_cell_plc` refuses
  `maximum_recoverable_lid_offset_y_m` unless `alignment_reference` is `lid` and the bound
  exceeds `maximum_lid_body_tag_offset_y_m`. `q502.py` silently ignores the key with body
  alignment. No declared profile is affected, because v9 is lid-referenced.
- **The hold timeout is checked only on a refusal,** as in `unloading.py`. The fault
  therefore falls on the first refused retry after the maximum, not at the maximum itself
  (258,180, not 258,060).
- **Dock-full test and the zone image.** The PLC's `DockFull` counts a storage zone as held
  if its Present image shows any body or the transport locates a body there.
  `receiving.dock_full` reads the same two sources. In the parity runs the phantom body is
  visible only in the image; that is what the refusal tests.
- **plc/plant_c3 not regenerated.** `build_plant_plc.py`'s dry macros are global (523/313),
  so a rebuild of that frozen record would need its own regeneration. As in S0-6P,
  `plc/plant_c3` (the C3 record) was not regenerated. C3-P1 is replayed on the C2 build.
- **Pre-existing test failure.** `tests/test_s01n_v4.py::RejectLidRule` fails on this
  branch both before and after W1. It asserts a line of `setup/audit_robot_cycle.py` that
  W1 does not touch.

## Not claimed

- **Closed-loop native runs.** No closed-loop native run with the PLC collection, dock_full
  or loose-lid paths: no Isaac Sim, no ROS 2. The `native_robot_cycle.py` wiring is
  unit-checked only. M1e exercises it.
- **Physical meaning of the interventions.** The parity interventions are synthetic. The
  8 s hold maximum is a parity value, not the v3 1,200 s design value.
- **The PLC never removes bodies.** The physical removal stays the native side's act.
- **No new plan keys enabled in committed programs.** Enabling them is W3's frozen-design
  plan file.
- **No whole-testbed gate.**
