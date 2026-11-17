# Gate R4: every dry-line controller on the IEC PLC — 16–17 November 2026

**Verdict: R4 passes (gates R4-P1 and R4-P2).** In the F2-R weak-closure cycle, one
IEC 61131-3 program on the pinned, unmodified OpenPLC runtime commands the whole
dry line:
- both cappers, both fillers (with the feed interlock), both weighers;
- the 32-zone inbound transport with its robot-pick endpoint;
- the outbound transport with its robot receiving book;
- the robot cell and the Q502 fixture (R2).

The UR10's goals come from the robot job server (R3). In the closed-loop run
`r4c_v2`, all five readers pass:
- cycle reader 29/29;
- recording reader;
- ROS2 reader 7/7;
- the new dry-line PLC reader 12/12;
- the job reader 7/7.

On the way, one admission preflight and the first gate run `r4c_v1` failed. Both
are preserved and explained below.

Scope: sub-phase R4 of [the plan](../PLAN_NEXT_STEPS_20261109_EN.md). The wet line
is controlled separately (plan P), and the two are not yet on one clock (phase C).
G0–G7 remain incomplete.

## Design (declared before the runs)

- **One runtime, three transaction blocks.** OpenPLC allows one runtime per distro,
  so everything is one program, `DryLineControl`. Each block has its own request,
  acknowledgement and tick check, and is served where the driver stepped the
  Python controllers:
  - **C** (0.05 s): outbound control, then the R2 cell, then the cell's messages to
    the program's own endpoints;
  - **K** (0.05 s): the cappers;
  - **S** (0.1 s): weighers, fillers and inbound transport.

  A missing or repeated block tick latches the whole program safe.
- **Code.**
  - [`gen_dry_plc.py`](../../setup/gen_dry_plc.py) keeps the R2 function blocks
    verbatim and lifts the R2 program statements unchanged into block C.
  - It adds [`Stations`](../../plc/dry_line/Stations.st.in),
    [`Transport`](../../plc/dry_line/Transport.st.in) and
    [`Outbound`](../../plc/dry_line/Outbound.st.in), ported line by line, and the
    [program](../../plc/dry_line/DryLineProgram.st.in).
  - The register map is generated for both sides by
    [`dry_io.py`](../../sim/materialflow/dry_io.py): 519 input words and 132 LINTs,
    300 output words and 162 LINTs. Item sets travel as bitmasks over the 18 bodies.
- **Glue moved into the PLC.** The driver glue that decided from controller state:
  - the capper exit-beam tag hold;
  - the capper and PICK availability;
  - the station departure permits;
  - the feed interlock;
  - the ready bodies, now built from the PICK candidate and the PLC's own weigh
    claims.
- **Twin witness.** The unchanged Python controllers are wired as the driver
  wires them ([`dry_plc.py`](../../sim/materialflow/dry_plc.py)). After every
  transaction their encoded state must equal the PLC's whole output image, and the
  rebuilt commands must equal theirs. In closed loop a difference ends the run.
- **What the plant receives.** All commands are decoded from the PLC. Belt speed
  targets arrive as their 2^-40 value; this changed no physics bit, because the
  belt surface velocity is single precision.

## Path to the gates

All outputs are in `outputs/dry_plc_r4_20261116/`. Summaries are in
[`docs/evidence/dry-plc-r4-20261116/`](../evidence/dry-plc-r4-20261116/).

| Step | Outcome |
|---|---|
| R4-0 trace (`trace_v1`, R3 configuration, `--dry-trace`) | Attempt 1 final. Replay of 61,086 controller calls through fresh controllers: 0 return and 0 glue mismatches. **Admitted.** |
| Development replays | `dev_replay_v2`: stale active-transfer slots were published after compaction; the status encoding was fixed. `dev_replay_v3`: 25,490 transactions, 0 mismatches. The latch held on gap and repeat. |
| **R4-P1** (`3552c69`) | `r4p1_replay` 25,490/25,490, 0 mismatches. `r4p1_gap` and `r4p1_repeat`: the latch held. **PASS.** |
| Closed-loop smoke v1 (40 s) | 2,000 transactions, 0 mismatches; dry PLC reader 12/12 |
| `path_preflight_r5` | `spawner exit 1` in `cm_setup`, before activation. A `failure.json` was written, so the attempt was final: **not admitted**. **Retry-policy amendment:** a pre-activation startup exception is retried like a crash. |
| `path_preflight_r6` | Admitted (all three readers) |
| `r4c_v1` | **Failed, preserved.** The witness stopped the run at 273 s. The output images were equal, but the rebuilt outbound request carried the gross mass at 2^-40, while the twin's carried the exact weigher mean. A defect in the check, not a divergence; fixed to compare that field quantized. |
| `path_preflight_r7` | Admitted (all three readers) on the corrected sources |
| **`r4c_v2`** | Attempt 1 final, 76.9 min. **All five readers pass.** |

## Gate R4-P2 results (`r4c_v2/attempt_1`)

| Reader | Result |
|---|---|
| Cycle reader | **29/29.** A000 REJECT (separation 0.64 mm, pull at most 1.01 N), then REJECT export at 360.7 s. B000 PASS, then GOOD export at 508.7 s. FK error 9.4 µm. |
| Recording reader | **PASS** |
| ROS2 reader | **7/7.** 37 goals; targets within 1.2e-7 rad |
| Dry-line PLC reader ([`audit_dry_plc_trace.py`](../../setup/audit_dry_plc_trace.py)) | **12/12.** K 10,196, C 10,196 and S 5,098 transactions, each acknowledged, with no latch and the twin clean. Every applied command was the PLC's: handling at every frame; cappers, fillers and belts in the 0.1 s trace; outbound belts. The 4 inbound and 4 outbound messages were the PLC's. Mean exchange 16.7 ms. |
| Job reader (dry revision) | **7/7.** 37 jobs exactly where the PLC words call for them, each recomputed bitwise |

**Report only:**
- **Against `r3_v2`** (the dry controllers in Python): handling commands and robot
  joint states are identical at all 10,196 scans.
- **Wall cost:** 76.9 min.

## Scope and limits

- **Still separate:** the wet line, on its own PLC program (plan P), and the
  coordination of wet and dry on one clock (phase C).
- **Twin dependency.** The Python-format records come from the certified twin;
  the commands come only from the PLC.
- **Not exercised in closed loop:** fault paths (denials, timeouts, latch). The
  latch is tested in replay only.
- **Retry policy.** It was amended during R4, before the gate. Crashes and
  startup exceptions of `isaacsim.ros2.control` remain open platform issues.
