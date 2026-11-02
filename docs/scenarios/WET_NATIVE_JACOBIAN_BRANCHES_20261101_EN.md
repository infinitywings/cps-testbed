# Native line startup: Jacobian branch diagnosis

1 November 2026, America/New_York. Offline review of existing evidence only. No
model was compiled or simulated for this note, no physical parameter changed,
and nothing here qualifies a line, a source-to-line gate or any G0–G7 gate.

## Question

The 29 October passive probes (`outputs/wet_native_jacobian_20261029/`) showed
that consecutive actual DASSL Jacobians of the 200-state `FeedLineInput` model
differ by 0.436/0.509 (weighted) while the state changes by only ~1e-13
(relative), and that the opt-in nominal-floor candidate leaves those
differences almost unchanged (0.440/0.514). The handover asked what this
evidence supports before any new run.

## Inputs

| Input | SHA-256 |
|---|---|
| `passive_probe_v1/owner/jacobians.jsonl` (baseline, 3 matrices) | `4adaf8b1e46eccea333c4fcac69f3a883c6090dc9d63e85af917d85c7a1b9895` |
| `floor_probe_v2/owner/jacobians.jsonl` (nominal floor, 3 matrices) | `e1c4c8a5b8ccdd07dcfbcbac6009652c6d75aa62d0734f8d02ba37af6ef68f00` |
| `passive_probe_v1/owner/rhs_calls.csv` (first 1000 ODE callbacks) | `b361fc8b7b8fed2045d00bde18d87662e80b3281b6b0fe6faa2d345699042bd8` |
| `floor_probe_v2/owner/rhs_calls.csv` | `7033a3f918843e2c0af6bd076263b8fa8d07ffd2adfef6e656117211016a5cf1` |
| `line_input_build_v2/runtime/CPSNativeLine.FeedLineInput_init.xml` | `999ac0d94e87479b39df682c1109f6d22aea3ff866725af0c9f87f55aab6bafd` |

The uncommitted bridge/owner/probe source in the working tree is byte-identical
to the frozen copies in `floor_probe_v2/source/` and `bridge_floor_v2/`
(SHA-256 prefixes `ff4fc20b…`, `480c682c…`, `45603312…`). It was not edited.

Readers (new, offline): `setup/analyze_native_jacobian_branches.py`
(`d13fb7fa…`) and `setup/analyze_native_rhs_branch_cluster.py` (`c19b406a…`).
Outputs: `branch_analysis_v1/`, `branch_analysis_v2/` and
`rhs_branch_cluster_v1/` under the same evidence root. `v1` used the sign of
`yp`; `v2` uses the exact upstream rule `h*yp >= 0`. Both readbacks are
byte-identical (`b9735b56…`), so no capture hit an underflow edge case. All
input bytes were rehashed after reading and are unchanged.

## Mechanism in the finite-difference code

Pinned OpenModelica 1.27.1 `jacA_numColored` perturbs column *i* by
`+δ` when `h*yprime[i] >= 0` and by `−δ` otherwise
(`outputs/wet_native_line_20261029/upstream_1_27_1/dassl.c`). Where the
right-hand side has a kink, the two directions measure different one-sided
derivatives. At the at-rest initial state, many `yprime` entries are numerical
zeros, so their sign is effectively round-off.

## Findings

1. **Matrix variability is branch selection, not noise.** Sixteen state columns
   carry entries above 1e3 in one capture that are exactly 0.0 in another
   (values up to 2.3e10). In all 6 captured matrices (2 runs × 3), the large-entry
   support of each of the 16 columns is fully determined by the perturbation
   sign. The largest |yp| among them is 7.4e-13.
2. **Excluding those 16 columns, the matrices agree.** Unscaled relative
   Frobenius differences between consecutive captures:

   | Run | Pair | All columns | Excluding branch columns |
   |---|---|---|---|
   | baseline | 1→2 | 1.78e-2 | 5.6e-12 |
   | baseline | 2→3 | 1.79e-2 | 2.0e-6 |
   | nominal floor | 1→2 | 2.57e-2 | 4.4e-8 |
   | nominal floor | 2→3 | 2.58e-2 | 2.0e-6 |

