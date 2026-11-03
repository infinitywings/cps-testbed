# Native production with gravity filling (plan F1) — 3 November 2026

This is plan phase F1 of [the whole-testbed plan](../PLAN_WHOLE_TESTBED_20261102_EN.md):
the dosing stage sits inside the native plant, on the same medium and solver as
production. Evidence is in `outputs/wet_native_filling_20261103/`.

## Plant, controller and audit

- **Plant.** `CPSWetThermal.FillingLineInput` is the D1 production line with CIP
  plus two gravity dosing heads (A/B). Each head is a valved pipe from the
  elevated receiver (0.6 m drop, nominal 0.02 kg/s) to an atmospheric nozzle.
  Local protection closes a head when the receiver level is below 0.015 m.
  A receiver load cell (`measuredReceiverMass`, 0.2 s filter) and the heads'
  integrated transfer (`transferredMass`/`Tracer`/`Enthalpy`) are public.
  Non-filling I/O contracts are byte-identical, so earlier evidence is untouched.
- **Sequencer.** [`fill_sequencer.py`](../../sim/materialflow/fill_sequencer.py)
  runs index → wait → fill → tail per lane. It opens a head on an empty package
  and closes it at 0.99 kg reported; the head's integrated transfer over the
  fill window is the package content.
- **Audit.** [`setup/audit_native_line_filling.py`](../../setup/audit_native_line_filling.py)
  checks:
  - conservation including the packaged mass;
  - the replay reference;
  - protection, with the BOOL-INIT rule, waste protection and head protection;
  - the recipe steps, as in D2;
  - packages judged from truth: 1 ± 0.02 kg, recipe share ± 0.03, not
    rejected, at least 15 packages, unattributed head transfer ≤ 1e-4 kg.

## F1 v1: FAIL — start-up packages diluted

Preregistration RKA `jrn_01M6FRVN07QCWVEE42CZVTWCJQ`; finding
`jrn_01M6G05FZGBNJM9JW41PV09B8A`. Readback `filling_audit_v1/readback.json`
(`399a7706…`).

| Criterion | Result |
|---|---|
| Complete | yes, 2,352.8 s; 63 transactions; native exit 0 |
| R1 | share 0.296; hold 181.0 s; release 35.97 °C; 18.29 kg delivered — pass |
| Balances | 1.8e-8 kg / 1.4e-14 kg / 0.044 J |
| Replay reference | 1.3e-7 kg, 0.13 Pa, 1.0e-6 kg/s, 5.1e-7 K; commands identical — pass |
| Protection | 0 violations — pass |
| Packages | 18, true mass 0.9991–1.0011 kg, reported − true = 0, unattributed 4.7e-7 kg |
| **Package share** | **packages 1–7 at 0.135–0.266 — fail** |

**Cause.** Filling started while the batch was still arriving. The first
packages contained the 1 kg water heels that the buffer and receiver hold from
commissioning; CIP does not clean them. Shares rose monotonically from 0.135 to
0.292.

## Declared revisions for v2 (before any v2 data)

Preregistration RKA `jrn_01M6G07KCHK43N16FFDAC7CJ40`.

- **Controller.** In a filling plant the package is the quality point, so the
  batch is planned to bring the downstream heel to the recipe share:
  s_b = s + (s − s_heel) · D / B. Here D is the public buffer + receiver mass at
  batch start, and B is the delivered batch (batch + reactor heel − 1.8 kg mix
  heel − 1.0 kg release heel). The plan is logged as a `charge_plan` event.
  Non-filling plants are unchanged.
- **Sequencer gating.** New packages start only once the batch is complete in
  the receiver: programme step done and buffer discharge closed.
- **Audit.** The recipe share is judged at the package. The delivered batch is
  judged against the logged planned share. All other criteria are unchanged.

## F1 v2: CENSORED — gate FAIL; every finished package passes

Finding RKA `jrn_01M6G9JKN1F899QXKEY3SE2BVN`. (That note cites the v1
preregistration with a "successor" suffix by mistake; the v2 preregistration is
`jrn_01M6G07KCHK43N16FFDAC7CJ40`.) Readback `filling_audit_v2/readback.json`
(`d1155eeb…`), frozen audit, run unchanged.

The run used its full 7,200 s wall budget and stopped at 2,621.6 s simulated
with 12 packages. The preregistered verdict is **FAIL**: incomplete, 12 < 15
packages, and the last live row (2,621.6 s) is missing from the killed native
result, so transport fails on that one row.

| Criterion | Result |
|---|---|
| R1 | hold 181.0 s; release 35.97 °C; 18.28 kg delivered; batch share 0.328 vs planned 0.333 — pass |
| Balances | 2.2e-8 kg / 9.7e-14 kg / 0.054 J — pass |
| Replay reference | 1.9e-7 kg, 0.13 Pa, 5.6e-7 kg/s, 4.6e-7 K; commands identical — pass |
| Protection | 0 violations; t = 0 `receiverHigh` reported under BOOL-INIT with all commands 0 — pass |
| Filling protection | 0 violations |
| Packages finished | **12 of ≥ 15 — fail (censored)** |

**Report only: the revision works.** All 12 finished packages pass on their
own:
- true mass 1.0006–1.0028 kg; reported − true = 0;
- share **0.284** for the first A/B pair, then **0.2945** for pairs 2–6
  (recipe 0.30 ± 0.03);
- unattributed head transfer 3.5e-7 kg per head.

Compare F1 v1, where packages 1–7 were at 0.135–0.266.

**Why it was censored (open issue FILL-STIFF).**
- Before filling, a 0.1 s tick cost 0.08–0.10 s of wall time.
- Both heads closed in the same transaction at 2,404.7 s. From then on the run
  stayed at about 30 wall-s per simulated second: 148 wall-s per 5 simulated
  seconds, flat for 215 simulated seconds across 10 open/close transactions,
  whether the heads were open or closed.
