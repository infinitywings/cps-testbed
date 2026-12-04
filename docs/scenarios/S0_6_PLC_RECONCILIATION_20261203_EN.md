# Plan S0-6P: the dry PLC requests reconciliation of a held robot delivery; Python decides it

Declared 3 December 2026, before any S0-6P code is written. Part of the current goal (design
freeze, [ROADMAP](../../ROADMAP.md)); GitHub issue
[#8](https://github.com/infinitywings/plantarena/issues/8). The decision side was
implemented and unit-tested on 24 November
([PLAN_NEXT_STEPS, S0-6 code result](../PLAN_NEXT_STEPS_20261109_EN.md)):
`ReceiverReservations.reconcile_held` in `sim/materialflow/transfers.py` resolves a
FAULT_HELD transfer only on a current, trusted, supported location witness. Its first native
use is the S0-2N drop recovery (Q502 held transfer → `DROP_TRAY`, Python cell control).

## What is missing

The dry-line PLC (`plc/dry_line/*.st.in` → `DryLineControl.st`; STruC++ + OpenPLC v4,
checked transaction by transaction against the Python twin `sim/materialflow/dry_plc.py`)
ports `OutboundControl` line by line. A robot delivery that departs and is not received
before its deadline becomes FAULT_HELD (`Outbound.st.in`, RState 4). Today:

1. the PLC holds that route's entry belt for ever. Only a late stable receipt can clear the
   hold; nothing else releases it;
2. neither the PLC nor `OutboundControl` exposes a request for reconciliation, and no input
   carries a decision back;
3. `OutboundControl` cannot apply `reconcile_held`. A RECONCILED_RECEIVED outcome would leave
   the body outside the outbound transport, and a RECONCILED_DIVERTED one would leave the
   pending delivery open;
4. the twin encoder (`dry_plc.RES_STATES`) has no reconciled states.

## Design

The PLC **requests**; Python **decides** with `reconcile_held` on a native witness; the PLC
**applies** the decided outcome. A timeout never decides, and the PLC never decides.

### Python (`sim/materialflow/receiving.py`, `OutboundControl`)

- `reconciliation_requests()` returns, per route, the item of the pending delivery that is
  FAULT_HELD and has no reported receipt (0 or absent otherwise). At most one live
  reservation exists per route, because `reserve` already refuses a route with a RESERVED,
  IN_TRANSIT or FAULT_HELD reservation.
- `reconcile_held(item_id, witness, tick)` calls `robot_book.reconcile_held` for that
  delivery with the outbound observers (`native.pose_contact`, `native.outbound_contact`).
  The refusal `ValueError` propagates and nothing changes: the hold stays and the request
  remains.
  - **RECONCILED_RECEIVED** (the witness zone is the route's entry): the body enters the
    outbound transport as on a stable receipt. It sets `transport.locations[item] = entry`
    and `reported_received_tick = tick`, and logs a `held_delivery_reconciled_received`
    event.
  - **RECONCILED_DIVERTED** (any other zone): the delivery is closed with
    `reconciled_diverted_tick = tick` and the body gets no outbound location. The custody
    ledger must still witness the physical move.
- The entry hold in `step` already tests only RESERVED, IN_TRANSIT and FAULT_HELD, so both
  outcomes lift it. A late stable receipt while FAULT_HELD still claims as before.
- `summary()` adds nothing new. The reconciliation record is inside `robot_receiving`,
  which is the existing checkpoint.

### PLC (`plc/dry_line/Outbound.st.in`, registers `sim/materialflow/dry_io.py`)

- **New input words, appended after `PickClear`:**
  - `ORecSeq`: a sequence number. 0 means no decision; a new decision has the last applied
    value + 1.
  - `ORecItem`: the item ID.
  - `ORecOutcome`: 1 for received, 2 for diverted.
- **New output words, appended after `Overflow`:**
  - `ORecReq[1..2]`: per route, the requested item (0 for none). It is set while RState is
    4 and the pending delivery has no receipt.
  - `ORecAck`: the last applied sequence number.
  - `ORecReason`: 0 for accepted. Otherwise a `cell_plc.REASONS` code: a sequence error
    returns `out_of_order` (code 11, as in `Message`); an item not in RState 4 or an outcome not 1 or 2 returns
    `execution_uncertain`.
- **New method `Outbound.Reconcile(Seq, Item, Outcome)`,** called once per block-C scan
  before `Step` when `Seq <> 0` and `Seq <> ORecAck`.
  - Outcome 1: RState 6, `T.SetLocation(Item, Entry[route])`, the pending receipt tick set to
    `Now`, and `Reported[route] := Item`.
  - Outcome 2: RState 7.
  - Both outcomes free the slot and lift the hold, because every scan test is on states 1,
    2 and 4.
- **New states in the twin's `RES_STATES`:** `RECONCILED_RECEIVED: 6` and
  `RECONCILED_DIVERTED: 7`. `encode` and `block_c` carry the new fields.
- **Old offsets are unchanged.** The new fields are appended to the word areas, so every
  existing word keeps its offset and the LINT areas keep their content. The Modbus base of
  the LINT holding registers moves with the larger word count; `modbus_io.c` takes its sizes
  from the regenerated spec.
- **The Python decision hook in the closed loop (`dry_plc_loop`):** an optional
  `reconciler(tick, requests) -> decision or None` supplied by the driver. Without one, the
  decision inputs stay zero, so old configurations run as before apart from the appended
  registers.

## Acceptance (S0-6P)

1. **Python unit tests** (`tests/test_materialflow_receiving.py`), with witnesses built from
   the native `gc_v3` arrival witnesses already used by the transfer tests. They must show:
   - the request appears only in FAULT_HELD without a receipt, and per route;
   - received: the body is on the entry in the transport, the hold is lifted, the slot is
     free, a new reservation on the route is admitted, and the body is then transported
     on;
   - diverted: no outbound location, the pending delivery is closed, the hold is lifted,
     and the route can be reserved again;
   - refused (no witness, stale, untrusted observer, another body, unsupported,
     unlocated): nothing changes and the request remains;
   - a late stable receipt still claims;
   - a checkpoint and restore round trip keeps the record.
2. **Register spec tests:**
   - every existing field keeps its word or LINT offset;
   - pack and unpack round-trip the new fields;
   - `encode` maps states 6 and 7.
3. **Regenerated and compiled PLC.** `gen_dry_plc.py`, the pinned STruC++ compile and the
   OpenPLC v4 build succeed, with a new build receipt.
4. **Identity on the admitted R4-P1 trace.** `check_dry_plc_replay.py` on `trace_v1` gives
   0 mismatches. A projection digest over the pre-S0-6P register fields must equal the
   admitted row hash `7795f3dd…`. The gap and repeat latch checks must reproduce their
   recorded outcome.
5. **Plant builds.** `check_plant_c2_replay.py` and the C3 restart re-drive must reproduce
   their recorded verdicts on the regenerated plant programs.
6. **End to end.** One open-loop trace drives the PLC and the twin together: a robot
   delivery departs and is never received, so it becomes FAULT_HELD. Then each of three
   variants is applied:
   - (a) a received decision;
   - (b) a diverted decision;
   - (c) no decision (a refused witness).

   Every transaction must match between the PLC and the twin (0 mismatches), including
   `ORecReq`, `ORState` 4 → 6 or 7, `OLoc`, the entry belt hold and its release, and
   `ORecAck` / `ORecReason`. The full tick timestamps of the request, the decision and the
   release are reported.

## Freeze (3 December 2026, before any acceptance run)

Code frozen at commit `130ef13` on branch `codex/s06p-plc-reconcile`. Acceptance runs
`docs/evidence/s06p-20261203/launch_s06p_v1.ps1` on the frozen commit.

The development runs before the freeze stay under `outputs/s06p_20261203/`. They are not
acceptance evidence:

- **R4-P1 identity:** 0 mismatches over 25,490 transactions. The legacy projection
  reproduces `7795f3dd…`. Gap and repeat reproduce `dcbbc4c7…` and `8ce16b66…`.
- **End to end:** all three variants ran with 0 mismatches over 17,717 transactions.
- **C2-P1:** reproduced chain `91acad…`. There were no dry or wet mismatches, and the
  appended words stayed zero.
- **C3-P1:** the six-restart re-drive reproduced chain `61221753…` over 54,284
  transactions.

Details fixed by the freeze:

- **Legacy traces.** Traces recorded before S0-6P carry 519 input words. The replay
  checkers handle them in three steps:
  - they convert the written registers with `dry_io.from_legacy_written`, so the
    appended decision words are zero;
  - they compare only the legacy part of the output words (`dry_io.legacy_qw`);
  - they require every appended output word to stay zero.

  The C3 chain covers only the legacy part, so it stays comparable with the recorded
  chain.
- **Shared templates.** Three live plant programs share the templates, and each was
  regenerated: `plc/plant` (C1), `plc/plant_c2` (C2, also used by C3) and `plc/plant_gc`
  (Gate C). Each diff contains only the S0-6P lines, the program hashes and the hashes of
  the two changed templates. The Gate C program compiles and builds; no Gate C run is
  part of this acceptance. `plc/plant_c3` is a superseded record and is left unchanged.
- **Acceptance item 2.** `tests/test_s06p_registers.py` covers the register spec tests.

## Result (3 December 2026): S0-6P PASS

Acceptance ran on the frozen commit `1ed16e5`, from 18:48 to 20:06. The launcher log, the
build receipts and every summary are in
[`docs/evidence/s06p-20261203/`](../evidence/s06p-20261203/).

| Item | Verdict |
|---|---|
| 1, 2. Unit tests | **PASS.** 61 tests OK: receiving (with the 7 reconciliation tests), transfers, and the 11 register spec tests. |
| 3. Regenerate, compile, build | **PASS.** The regenerated dry and C2 programs are byte-equal to the frozen ones. The pinned STruC++ compile and the OpenPLC v4 build succeed for both. |
| 4. R4-P1 identity | **PASS.** Replay: 0 of 25,490 transactions mismatched. The legacy projection gives `7795f3dd…`, equal to the admitted row hash, and the appended registers stay zero. Gap and repeat each give 0 mismatches with the latch held; their projections `dcbbc4c7…` and `8ce16b66…` equal the recorded runs. |
| 5. Plant builds | **PASS.** C2-P1 replay: chain `91acad…`, 4 + 4 doses. C2-P1d (1.5 kg): `2b779e…`, both lanes wait 300 ticks. C2-P1d2 (2.5 kg): `b123a5…`, only B waits, released at 24,365. C3-P1, six restarts: chain `61221753…` over 54,284 transactions. Every run has 0 dry and 0 wet mismatches and appended words all zero, and every chain equals the recorded one. |
| 6. End to end | **PASS.** All three variants: 0 mismatches over 17,717 transactions. See the timeline below. |

**End-to-end timeline.** The intervention hides delivery A000 (REJECT route) from its
entry. Ticks are dry-PLC ticks at 1/600 s. *(Erratum, 3 December, G0 review R2: first published as "0.01 s"; departure to FAULT_HELD is 35,970 ticks, about 60 s, the declared deadline. No verdict changes.)*

- Departure is seen at 164,010.
- FAULT_HELD and the request (`ORecReq` = A000) both appear at 199,980.
- The decision is written at 200,610. The request is last shown at 200,580.

| Variant | Final state | Ack / reason | Outcome |
|---|---|---|---|
| Received | 6 | 1 / 0 | `OLoc` = REJECT_00. The entry belt moves again at 202,770. |
| Diverted | 7 | 1 / 0 | No outbound location. The route's hold is lifted. |
| Refused (stale witness) | 4 | 0 / 0 | Python refused the witness ("requires a trusted, current, supported location witness"), so nothing was written. The request persists to the end of the run (212,610). |

What this shows: the dry PLC requests reconciliation of a held robot delivery, Python
decides it, and the PLC applies only the decided outcome. A refusal leaves the hold and
the request in place. The pre-S0-6P register image and the plant C2/C3 verdicts are
unchanged. The witnesses here are synthetic and declared as such. Native witnesses and
the S2 cases are not claimed.

## Not claimed

- **Native S2 cases.** The lost-receipt and jam/drop cases on the native plant are S2
  scenarios; they must end in one of these three outcomes when they run.
- **Native witnesses in the dry closed loop.** Producing native witnesses from inside the
  dry PLC closed loop belongs to S2.
- **Other PLC programs.** No other PLC program changes, apart from the regenerated shared
  `Outbound` part.
- **No whole-testbed gate.**
