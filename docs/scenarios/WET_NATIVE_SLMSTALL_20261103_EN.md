# SLM-STALL: diagnosis and smooth-friction candidates — 3 November 2026

F2 v1 was censored because the adopted SLM-1 plant (`FillingLineInputSL`)
needed 42.7 s and then 330 s of wall time for two single 0.1 s steps, shortly
after the reactor transfer started. Its command history differed from F1 v4's
only by a 0.1 s shift ([F2 report](NATIVE_CYCLE_F2_20261103_EN.md)). The PI
asked to fix this (reply "Fix SLM-STALL").

Evidence is in `outputs/wet_native_slmstall_20261103/`. RKA notes:
- plan `jrn_01M6HM104XNK00GMBX05GBBJ66`;
- findings `jrn_01M6HMFPF731CK678NRHPV49XW`, `jrn_01M6HN7676866VSMYMS0CA8HP7`,
  `jrn_01M6HPBVERFDJYTV5GTAZEJVPC`, `jrn_01M6HQ1JQ5J1Q5XCFHVV2B6HDS`,
  `jrn_01M6HQV89RBJ2V5HXY3ZRY1JMC` and `jrn_01M6HRDGET8EBEKDH2BFKTMN3R`.

## Robustness test

[`setup/probe_native_filling_stiffness.py`](../../setup/probe_native_filling_stiffness.py)
`--tick-shift N` replays F1 v4's recorded native transactions with every
transaction after the first moved by *N* ticks. Runs cover 0–420 s with no
controller. Shifts −3 to +3 make a seven-history matrix.

On SLM-1, 3 of the 7 histories contain a step longer than 5 s:

| Shift | −3 | −2 | −1 | 0 | +1 | +2 | +3 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Slowest step, s | 1.3 | 0.9 | 330 | 0.28 | 70 | 68 | 0.9 |

## Attribution

**Solver counters.** The Jacobian captures show Newton convergence-failure
storms, not error-test failures:
- 338.5 → 338.8 s: 9,187 steps with 4,558 convergence failures;
- 350.9 → 351.9 s: 68,724 steps with 34,344 convergence failures;
- the integration order drops to 3 in both windows.

SLM-1 adds no algebraic loops: it has the same 8 one-unknown metered-pipe
systems as the original. It does make the short-pipe flows explicit functions
m = f(Δp) of very stiff pressure states, with eigenvalues of −4e9 to −7.9e9 1/s.

**Diagnostic replay.** This is an offline replay of the shift +1 probe with
every solver step and the recirculation internals in the result file
(`diag_replay_shift1`). It uses the diagnostic-only builder options
`--diagnostic-filter` and `--simulation-flags`. An attempt that failed on flag
parsing is kept in `failed_diag_attempt_v1`.
- The stall reproduces offline: 254 wall-s against 51 for shift 0.
- 35,920 solver steps fall in 338.90–338.95 s.
- There the line suction pipe flow chatters between 0.0295 and 0.0340 kg/s,
  with 27,340 direction reversals.

With D = 12 mm, these flows are Re ≈ 3,500–4,050. That is the C1 joint at
Re_turbulent = 4,000 in MSL `WallFriction.Detailed`. While the recirculation
pump spins down, the joint acts through the steady pipe's explicit flow law
directly on the pump-volume pressure. MSL `LaminarAndQuadraticTurbulent` is
also only C1 (`regRoot2`, `smoothOrder=1`).

## Candidates

All candidates are new identities in
[`CPSWetThermalSLM.mo`](../../models/materialflow/CPSWetThermalSLM.mo) and
[`CPSWetSmoothFriction.mo`](../../models/materialflow/CPSWetSmoothFriction.mo).
`CPSWetThermal.mo` is unchanged, so the SLM-1 F1/F2 evidence stays
source-matched.

Each admission uses the same four criteria:
- **R**: the shift matrix, with no step longer than 5 s.
- **S1**: the frozen cost criterion.
- **S2**: the frozen slow-equivalence comparator against the original on F1
  v2's history, on every channel except the mix1/mix2 masses. Those two must
  stay within SLM-1's disclosure (see the correction below).
- **C**: the new [`setup/check_section_balance.py`](../../setup/check_section_balance.py)
  reader, with plant mass ≤ 1e-5 kg and mixing section ≤ 1e-6 kg.
  - Calibration: SLM-1 passes at 1.3e-8 / 1.0e-7 kg; SLM-1b fails at
    −5.6e-4 kg.

