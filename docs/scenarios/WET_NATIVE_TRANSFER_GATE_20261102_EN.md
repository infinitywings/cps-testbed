# Cold active-transfer gate, adopted single line — 2 November 2026

The PI chose the cold active-transfer gate as the first step of handover item 4
(reply: "Yes, transfer gate"; RKA `jrn_01M6EXM7AQE9XK96G6GJP2PFQR`). The gate
was preregistered before any run (RKA `jrn_01M6EXMR5FNBP410C0GYTWB5V7`). The result is recorded in RKA `jrn_01M6EY0PTWF8C77QVY4DVZ6P7Y`.

**Verdict: PASS** on every preregistered criterion. The plant physics, solver
settings and frozen bounds are unchanged.

## What was tested

- **Plant.** The adopted single default line `CPSWetSmoothCheck.FeedLineInput`,
  built at tolerance 1e-9 with DASSL defaults (order ≤ 5) and a 40 s stop time
  (`transfer_line_input_build_v1`). The input bridge is the passive
  `input_bridge_build_v4` used by the 20 s gates.
- **Schedule `cold-transfer`.** 40 s, 401 ticks of 0.1 s, seven epochs. No
  command is ever closed.

  | Time | Command | Epoch |
  |---:|---|---:|
  | 1 s | water and stock pumps 0.8 | 1 |
  | 2 s | water inlet | 2 |
  | 10 s | stock inlet | 3 |
  | 20 s | recirculate (mix1 → mix2) | 4 |
  | 22 s | mix2 → reactor | 5 |
  | 24 s | reactor → buffer | 6 |
  | 26 s | buffer → receiver | 7 |

  The first three epochs are the passed 20 s source-to-line gate.
- **Reference.** `CPSWetTransferGate.ColdTransferReference` applies the same
  schedule to the same plant offline (40 s simulate, tolerance 1e-9).

## Code changes

- `sim/materialflow/line_channels.py`: named schedules (`source-line`,
  `cold-transfer`), `schedule_updates()` and `transfer_channels()`. The extra
  reads are the five vessel levels and the recirculation pump discharge flow.
- `models/materialflow/CPSWetTransferGate.mo`: the reference model (new).
- `setup/build_native_io_bounded.py`: profiles `transfer-line-input` and
  `transfer-line-reference` with a 40 s horizon and a 900 s wall cap. Other
  profiles keep 20 s and 300 s.
- `setup/run_native_line_pilot.py`: `--schedule`. The `source-line` schedule
  issues the same transaction IDs and payloads as before.
- `setup/audit_native_line_readback.py`: `--schedule`, horizon-generic row and
  receipt checks, and the cold-transfer movement and protection checks.
- **Regression.** Re-auditing the passed single and dual 20 s gates with the
  generalised reader gives readbacks identical to the originals, apart from the
  input hashes (`single_gate_audit_regression_v1`,
  `dual_gate_audit_regression_v1`).

## Results

Evidence is in `outputs/wet_native_transfer_20261102/`. The audit readback is
`transfer_gate_audit_v1/readback.json`.

| Criterion | Result |
|---|---|
| Complete run | 401 rows to 40.0 s; producer completed; exit 0 |
| Readback transport | public = native at the same phase; finite; no relabel |
| Receipts | 7/7 consumed at their ticks, first observed one tick later¹ |
| Prefix balances M / T / E | 3.6e-11 kg / 1.2e-17 kg / 5.5e-5 J |
| Reference max mass / tracer / energy | 3.3e-8 kg / 3.7e-14 kg / 3.5e-3 J |
| Reference max pressure / flow | 0.051 Pa / 6.3e-7 kg/s (flow set includes recirculation) |
| Command vectors vs reference | identical off schedule ticks |
| Recirculation, integrated | 1.89 kg |
| Transferred mass: toReactor / toBuffer / toReceiver | 0.977 / 0.715 / 0.630 kg |
| Transferred tracer: toReactor / toBuffer / toReceiver | 1.06e-6 / 2.6e-7 / 4.9e-8 kg |
| Protection logic | 0 violations over 401 rows |

¹ The audit key keeps its legacy name `actual_three_input_receipts_passed`; it
now checks every receipt of the selected schedule (7 here).

**Flows at 40 s.**
- water feed 0.112 kg/s;
- stock feed 0.108 kg/s;
- recirculation 0.089 kg/s;
- mix2 → reactor 0.058 kg/s;
- reactor → buffer 0.045 kg/s;
- buffer → receiver 0.045 kg/s.

The vessels fill steadily. At 40 s the reactor holds 1.26 kg, the buffer
1.09 kg and the receiver 1.63 kg.

### Report-only items (not criteria)

- **Protection trips.** None occurred, as expected, because no trip was
  commanded. Level ranges stayed far from every threshold:
  - mix1 0.033–0.219 m, mix2 0.033–0.290 m (inlet-high limit 0.85 m);
  - reactor 0.033–0.042 m, buffer 0.033–0.036 m (low limit 0.015 m).

  The gate therefore checks the switch logic, not the trip response. Trip
  response needs its own gate.
- **Level agreement with the reference.** 2.2e-9 m maximum.
- **Prefix identity.** Over 0–20 s the transfer pilot equals the passed order-5
  20 s gate pilot exactly in every compared mass, tracer, energy, flow and
  pressure channel (maximum difference 0.0; `prefix_vs_20s_gate_v1`). The
  longer stop time did not change the solver path.
- **Cost.**
  - Pilot wall 104.4 s; the offline reference took 152.9 s.
  - LOG_STATS: 384,084 steps, 468,180 RHS calls, 14,880 Jacobians and 9,769
    error-test failures.
  - The 20–40 s half added about 48k steps and about 14 s of step wall time.
    Of that, the costly windows were 5.1 s after the mix → reactor opening and
    6.7 s after the buffer → receiver opening. The recirculation and
    reactor → buffer openings cost under 0.5 s each.
  - Step wall in 2 s bins: 0–2 s 17.8 s, 2–4 s 38.7 s, 10–12 s 26.4 s, every
    other bin ≤ 6.7 s.

  This fits the stiffness attribution: input events excite the near-undamped
  local modes. It also shows that not every opening is equally costly.

## Scope and limits

- This is a cold (isothermal), single-line gate over a 40 s horizon.
- Not covered:
  - closing commands, heating, holding, cooling or release;
  - thermal utility or CIP coupling;
  - repeated production;
  - the dual line;
  - the preopen wrapper;
  - protection-trip response;
  - any whole-testbed (G0–G7) claim.
- The reference uses the same DASSL family. Agreement shows that the live
  native I/O path reproduces the offline programme, not that the solution is
  exact.