- F1 v1 ran the same heads at 0.07–9 wall-s per simulated second and always
  recovered.
- The offline replay reference of the same command sequence did **not** enter
  the regime. It took 2,189 wall-s for 2,622 simulated seconds, comparable to
  v1's 1,786 for 2,353. This differs from DUAL-CIP-STIFF, where the offline
  reference was equally slow.
- No output is subnormal before 2,530 s (only `hot.branchFlow[1]` afterwards).
- This is the same family as the documented, essentially undamped hydraulic
  modes ([stiffness note](WET_NATIVE_STIFFNESS_20261102_EN.md)), but here the
  costly window never closes.

## FILL-STIFF replay probe

Preregistration RKA `jrn_01M6G9JNZEZT7EW6KPV58YQKZH`; finding `jrn_01M6GBJNP3R75CPYZTVBB3AJ39`.

**Method.**
- [`setup/probe_native_filling_stiffness.py`](../../setup/probe_native_filling_stiffness.py)
  replays v2's 40 recorded native transactions on their recorded ticks. It
  uses the same build, no controller, and the passive timed-Jacobian bridge.
- The run reached 2,452 s in 1,959 s of wall time.
- [`setup/analyze_filling_stiffness.py`](../../setup/analyze_filling_stiffness.py)
  applies the preregistered rules. Readback `stiff_analysis_v1/readback.json`
  (`bb22d272…`).

**Verdict: reproduced, hydraulic ringing.**
- **(R) Reproduction.** The mean tick wall is 0.0069 s over 2,380–2,400 s and
  2.98 s over 2,410–2,450 s, a ratio of 430 (rule ≥ 10). The recorded
  commands alone reproduce the regime online.
- **(A) Attribution.**
  - The median step ratio, quiet over slow, is 7.3e4 (rule ≥ 10).
  - Every slow capture has 17–19 lightly damped, step-relevant pairs, all
    hydraulic.

| Capture (gate → actual) | Label | Tick wall | h | Order | Steps / error-test fails since restart | Leading pair |
|---|---|---:|---:|---:|---|---|
| 2,300 → 2,316.85 | quiet | 0.006 s | 1.76 s | 5 | 489 / 35 | — (slow level mode, 0 Hz) |
| 2,390 → 2,395.25 | quiet | 0.006 s | 1.11 s | 5 | 63,958 / 261 | — |
| 2,404.5 → 2,405.05 | quiet (preregistered) | 2.80 s | 2.17 s | 4 | 63,966 / 262 | — |
| 2,407 → 2,407.00 | slow | 2.97 s | 2.5e-5 s | 5 | 183,362 / 2,395 | line suction pipe 6.37 kHz, ζ = 7.5e-6 |
| 2,420 → 2,420.00 | slow | 3.34 s | 2.3e-5 s | 4 | 813,665 / 19,449 | same; circulation pipe 1.52 kHz, ζ = 0.044 |
| 2,440 → 2,440.00 | slow | 3.00 s | 2.2e-5 s | 5 | 2,402,169 / 46,528 | same |
| 2,448 → 2,448.00 | slow | 2.54 s | 2.7e-5 s | 5 | 182,103 / 3,021 | same |

**Notes on the result.**
- **Accuracy-limited.** There are 0 convergence failures in every capture.
  Whole-run LOG_STATS: 4.59 M steps, 120,080 Jacobians, 83,917 error-test
  failures, 38 convergence failures.
- **Other step-relevant modes.** The slow captures also have real modes at
  about −5.9e5 s⁻¹ in the water/stock header pipe and pump volume.
- **One capture straddles the boundary.** The 2,404.5 s capture was labelled
  quiet in advance. It landed at 2,405.05 s, inside the first slow tick (the
  close was at 2,404.7 s), but at a large step. Excluding it does not change
  the verdict.
- **Why the window never closes.** The ringing is in the line suction pipe
  (the 0.15 m pipe from mix tank 1 to the idle recirculation pump). Its damping
  ratio of 7.5e-6 is effectively zero at zero flow. Each later open/close
  transaction restarts the solver and re-excites it. The offline reference
  happened to be damped out numerically; the online path was not. Neither is a
  physical effect: the mode is a 6.4 kHz acoustic pair irrelevant to 0.1 s
  control.
- **What this implies.** This is the
  [documented near-undamped hydraulic mode set](WET_NATIVE_STIFFNESS_20261102_EN.md),
  now persistent rather than transient. The same family very probably explains
  DUAL-CIP-STIFF (not probed). With the defaults the PI accepted, long horizons
  are not affordable: F1 v2 and D3 were both censored, and F2 would need about
  15,000 wall-s for its ~500 s of filling. A remedy needs a PI decision (see
  PROGRESS).

## Visual replay

- F1 v1: whole plant `outputs/wetplant_visual_20261102/replay_filling_f1v1/replay.mp4`;
  filler close-up `replay_filling_f1v1_closeup/replay.mp4`.
- F1 v2: filler close-up `replay_filling_f1v2_closeup/replay.mp4`, from 2,360 s
  to the censoring point.

## Scope

- One line, R1 only, headless virtual 1 kg packages.
- Not covered: the Isaac discrete chain (F2), external PLC/ROS2, or G0–G7
  admission.
- FILL-STIFF follow-up: [SLM-1 / SLM-1b revisions and F1 v3](WET_NATIVE_SLM1_20261103_EN.md).
- Open issues: FILL-STIFF, DUAL-CIP-STIFF, BOOL-INIT, STAG-OPEN, and the
  missing ambient heat loss of the process vessels.