3. **The branch columns** are the two line-feed actuator states
   (`stockFeed/waterFeed.drive.internalPosition`), mover-volume and adjacent pipe
   pressures across the recirculation pump and both supply pumps, the
   `waterFeed/stockFeed` retained-pipe outlet pressures, both mixing-vessel levels
   and both raw-tank levels/temperatures. The actuator kink is confirmed in
   source: `CPSProcess.Actuator` sets
   `position = noEvent(max(0, min(1, internalPosition)))`, and the drives start
   exactly at 0. The element that owns the other kinks is **not yet attributed**.
   The MSL `ValveIncompressible(checkValve=true)` in the pump discharge uses
   `regRoot2(dp, dp_turbulent, 1, 0, use_yd0=true, yd0=0)`, which is C1 with zero
   slope at Δp = 0. So the check valve alone does not explain a one-sided
   derivative at Δp = 0. Zero-speed Buildings mover characteristics, upwind
   stream selection at zero flow and hydrostatic `max(0, …)` port terms remain
   candidates.
4. **The nominal-floor candidate fixes a different, smaller defect.** At the
   identical first capture (same `y`, `yp`), it changes the matrix by 7.8e-13
   relative. Five zero-flow pipe-momentum diagonals change from exactly 0 to
   −0.449, and three suction diagonals change by about 17 %. These are friction
   terms that the baseline step size loses to round-off. The candidate does
   not touch the branch columns and does not change the retry structure below.
   It remains opt-in and unpromoted.
5. **Solver work is dominated by retries near a branch.** In both runs, 850/838
   of the first 1000 callbacks are numerical-Jacobian evaluations (19-colour
   bursts). After a normal start-up with step doubling, DASSL backtracks first at
   call 553 (t = 0.06587 s). It then performs 20 retry Jacobian bursts, and 447
   calls (44.7 %) are spent between t ≈ 0.0646 and 0.0696 s. Across Newton
   iterates in that region, the recirculation mover-minus-pipe pressure
   difference changes sign 14 (baseline) and 9 (floor) times, within
   −1.75…+0.038 Pa. The downstream pressure derivative has a median magnitude
   of 2.4e4 / 2.2e4 Pa/s when the mover side is higher, against 234 / 214 Pa/s
   otherwise. The water-pump pair also oscillates around zero (±4e-3 Pa)
   without a comparable derivative asymmetry. The stock-pump pair stays at
   exactly 0 Pa.

## What this supports and what stays open

Supported, within the first 1000 callbacks and 3 matrices of an idle 0.1 s
probe:

- The large inter-call Jacobian differences are one-sided finite differences at
  RHS kinks. The side is chosen by the sign of a numerically zero `yp`.
- The nominal-floor candidate does not address this. Promoting it as a
  start-up fix is not justified.
- Early solver effort is dominated by retries while Newton iterates switch
  sides of the recirculation branch.

Not established:

- Whether the same mechanism dominates the 2.5 s coupled prefix
  (`line_input_pilot_v5`), the 1e-10 idle timeout (`legacy_idle_refactor_v1`,
  0.7 s) or any 20 s endpoint. Only the first ~0.07 s was instrumented.
- Which library equation creates the recirculation and supply-pump kinks.
- Any physical interpretation. These are solver trial points, not valve
  cycling, validated poles or attack effects. No physical pass, no repaired
  endpoint and no change to the frozen limits (mass 1e-5 kg, tracer 1e-10 kg,
  energy 5 J, pressure 5 Pa, flow 1e-4 kg/s).

## Counter-only diagnostic result (run 1 Nov 2026)

The step proposed below was approved by the PI, frozen in RKA before launch
(`jrn_01M6CWRKA979DKS85K44DPF6ZA`) and run once. Evidence root:
`outputs/wet_native_branch_20261101/`.

