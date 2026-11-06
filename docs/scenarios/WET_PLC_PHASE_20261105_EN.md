# Wet-line control on an IEC 61131-3 PLC (plan P) — 5 November 2026

The PI chose the PLC/ROS2 phase (reply "PLC/ROS2 phase"). Until now the wet line
has been controlled by a replaceable Python soft-PLC inside the runner process:
[`recipe_plc.py`](../../sim/materialflow/recipe_plc.py) and
[`fill_sequencer.py`](../../sim/materialflow/fill_sequencer.py), plus the per-batch
filling hold in [`run_native_recipe.py`](../../setup/run_native_recipe.py). G3
requires declared controllers, transaction traces and one causal time base.
Plan P moves the whole wet-line controller into an actual IEC 61131-3 program on
the pinned official OpenPLC v4 runtime, outside the runner process. ROS2 follows
as a separate sub-phase (see "Phase outline").

Evidence is in `outputs/wet_plc_p_20261105/`. Preregistration RKA `jrn_01M6Q5QDX6GAW49JS7NZMS0WM1`;
finding `jrn_01M6Q9Y32GB0H5DHDR3W4R55AZ`. Portable copies are in
[`docs/evidence/wet-plc-p-20261105/`](../evidence/wet-plc-p-20261105/).

**Result: plan P passes.** The IEC 61131-3 program on the official OpenPLC
runtime now controls the dual wet line, from recipe and CIP through filling.
- **P1 v1 failed** on an order-sensitive record comparison in the reader.
- **P1 v2 passes on both cases**, under the declared revision.
- **P2 closed loops CL1 and CL2 pass both readers.**
- Each closed loop staged the same transactions as its Python-controlled
  counterpart and produced bitwise-identical packages.

This makes the wet-line controller an external, replaceable PLC with a
tick-locked transaction trace. It does not cover the dry chain or ROS2, and
does not complete G3 for the plant.

## Design

**Program.** [`plc/wet_line/WetLineControl.st`](../../plc/wet_line/WetLineControl.st)
is a line-by-line port of the Python controller:
- `LineRecipe` covers the recipe and CIP steps and the buffer discharge.
- `FillLane` covers the dosing heads, including the start-up purge.
- The program itself holds the per-batch downstream hold, the utility
  thermostats and the completion flag.

It is compiled by the pinned STruC++ (`fcccfbd`, official public API) and linked
against the pinned OpenPLC runtime (`8d69d93`, unmodified), as for the earlier
native-factory cell PLC. The task interval is 10 ms of wall time.

**Clock.** The simulated tick (0.1 s) is the only time base.
- One Modbus/TCP write carries the complete input image of one tick, with the
  request number committed last. The PLC acts only on a new request.
- The PLC acknowledges the request and echoes the tick from its completed scan.
  Repeated wall-time scans change nothing.
- A missing or repeated tick latches a safe state: all commands closed, fault 1.
  Nothing re-synchronises silently.

**I/O.** The adapter is [`plc/wet_line/modbus_io.c`](../../plc/wet_line/modbus_io.c);
it holds protocol work only, no control logic.
- **Inputs.** The PLC sees only the controller's public instruments, the same 20
  as the Python controller: masses, fractions, receiver, head totalisers, reactor
  and skid temperatures. They arrive as signed 64-bit fixed point with a
  resolution of 2⁻⁴⁰ (about 9 × 10⁻¹³).
- **Outputs.** Commands leave as per-mille words (0, 800, 1000).
- **Status.** The status words report, per line:
  - phase, programme step, released batches, accepted steps and rinse count;
  - the discharge state, the downstream hold and this tick's phase
    transitions;
  - the charge plans, and per head the lane state and completed
    package/purge records.

From these the runner rebuilds the controller log and the package and purge
records in the Python record format. The unchanged filling reader can therefore
judge a PLC-controlled run.

**Arithmetic.** Floating-point expressions keep the Python evaluation order.
Fixed-point decoding (n × 2⁻⁴⁰) is exact in both implementations, and no fused
multiply-add is generated (x86-64 baseline). The Python reference controller
fed the same quantized values must therefore give the identical command image
on every tick. That is the equivalence tested below.

**Scope.** Filling plants (SLT identity, purge optional), one or two lines, at
most four programme steps per line. The plant's local protections stay in the
plant. Neither PLC nor runner has any private evaluator handle.

**Code.**
- [`sim/materialflow/wet_plc.py`](../../sim/materialflow/wet_plc.py):
  register map, fixed-point path, client, runtime owner, record rebuild, and the
  Python twin with the runner's per-tick glue.
- [`setup/compile_wet_plc.mjs`](../../setup/compile_wet_plc.mjs) and
  [`setup/build_wet_plc.py`](../../setup/build_wet_plc.py): build.
- [`setup/check_wet_plc_replay.py`](../../setup/check_wet_plc_replay.py): P1.
- [`setup/run_native_plc_recipe.py`](../../setup/run_native_plc_recipe.py) and
  [`setup/audit_wet_plc_trace.py`](../../setup/audit_wet_plc_trace.py): P2.

## Development (disclosed, not a gate)

