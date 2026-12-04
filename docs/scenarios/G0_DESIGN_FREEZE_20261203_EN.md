# G0 design freeze record (approved by the PI, 3 December 2026)

This record closes the G0 review package
([issue #9](https://github.com/infinitywings/plantarena/issues/9)) once the PI approves it.
It lists the design that S1 starts from, the evidence for each G0 deliverable, how each of
the goal's six known design issues was resolved or deferred, and what stays open.

**Status: approved (3 December 2026).** The PI approved the freeze as proposed; see §8.
G0 is closed. Changes from here on are declared plant or controller revisions with new
identities, as before.

## 1. What G0 requires

From [the goal](../GOAL_TESTBED_CLOSED_LOOP_V1_EN.md), row G0: every claimed procedure has a
production purpose, typed inlet and outlet, a finite source and receiver, and a realistic
control and physical boundary. The evidence is a reviewed process graph and P&ID, a
station-purpose table, endpoint, support and clearance drawings, the gripper and load-path
choice, an event-level cycle chart, and explicit reservation and timeout semantics.

## 2. The review package

| G0 deliverable | Artefact | Source of truth |
|---|---|---|
| Process graph and P&ID | `docs/drawings/CPS-WL-DWG_revB.pdf` (rev A kept) | `setup/make_design_drawings.py` |
| Station-purpose table | [`G0_STATION_PURPOSES_20261203_EN.md`](G0_STATION_PURPOSES_20261203_EN.md) | configs and code cited per row |
| Endpoint, support and clearance drawing | `docs/drawings/CPS-DC-DWG_revA.svg` | `setup/make_dry_cell_drawing.py` from the frozen configs |
| Gripper and load path | §3 below; [S0-2N report](S0_2_FILLED_GRIP_20261203_EN.md) | `body_gripper_v4`, `grip_hold_lock_v2`, `drop_recovery_v2` |
| Event-level cycle chart | `docs/figures/cycle_chart_gc_v3.svg`; S0-4 in the [plan](../PLAN_NEXT_STEPS_20261109_EN.md); carry-forward check `docs/evidence/g0-20261203/CYCLE_CHART_CARRY_FORWARD.md` | `setup/cycle_chart_gc_v3.py` |
| Reservation and timeout semantics | [`G0_RESERVATION_TIMEOUT_SEMANTICS_20261203_EN.md`](G0_RESERVATION_TIMEOUT_SEMANTICS_20261203_EN.md) | `sim/materialflow/transfers.py`, `receiving.py`, `plc/dry_line/Outbound.st.in` |

Section 7 records what the review of these artefacts found.

## 3. Frozen identities

Git blob IDs are at commit `5fd92c4` (the first 12 hex digits). They identify the file
contents independently of line endings.

**Wet plant.**

| Item | Identity | Evidence |
|---|---|---|
| H-fix plant (`SLT-HFIX`) | `models/materialflow/CPSWetHFix.mo` `4d3db344d4d0` | HF0–HF2 ([declaration](WET_HFIX_DECLARATION_20261130_EN.md)); RQ-HFIX 8 of 8 ([requalification](WET_HFIX_REQUALIFY_20261130_EN.md)) |
| Dual-line default | SLM-2b, as used by RQ-HFIX and Gate C | the requalification report |

**Dry cell.**

| Profile | Identity | Role | Evidence |
|---|---|---|---|
| `outbound_receiving_v4` | `ced8a1fe8f04` | dock: 1 + 4 powered 0.6 m zones per route past the 2.55 m export plane; boundary collection after 60 s on the last zone; `dock_full` back-pressure | S0-1N v5 |
| `robot_unloading_v3` | `00de3cff467b` | unloading onto the dock | S0-1N v5 |
| `robot_handling_v5` | `da7aa908df00` | handling profile; points to the gripper | S0-1N v5, S0-2N |
| `body_gripper_v4` | `4de0739e33ef` | ledge (capture) grip; 2 N locating close | S0-2N |
| `grip_hold_lock_v2` | `9bcde3201bc0` | locked hold after a settled close: 2 N preload, 40 N limit | S0-2N |
| `drop_recovery_v2` | `ac1c3e2e9fd2` | drop tray (floor 0.50 m, rim 0.72 m), forced release, detection | S0-2N |
| `q502_retention_v9` | `bced3a13477b` | Q502 closure-retention test; loose-lid domain | S0-1N v5, S0-2N; [Q502 v9](Q502_LOOSE_LID_20261201_EN.md) |
| `capping_commissioning_v3` | `744dca493fb5` | capper | S0-1N v5 |
| `reference_package_v3` | `7233608e6538` | package geometry and mass | all dry runs |
| `material_chain_v2` | `a58f8762e8c9` | historical chain design; its `grip_candidate` is superseded (S0-2), the file is kept unchanged because frozen evidence hashes it | — |
| `--arm-velocity-feedforward` | flag, native motor-target path | arm tracking | S0-2N |

**Control.**

| Item | Identity | Evidence |
|---|---|---|
| Dry PLC outbound program | `plc/dry_line/Outbound.st.in` `c8050d0c5142` | S0-6P |
| Register map (appended IW 519–521, QW 300–303) | `sim/materialflow/dry_io.py` `850f439bd293` | S0-6P |
| Reservations and reconciliation | `sim/materialflow/transfers.py` `0303a9e4e3f3`, `receiving.py` `b7158289d7ee` | S0-6 code, S0-6P |
| S1 demand | 18.5 packages per hour for the cell, split equally between lines | S0-4 (0.8 × 23.1 measured) |

## 4. The six known design issues

| # | Issue | Resolution | Status | Evidence |
|---|---|---|---|---|
| 1 | External support | Powered dock past the export plane, supported zones, boundary sink after 60 s rest on the last zone, `dock_full` back-pressure | **Resolved** | S0-1N v5: 12 shipped, 6 per route; 30 refusals on a full dock, none faulting |
| 2 | Load path | Ledge grip; jaws locate at 2 N and lock at 40 N once settled; lid carries no load; forced release lands in a declared tray | **Resolved** within the declared limit that walls and jaws are rigid | S0-2N: 3,221 blocks, 0 failing; lid contact 0.0 N in controlled handling; drop recovered |
| 3 | Station purpose | WEIGH records gross mass, identity and lid presence before the robot; its precheck verdict is logged but routes nothing (finding R4). Q502 is the robot-loaded closure-retention test and the only routing outcome: GOOD/REJECT, with REJECT lids to a finite scrap tray. A loose lid that passes the WEIGH precheck and separates at Q502 is the recorded reason the Q502 test exists | **Resolved**, with the WEIGH wording corrected by R4 | S0-3 on F2, F2-R, Gate C; Q502 v9 |
| 4 | Timing | Capacity from an event-level chart of measured stage intervals; robot cell is the bottleneck at 155.7 s per cycle, 23.1 packages per hour; demand 18.5 | **Resolved** for gc_v3; the carry-forward check to the current cell is in §7 | S0-4 |
| 5 | Concentration role | PI's D3 stock-recovery route kept; not integrated in the SLM-2b plant | **Deferred** to S0-5, after S1 starts, as declared 24 November. S1 and S2 claims exclude concentration; G1 stays open | plan §4, S0 item 5 |
| 6 | Reservation lifetime | Freshness TTL and capacity reservation are separate; a timeout never frees a reservation in flight; a hold ends on a trusted native witness (`reconcile_held`) or on a late receiver claim, which is logged as `receiver_claim_not_physical_proof` (R11); reconciliation is explicit and logged | **Resolved** for the outbound robot delivery and the Q502 drop. Zone-transfer and robot-cell holds have no requester or consequence yet (R6, R7), and the diverted outbound branch has no physical receiver (R3): all S2 preconditions | S0-6 code (7 tests), S0-6P PASS; [semantics spec](G0_RESERVATION_TIMEOUT_SEMANTICS_20261203_EN.md) |

## 5. Control-path parity

S1 and S2 must state which control path runs the dry cell. Today:

| Mechanism | Python cell control | Dry PLC |
|---|---|---|
| Reservations, departure, IN_TRANSIT, FAULT_HELD | yes | yes |
| FAULT_HELD reconciliation | decides | requests and applies (S0-6P) |
| Boundary collection and shipped record (S0-1) | yes | no |
| `dock_full` reservation refusal (S0-1) | yes | no |
| Drop detection and drop-tray reconciliation (S0-2) | yes | no |
| Robot-cell grip and Q502 reservation deadlines (FAULT_HELD) | yes | no: the robot-cell PLC keeps only `QActive` (R6) |
| Zone-transfer FAULT_HELD | state only; belts keep driving, nothing requests reconciliation (R7) | no such state |
| Hold lock, arm feedforward | actuator level in the native plant; not controller logic | — |

Porting the three Python-only mechanisms is S1/S2 work. Until then, a campaign with the
dry chain on the PLC runs without paused collection or forced drops, or declares Python
cell control.

## 6. Open items that do not block the freeze

- **Empty-container ingress (G2).** Containers have no finite external source yet. G2
  stays open on it; it is a source-side addition and changes no frozen station.
- **STAG-OPEN (G1, issue #4)** and **concentration (S0-5, issue #5)**: G1 closes after
  this goal, as declared.
- **No coupled run of the frozen design yet** (R17). The wet H-fix plant and the current
  dry cell have each qualified alone; S1 is their first coupled run.
- **PLC gates on the H-fix plant.** RQ-HFIX requalified the eight wet gates; the PLC
  gates P1/P2 and CL1/CL2 were not rerun on `SLT-HFIX`. S1's first PLC campaign is the
  first PLC evidence on the H-fix plant.
- **Rigid walls and jaws; rigid liquid mass.** Declared modelling limits (S0-2N scope).
- **Capacity.** S1 re-measures the bottleneck. If the measured rate falls below
  18.5 packages per hour, that is a result, not something to tune away.
- **Wet design nodes not in the native plant** (R8): CIP draws its rinses from the shared
  water (no CIP601 tank); each line has its own finite 50 L waste tank without discharge
  (no shared WASTE602); supplies have no refill ports; B302 and COND304 belong to S0-5.
  The native plant is the frozen one; S1 campaign lengths must fit its finite stocks.
- **S2 preconditions from the review** (R3, R6, R7): a physical receiver for a diverted
  outbound delivery, and a requester and consequence for zone-transfer and robot-cell
  holds, are declared before the native lost-receipt and jam/drop cases run.
- **Linux replication (L1–L4)** is unchanged.

## 7. Review findings

The station-purpose and reservation documents were compiled from the code, and every row
cites its source. While compiling them, 11 disagreements between code and documents were
found; none was fixed in code. I checked R2, R4, R5 and R11 against the code and the
recorded runs, and spot-checked the wet values of the station table (supplies 150 and
100 kg, utilities 9 and 3 kW, 50 L receivers) against the Modelica sources.

| # | Finding | Disposition |
|---|---|---|
| R1 | `MATERIAL_CHAIN_HANDOFFS_V1_EN.md` §3–4 is stale: an unstarted reservation expires (EXPIRED_UNUSED) rather than faulting; four of its states do not exist; FAULT_HELD → IN_TRANSIT is not implemented; quarantine is RECONCILED_DIVERTED; there is no 3 s receipt timeout | Superseded by the semantics spec; a pointer is added at the top of that document |
| R2 | The S0-6P report gives PLC ticks as 0.01 s; they are 1/600 s (departure to FAULT_HELD = 35,970 ticks ≈ 60 s, the declared deadline) | Erratum added to the report; no verdict changes |
| R3 | `OutboundControl.reconcile_held` diverts to the label `SCRAP`; no physical receiver exists for a whole body (the Q502 scrap tray holds lids). Only the drop path diverts to a real receiver (`DROP_TRAY`) | Open; S2 precondition (§6). S0-6P judged the decision and its PLC application, not the physical move |
| R4 | WEIGH's `precheck_ok` (`weighing.py:35`) and PLC `ClaimOk` (`Stations.st.in:255`) route nothing, although S0-3 and `material_chain_v2` describe WEIGH as a pre-robot reject check | §4 row 3 restated: WEIGH is a non-routing record; Q502 is the routing outcome. Adding a WEIGH reject path would be a declared revision. **PI decision requested** |
| R5 | The docstring at `handling.py:107` and the `--drop-recovery` help text at `native_robot_cycle.py:75` name `drop_recovery_v1.json`; v2 is the frozen tray. The S0-2 design section shows the v1 tray, superseded by Amendment 2 | Text only; the runs passed v2 explicitly. Left unchanged here because those sources are hashed by recorded evidence; corrected with the next declared code change |
| R6 | The robot-cell PLC has no reservation deadlines; its grip and Q502 transfers never reach FAULT_HELD as reservations. The unload cell faulting at 8 s while the outbound hold waits 60 s is deliberate (`deadline_basis`) | Parity table (§5); S2 precondition |
| R7 | A zone-transfer FAULT_HELD has no consequence: belts keep driving and nothing requests reconciliation; the PLC transport has no such state. PLAN item 6 reads as covering every reservation | Scope stated in §4 row 6 and §5; S2 precondition |
| R8 | Wet design nodes of `material_chain_v2` / `wet_production_realization_v1` (CIP601, shared WASTE602 with discharge, refill ports, B302, COND304) are absent from SLM-2b; the single-position dock of `MATERIAL_CHAIN_V2_EN.md` §2 is superseded by S0-1 | Declared simplifications of the frozen plant (§6); the native plant is the source of truth |
| R9 | Container ingress is pre-placed staging (`dry_chain.py:53-80`) | Already open as G2 (§6) |
| R10 | The PLAN S0-6 "still open" entry of 24 November must be read with the S0-6P result | Annotated in the plan |
| R11 | A late receiver claim also ends FAULT_HELD (`transfers.py:180-194`, logged `receiver_claim_not_physical_proof`); the outbound claim is gated by sensor stability, not by a trusted-observer witness | Accepted explicitly: a late claim is the same evidence that completes a normal receipt, and it is logged as not physical proof. S2's lost-receipt case must show which path closed each hold. Restricting claims from FAULT_HELD would be a declared revision. **PI may override** |

**Dry-cell drawing and cycle chart.** `CPS-DC-DWG_revA` is generated from the frozen
configs; its manifest records their sha256 and every value used, and 26 of 26 boxes
match the stage recorded by S0-2N `acceptance_v1`. The gc_v3 Gantt figure reads only the
stored S0-4 JSON, whose sha256 is unchanged (`3b605b51…`). The carry-forward script
recomputes the gc_v3 chart, checks it against that JSON, and applies the same definitions
to S0-1N v5 and S0-2N v1 ([note](../evidence/g0-20261203/CYCLE_CHART_CARRY_FORWARD.md)).

| # | Finding | Disposition |
|---|---|---|
| R12 | The robot cell is still the bottleneck. Its nominal cycle is shorter in the current cell: lane-balanced 149.4 s (24.1 per hour) against 154.0 s in gc_v3; utilisation at 18.5 per hour is 0.768 | Demand stays 18.5 per hour as frozen; 155.7 s is now a conservative bound |
| R13 | The fillers got slower. In S0-1N v5 and S0-2N v1, each fill takes longer than the last, 52.2 to 87.7 s over 7 fills per lane, against a flat 40–42 s in gc_v3. Those runs used the held-input FMI wet source; gc_v3 used the PLC wet plant. The cause is inferred, not verified | **S1 watch item.** S1 reports filler time against fill index with the coupled wet plant. If fills approach the robot cycle, the bottleneck moves, and that is reported as a result |
| R14 | `entry_robot_clear_margin_m` (0.15, `outbound_receiving_v4`) is declared but read by no code | Recorded; the drawing lists it, not drawn |
| R15 | Superseded config values: GOOD/REJECT centres in `robot_handling_v5` and the outbound x in `material_chain_v2` (runtime follows `outbound_receiving_v4`, −0.452 / 0.048); the 0.24 PICK width in `material_chain_v2` is the conveyor envelope (the belt is 0.06) | Recorded on the drawing; historical files stay unchanged because evidence hashes them |
| R16 | The UR10 reach (1.184 m wrist centre, from the recorded URDF) and the 4 cm tool–rim clearance are in no config | Drawn dashed and listed as non-config values |

**Drawing set rev B.** `setup/make_design_drawings.py --rev B` stops unless 24 exact
Modelica snippets are present and the hashes of the 15 model sources in the build
manifest match the repository. Rev A regenerates unchanged on sheets 02–09; sheet 01
prints the generator's own hash. Two runs give identical files. The geometry file's
absolute `source_build` path was made repository-relative before publication, and rev B
was regenerated (geometry `befb9659…`).

| # | Finding | Disposition |
|---|---|---|
| R17 | No run couples the H-fix wet plant to the current dry cell (dock sink, drop tray, hold lock). Wet-to-dry coupling ran only in Gate C (19 November, SLM-2b, before HF1/HF2). Sheets 02 and 09 draw a combined process that has not run as a whole | Stated on the sheets and in §6. S1's first campaign is the first coupled run of the frozen design |
| R18 | HF1 reads the mean of the two mix levels; that equals the combined inventory only because both tanks have the same area (0.015 m²) | Recorded; any change to the mix-tank areas re-opens HF1 |
| R19 | `material_chain_v2` places GOOD at x 0.35, REJECT at −0.35 and the dock end at 3.05; `outbound_receiving_v4` has −0.45, 0.05 and 5.55 | Same as R15: v4 is frozen; v2's outbound figures are superseded |
| R20 | The wet layout heights (sheet 05) and the Isaac dry deck (sheet 09, z 0.8) are in different frames; the set is not one arranged floor plan | Stated in the drawings README; a common site plan is not a G0 requirement |

All artefacts of §2 are reviewed. No finding blocks the freeze. R4 and R11 are put to the
PI as decisions; R3, R6, R7 and R13 become S1/S2 obligations.

## 8. PI review

The PI was asked to approve or amend the freeze of §3, and to decide R4 (WEIGH as a
non-routing record, or a pre-robot reject path) and R11 (accept a late receiver claim as
ending FAULT_HELD, or restrict it).

**Decision (3 December 2026), verbatim:** "Approve as proposed".

"As proposed" adopts the dispositions written in this record:
- the freeze of §3;
- R4: WEIGH is a non-routing record, and Q502 is the only routing outcome;
- R11: a late receiver claim may end FAULT_HELD, logged as `receiver_claim_not_physical_proof`.

RKA: PI directive `jrn_01M8ZJY76XD3XYMYZ0NXM6MSP7`, decision
`dec_01M8ZJYBAV5CPTXQBCW90AVC2G`; review log `jrn_01M8ZGS9X0KJYEXMKRXAT0C68T`.