| Item | Identity / outcome |
|---|---|
| `bridge_counter_v1` | Retained failed strict compile (`fail()` used before its declaration); not a run |
| `bridge_counter_v2` | Source `eb89d509…`, artifact `83536024…`, strict `-Werror` compile passed |
| `counter_probe_v1` | Retained environment failure: wrong interpreter (no `asyncua`); failed before any native process, no data |
| `counter_probe_v2` | Same frozen sources; OPC UA client runtime; 1.0 s reached in 80.9 s wall, graceful close, final snapshot complete |
| `counter_analysis_v2` | Reader `setup/analyze_native_branch_counters.py` (`f53ed2cd…`), readback `696d27d2…`; inputs unchanged |

The counter is env-gated in the existing diagnostic bridge. It records only
per-0.1 s callback, context, burst and retry counts, plus sign changes, min and
max of five signals. It records no state vectors and adds no evaluations or
writes. Model, tolerance and inputs were unchanged (idle line, no commands, no
nominal floor).

**Verdict by the frozen criteria: support.**

| Quantity (idle, 0–1 s) | Value |
|---|---|
| Callbacks / share in numerical-Jacobian context | 916,920 / 83.2 % |
| Retry bursts / after 0.07 s | 30,627 / 30,237 (first at 0.07008 s) |
| Callbacks in windows with a recirculation sign change | 99.9998 % |
| DASSL steps, mean step | 78,090, 12.8 µs |
| Jacobian evaluations; error-test / convergence-test failures | 40,160; 3,979 / 10,607 |
| State / time events | 0 / 0 |
| Native time in Jacobian evaluation | 49.9 s of 73.7 s |
| Wall per public 0.1 s step | 3.0–17.7 s (heaviest 0.7–1.0 s) |

Qualifiers that bound this result:

- **The window test is coarse.** The recirculation pair changes sign in every
  window (62–2,715 times; about 90 % of ODE iterates on the mover-high side;
  trial range −339…+0.94 Pa). The water-pump pair does too (242–2,602;
  −41…+0.62 Pa). The stock-pump pair stays at exactly 0 Pa, and the actuator
  states flip only 0–54 times. The result supports solver iterates
  persistently straddling zero-flow branches. It does not single out the
  recirculation path.
- **The plant is essentially at rest.** At the accepted 0.1 s outputs,
  recirculation Δp is −3.7e-3…+4.1e-3 Pa and the check-valve flows are
  0…3.6e-7 kg/s. Large excursions are trial iterates, not physical
  oscillation.
- **This is association, not causal proof.** A causal test needs an
  intervention on the branch construct or a branch-consistent Jacobian.
- At this rate a 20 s idle horizon needs about 25 minutes of wall time, which
  is consistent with the earlier 180 s censoring.

No physical bound, source model or tolerance changed, and no gate passed.

## Kink attribution in the generated code

Static reading of the retained generated C for `line_input_build_v2` (no
compile or run). File and line references are under `retained_runtime/`;
"main" is `CPSNativeLine.FeedLineInput.c`.

- **Check valves (all non-actuator branch columns).** Every one goes through
  the MSL check-valve law
  `regRoot2(dp, dp_small, 1.0, 0.0, use_yd0=true, yd0=0.0)` with
  `dp_small = system.dp_small = 1 Pa`.
  - For Δp < 0 the flow is exactly 0.0, bitwise.
  - For 0 ≤ Δp < 1 Pa, ṁ = Av√ρ·(2.5ξ² − 1.5ξ³) with ξ = Δp/1 Pa.
  - The function is C1 with zero slope at 0. A forward difference, however,
    measures a step-dependent secant (2.5·Av√ρ·δ) on the opening side and
    exactly 0 on the other.
  - Recirculation example: equation 7197 in `_02nls.c:10284` (spot-checked),
    inside NLS 7202 with tearing variable `dischargeCheck.port_a.p`.
  - The same construct appears in the supply-pump discharge checks
    (`_02nls.c:8324/8990`), the feed checks (`9745/9242`) and the raw-tank
    bypass checks (`8060/8726`). Those last checks are reached from level and
    ρ(T) through hydrostatic heads; their `max(0, level − 0.005)` is far from
    its kink.
- **Actuators (columns 50, 108).** `position = fmax(0, fmin(1, internalPosition))`
  (main:22642–22659, 21824–21836; spot-checked) is a true kink at the start
  value 0. Its FD entry (~2e10) does not scale with the step.