Development used only `rq1_run_v1` (single line, R1,CIP,R2, no purge) and the
single-line build `rq1_build_v1`. Outputs are in `outputs/wet_plc_dev_20261105/`.
- **Smoke replay** of the first 600 ticks: no mismatch.
- **Full replay of `rq1_run_v1`:**
  - 57,347 ticks with zero command or status mismatches;
  - the twin reproduced the 99 recorded transactions on both the raw and the
    quantized rows;
  - 34 packages and 30 transitions were rebuilt identically;
  - the safe-latch test passed;
  - median exchange 9.8 ms (p99 10.7 ms); 581 s of wall time.
- **First 60 s closed-loop smoke** failed with no exchange. The client had
  connected before the native owner started. The adapter's 2 s receive timeout
  then closed the idle connection: `EOFError` at t = 0.1 s, kept as
  `smoke_cl_rq1_failed_idle_timeout`.
  - **Fix:** the client now connects after the owner is up.
  - **Fix:** the adapter no longer has a receive timeout. In closed loop one
    simulated tick can exceed any fixed wall bound; its send timeout remains.
- **Rerun closed-loop smoke:** 600 exchanges, native exit 0, and the trace
  reader passed.
- The full development replay ran with the earlier adapter, which differed only
  in that receive timeout. No PLC program change came out of development.

Neither dual lines nor the purge were exercised in development. The gate cases
below cover both.

## Plan (preregistered before any gate run)

**Frozen identities.** Gate build `outputs/wet_plc_p_20261105/plc_build_v1`,
with `build_receipt.json` SHA-256 `5b2a7d27…`. Any later source change is a new
version.

| File | SHA-256 |
|---|---|
| `plc/wet_line/WetLineControl.st` | `feaeeb0c…` |
| `plc/wet_line/modbus_io.c` | `0b8aab52…` |
| `sim/materialflow/wet_plc.py` | `5453d512…` |
| `setup/check_wet_plc_replay.py` | `1c4b0d45…` |
| `setup/run_native_plc_recipe.py` | `8940c24e…` |
| `setup/audit_wet_plc_trace.py` | `43e08620…` |
| `setup/compile_wet_plc.mjs` / `setup/build_wet_plc.py` | `2510ea3a…` / `b5a88abe…` |
| launch script `launch_p_v1.sh` (copy in `docs/evidence/wet-plc-p-20261105/`) | `4700b9b5…` |

**P1, open-loop differential replay.**
- Cases: `rq2_run_v2` (dual, R1@2 / R2@60, purge) and `dc1_run_v1` (dual,
  R1,CIP,R2 / R2,CIP,R1, purge). Neither was used in development.
- Each run's recorded public rows are served tick by tick to the Python twin and
  to the IEC program, on the same fixed-point values.
- Pass (`p1_replay_passed`) requires all of:
  - the twin reproduces the run's recorded transactions on its unquantized rows,
    which validates the copied glue;
  - zero ticks where the command image or the integer status differ;
  - the rebuilt records equal the twin's: transitions, charge plans, packages
    and purges, with reported masses and planned shares within 1e-9;
  - no protocol violation;
  - a final ten-tick gap latches the safe state with all commands closed.
- Report only: whether the quantized twin reproduces the recorded transactions;
  exchange latency; wall time.

**P2, closed loop on the native plant.** The IEC PLC is the only controller.
- **CL1:** RQ2 v2's configuration on `rq2_build_v1`, horizon 5,400 s, tail 30 s.
- **CL2:** DC1's configuration on `dc1_build_v1`, horizon 7,000 s, tail 30 s.
- Each run gets a replay reference of its own consumed transactions, as in
  RQ2 v2 and DC1.
- One native owner and one PLC runtime at a time. Each step has a 7,200 s wall
  budget; exhaustion is censoring, not a pass.
- A run passes when both readers pass:
  - the **unchanged** filling reader
    [`audit_native_line_filling.py`](../../setup/audit_native_line_filling.py)
    (`a75ace16…`) gives `filling_gate_passed`, with all its criteria as in DC1;
  - the trace reader gives `trace_gate_passed`:
    - one acknowledged exchange per tick, with the correct clock and
      configuration echo and no fault or latch;
    - a trace hash chain equal to the runner's;
    - each input image exactly the encoding of that tick's recorded public
      row;
    - every PLC command change exactly one native transaction at that tick with
      the same payload, and no other transaction;
    - the twin, on the closed-loop rows, giving the PLC's image on every tick.
- Report only: comparison with the Python-controlled run of the same
  configuration (transactions, packages, timing); PLC latency and wall cost.

## P1 v1 result: FAIL (reader defect); declared revision P1 v2

Both P1 v1 replays failed on one criterion, the record comparison (RKA
`jrn_01M6Q8WZAXY7YSS8Y5VM9EHSZ8`). Reports
`p1_rq2v2_v1` and `p1_dc1_v1` are kept, with copies in the evidence folder.

