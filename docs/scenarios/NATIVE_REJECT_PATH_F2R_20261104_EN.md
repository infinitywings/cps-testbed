# Supported reject path through Q502 (plan F2) — 3–4 November 2026

The PI asked to add the reject path (reply "Add reject path"). This completes
the F2 scope item "a reject path and supported reject receiving". Evidence is
in `outputs/materialflow_reject_20261103/`; portable copies are in
[`docs/evidence/reject-path-20261104/`](../evidence/reject-path-20261104/).
RKA notes:
- methodology `jrn_01M6HYGXK6HRCTNKND9HWN1QWB`;
- findings `jrn_01M6J43CP1G1V6E22P3REF18W2` and `jrn_01M6JA3NQF2SJXSJY5V7FW6Q19`;
- preregistration `jrn_01M6JBZX6QAXJ6AF9QRRDK3VTH`.

**Result: the preregistered gate run F2-R v1 passes both frozen audits.**
- Lane B's original body passes Q502 and is exported on the GOOD route.
- Lane A's body has a deliberately weakened lid fastener. It is rejected, its
  separated lid ends in the scrap tray, and the same body is exported on the
  REJECT route.

[English-narrated recording](../evidence/reject-path-20261104/native_reject_cycle_EN.mp4)
([transcript](../evidence/reject-path-20261104/narration_en.md)).
- 2,508 native frames at 5× playback, then a labelled freeze; 109.5 s in
  total.
- No attack. The fault is the declared `weak_closure` equipment profile.

![Actual lid carried to the scrap tray](../evidence/reject-path-20261104/actual_lid_to_scrap_frame.png)

## What existed and what was missing

**Already present:**
- Q502 REJECT verdict on lid relative separation during the actual pull.
- A physical finite scrap tray in the Q502 scene, with a scrap instrument.
- Robot REJECT-route unloading. The cell controller routes by verdict, and the
  REJECT motions were already swept by the path preflight.
- An outbound REJECT route with four external storage slots.
- The `weak_closure` fault profile: every lane-A reference fastener is 0.5 N
  at formation; nominal fasteners are 8 N.

**Missing**, as stated in the
[Q502 progress note](Q502_PHYSICAL_PROOF_PROGRESS_EN.md):
- lid removal to the scrap tray, reject unloading and recovery;
- the cycle driver refused `weak_closure` in a full cycle.

## Declared design

**Q502 reject recovery** ([`q502_retention_v8.json`](../../configs/design/q502_retention_v8.json),
[`q502.py`](../../sim/materialflow/q502.py)). After a REJECT:
1. **SCRAP_LIFT.** The fine axis returns home and the coarse axis raises with
   the hooks closed, carrying the separated lid.
2. **SCRAP_TRAVEL.** The gantry returns home, over the tray.
3. **SCRAP_LOWER.** The coarse axis lowers only to −0.575 m. The tray floor
   (0.90 m) is above the test-height lid (0.879 m), so a full lowering would
   collide; the hook feet stay about 15 mm above the floor.
4. **SCRAP_RELEASE.** The hooks open and the lid drops about 20 mm. The scrap
   instrument must count it for 0.5 s.
5. **SCRAP_RAISE, then UNCLAMP.** The fixture reaches READY_UNLOAD with the
   verdict still REJECT.

Each step is bounded by `phase_timeout_s`; a failure becomes INDETERMINATE and
holds everything. The scene ([`native_q502.py`](../../sim/materialflow/native_q502.py))
accepts the declared partial coarse target.

**Cycle driver** ([`native_robot_cycle.py`](../../sim/materialflow/native_robot_cycle.py)):
- runs `weak_closure` when the Q502 plan declares recovery;
- expects REJECT for lane-A bodies and PASS for lane B;
- completes only when GOOD exports are seated original assemblies, and REJECT
  exports are bodies on the REJECT route whose broken lid is in the tray.

`--development-unadmitted` runs skip the preflight gates, are flagged in the
manifest and result, and can never pass the cycle audit.

**Audits:**
- [`audit_cycle_q502.py`](../../setup/audit_cycle_q502.py) reconstructs REJECT
  jobs from physics:
  - a single REJECT and the declared state sequence;
  - hooks under the skirt at the PROOF start;
  - pull ≤ 2.15 N from the PROOF switch to the verdict, with separation
    above 0.5 mm;
  - the body held and supported until UNCLAMP;
  - the lid never more than 1 cm below its verdict height;
  - the lid in the tray, with tray support, at the reported scrap tick and at
    the end.