- **Ruled out at rest.** Zero-speed Buildings mover curves (∝ r_N², exactly 0
  with zero slope) and the filter `regRoot`, which is smooth. Upwind and
  `semiLinear` terms are either multiplied by the one-sided flow or feed no
  derivative.
- **Quantitative cross-check (verified on the captured matrix).**
  - The derivative of the circulation-pipe pressure with respect to the
    circulation momentum state is G = 7.939e10 Pa/s per kg/s.
  - Av√ρ = 0.12/regRoot(200, 1) = 8.485e-3.
  - With DASSL's actual step δ = √eps·|p| = 1.494e-3 Pa, the predicted
    recirculation entry 2.5·Av√ρ·G·δ is 2.517e6. The observed entry is
    2.511e6, so the implied step 1.491e-3 Pa is 0.2 % from the actual one.
  - The large pressure-pair entries are therefore secants of the
    regularization polynomial, not true derivatives (the true value at
    Δp = 0 is 0 on both sides).
- **Implication (inferred).**
  - Within 0–1 Pa the local flow gain rises from 0 to Av√ρ·1.39/Pa. Through
    G that is up to about 9e8 s⁻¹ of local stiffness. Below 0 Pa the gain is
    exactly 0.
  - Solver iterates moving by more than 1 Pa therefore cross between a
    zero-gain branch and a very stiff branch. This is consistent with the
    convergence failures, the Jacobian refreshes and the 12.8 µs mean step.
  - The same check-and-filter block is the one the 1.27.1 symbolic-Jacobian
    generator rejected (`WET_JACOBIAN_AND_FMI_DIAGNOSIS_20261029_EN.md`).
  - Three of the four FMI/CVODE water-source runs also failed at about 0.069–0.072 s,
    which matches the retry onset here. That cross-backend match is an
    inference, not a demonstrated common cause.

## Decision required before any remedy

Every remedy changes the low-Δp flow law or the process design, so each is a
physical-model revision that needs PI approval, parameter provenance, a new
model identity and the 20 s idle/source equivalence checks at unchanged
frozen bounds.

1. **Replace the MSL check valves with Buildings 14
   `FixedResistances.CheckValve` (recommended for a first A/B).** It has a
   `smooth(2)` law, declared leakage `l` (library default 0.001 of Kv) and a
   closing pressure, so there is no exactly-zero branch at rest. Leakage is a
   real, declared reverse path and must enter the ledger.
2. **Keep MSL valves and widen their regularization band** (`dp_small`, or
   `use_Re`). This is smaller in scope, but the exactly-zero reverse branch
   remains and the secant only shrinks.
3. **Add a cracking-pressure valve**, so that an off pump sits firmly inside a
   smooth closed region. This needs a custom component and supplier data.
4. **Re-examine which check paths the process actually needs.** For example,
   is the recirculation discharge check required?

A separate small revision is a smooth actuator saturation, or starting
actuators strictly inside (0, 1).

No solver-only fix is available without new evidence. The symbolic Jacobian
is rejected for this block, and the nominal floor does not address it.

## Smooth check-valve A/B (PI choice: Buildings CheckValve)

The PI chose option 1 (RKA `jrn_01M6CZZADSVS8N6JHQM19830WZ`). The A/B was
preregistered (`jrn_01M6CZZB119E6PF5JD79YRT0K5`) before any run. Evidence root:
`outputs/wet_native_checkvalve_20261101/`.

**Candidate identity.**
- `models/materialflow/CPSWetSmoothCheck.mo` (`a727d7e0…`) replaces only the 10
  MSL check sites with `Buildings.Fluid.FixedResistances.CheckValve`: 3 pump
  discharge checks (water, stock, recirculation), 5 line transfer checks
  (`waterFeed`, `stockFeed`, `toReactor`, `toBuffer`, `toReceiver`) and 2 bypass
  checks. (An earlier version of this note and the Stage 1/2 RKA notes said 7;
  the compiled init XML lists 10 sites.)
- Same `m_flow_nominal` and `dpValve_nominal = 200 Pa`.
- Leakage `l = 0.001` and `dpValve_closing = 100 Pa` are Buildings library
  defaults, not supplier data.