| Case | Ticks | Twin = recorded (raw / quantized) | Image mismatch ticks | Protocol | Safe latch | Record check |
|---|---:|---|---:|---|---|---|
| `rq2_run_v2` | 33,245 | 67 / 67 transactions | 0 | 0 violations | pass | transitions "differ" |
| `dc1_run_v1` | 66,932 | 162 / 162 transactions | 0 | 0 violations | pass | transitions and charge plans "differ" |

**Diagnosis (report only).** The difference is ordering, not content.
- The twin's log is concatenated line by line: all of line 1, then line 2.
- The PLC records are rebuilt tick by tick, so on two lines the entries
  interleave.
- The v1 comparison compared the two sequences in order, so on two lines it
  failed by construction. The single-line development case could not show this.
- Compared as per-line sequences, both cases agree exactly:
  - 18 and 60 transitions;
  - the charge plans, with planned shares within 3.3e-13;
  - all packages and purges, with reported masses identical.
- The per-tick images had already included each tick's transition list. They
  matched on every tick.

**Declared revision P1 v2, before any rerun.**
- The checker `setup/check_wet_plc_replay.py` (`bf799c58…`) compares
  transitions and charge plans per line, in order within each line. Nothing else
  changes.
- The same two cases are rerun in full on the same frozen build `plc_build_v1`
  with `launch_p1_v2.sh` (`68142c14…`), under the same pass criteria.
- P1 v1 remains a recorded failure.

## Results

### P1 v2: PASS

| Case | Ticks | Twin = recorded (raw / quantized) | Image mismatch ticks | Records | Protocol | Safe latch | Readback |
|---|---:|---|---:|---|---|---|---|
| `rq2_run_v2` | 33,245 | 67 / 67 | 0 | equal: 18 transitions, 34 packages, 4 purges | 0 | pass | `5785c934…` |
| `dc1_run_v1` | 66,932 | 162 / 162 | 0 | equal: 60 transitions, 68 packages, 4 purges | 0 | pass | `ca78a665…` |

- Each exchange took 9.7–9.8 ms at the median (p99 10.5 ms, maximum 18 ms).
  The replays took 340 s and 683 s of wall time.
- The PLC trace hash chains are identical to P1 v1's (`6aa64e3e…`,
  `8e5272ca…`). The PLC replayed bit for bit.
- The WSL launcher printed one `wsl: An internal error occurred.` line at start.
  Both steps then ran and exited 0.

### P2: CL1 and CL2 PASS

| Criterion | CL1 (RQ2 v2 configuration) | CL2 (DC1 configuration) |
|---|---|---|
| Filling reader (unchanged `a75ace16…`) | `filling_gate_passed`, readback `383a673e…` | `filling_gate_passed`, readback `9024b0b3…` |
| Completion | lines done 3,294.5 s; native exit 0 | lines done 6,663.2 s; native exit 0 |
| Steps | R1, R2 pass | L1 R1, CIP, R2 and L2 R2, CIP, R1 pass |
| Packages / purges | 34 (0.9989–1.0028 kg) / 4 accepted | 68 (0.9989–1.0028 kg) / 4 accepted |
| Balances | 5.2e-8 kg / 1.3e-13 kg / 0.84 J / 0 | 6.1e-8 kg / 1.9e-13 kg / 0.97 J / 0 |
| Replay reference | pass; applied commands identical | pass; applied commands identical |
| Protection / waste / heads | 0 violations | 0 violations |
| Trace reader | `trace_gate_passed` | `trace_gate_passed` |
| Exchanges (one per tick, acknowledged) | 33,245; 0 protocol or input-image mismatches | 66,932; 0 protocol or input-image mismatches |
| PLC command changes = native transactions | 67 = 67 | 162 = 162 |
| Twin on the closed-loop rows | 0 mismatch ticks | 0 mismatch ticks |

**Report only.**
- **Against the Python-controlled runs** (`rq2_run_v2`, `dc1_run_v1`):
  - the staged transactions are identical, tick and payload;
  - the completion times are identical;
  - every package window, true mass and stock share is identical (difference
    0.0);
  - the step windows and balances are identical.
- **Why identical.** Quantizing the instruments at 2⁻⁴⁰ changed no controller
  decision, and the native plant is deterministic for a given command sequence.
- **Cost.**
  - CL1: 564 s of wall time, against 374 s with the Python controller.
  - CL2: 1,206 s, against 723 s.
  - The difference is the PLC exchange: median 3.4 ms and 7.1 ms, p99 about
    11 ms, at most 16 ms.
  - The replay references were unchanged in cost. The CL2 run directory
    holds 3.9 GB, which stays in `outputs/`.

## Scope and limits

- This replaces the wet-line controller only. The dry chain (Isaac filling,
  capping, robot) and ROS2 are not part of P.
- The Modbus link is loopback application I/O, with no network-security claim.
- P does not establish G3 for the whole plant, nor G0–G7.

## Phase outline (not preregistered)

1. **P (this plan):** wet-line controller on IEC/OpenPLC, open-loop equivalence,
   then closed loop.
2. **R:** the dry-chain cell supervisor to IEC, and the UR10 through the actual
   ROS2/ros2_control path on the native discrete chain.
3. **C:** wet and dry chains on one causal clock, with the filler permits as the
   coupling, toward G3.