| Candidate | Change from SLM-1 | R slowest step | S1 | S2 | C (mixing section) | Verdict |
|---|---|---:|---|---|---:|---|
| SLM-1c `SLC` | circulation keeps its inertance | 1.04 s | pass | Σ 0.0035 | 8.9e-6 kg | fail (C) |
| SLM-1d `SLD` | SLC + extensive mix-tank states | 343 s | pass | Σ 0.0035 | 2.2e-6 kg | fail (R, C) |
| SLM-2 `SLS` | C∞ laminar + quadratic friction, fixed Blasius λ | 0.62 s | pass | feeds 0.019 kg, mix 0.030 kg | 1.0e-7 kg | fail (S2) |
| **SLM-2b `SLT`** | **Detailed laminar/turbulent branches, C∞ transition** | **0.63 s** | **pass** | **mix 0.0139 / 0.0172, Σ 0.0038 kg** | **1.0e-7 kg** | **see below** |

**What the candidates show.**
- Restoring inertance re-forms a lightly damped tank-circulation mode, and
  the mixing tank then drifts (SLM-1c, as SLM-1b before).
- Smoothing the friction law removes the stalls without that drift (SLM-2).
- SLM-2's fixed turbulent friction factor shifted the turbulent supply flows.

**How SLM-2b is built.**
- Detailed's laminar branch (Re = λ₂/64) and its turbulent branch (explicit
  Colebrook in λ₂) are kept exactly outside Detailed's own transition region,
  Re₁ to Re_turbulent.
- Inside it, the two branches are joined by log Re = (1 − w) log Re_lam +
  w log Re_turb.
- The weight w = f(t)/(f(t) + f(1 − t)) is a compact C∞ step, with
  f(t) = e^(−1/t) and t linear in log λ₂.
- Mean port density and viscosity replace the flow-direction switch, and the
  static head uses the mean density.
- Offline check for D = 6–30 mm: identical to Detailed outside the transition
  (relative difference 1e-15); monotone; at most 13 % from Detailed's C1
  Hermite inside it.

## SLM-2b result

- **R pass.** Slowest steps were 0.59–0.63 s, only at start-up. Each history
  took 42–43 wall-s.
- **S1 pass.** The probe took 212 wall-s.
- **C pass.** Plant residual 2.2e-9 kg; mixing section 1.0e-7 kg.
- **S2.**
  - Every channel except the mixing tanks passes. The worst transfer is
    2.5e-3 kg, against SLM-2's 0.019 kg.
  - mix1 (0.0139 kg) and mix2 (0.01716 kg) stay within the 0.0172 kg
    disclosure.
  - The worst deviation of mix1 + mix2 is **0.00378 kg at 175.5 s**, at the
    stock-inlet closure. That exceeds the preregistered 0.0032 kg.
- **By the written rule SLM-2b is not admitted.** Nothing has been adopted,
  and SLM-1 remains the plant of the passed F1 v4 and F2 v2.

### Correction

The 0.0032 kg bound came from my SLM-1 report sentence "their sum stays within
0.0032 kg". That figure was the sum at the mix2-maximum tick (0.00315 kg at
358 s). Recomputed over all ticks with the same code, SLM-1's own worst sum
deviation is 0.00369 kg, also at 175.5 s, and SLM-1c's is 0.00354 kg. The
SLM-1 report sentence is corrected.

The preregistered intent was to stay within SLM-1's maxima. Against 0.00369 kg,
SLM-2b exceeds the bound by 1.0e-4 kg.

## Adoption

The PI replied "Adopt SLM-2b" (RKA `jrn_01M6HRYVN8RJRZRF6ASYJ223NJ`). The
disclosed deviation is the mixing-tank sum, 0.0038 kg against SLM-1's
0.0037 kg.
- F1 v5 on SLM-2b passes the frozen F1 reader.
- F2 v3 passes both frozen audits.

Details are in the [F2 report](NATIVE_CYCLE_F2_20261103_EN.md#f2-v3-on-the-adopted-slm-2b-plant-pass).

## Scope

- SLM-1c, SLM-1d and SLM-2 have diagnostics and admission probes only.
- Earlier single- and dual-line gates are not re-qualified on SLM-2b.
- No whole-testbed claim.