- Control valves are unchanged. The state set (200 states, same order) and the
  10 inputs are unchanged.

**Original sources stay behavior-neutral.** The original sources gained only
default-preserving replaceable hooks. A default rebuild
(`default_line_input_build_v1`) is generated-model identical to the baseline
`line_input_build_v2`: 14,291 equations, and variables and XML starts match
when source positions are ignored (`setup/compare_native_builds.py`).

**Stage 1 (idle 0–1 s, same counter probe and bridge): support.**

| | Baseline | Candidate |
|---|---:|---:|
| Callbacks | 916,920 | 124,598 (×7.4 fewer) |
| Retry bursts after 0.07 s | 30,237 | 1,475 (×20.5 fewer) |
| DASSL steps / Jacobian evaluations | 78,090 / 40,160 | 44,268 / 3,359 |
| Error-test / convergence failures | 3,979 / 10,607 | 1,727 / 155 |
| Wall time for 1 s | 80.9 s | 21.5 s |

**Stage 2 (fixed programme: supply pumps 0.8 at 1 s, water inlet at 2 s, stock
inlet at 10 s).**
- **Native run:** `line_pilot_v1` completed 20.0 s in 99.2 s of wall time with
  exit code 0. All three receipts were consumed at 1, 2 and 10 s.
- **Offline reference:** the candidate reference `line_reference_v1` completed
  20 s.
- **Gate audit:** the unchanged `setup/audit_native_line_readback.py` reports
  `source_line_input_gate_passed = true`.

| Check | Result | Frozen limit |
|---|---|---|
| Rows / end | 201 / 20.0 s, public = native, no incomplete tail | complete |
| Balances (M, T, E) | 2.6e-11 kg, 1.2e-17 kg, 5.5e-5 J | 1e-5 kg, 1e-10 kg, 5 J |
| Native vs candidate reference (M, T, E, P, flow) | 5.0e-8 kg, 7.0e-14 kg, 5.2e-3 J, 0.050 Pa, 2.6e-7 kg/s | 1e-5, 1e-10, 5, 5, 1e-4 |
| Feed movement | water 2.03 kg; stock 1.11 kg with 2.18e-6 kg tracer | measurable |

**Physics-change disclosure.** Over the common 0–2.5 s prefix
(`setup/compare_native_line_prefix.py`), the candidate differs from the
baseline beyond the frozen limits:

- mass 5.6e-5 kg (`mix2`);
- energy 5.8 J;
- pressure 29 Pa (`stock.pressure`).

Tracer and flow stay inside their limits. This is a declared physics revision,
not an equivalent replacement. Reverse leakage through the new checks peaks at
1.0e-7 kg/s on the recirculation check and stays at or below 3.5e-10 kg/s at
every other site.

**Scope.** This is the first complete native source-to-line 20 s
input/reference gate, and it holds for this candidate identity only.
Still open:

- adopting the candidate as the default;
- provenance or sensitivity for `l` and the closing pressure;
- the remaining stiffness (mean step about 59 µs);
- active recipe, thermal, CIP, packaging and control integration;
- all G0–G7 gates.

## Proposed next bounded step (run as above)

Preregister one counter-only passive diagnostic of the same frozen build
(`line_input_build_v2`, no commanded inputs, baseline tolerance, no nominal
floor), 0 → 1.0 s, 120 s wall cap, fresh output directory. For each 0.1 s
window, record counts only:

- callbacks by context;
- Jacobian bursts and retry bursts;
- sign changes among iterates for the three mover/pipe pairs and the two
  actuator states.

Do not store full state vectors.

- **Support:** retry bursts recur after 0.07 s, and at least 50 % of callbacks
  fall in windows with recirculation-pair sign changes.
- **Refute:** retries vanish after the first cluster, or fewer than 20 % of
  callbacks coincide with branch sign changes.
- **Inconclusive:** the process fails or is censored before 0.5 s.

In parallel, and without simulation, attribute the recirculation kink in the
generated equations for `der(line[1].circulation.pipe.mediums[1].p)`.

