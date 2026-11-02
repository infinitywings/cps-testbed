# Residual stiffness of the adopted smooth-check line — 2 November 2026

The PI chose to investigate the residual stiffness next (reply: "Yes, stiffness").
This note covers the existing-evidence review and one preregistered passive
probe. No model, tolerance or solver setting was changed, and no remedy has been
chosen.

## Summary

- The "mean step about 59 µs" figure is misleading. About 99 % of the
  single-line wall time falls in three short windows: 0.2–0.7 s,
  2.1–3.9 s and 10.1–11.4 s. Outside them a 0.1 s tick costs about 0.01 s.
- **Cause.** The model contains 12–14 essentially undamped (damping ratio
  < 0.02) local hydraulic oscillators at 255 Hz–6.4 kHz. Each is formed by a
  pipe momentum state and its compliant pressure nodes. When the solver starts,
  or when an input event opens a valve, these modes are excited. DASSL then
  resolves the ringing at steps of about 1–3e-5 s and order 4–5. Each window
  ends abruptly, with no visible physical change, once numerical damping
  removes the ringing and the step grows to 0.02–0.1 s.
- The preregistered verdict is **support**. A supplementary analysis refines
  it: the modes are present in every window, quiet ones included. What differs
  is whether they are excited, not whether they exist.

## Evidence review (no new run)

The evidence is the per-tick owner wall stamps (`io_events.jsonl`) of the two
passed gates.

| Share of step wall time | Single default | Dual default |
|---|---:|---:|
| 0–1 s, idle before any command | 16 % | 14 % |
| 2–5 s, after the water inlet opens | 45 % | 43 % |
| 10–13 s, after the stock inlet opens | 31 % | 36 % |
| 5–10 s and 13–20 s, quiet | ~1 % | ~6 % |

- **Abrupt ends.** On the single line a tick costs about 2 s up to 3.9 s and
  0.01 s from 4.0 s on. Over the same interval the water feed flow changes
  smoothly from 0.1119 to 0.1123 kg/s. The 10.1–11.3 s window ends the same way.
  In the idle window 0.2–0.7 s the pressures are constant to 0.1 Pa.
- **Accuracy-limited steps.** LOG_STATS reports:
  - 336,150 steps and 409,408 RHS calls;
  - 13,378 Jacobian evaluations;
  - 8,764 error-test failures against 248 convergence failures;
  - 0 state or time events.

  The step size is limited by accuracy, not by Newton convergence.
- **Step count, not slow arithmetic.** In the idle counter screen, wall time is
  proportional to callbacks (90–130 µs per call), so subnormal arithmetic is
  ruled out.
- **Sign flips at idle.** The costly idle windows coincide with 850–1,350 sign
  changes per 0.1 s of the recirculation check Δp, at about 1e-4 Pa.
- **Candidate states.** The model has 23 pipe momentum states (`m_flows`, fixed
  initial value 0) and 31 pressure states.

## Preregistered probe

RKA `jrn_01M6EQZBGPZH70XDWN2SX2D229`.

- **Bridge.** The input bridge gained an optional `CPS_NATIVE_JAC_TIMES` mode.
  It captures the first actual DASSL Jacobian at or after each listed time and
  records the DDASKR order and step/failure counters. Without the variable, the
  original first-3 capture is unchanged.
- **Probe.**
  [`probe_native_stiffness_jacobians.py`](../../setup/probe_native_stiffness_jacobians.py)
  replays the 20 s gate schedule on the adopted default build
  (`smoothcheck_line_input_build_v2`). It captures at 0.45, 2.5, 3.5, 4.5, 7,
  10.5, 12 and 15 s.
- **Passivity.** The run reproduced the gate's solver totals exactly: 336,150
  steps, 13,378 Jacobians and 8,764 error-test failures.
- **Reader.**
  [`analyze_stiffness_jacobians.py`](../../setup/analyze_stiffness_jacobians.py)
  classifies each capture by its actual time.

