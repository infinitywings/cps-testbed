# G0 handoff reservation and timeout semantics (3 December 2026)

This is the G0 deliverable "explicit reservation and timeout semantics" for the
design-freeze review ([issue #9](https://github.com/infinitywings/plantarena/issues/9);
record: [`G0_DESIGN_FREEZE_20261203_EN.md`](G0_DESIGN_FREEZE_20261203_EN.md)). It is
derived from the code at commit `5fd92c4`. Where code and earlier documents differ, the
code is stated and the difference is listed in §7.

**Supersedes** §3 (state machine) and §4 (timing paragraph) of
[`MATERIAL_CHAIN_HANDOFFS_V1_EN.md`](MATERIAL_CHAIN_HANDOFFS_V1_EN.md) (lines 37–72).
That machine has states the code never had: RECEIVER_READY, PHYSICALLY_RECEIVED,
COMMITTED and RELEASED. It also has transitions the code does not make:

- RESERVED → FAULT_HELD on timeout;
- FAULT_HELD → IN_TRANSIT continuation.

Its "3 s candidate receipt timeout" (line 72) matches no value in code (see §4).
§1, §2 and §5–7 of that document are unchanged.

**Decisions this implements.**

- PLAN S0 item 6, "Reservation lifetime: a hold ends only on a physical witness" (`docs/PLAN_NEXT_STEPS_20261109_EN.md:2530-2547`).
- S0-6 code result (24 November, PLAN:2613-2650).
- S0-6P, PLC requests and applies, Python decides (PLAN:2702-2711; [`S0_6_PLC_RECONCILIATION_20261203_EN.md`](S0_6_PLC_RECONCILIATION_20261203_EN.md)).
- Control-path parity (PLAN:2718-2730).

## 1. Principle

> **A timeout never decides where material is. Only a trusted physical witness resolves
> FAULT_HELD.**

Concretely, in `sim/materialflow/transfers.py`:

- **A timeout before movement.** It only releases a permission that was never used. RESERVED becomes EXPIRED_UNUSED at `ready_until_tick`, and the slot and item are freed (`advance_timeouts`, lines 157-162). No material has moved, so nothing about material is decided.
- **A timeout after movement.** It only *raises* a fault. IN_TRANSIT becomes FAULT_HELD with fault `arrival_timeout`. The receiver slot and the item reservation are **kept**; the event is logged as `arrival_timeout_slot_retained` (lines 163-165). No timeout, slot report (line 104) or epoch change (`restore`, lines 237-304) frees a reservation in flight.
- **Resolving FAULT_HELD.** It needs one of two:
  - **`reconcile_held`** (lines 196-229), on a witness that meets all of these conditions:
    - comes from a trusted observer (`native.pose_contact`, `native.outbound_contact`, or `native.robot_contact` for the drop path);
    - is current (`tick == now`);
    - identifies this item;
    - places it in a named zone;
    - has `supported` and `fully_inside` both true.

    Anything else raises and logs `reconciliation_witness_not_accepted`. The hold stays.
  - **A late `receiver_claim`** by the receiving controller (lines 180-194). In the outbound this is gated by the stable supported-receipt test (§2.4). See §7 item 11 for how this relates to the principle.
- **Controllers request; Python decides.** A controller may request reconciliation (Python `reconciliation_requests`, `receiving.py:78-84`; PLC `RecReq`, `Outbound.st.in:187-192`). The decision is always Python's `reconcile_held` on a witness.
- **Unresolved holds.** A hold that no witness resolves by the run horizon stays FAULT_HELD. Its outcome is censored, never assumed delivered (PLAN:2543-2544).

Controller belief and physical truth are separate namespaces (`transfers.py`):

- `ReceiverReservations` (lines 55-304): the controller's capacity reservations.
- `PhysicalCustody` (lines 307-406): observer-witnessed custody; arrival needs `fully_inside`, `supported` and `released`.
- `SequencedCommands` (lines 408-441): exactly-once replies; a handler exception gives `execution_uncertain`.

The book labels a receiver claim `receiver_claim_not_physical_proof` (line 192).

## 2. Where reservations are used

| Book | Sender → receiver | Code | Ready TTL | Arrival deadline |
|---|---|---|---|---|
| 2.1 Zone transfer (dry conveyor) | zone → next zone | `dry_chain.py:233-238` | 1 s | ceil((d/v + v/a + 1.5 s) × 600) ticks |
| 2.2 Grip, pick | PICK_x → ROBOT | `handling.py:74-81` | `ready_message_validity_s` 1.0 | `grip_receipt_deadline_s` 12 s |
| 2.3 Q502 nest | ROBOT → Q502 | `handling.py:74-81` | 1.0 | `q502_receipt_deadline_s` 60 s |
| 2.4 Outbound robot delivery | robot → GOOD/REJECT entry | `receiving.py:137-166` (`robot_book`, line 56) | `ready_validity_s` 1.0 | `robot_receiving_deadline_s` 60 s |
| 2.5 Grip, unload | Q502 → ROBOT | `unloading.py:113-117` | 1.0 | 12 s |

How each book is used:

- **Transfers 2.1–2.3 and 2.5** are reserved and departed in the same step, so their ready TTL never runs out in practice.
- **Transfer 2.4** is the only one with a separate reserve message (`reserve_original_body`) and commit message (`commit_robot_delivery`). Its ready TTL is therefore live.
- **Reconciliation** of FAULT_HELD has a consumer for only two of the books:
  - the outbound delivery (2.4);
  - the Q502 nest during a declared drop (2.3, with `divert_to='DROP_TRAY'`, `handling.py:104-137`).

## 3. State machine

```mermaid
stateDiagram-v2
  [*] --> RESERVED: reserve (receiver ready, slot empty, ready TTL live)
  RESERVED --> IN_TRANSIT: depart (before ready_until)
  RESERVED --> EXPIRED_UNUSED: advance_timeouts (now at or past ready_until)
  RESERVED --> CANCELLED_UNUSED: cancel_unstarted (Python only)
  IN_TRANSIT --> CLAIMED_RECEIVED: receiver_claim (stable receipt)
  IN_TRANSIT --> FAULT_HELD: advance_timeouts (now past expected_arrival)
  FAULT_HELD --> CLAIMED_RECEIVED: receiver_claim (late stable receipt)
  FAULT_HELD --> RECONCILED_RECEIVED: reconcile_held (witness zone is the receiver)
  FAULT_HELD --> RECONCILED_DIVERTED: reconcile_held (witness zone elsewhere)
  EXPIRED_UNUSED --> [*]
  CANCELLED_UNUSED --> [*]
  CLAIMED_RECEIVED --> [*]
  RECONCILED_RECEIVED --> [*]
  RECONCILED_DIVERTED --> [*]
```

There is no other edge. In particular:

- FAULT_HELD is never left by a timeout, a cancellation or an epoch change.
- No transition returns to IN_TRANSIT.

The PLC encodes the states as `RState`; CANCELLED_UNUSED has no code there.

| State | RState (`Outbound.st.in:14, 26-28`) |
|---|---|
| none | 0 |
| RESERVED | 1 |
| IN_TRANSIT | 2 |
| EXPIRED_UNUSED | 3 |
| FAULT_HELD | 4 |
| CLAIMED_RECEIVED | 5 |
| RECONCILED_RECEIVED | 6 |
| RECONCILED_DIVERTED | 7 |

## 4. Transitions

Each entry lists the transition's guard, who decides, and its effect. Code references
are to `transfers.py` unless stated.

**reserve (none → RESERVED)**
- **Guard:**
  - `now < ready_until`;
  - `expected_arrival > now`;
  - the receiver reports ready, and the slot is reported empty;
  - the slot and the item are both free;
  - for the outbound, these checks in order:
    1. route and message fresh;
    2. mass > 0;
    3. entry available and clear;
    4. body not already in outbound;
    5. not `dock_full` (Python only);
    6. entry transport idle.

  The guard is at lines 106-140; outbound at `receiving.py:137-166`, PLC `Outbound.st.in:65-87`.
- **Who decides:** the receiver's controller, on its own sensor image.
- **Effect:**
  - stores `ready_until` and `expected_arrival`;
  - a reused id with the same payload replays the snapshot; a different payload raises;
  - a refusal is a sequenced reply with a reason (§5).

**depart (RESERVED → IN_TRANSIT)**
- **Guard:** `now < ready_until` (lines 142-151; PLC 95-97).
- **Who decides:** the sender controller, at commit.
- **Effect:**
  - `departed_tick` is set;
  - `controller_departure_claim` is logged;
  - idempotent.

**advance_timeouts (RESERVED → EXPIRED_UNUSED)**
- **Guard:** `now >= ready_until` (lines 160-162; PLC 154).
- **Who decides:** the clock, on the book only.
- **Effect:**
  - the slot and item are freed;
  - `unused_reservation_expired` is logged.

**cancel_unstarted (RESERVED → CANCELLED_UNUSED)**
- **Guard:** not departed (lines 168-178).
- **Who decides:** the cell controller.
- **Effect:**
  - the slot and item are freed;
  - started movement raises "requires explicit reconciliation";
  - this transition is not in the PLC.

**advance_timeouts (IN_TRANSIT → FAULT_HELD)**
- **Guard:** `now > expected_arrival` (lines 163-165; PLC 155).
- **Who decides:** the clock raises the fault; it decides nothing about material.
- **Effect:**
  - fault `arrival_timeout`;
  - the slot and item are **kept**;
  - the outbound entry belt stays held (`receiving.py:168-196`; PLC 180-186);
  - the outbound raises a reconciliation request (`receiving.py:78-84`; PLC 187-192).

**receiver_claim (IN_TRANSIT or FAULT_HELD → CLAIMED_RECEIVED)**
- **Guard:**
  - receiver identity matches;
  - outbound: tag equals the item, fully inside, entry load ≥ 0.8 × gross, robot clear, gripper released, stopped, all held 0.3 s (`receiving.py:168-196`; PLC 158-174);
  - Q502 nest: tag, stopped, load ≥ 0.8 (`handling.py:93`);
  - grip: source clear for 0.2 s (`handling.py:83`; `unloading.py:127-131`);
  - zone: fully inside the receiver image (`dry_chain.py:166-188`).
- **Who decides:** the receiver controller, on sensor stability.
- **Effect:**
  - the reservation is freed;
  - `reported_occupancy` is set;
  - the outbound location is set.

**reconcile_held (FAULT_HELD → RECONCILED_RECEIVED)**
- **Guard:** a trusted, current, supported, fully-inside witness locates the item **on the receiver zone** (lines 196-229).
- **Who decides:** Python, on the witness. The PLC may only request.
- **Effect:**
  - the reservation is freed and occupancy set;
  - outbound: location = entry, `reported_received_tick` (`receiving.py:86-105`);
  - PLC: `RState := 6`, `SetLocation` (`Outbound.st.in:123-125`).

**reconcile_held (FAULT_HELD → RECONCILED_DIVERTED)**
- **Guard:** the same witness locates the item **in another zone**.
- **Who decides:** Python, on the witness.
- **Effect:**
  - the reservation is freed;
  - destination `divert_to`, `reject_cause='transfer_fault'`;
  - outbound: destination is the default `'SCRAP'` label (§7 item 3);
  - drop path: destination is `DROP_TRAY`;
  - PLC: `RState := 7` (`Outbound.st.in:126-127`).

**reconcile_held, witness refused (FAULT_HELD → FAULT_HELD)**
- **Guard:** the witness is missing, stale, untrusted, unsupported, not fully inside, or names the wrong item.
- **Who decides:** Python.
- **Effect:**
  - ValueError and `reconciliation_witness_not_accepted`;
  - the hold and the request remain (S0-6P "Refused" variant, S0-6P report §Result).

**Message envelope (any → no change)**
- **Guard:** the envelope is stale or invalid, the sequence carries a different payload, or the sequence has a gap.
- **Who decides:** `SequencedCommands` (lines 408-441).
- **Effect:**
  - the reply is `invalid_or_stale_envelope`, `sequence_payload_conflict` or `out_of_order`;
  - a handler exception gives `execution_uncertain`;
  - replies are cached and returned again on retry.

**PLC application (PLC FAULT_HELD → 6 or 7)**
- **Guard:**
  - `ORecSeq = RecAck + 1`, otherwise reason 11;
  - item in range, outcome 1 or 2, `RState = 4`, pending, and not yet received;
  - otherwise reason 12 with `RecAck` advanced (`Outbound.st.in:105-130`).
- **Who decides:** the PLC applies only the decided outcome. It is called when `VORecSeq <> 0` and `<> O.RecAck` (`DryLineProgram.st.in:94-95`; `dry_plc.py:223-228`).
- **Effect:** `ORecAck` and `ORecReason` are written back (`dry_plc.py:311-314`).

## 5. Timing values

The dry cell and cell control run on a 600 ticks/s base (`dry_chain.py:14`;
`robot_packaging_commissioning_v3.json` `clock_ticks_per_second`). The PLC constants are
the configs × 600 (`plc/dry_line/plan_constants.json`). The wet PLC and DoseGrant scan
at 0.1 s per tick.

**Freshness (TTL)**

| Value | Meaning | Source |
|---|---|---|
| 1.0 s | Outbound ready validity: a reservation expires unused; the robot message payload must also be younger than this | `outbound_receiving_v4.json:41`; PLC `out_ready_validity_ticks` 600 |
| 1.0 s | Robot reservations, `ready_message_validity_s` | `robot_transfer_v2.json:73`; `robot_unloading_v3.json:24` |
| 1 s | Zone-transfer ready | `dry_chain.py:233-238` |

**Arrival deadlines**

| Value | Meaning | Source |
|---|---|---|
| 60 s | Outbound robot delivery: IN_TRANSIT → FAULT_HELD, measured from the reservation (`deadline_basis`) | `outbound_receiving_v4.json:42, 48`; PLC 36,000 ticks |
| 12 s | Grip receipt | `robot_transfer_v2.json:74`; `robot_unloading_v3.json:25` |
| 60 s | Q502 nest receipt | `robot_transfer_v2.json:75` |
| (d/v + v/a + 1.5 s) | Zone transfer; v = 0.04 m/s, a = 0.1 m/s² on the outbound | `dry_chain.py:233-238`; `outbound_receiving_v4.json` |

**Stability (receipt evidence)**

| Value | Meaning | Source |
|---|---|---|
| 0.3 s, ≥ 0.8 × gross, < 0.01 m/s | Outbound entry receipt | `outbound_receiving_v4.json:39-40, 43`; PLC 180 ticks |
| 0.2 s | Source clear, so the grip receipt can be claimed | `robot_transfer_v2.json:66`; `robot_unloading_v3.json:18` |
| 0.5 s | Q502 support | `robot_transfer_v2.json:70`; PLC 300 ticks |
| 0.5 s | Receiver support before opening (unload) | `robot_unloading_v3.json:19` |
| 0.5 s | Physical receipt stability (observers) | `robot_transfer_v2.json:79`; `handling_observer.py:15`; `receiving_observer.py:21` |
| 1.2 s | Close hold | `robot_transfer_v2.json:64`; `robot_unloading_v3.json:17` |
| 1.0 s, ≥ 0.8 support | Drop-tray receipt | `drop_recovery_v2.json` |
| 60 s rest | Boundary collection: rest on the last zone before collection is requested | `outbound_receiving_v4.json:55-61`; `receiving.py:112-131` |

**Detection**

| Value | Meaning | Source |
|---|---|---|
| < 0.25 × mass for 0.1 s | Drop detection: grip and Q502 load | `drop_recovery_v2.json`; `handling.py:104-137` |
| 90 s | A dropped body not located is a cell fault | `drop_recovery_v2.json`; `handling.py:104-137` |

**Cell phase timeouts (cell → FAULT_HELD)**

| Value | Meaning | Source |
|---|---|---|
| motion duration + 5 s | Per motion phase (Python) | `robot_transfer_v2.json:59`; `robot_unloading_v3.json:28`; `handling.py:95-97`; `unloading.py:148-151` |
| 4 s + 5 s | Binding (unload) | `robot_unloading_v3.json:26` |
| 8 s | `U_WAIT_RECEIPT` in the unload cell | `robot_unloading_v3.json:27`; PLC `ut_U_WAIT_RECEIPT` 4,800 ticks |
| 7–13 s | PLC per-state values, e.g. `lt_HOME` 7,800 ticks | `plan_constants.json:45-74`; `RobotCellControl.st.in:20-63, 300` |

**Back-pressure**

| Value | Meaning | Source |
|---|---|---|
| retry 2.0 s, max hold 1,200 s | `dock_full`: the cell holds in U_BIND and retries; past the maximum it faults `dock_full_hold_timeout` | `robot_unloading_v3.json:33-34`; `unloading.py:95-106, 119-120` |

**Q502 proof**

| Value | Meaning | Source |
|---|---|---|
| seek 8 s, proof 12 s, phase 18 s | Proof timeouts; an INDETERMINATE result leads to FAULT_HELD | `q502_retention_v9.json:72-74`; `q502.py:194-197`; PLC 4,800 / 7,200 / 10,800 ticks |
| 1.0 s, 0.3 s, 0.5 s | Proof hold, clamp stability, scrap settle | `q502_retention_v9.json:9, 17, 123` |

**Station holds (dry)**

| Value | Meaning | Source |
|---|---|---|
| FILL 600, CAP 600, WEIGH 300 ticks | Python holds | `dry_chain.py:71` |
| FILL settle 360, WEIGH settle 300 ticks | PLC | `plan_constants.json:21-22` |

**Wet stall cuts (close a valve, decide nothing)**

| Value | Meaning | Source |
|---|---|---|
| 60 s | Transfer from mix to reactor: closes when the measured fall is < 0.05 kg | `recipe_plc.py:19, 117-119` |
| 60 s | Discharge from buffer to receiver: closes when the measured fall is < 0.02 kg | `recipe_plc.py:23, 108-112` |
| 5 s | Fill-head stall: the head is closed and the package rejected | `fill_sequencer.py:20, 51` |
| 0.5 s, 3 s | Fill settle, index | `fill_sequencer.py:18-19` |
| 0.5 s | DoseGrant tail quiet before the dose is reported | `dose_grant.py` |

Points to note:

- **There is no 3 s receipt timeout.** The receipt-related values are:
  - outbound stability 0.3 s;
  - the outbound deadline 60 s;
  - the unload cell's own `U_WAIT_RECEIPT` 8 s.

  The cell faults after 8 s, long before its outbound reservation turns FAULT_HELD at 60 s. This is deliberate: the deadline is measured from the reservation and has to cover the whole carry (`outbound_receiving_v4.json:48`; `robot_unloading_v3.json:29` `timeout_policy`).
- **The wet side has no reservation book.** Its finite-capacity reservation is DoseGrant receiver headroom: grant when receiver ≥ 0.74775 + 1.0 × (open doses + 1) + 0.25 kg (`dose_grant.py:9`). Wet stall timeouts close valves and log, and decide no inventory; inventory is the FMU's measured state.

## 6. Control-path parity

Which path implements each mechanism today. For grep, `plc/` has no match for
`dock_full`, `boundary_collection`, `drop_recovery` or `DROP_TRAY`.
`native_robot_cycle.py:88` refuses drop recovery and `:97` refuses the boundary sink unless
`--cell-control python`.

**Zone-transfer reservations**
- **Python:** yes (`dry_chain.py:166-188, 233-238`).
- **Dry PLC (S0-6P program set):** reduced to "an item with an active transfer" (`Transport.st.in:1-5`).

**Zone-transfer arrival timeout → FAULT_HELD**
- **Python:** yes, but no consequence and no reconciliation requester (`dry_chain.py:244-247`).
- **Dry PLC:** no.

**Grip and Q502 nest reservations with 12 s / 60 s deadlines**
- **Python:** yes (`handling.py:74-93`; `unloading.py:113-131`).
- **Dry PLC:** only `QActive`, the Q502 nest gate for a new pickup (`RobotCellControl.st.in:13-14, 79, 202, 232`). No deadlines.

**Outbound robot reservation: reserve, commit, TTL, deadline, stable receipt**
- **Python:** yes (`receiving.py:137-196`).
- **Dry PLC:** yes (`Outbound.st.in:55-103, 153-174`).

**Stale or out-of-sequence message refusal**
- **Python:** yes (`transfers.py:408-441`).
- **Dry PLC:** yes, reasons 11 and 2 (`Outbound.st.in:65-67`).

**Entry belt held while a reservation is live or the robot is not clear**
- **Python:** yes (`receiving.py:168-196`).
- **Dry PLC:** yes (`Outbound.st.in:180-186`).

**FAULT_HELD reconciliation request**
- **Python:** yes (`receiving.py:78-84`).
- **Dry PLC:** yes, `RecReq` (`Outbound.st.in:187-192`).

**FAULT_HELD reconciliation decision**
- **Python:** decides (`transfers.py:196-229`).
- **Dry PLC:** none, by design (S0-6P).

**FAULT_HELD reconciliation applied**
- **Python:** yes (`receiving.py:86-105`).
- **Dry PLC:** yes, `Reconcile`, `ORecAck`/`ORecReason` (`Outbound.st.in:105-130`).

**`dock_full` refusal and U_BIND back-pressure hold (S0-1)**
- **Python:** yes (`receiving.py:107-110, 137-166`; `unloading.py:95-106`).
- **Dry PLC:** **no**.

**Boundary collection and shipped record (S0-1)**
- **Python:** yes (`receiving.py:112-131`).
- **Dry PLC:** **no**.

**Drop detection and DROP_TRAY reconciliation (S0-2)**
- **Python:** yes (`handling.py:104-137`).
- **Dry PLC:** **no**.

**Cell phase timeouts → cell FAULT_HELD**
- **Python:** yes.
- **Dry PLC:** yes, per-state ticks (`RobotCellControl.st.in:20-63, 300`).

**Q502 seek, proof and phase timeouts; scrap capacity**
- **Python:** yes (`q502.py`).
- **Dry PLC:** yes, the ProofControl port.

**CANCELLED_UNUSED**
- **Python:** yes (`transfers.py:168-178`).
- **Dry PLC:** no state code.

This agrees with PLAN:2718-2730 and the freeze record §5. Porting the three Python-only
mechanisms is S1/S2 work. Until then, a dry-PLC campaign runs without paused
collection or forced drops, or declares Python cell control.

## 7. Code–document disagreements (none fixed here)

1. **HANDOFFS_V1 §3–4 is stale** (`MATERIAL_CHAIN_HANDOFFS_V1_EN.md:37-72`).
   - A RESERVED timeout is EXPIRED_UNUSED in code, not FAULT_HELD.
   - RECEIVER_READY, PHYSICALLY_RECEIVED, COMMITTED and RELEASED do not exist.
   - FAULT_HELD → IN_TRANSIT is not implemented.
   - Quarantine is RECONCILED_DIVERTED.
   - The 3 s receipt timeout is absent.

   This document replaces those sections.
2. **The S0-6P report says "Ticks are PLC ticks at 0.01 s"** (`S0_6_PLC_RECONCILIATION_20261203_EN.md:174`). The PLC constants are at 1/600 s: 60 s = 36,000 ticks (`plan_constants.json:26`). The reported departure (164,010) to FAULT_HELD (199,980) interval, 35,970 ticks, is ≈ 60 s only at 600 ticks/s. At 0.01 s it would be 360 s.
3. **The outbound diverted destination is a label only.** `OutboundControl.reconcile_held` uses the default `divert_to='SCRAP'` (`receiving.py:86-105`). PLAN item 6 says "move it to the scrap tray" (PLAN:2541-2542). No finite body scrap receiver exists: the Q502 scrap tray holds 3 lids. Only the drop path diverts to a real receiver (`DROP_TRAY`).
4. **WEIGH precheck routes nothing.**
   - `precheck_ok` (`weighing.py:35`) and PLC `ClaimOk` (`Stations.st.in:255`) are computed but not consumed.
   - The freeze record §4 row 3, S0-3 and `material_chain_v2` PRE_ROBOT_REJECT describe WEIGH as a reject check.
   - There is no pre-robot reject path.
5. **Stale `drop_recovery_v1.json` references.** `handling.py:107` and the `--drop-recovery` help text (`native_robot_cycle.py:75`) cite v1, but v2 is the accepted config. The S0-2 design section's tray (0.62 m floor, 0.10 m walls) is superseded by its Amendment 2 (0.50 m / 0.22 m).
6. **The robot-cell PLC has no reservation deadlines.** The unload cell faults at 8 s in U_WAIT_RECEIPT while the outbound reservation holds 60 s; this is deliberate (§5). Separately, the robot-cell PLC keeps only `QActive`. It has no grip or Q502 arrival deadline, so its Q502 and grip transfers never reach FAULT_HELD as reservations.
7. **Zone-transfer FAULT_HELD is inert.** In Python it changes no command: both belts keep driving (`dry_chain.py:244-247`). There is no reconciliation requester. The PLC Transport omits the state. PLAN item 6 reads as applying to every reservation; it is implemented for the outbound delivery and the drop path only.
8. **Wet design versus native plant** (station table §4).
   - Not native: the CIP601 tank, the shared WASTE602 with discharge, and the raw refill ports (`material_chain_v2.json`; `wet_production_realization_v1.json`).
   - The MATERIAL_CHAIN_V2 §2 single-position dock is superseded by S0-1.
9. **Container ingress is pre-placed staging** (`dry_chain.py:53-80`); G2 is open.
10. **The PLAN S0-6 "Still open" entry (24 November)** deferred the PLC wiring to S2. It is annotated as superseded by S0-6P, which is consistent, but the two entries must be read together (PLAN:2613-2650, 2702-2711).
11. **A late receiver claim also leaves FAULT_HELD** (`transfers.py:180-194`), and the book logs it as `receiver_claim_not_physical_proof`. PLAN item 6 says a hold ends only on a physical witness. In the outbound, the claim is gated by the stable supported-receipt test (tag, fully inside, load, released, stopped, 0.3 s), so it is sensor evidence. It is not a trusted-observer witness. The freeze review should accept this explicitly or restrict claims from FAULT_HELD.

## 8. Deferred to S2/G5

- **Native lost receipt.** A real delivery whose receipt is never seen must end in RECONCILED_RECEIVED, RECONCILED_DIVERTED or a censored FAULT_HELD. S0-6P showed these outcomes only with synthetic, declared witnesses ("Not claimed", S0-6P report:192-200).
- **Native jam and drop under the PLC.** The jam and drop cases on the native plant with the dry PLC in the loop. The drop path today is Python only.
- **Native witnesses inside the dry PLC closed loop.** Producing `native.*` witnesses while the PLC runs the cell.
- **Zone-transfer and robot-cell PLC holds.** These need a consequence and a requester (§7 items 6 and 7) before S2 can exercise jams on conveyors and in the cell.
- **PLC ports of `dock_full`, boundary collection and drop recovery** (§6), declared as S1/S2 work.