Any later remedy that alters physics, for example a justified check-valve
cracking pressure, a smooth actuator saturation or a zero-flow regularization
change, is a physical-model revision. It needs parameter provenance, a new
model identity and the existing 20 s idle/source equivalence checks before line
admission. A solver-only workaround must leave physical bounds unchanged and
must not be inferred from speed alone.

## Check-valve parameter sensitivity (1–2 November 2026)

The PI chose to run a sensitivity check before deciding whether the candidate
becomes the default. The design was preregistered before any variant ran
(`jrn_01M6D803M4M7JP5Q53PKNATWVC`). Evidence root:
`outputs/wet_native_checkvalve_sensitivity_20261101/`.

**Variants.** Each variant changes one library default at all ten check sites:

| Variant | Leakage `l` | `dpValve_closing` |
|---|---:|---:|
| LeakLow | 1e-4 | 100 Pa |
| LeakHigh | 1e-2 | 100 Pa |
| CloseLow | 1e-3 | 50 Pa |
| CloseHigh | 1e-3 | 150 Pa |
| Candidate default | 1e-3 | 100 Pa |

- **v1 failed (retained).** `CPSWetSmoothCheckSensitivity.mo` v1
  (`c652361d…`) used package-constant modifiers. All eight builds (`*_v1`)
  flattened but failed OpenModelica 1.27.1 SimCode with `Internal error
  createModelInfo failed`. No probe or pilot ran.
- **v2 approach.** v2 (`c00f6e8b…`) sets component modifiers on the ten check
  instances. `CPSWetSmoothCheck.mo` is unchanged.
- **Structure check.** Against the candidate, the only added variables are
  `checkLeakage` and `checkClosing`. The model has 20 more equations: one
  parameter binding per parameter at each of the ten sites.
- **Parameter check.** The reader `setup/summarize_smoothcheck_sensitivity.py`
  resolves each site through its binding equation and confirms that every
  variant compiled with the declared values.

**Per-variant procedure.** Each variant ran the same steps as the candidate, in
sequence, with one native owner at a time:
1. a bounded build at rtol 1e-9;
2. the idle 1 s counter probe, with the unchanged `bridge_counter_v2`;
3. the 20 s fixed-programme pilot (`input_bridge_build_v4`);
4. an offline variant reference;
5. the unchanged Stage 1 comparison, gate audit and prefix-disclosure readers.

**Verdict: robust.** All four variants are Stage 1 *support*, and all four pass
`source_line_input_gate_passed`. The summary readback is
`summary_v2/readback.json` (`11ebeffb…`).

| Variant | Stage 1 callbacks / late retries | 20 s pilot wall | DASSL steps / Jacobians / conv. failures | Max diff vs candidate default, 0–20 s (M, E, P) |
|---|---|---:|---|---|
| Baseline (MSL) | 916,920 / 30,237 | did not reach 20 s | — | — |
| Default (`l` 1e-3, 100 Pa) | 124,598 / 1,475 | 99.2 s | 336,150 / 13,378 / 248 | — |
| LeakLow | 86,083 / 325 | 123.2 s | 508,648 / 17,447 / 147 | 4.5e-7 kg, 0.047 J, 0.035 Pa |
| LeakHigh | 117,389 / 3,833 | 71.8 s | 271,606 / 10,884 / 1,265 | 4.2e-5 kg, 4.4 J, 0.25 Pa |
| CloseLow | 107,483 / 2,562 | 90.9 s | 340,684 / 14,744 / 416 | 5.1e-3 kg, 540 J, 14.8 Pa |
| CloseHigh | 139,857 / 890 | 73.7 s | 292,022 / 9,729 / 50 | 4.7e-3 kg, 488 J, 14.4 Pa |

Every variant passes the gate's own checks:
- balance residuals of at most 4.5e-11 kg, 2.6e-17 kg tracer and 1.3e-4 J;
- native-vs-reference differences of at most 5.1e-8 kg, 5.3e-3 J, 0.14 Pa and
  9.9e-8 kg/s.

**What the sensitivity shows.**
- **The solver benefit does not depend on the defaults.** Callbacks drop at
  least ×6.6 relative to the MSL baseline in every variant. The 20 s gate
  passes in every variant.