| Capture time | Window | Step h | Order | Step-relevant lightly damped pairs (hydraulic) |
|---:|---|---:|---:|---:|
| 0.451 s | costly | 2.2e-5 s | 5 | 17 (17) |
| 2.500 s | costly | 1.1e-5 s | 4 | 13 (13) |
| 3.502 s | costly | 2.7e-5 s | 5 | 16 (16) |
| 5.108 s | quiet | 0.055 s | 5 | 0 |
| 8.666 s | quiet | 0.107 s | 4 | 0 |
| 10.525 s | costly | 1.0e-5 s | 5 | 12 (12) |
| 13.326 s | quiet | 0.025 s | 4 | 0 |
| 15.924 s | quiet | 0.071 s | 4 | 0 |

The median step ratio, quiet over costly, is 3,858. Every costly capture has
lightly damped, step-relevant pairs dominated by pipe-flow and pressure states,
so the verdict is **support**. Evidence is in
`outputs/wet_native_stiffness_20261102/`; `jacobian_analysis_v1/readback.json`
is `164d26fc…`.

**Failed cross-check.** The preregistered check that the step counter never
decreases fails: the counter falls from 153,573 at 8.67 s to 42,160 at
10.53 s. DDASKR's counters restart at the solver reinitialisation that follows
each input event, so they count steps since the last restart, not since t = 0.
The segment values are consistent with the LOG_STATS total:
- about 154k steps over 2–10 s;
- about 113k steps over 10–20 s;
- about 70k steps over 0–2 s.

## Supplementary analysis (not preregistered)

The preregistered "step-relevant" filter (|λ|h in [0.05, 20]) excludes the
quiet captures partly by construction, because their h is large. Listing the
lightly damped hydraulic pairs regardless of h
(`supplementary_modes_v1/readback.json`, `1113a3d0…`) finds the same set in
every capture, quiet ones included. All of these are local pairs dominated by
the named site:

| Site | Frequency | Damping ratio |
|---|---:|---:|
| Line suction pipe (`line[1].suction.stored.pipe`) | 6.4 kHz, 4.5 kHz | < 0.001 |
| Water / stock suction pipes | 6.4 kHz, 4.5 kHz | < 0.003 |
| Equalizer pipe | 3.2 kHz, 2.2 kHz | < 0.001 |
| Circulation pipe | 1.36 kHz | < 0.001 |
| Water / stock header pipes | 437 / 404 Hz | ~0.002–0.003 |
| Pump mover volumes (recirculation, stock, water) | 321 / 255 / 271 Hz | 0.001–0.016 |
| Closed transfer pipes (toReactor, toBuffer, toReceiver) | 896 Hz | 0.148 |
| Stock feed pipe | 855 Hz | 0.183 |

**Interpretation.**
- The near-undamped modes are permanent features of the linearised model.
- They are excited when the solver starts and at input events: valve openings,
  together with the solver restart at those events.
- With a damping ratio near 0, excited ringing does not decay physically. High
  order BDF resolves it accurately at small steps until numerical dissipation
  removes it. The step then grows quickly, which is the abrupt switch observed.
- Existing data cannot separate the physical excitation of an input event from
  the solver restart at the same event.

**Caveats.** These are actual iteration Jacobians at trial points, not validated
physical poles. Kilohertz pipe acoustics are physically real in liquid lines.
However, the near-zero damping at zero or low flow comes from the regularised
friction law, and kilohertz dynamics are irrelevant to 0.1 s control ticks.

## Remedy options (decision required)

No remedy has been applied. Each option below needs a PI decision and its own
gate rerun.

1. **Numerical only: cap the DASSL order**, for example the OpenModelica
   simulation flag `-maxIntegrationOrder=2`. BDF of order 1–2 is A-stable, so
   its dissipation damps the near-imaginary modes without any model change. One
   preregistered A/B on the default line would test it, rather than a solver
   grid. Accuracy at tolerance 1e-9 must be shown against the frozen reference
   bounds.