- [`audit_robot_cycle.py`](../../setup/audit_robot_cycle.py) routes bodies by
  the declared fault profile. The original lid must stay seated only until the
  Q502 receipt, and its retainer must then be broken.

## Q502 mode-switch impulse (pre-existing defect, fixed)

The first development run (`dev_v2`) exposed it.
- **Symptom.** One physics frame after SEEK→PROOF, the hooks hit the lid with
  2.93 N. That broke the 0.5 N fastener before the controlled ramp acted, so
  the REJECT verdict was right for the wrong reason.
- **Pre-existing.** The same one-frame peak is in the passed nominal cycles:
  F2 v3 B000 2.849 N and A000 2.901 N, and F2 v2 likewise. The 27 October
  cycle ran the same code and is likely affected too; it is not re-audited.
  - Their hold-window criterion (2.0 ± 0.15 N for 1 s) still passed, and their
    recorded verdicts are not rewritten.
  - But those proofs exceeded the declared test force for one frame. The 8 N
    nominal fasteners survived it.
  - Re-audited with the stricter whole-window bound below, F2 v3 fails.
- **Cause and fix.** At the drive-mode switch, the explicit gravity-compensating
  fine force and the old position drive acted together for one frame.
  - Authoring the new target alone did not help (`dev_v3`; stopped through the
    driver's stop file, censored at 240 s).
  - Delaying the explicit force by one frame removes the impulse (`dev_v4`).
- **Side effect.** The head now briefly loses contact (about 0.3 s) and
  re-engages under the force ramp. In F2-R v1 the re-contact transient was
  1.18 N, which broke the 0.5 N fastener; the nominal maximum was 2.02 N.
  - The tester never exceeds 2.15 N, so a lid failing below that is a valid
    REJECT.
  - The test does not measure the fastener's actual failure force.
- **Audit tightening.** PASS jobs must now also keep pull ≤ 2.15 N over the
  whole PROOF window, not only in the hold.

## Development runs (no credit, preserved)

| Run | Outcome |
|---|---|
| `dev_v1` | Stopped at 118 s, before Q502, on a transient Windows sharing lock of a fresh PNG. The recorder now retries inside its bounded 15 s wait. |
| `dev_v2` | Full B→GOOD, A→REJECT cycle; found the impulse. |
| `dev_v3` | Ineffective target-authoring fix; stopped, censored. |
| `dev_v4` | Fix verified. Both Q502 jobs pass the extended audit; the cycle audit fails only its development-run check, by design. |

## Gates and gate run

- **Fresh gates.** A robot-path preflight on the final sources (commit
  `e499787`) with Q502 v8, `path_preflight_v2`, ran 273.1 s with 0 N
  robot–fixture contact. Both frozen readers pass:
  - robot path, `--cycle`;
  - idle fixture, `--from-path`.

  Both gates cover the changed Q502, driver and recorder sources and the v8
  plan.
- **F2-R v1** used the `weak_closure` case, the SLM-2b plant (plan v3) and
  Q502 v8, with the real gates and the F1 v5 native-line gate.

### Audit results

| Criterion | Result |
|---|---|
| Cycle audit, frozen (`26bbb0ca…`) | **PASS**: 29/29; snapshot unchanged |
| B000 (lane B) | PASS proof, 1.851–2.022 N; whole-window maximum 2.022 N; GOOD export at 345.16 s with its original seated lid |
| A000 (lane A) | REJECT at 372.8 s: separation 0.57 mm, maximum pull 1.18 N ≤ 2.15 N; hooks under the skirt at the start; body held (no measurable shift) |
| A000 lid | Never below its verdict height (minimum 0.8792 m); in the tray at the scrap count (392.6 s) and at the end |
| A000 body | Unclamped at 399.8 s; REJECT handoffs; REJECT export at 500.58 s |
| Other | spill 8.5e-13 kg; balances 2.6e-10 kg; FK 9.6 µm |
| Recording audit, frozen (`ad5ad915…`) | **PASS**: 2,508 frames, 0.1–501.5 s |

## Scope

- One finite REJECT order plus one GOOD order on the native SLM-2b plant.
- Not claimed:
  - recovery from other faults (indeterminate proofs, drops, jams, a full
    scrap tray);
  - external PLC/ROS2, sustained capacity, or G0–G7.
- The scrap tray is not emptied; its capacity is 3 lids.
- The Q502 test bounds the force but does not measure a fastener's failure
  force.