- **Leakage is physically minor over one decade.**
  - LeakLow stays inside every frozen limit against the default.
  - LeakHigh exceeds only the mass limit: 4.2e-5 kg in `mix1` at 17.6 s,
    about 0.002 % of 1.80 kg.
  - Lower leakage costs more DASSL steps (×1.5 at 1e-4).
- **The closing pressure changes the physics materially.**
  - ±50 Pa moves `line[1].mix1` mass by about 5 g at 13.7 s (0.37 % of
    1.40 kg). The energy shift is about 500 J, and `stock.pressure` moves by
    about 15 Pa.
  - These differences exceed the frozen M, T and E bounds and the P bound.
  - The 100 Pa default is a library convention (`dpValve_nominal/2`), not a
    measured cracking pressure. Fixing it from a declared valve specification
    should come before default adoption, because it decides the fill
    trajectory at the 0.4 % level.

**Still open.**
- the PI decision on default adoption;
- a provenance value for `dpValve_closing`, and a provenance value for
  leakage, which matters less;
- the remaining stiffness (default mean step about 59 µs over 20 s);
- every whole-testbed gate (G0–G7).

## Default adoption (2 November 2026)

The PI chose to adopt the candidate with the 100 Pa default and to disclose the
library defaults (reply: "Adopt 100 Pa, disclosed").

**What changed.**
- `sim/materialflow/line_channels.py`: `source_line_spec(smooth_check=None)` now
  resolves the single default line to `CPSWetSmoothCheck.FeedLineInput`.
  `smooth_check=False` selects the legacy `CPSNativeLine.FeedLineInput`.
- The default spec and hardware tables are identical to those in the plan of the
  passing gate run `line_pilot_v1`. Read channels are identical to the legacy
  model.
- `setup/run_native_line_pilot.py` and `setup/probe_native_branch_counters.py`
  accept `--msl-check` for the legacy line; `--smooth-check` is still accepted
  and now explicit.
- The frozen-baseline diagnostics are pinned to `smooth_check=False`:
  `probe_native_jacobians.py`, `probe_native_rhs_repeat.py` and
  `probe_native_alias_reads.py`.

**What did not change.**
- No Modelica source changed. `CPSNativeLine.FeedLineInput` keeps its
  generated-model identity, and `CPSWetSmoothCheck.mo` stays `a727d7e0…`.
- The dual-line and preopen wrappers keep the MSL checks. The candidate is
  scoped to one line.
- The builder profile `line-input` still names the legacy class; the adopted
  default builds with `smoothcheck-line-input`.

**Disclosure.**
- The default line is a declared physics revision against the MSL baseline.
  Over 0–2.5 s it differs by 5.6e-5 kg, 5.8 J and 29 Pa.
- Leakage `l = 1e-3` and `dpValve_closing = 100 Pa` (`dpValve_nominal/2`) are
  Buildings library defaults, not measured or supplier values.
- Closing pressure is the parameter that matters. ±50 Pa shifts the `mix1` fill
  by about 0.37 %. A future measured value requires a new model identity and a
  rerun of the 20 s gate.

## Dual-line extension (2 November 2026)

The PI chose to extend the smooth checks to the dual-line wrapper next (reply:
"Yes, dual line"). The gate was preregistered in RKA
(`jrn_01M6EH8GHFH7CZT492MB9KWMW8`) before any dual run.

**Evidence before the run.** The legacy MSL `CPSNativeLine.DualFeedLineInput`
had only been compiled (320 states) on 29 October. No dual run existed. The MSL
dual baseline was not run here, because the single-line MSL baseline never
reached 20 s. The Stage 1 counter A/B was not run either, because its
comparator is single-line.

**Candidate.** The new file
[`CPSWetSmoothCheckDual.mo`](../../models/materialflow/CPSWetSmoothCheckDual.mo)
(`0c7b7455…`) holds two models:
- `FeedLineInput` extends `CPSWetSmoothCheck.FeedLineInput(nLines=2)`. Every
  check site of both lines and both supplies uses the adopted Buildings check
  (`l` = 1e-3, 100 Pa).
