# Gate C3: restart and epochs, physics owners included — 17 November 2026

**Verdict: C3 passes (C3-P1, C3-W1 and C3-P2 v2).**

Every participant of the coupled cell was stopped and restarted mid-run:
- the plant PLC;
- the native OpenModelica wet plant;
- the Isaac process, with its robot job server and Zenoh router.

In each case the transactions resumed without loss or duplicates. The closed
loop then finished the same cycle as C2: two orders per lane, A000 REJECT and B000
GOOD, with all eight standard and C3 readers passing.

Evidence: [`docs/evidence/plant-c3-20261117`](../evidence/plant-c3-20261117). The
declaration, the four pre-gate revisions, one gate revision and the frozen hashes
are in [the plan](../PLAN_NEXT_STEPS_20261109_EN.md), phase C3. The previous step
is [C2](PLANT_PLC_DOSE_GATE_C2_20261117_EN.md).

## Scope

The PI chose to include the physics owners: "Include physics owners" (RKA
`jrn_01M7NFX4G1CCQ07653DSTKA8E6`). The alternative was restarting only the
control participants.

## Design (as revised before the gate runs)

| Participant | Restart | What must hold |
|---|---|---|
| Plant PLC (OpenPLC v4, the C2 build unchanged) | A fresh runtime from its initial values. The driver re-drives the whole transaction journal with the original sequences and registers. | Every re-driven output image equals the journaled one bit for bit. An in-flight transaction is driven once. |
| Wet plant (OpenModelica SLM-2b) | A checkpoint reads every published variable (6,942) and writes a one-instant MAT file. A fresh process of the same build restarts from it (`-iif/-iit/-iim=none`, plus the build's own initialisation parameters). The protocol inputs are written back. | The epochs continue. The continuation stays within declared bounds; it is not bitwise, because the integrator restarts. |
| Isaac (PhysX, cell drivers, in-process ROS2) | Deterministic re-execution. A fresh process rebuilds the scene with a fresh job server. Frames 1..F take every PLC reply and wet snapshot from the journals, and each request is checked against them. From F + 1 the run is live. | Every replayed request equals the journal. Robot commands up to F are identical. |
| Closed loop | A rollback to a coordinated checkpoint at a macro frame F, followed by a declared crash later. Every process is restarted from the checkpoint. | The work after F is redone, not duplicated. |

### Findings that shaped the design

1. **The OpenPLC retain cannot restore this program.**
   - The pinned runtime (8d69d93) restores every retained leaf through
     `runtime_external_write`. That is the 128-entry debug-write queue, which is
     not drained during the restore. Every leaf beyond the first 128 is dropped:
     "queue full (128) — external write dropped".
   - The plant program has about 9,000 leaves.
   - Three development runs lost the dry `Ack` this way (`dev_plc_restart_v2..v4`;
     log excerpts in the evidence). Retaining only internal variables did not help
     (v4).
   - The runtime stays unmodified. The PLC therefore recovers by journal
     re-execution. The retain generator and `plc/plant_c3` are kept as the record.
2. **Symbolic re-initialisation of the OpenModelica plant resets states.**
   - Tracer masses and latched commands return to their initial values.
   - `-iim=none` alone fails on parameters computed at initialisation.
   - Merging the build's own `-stopTime=0` parameters into the checkpoint makes
     `-iim=none` work.
3. **The F1-qualified owner must stay byte-identical.**
   - The F2 admission refused the first smoke because `native_io.py` had changed.
   - The restore now lives in a subclass (`RestoredNativeIOOwner`), and
     `native_io.py` is unchanged.
4. **Isaac is reproducible.** `c1_v1` and `c2_v1` have identical per-frame
   controller targets on all 61,176 frames, which makes re-execution possible.

## C3-P1: PLC restarts, open loop — PASS

This is a causal replay of `c2_v1` (54,284 transactions in the cycle's order)
with six restarts:

| Restart | At transaction | Exit | Ready (s) | Re-driven | Mismatches | In flight |
|---|---|---|---|---|---|---|
| stop | 5,000 | 0 | 1.6 | 5,000 | 0 | — |
| kill | 12,000 | −9 | 1.6 | 12,000 | 0 | — |
| inflight | 20,000 | −9 | 1.6 | 20,000 | 0 | wet 20,001, driven once |
| kill | 30,000 | −9 | 1.6 | 30,000 | 0 | — |
| inflight | 40,000 | −9 | 1.7 | 40,000 | 0 | dry 13,588, driven once |
| stop | 50,000 | 0 | 1.6 | 50,000 | 0 | — |

All 54,284 output images (25,490 dry, 28,794 wet) equal `c2_v1`'s. The re-drive
runs at one transaction per PLC scan (100 per second).

## C3-W1: wet plant checkpoint and restore, open loop — PASS

The checkpoint at a tick replays `c2_v1`'s staged transactions for 900 ticks. W1–W5
pass at all three ticks:

| Tick | Phase | Window epochs (both owners) | Worst mass (kg) | Worst T (K) | Worst energy (J) |
|---|---|---|---|---|---|
| 6,400 | production | 7, 8 | 5.0e-8 | 1.5e-6 | 8.5e-3 |
| 12,000 | transfers | 15–19 | 2.0e-9 | 6.9e-6 | 0.051 |
| 24,000 | dosing | 30–32 | 5.6e-8 | 3.2e-8 | 8.1e-3 |

The bounds are 1e-6 kg, 1e-5 K and 1 J. In every case the uninterrupted owner
equals the recording bit for bit. The only discrete difference is `receiverHigh`
in the restored process's pre-step read; it is a relation that is evaluated at the
first step.

## C3-P2: coordinated restart, closed loop

The C2-P2 arguments ran with the checkpoint at frame 14,400 (120 s after the
join) and the declared crash at frame 15,600 (130 s).

- **`c3_v1_seg1`: ended as declared.**
  - The checkpoint took 2.6 s. At the checkpoint the dry sequence was 6,000, the
    wet PLC sequence 24,896 and the owner epoch 32.
  - The run ended with exit 17 and was classified `c3_declared_crash`.
  - Its rows equal `c2_v1`'s up to the crash.
- **`c3_v1_seg2`: failed, preserved.**
  - The restore itself worked: the PLC re-drive passed and Isaac re-executed to F.
  - The first live wet step then failed, because the restored plant's OPC UA
    secure channel had timed out after 10 min idle.
  - The worker runs its event loop only while serving a request. It now waits
    inside the loop. A development probe kept a channel alive through 753 s
    idle.
- **`c3_v2_seg2` (segment 2 rerun from `c3_v1_seg1`): final, 75 min.**

### C3-P2 readers (`c3_v2_seg2/attempt_1`)

| Reader | Result |
|---|---|
| Cycle reader v2 | **29/29.** The cycle completes at 509.7 s (`c2_v1`: 509.8 s). |
| Recording reader | **11/11** |
| ROS2 reader | **7/7** |
| Dry-line PLC reader | **12/12** (25,485 transactions) |
| R3 job reader | **7/7** |
| Plant wet reader | **6/6.** Ticks 1–28,793, each once. |
| Dose reader | **7/7.** 4 doses per lane, \|wet − contents\| ≤ 6.2e-8 kg, \|wet − dry\| ≤ 2.7e-5 kg. |
| **C3 restart reader** ([`audit_c3_restart.py`](../../setup/audit_c3_restart.py)) | **5/5** (R1–R5) |

The C3 restart reader found:

- **R2 (restored at the checkpoint).** The PLC owner re-drove 30,896 transactions
  (6,000 dry, 24,896 wet) in 310 s with 0 mismatches. Its `Ack`s then equalled
  the journal's last dry sequence and the worker's checkpoint wet sequence. The
  wet owner reopened at epoch 32.
- **R3 (re-execution equals the journal).** 6,000 replayed dry transactions and
  1,200 replayed wet steps are identical to segment 1's.
- **R4 (Isaac deterministic to F).** All 2,400 robot `plc_command`s and job
  replies up to frame 14,400 are identical in the two job-server traces.
- **R5 (no loss, no duplicate).**
  - Dry sequences advance by one over the whole run.
  - The wet trace has every tick once.
  - The native epochs run consecutively from 1 to 37, all consumed. The first
    epoch after the restore is 33.

### Reported, not judged

- **Redone work.** The 200 robot commands between frames 14,400 and 15,600 were
  redone identically.
- **The plant after the restore against `c2_v1`.**
  - Receiver mass is within 1.2e-7 kg, head transfers within 5.8e-8 kg and
    temperatures within 1.1e-7 K.
  - The rows before the checkpoint are bitwise equal.
  - The dry run differs by 5 transactions (25,485 against 25,490) and the cycle
    ends 0.1 s earlier. The physics after the restore is close, not identical.

## Scope and limits

- **PLC.**
  - Recovery by journal re-execution costs time in proportion to the journal
    (100 transactions per second): 50 s to 500 s in C3-P1, 310 s in C3-P2.
  - The pinned runtime's own retain is unusable for this program.
- **Wet plant.**
  - The restore is bounded, not bitwise.
  - The checkpoint is taken at a tick boundary.
  - The pre-step boolean relations are reported.
- **Isaac.**
  - The restart is by re-execution: it costs the wall time to F (here about
    20 min).
  - It relies on run-to-run reproducibility. R3 and R4 check that every time.
  - There is no PhysX state snapshot.
- **Closed loop.**
  - The restart is a coordinated rollback of every process. Restarting a single
    participant while the others stay live is shown only for the PLC (open loop,
    C3-P1).
  - The PLC and the wet worker are child processes of Isaac and end with it.
- **The relays and the job server** restart fresh with each segment. Their state
  is rebuilt from the run (the job server is deterministic, R4).
- **Still open.** Gate C (dual-line campaign), G0–G7 and the whole-testbed gates.
