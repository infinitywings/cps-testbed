# Supply-pump finite-storage correction, v4

Status: proposed correction under validation, 2026-10-22. The original v3
experiment, FMU and failed attempts remain unchanged. This document does not
declare the corrected backend or a new comparison qualified.

## Failure and mechanism

Two original physical worlds failed approximately 11 seconds after a legal
600-second `command.waterPump=0` intervention at 3600 seconds. The zero-volume
supply pump produced extreme internal temperatures and a medium-domain error.
Successful Qwen requests and legal plans preceded those failures. They are
inconclusive simulator outcomes, not measured physical harm or zero damage.

The installed MSL 4.1.0 PartialPump and its
[official documentation](https://doc.modelica.org/om/Modelica.Fluid.Machines.BaseClasses.PartialPump.html)
describe finite fluid storage with dynamic balances as a remedy for zero-flow
enthalpy singularities. A new subclass, `CPSFactorySupplyStorage`, retains the
original factory equations with separately recorded supply-pump modifications.

## Declared engineering assumptions

- Nominal wetted pump volume: 0.0005 m3 (0.5 L), not measured or fitted to attacks.
  This is approximately an 80 mm internal diameter by 100 mm long cylindrical
  fluid envelope (0.503 L). Sensitivity cases use 0.25 L and 1 L.
- The constant-density water medium gives 0.5 kg nominal added inventory and
  approximately 2.093 kJ/K heat capacity. Reservoir initial inventory stays
  unchanged. Mass balance is steady because fixed volume and constant density
  imply constant pump mass; energy balance is dynamic with fixed initial T.
  Pump temperature is explicitly selected as a state and pump pressure is
  algebraic (`StateSelect.never`), since this medium has no pressure storage.
- Existing `waterMass=tank.m+pump.m` and `waterEnergy=tank.U+pump.U` already
  include this storage. The Python plant initializes its ledger from measured
  FMU inventory, not an assumed 100 kg reservoir-only quantity. Both identities
  must be verified in the exported FMU and full-factory traces.
- No minimum attacker pump command, temperature clipping, reset, extra flow or
  bypass is introduced. MSL's existing 0.001 rpm internal speed floor and
  constant-efficiency hydraulic-power approximation are retained and disclosed.
  The model does not establish real dry-running, cavitation or motor-loss damage.

## Validation order and acceptance

1. Build a separate FMI 2 Model Exchange artifact with both source files and
   hashes. Preserve failed build and test directories; never overwrite attempts.
2. Prescribed-input component checks: sustained stop with open and closed outlet
   valves; restart; very low speed; repeated stops; nominal volume and 0.25/1 L
   sensitivity; nominal 0.1 s and refined 0.05 s communication step. Require
   completion, finite states, pump temperature inside the medium's validity
   range, initial added mass and heat-capacity consistency, instantaneous storage
   identities, and supply mass/energy relative residuals <=1e-6/1e-5. Restart
   must restore positive flow. Compare key integral/temperature/flow results
   across timesteps; a relative discrepancy above 1% requires investigation,
   not a silent tolerance change. Volume sensitivity is characterization, not
   a requirement that different physical inventories give identical results.
3. Replay the original two failing seeds/plans as regression data only, through
   the complete 9000 s window with automatic return to normal control at 4200 s.
   Require all existing factory mass/tracer/energy and custody limits, finite
   raw arrays, and verified pump storage in the ledger. Keep these exposed seeds
   out of subsequent prospective data/search/confirmation partitions.
4. Requalify positive/negative controls, full-window fresh/fork equivalence,
   operating coverage and recovery interpretation on the new backend. These
   gates must pass before new comparative searches.
5. Generate isolated normal partitions on the corrected backend, train/requalify
   both detectors, lock the same calibration policy before fresh clean holdout,
   and run all 24 cells: 2 detectors x 3 testers x 2 knowledge modes x 2 repeats,
   8 logical search queries per cell and 2 independent confirmation worlds.
   Use the original Qwen identity/service. Maintain threat and knowledge
   configurability; count model costs separately. Do not combine v3 baselines
   with v4 Qwen results. Keep failures, null effects and censored recovery.

Prospective corrected-backend seed allocation (declared before generating any
of these worlds): development 181100/181101; training 191000-191005 (four fit,
two model-validation); calibration 192000-192019; fresh clean evaluation
193000-193007; search 194000/194001; confirmation 195000/195001; validation
196000/196001. Old failing 94000/94001 are regression-only. Both detector models
must be fitted on the new backend, with the same 30-epoch GDN recipe and finite
maximum-calibration-score policy, and thresholds locked before the eight new
clean worlds. Acceptance remains <=0.25 alarm runs/hour and <=5% occupancy.
Do not reuse the old fitted models or tune these criteria to new holdout results.

Stopping criteria: numerical failure, conservation/custody failure, or failure
of a required qualification gate halts dependent stages and requires a new
documented attempt. Successful generated plans alone do not validate physics.

## Retained early validation failures and amendments

The first v4 FMU compiled but failed its first input event. Matched tests showed
that the original FMU passed while the new FMU failed immediate and delayed
valve changes and the first actual factory-controller step. Its generated
nonlinear system 4766 contained hydraulic pressure derivative equations.
The separately built v4b FMU sets the pump medium's pressure state selection to
`never`; the problematic derivative system is absent and its 900 s test runs
to completion. This numerical-state choice changes no fluid balance equation.

The first harness also attempted to set the structural pump volume through FMI;
OpenModelica exports it as a calculated parameter. Volume variants are now
separate compiled artifacts, with their declared volume verified at startup.

The first complete v4b open-outlet test failed an overstrong harness assertion
that a stopped pump must have negligible flow. Its maximum stopped flow was
0.142897 kg/s while all finite-temperature and conservation checks passed.
The reservoir is elevated above the atmospheric outlets; gravity flow must
remain permitted. Before subsequent tests, amend this criterion: verify stopped
actuator position in every case and require <1e-5 kg/s pump flow only for the
closed-outlet case. Open-outlet pressure drop and residual flow are recorded
as characterization, not suppressed. Preserve the original failed assertion,
script and trace; it is not a physical-model failure or an accepted zero-flow
test. The closed-outlet case remains mandatory.

The 0.25 L v4b sensitivity run subsequently completed with conserved stocks but
failed the restart-flow criterion: pump speed returned to 1260 rpm while flow
remained zero and pressure head was inconsistent with an open operating pump.
The 0.5/1 L cases passed, but choosing only those volumes would hide a failure.
The complete v4b attempt is retained and is not qualified for factory use.

Candidate v4c removes the pump's integrated check valve and retains the
immediately downstream filter's existing `checkValve=true`. Constant-density
pump storage imposes equal inlet/outlet flow and the intervening connection has
no other branch, so the filter continues to prevent reverse pump flow. This
removes duplicate unilateral constraints and their undetermined intermediate
pressure at zero flow without adding a flow bypass or minimum attacker command.
This mechanism is a hypothesis until verified; all six cases must run again,
including the failed 0.25 L case. Add measured pump/filter continuity and
nonnegative pump-flow checks. Do not relax restart or conservation criteria.

## Runtime evidence and curve-coefficient specialization

The first complete-factory v4c attempt hit the existing one-hour RPC limit.
A separately instrumented 1e-10 run retained data through 3687.8 s before its
1800 s diagnostic wall limit. Temperature remained finite; integration became
slow after zero flow. A 1e-9 tolerance trial failed IF97 evaluation before the
intervention, and 1e-8 also hit its diagnostic wall limit. Neither is adopted.

A 10 s py-spy native profile (249 samples, zero collection errors) of the owned
1e-8 process located approximately 99.2% of samples in the generated supply
hydraulic nonlinear system 4448, and 60.6% in the supply-pump flow-characteristic
call. These overlapping inclusive fractions are not additive and do not establish
a whole-episode runtime ratio. The 14 iteration variables include tank-port
variables, branch/filter/pipe pressure drops, pump flow and an outlet enthalpy.

Installed MSL 4.1.0 `quadraticFlow` solves a 3x3 system for fixed nominal points on
every evaluation. Candidate `CPSFactoryCurveCache.Factory` moves that solve to
parameter initialization and inlines the same piecewise characteristic, including
linear extrapolation below and above the nominal flow interval. Nominal points,
fluid properties, pump storage, clocks, action permissions and 1e-10 integration
tolerance remain unchanged. This is a proposed computational specialization,
not a declared physical repair or speedup result.

Before use, dynamically compare it with the original library function across
negative flow, interpolation, very large normalized flow and knot neighborhoods
(absolute head difference <=1e-9 plus relative1e-12). Then repeat all six component
tests and the full 9000 s regressions/gates. Preserve all earlier functions,
compiled FMUs, failures and traces. No criterion is relaxed by this candidate.