- `FeedLineReference` applies the unchanged single-line schedule to both lines.
  The pumps go to 0.8 at 1 s, both water inlets open at 2 s and both stock
  inlets at 10 s, with epochs 1/2/3.

No existing Modelica file changed. The spec selects the candidate only with
`source_line_spec(2, smooth_check=True)`. The dual default stays the legacy
model until a separate adoption decision.

**Tool changes.**
- `run_native_line_pilot.py --lines 2` applies the same three ticks (10, 20,
  100) to every line.
- `audit_native_line_readback.py --lines 2` compares flows and transfers over
  both lines and requires water, stock and tracer movement on each line. On the
  passed single-line gate, the edited reader gives a readback identical to the
  original `gate_audit_v1`.

**Retained failure.** The first build attempt, `dual_line_input_build_v1`,
exited in 0.4 s. Its WSL work directory name collided with the 29 October
legacy dual build of the same name. That directory was left untouched. The build
was rerun as `smoothcheck_dual_line_input_build_v1`; the reference run was
unaffected and not repeated.

**Result: the gate passes.** Evidence is in
`outputs/wet_native_dualline_20261102/` (`dual_gate_audit_v1/readback.json`,
`d2c4d748…`).

| Check | Dual line | Single default (`line_pilot_v1`) |
|---|---:|---:|
| Rows / end time | 201 / 20.0 s | 201 / 20.0 s |
| Pilot wall | 146.4 s | 99.2 s |
| DASSL steps | 368,352 | 336,150 |
| Jacobian evaluations | 8,019 | 13,378 |
| Prefix M / T / E residual | 1.5e-10 kg / 1.2e-17 kg / 1.8e-4 J | ≤ 4.5e-11 kg / 2.6e-17 kg / 1.3e-4 J |
| Native vs reference M / T / E / P / flow | 3.1e-8 kg / 2.4e-14 kg / 3.2e-3 J / 0.050 Pa / 6.8e-8 kg/s | ≤ 5.1e-8 kg / — / 5.3e-3 J / 0.14 Pa / 9.9e-8 kg/s |
| Receipts consumed | 3 of 3 | 3 of 3 |
| Public/native mismatches | 0 | 0 |

The build took 39 s; the offline reference took 297 s of its 300 s budget.

**Physical observations.** These are not gate criteria.
- Each line receives 1.3582 kg of water and 0.7482 kg of stock, carrying
  1.446e-6 kg of tracer, over 0–20 s. The two lines agree to 4e-11 kg.
- The single default line receives 2.032 kg of water and 1.113 kg of stock. The
  shared supplies split, so each dual line gets about 67 % of the single-line
  feed, and the dual total is about 134 % of it.
- The mean step is 54 µs, similar to the single line's 59 µs. Residual
  stiffness is therefore not specific to one line.

**Scope.** This is a 20 s cold source-to-line input/reference gate for two
symmetric lines on an identical schedule. It does not cover:
- staggered or asymmetric commands, or protection activation;
- recipe completion, thermal, CIP, packaging, PLC/ROS2 or sustained campaigns;
- any whole-testbed gate (G0–G7).

Whether the dual default switches to this candidate is a separate PI decision.

### Dual default adoption (2 November 2026)

The PI adopted the candidate as the dual-line default (reply: "Adopt dual
default"; RKA `jrn_01M6EQH4A0AH4GYG21XB1VM0M8`).

- `source_line_spec(2)` now resolves to `CPSWetSmoothCheckDual.FeedLineInput`.
  Its spec and hardware tables are identical to the plan of the passing run
  `dual_line_pilot_v1`, and its read channels are identical to the legacy dual
  model.
- `smooth_check=False` / `--msl-check` still selects the legacy
  `CPSNativeLine.DualFeedLineInput`.
- The preopen wrapper remains MSL, and the single-line default is unchanged.
- No Modelica source changed, and no new simulation was needed.
- The builder profile `dual-line-input` still names the legacy class; the
  adopted default builds with `smoothcheck-dual-line-input`.

The same disclosure as the single-line adoption applies. The check parameters
are Buildings library defaults, not measured values. The dual default has no
MSL dual run to compare against.