2. **Declared physics revision: steady-state momentum** in the short suction,
   equalizer, circulation and header pipes. This removes the local
   inertance–compliance oscillators while keeping compliance, mass and energy
   balances. It needs a new model identity and reruns of the single- and
   dual-line gates.

## Scope

- This is a diagnostic of the adopted single default line. The dual line shows
  the same window pattern from its wall stamps alone; its modes were not
  captured.
- It covers no recipe, thermal, CIP, packaging or PLC/ROS2 work, and makes no
  whole-testbed (G0–G7) claim.

## Order-cap A/B (2 November 2026)

The PI chose to test the numerical order cap first (reply: "Order cap A/B").
The test was preregistered in RKA (`jrn_01M6ERGXRPC1FGQ47FT2TQHTW5`):
- one value, `-maxIntegrationOrder=2`, with no grid;
- the same build, bridge, schedule, build tolerance (1e-9) and frozen
  reference as the order-5 gate run.

`NativeIOOwner(max_integration_order=…)` and `run_native_line_pilot.py
--max-integration-order` append only that runtime flag.

**Stage 1, single default line: REJECT.** Evidence is in
`outputs/wet_native_ordercap_20261102/`.

| | Order ≤ 5 (`line_pilot_v1`) | Order ≤ 2 (`single_order2_pilot_v1`) |
|---|---:|---:|
| Pilot wall | 99.2 s | 46.1 s |
| DASSL steps | 336,150 | 158,249 |
| RHS calls | 409,408 | 186,727 |
| Jacobian evaluations | 13,378 | 5,532 |
| Error-test / convergence failures | 8,764 / 248 | 1,519 / 200 |
| Ref max M / T / E | 5.1e-8 kg / — / 5.3e-3 J | 3.2e-7 kg / 7.0e-14 kg / 0.033 J |
| Ref max pressure | 0.14 Pa | **19.2 Pa (limit 5 Pa)** |
| Ref max flow | 9.9e-8 kg/s | 7.1e-7 kg/s |
| 20 s gate | pass | **fail** |

- **What passed.** The benefit criterion was met (46.1 s against the 49.6 s
  limit). Receipts, both feeds' movement, and prefix balances (≤ 2.2e-11 kg /
  2.9e-5 J) passed.
- **What failed.** Pressure alone failed. `single_gate_audit_v1/readback.json`
  is `527ce374…`; the order-5 comparison readback is `b39413a2…`.
- **Order-5 comparison.** Against the order-5 pilot, the maxima are
  2.9e-7 kg / 0.031 J / 19.2 Pa (`single_prefix_vs_order5_v1`).
- **Where the error sits.** The deviation alternates in sign. It appears only
  during about 0.8 s after each valve opening: `water.pressure` −10 / +19 /
  +8 / −19 / +3 / +11 / −8 Pa at 2.1–2.7 s, and `stock.pressure` up to 15 Pa at
  10.1–10.7 s. The order-5 pilot and the reference agree to 0.02 Pa there.
- **Interpretation.** These windows are the pump and header ringing
  (255–437 Hz modes). The order-2 dissipation damps exactly that ringing, which
  shifts the sampled pump pressure.
- **Caveat.** The reference uses the same DASSL family (order ≤ 5). This A/B
  cannot show which solution is closer to the exact one. It shows only that the
  order cap fails the frozen 5 Pa bound.

As preregistered, Stage 2 (dual line) was not run, and the default solver
settings are unchanged. The `--max-integration-order` option remains available
for diagnostics only.

## Decision (2 November 2026)

The PI accepted the current solver cost (reply: "Accept current cost"; RKA
`jrn_01M6ERS02M03CNZWX4D3F8C6D9`). The defaults stay unchanged: DASSL with
order ≤ 5 and build tolerance 1e-9. A 20 s source-to-line gate costs about 99 s
of wall time for the single line and about 146 s for the dual line. The
steady-state-momentum remedy is not pursued now. It remains a documented option
if longer horizons make the transient windows prohibitive.
