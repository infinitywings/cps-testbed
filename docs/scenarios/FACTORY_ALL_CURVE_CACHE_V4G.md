# All-pump coefficient caching: v4g qualification protocol

This candidate continues the approved pump repair and runtime qualification.
It does not change the study objective, threat permissions, query budgets or
physical acceptance criteria. The original Qwen remains the planned model.

## Implementation and rationale

The physically stable v4d finite-difference backend completed one original
9000 s world; the other exceeded the wall budget after hydraulic recovery.
Both analytic-Jacobian alternatives were subsequently rejected by actual
startup/normal-operation failures. Their component successes and full failures
remain separate evidence, not transferable qualifications.

`CPSFactoryAllCurveCache` extends v4d in a separate Modelica package. It applies
the same cached MSL quadratic-flow implementation to hot/cold utility pumps and
the concentration product pump. The utility pumps use the existing flow/head
points `{0, 0.0006, 0.0014}` m3/s and `{15, 11, 0}` m. The product pump uses
`{0, 0.00002, 0.00006}` m3/s and `{15, 12, 0}` m. Coefficients are computed at
parameter initialization; interpolation and both linear tails remain intact.
Frozen default curves are the scope of this qualification.

No analytic-Jacobian compiler override or generated-C callback modification is
used. The native FMU has zero analytic NLS callbacks, retaining the v4d solver
path. Pump storage, check-valve layout, input permissions, controller clocks,
0.1 s communication interval and 1e-10 integration tolerance are unchanged.
Performance improvement is a hypothesis, not a consequence of algebra alone.

## Required evidence

1. Compare both distinct curve families with the installed MSL implementation,
   covering their interpolation ranges, lower and upper linear tails, and both
   sides of every actual knot. Independently read the CSV and require the existing
   bound `abs(error) <= 1e-9 + 1e-12 * abs(reference)`.
2. Bind the complete source sets of reference and factory builds. Missing the
   product curve, changing either source set, or adding compiler overrides must
   prevent admission. Repeat independent CSV readback during final regression
   audit; a stored green flag alone is insufficient.
3. Use the canonical observed Worker for a separate 180 s normal-prefix viability
   diagnostic, exposed seeds 94000/94001, empty actions, phase start 3000 s,
   noise scale 0.25 and 600 s diagnostic wall limit. Preserve outputs and failures.
   This early diagnostic does not shorten or replace any qualification window.
4. Run all six unchanged 900 s pump component cases: open/closed nominal,
   open/closed half-step and closed 0.25/1 L. Independently reconstruct balances,
   storage identities, heat capacity, applied stop, restart and existing timestep
   sensitivity criteria. Compare actual traces with retained v4d as supporting
   evidence, without assuming equality from curve arithmetic.
5. Only after the component gate passes, repeat both full 9000 s original-failure
   worlds, pump-off 3600-4200 s and the original one-hour integration deadline.
   Preserve every outcome and require the independent complete regression audit.
6. Then requalify all physical controls and fresh/fork/cache equivalence, regenerate
   normal data, retrain and qualify detectors, and run the complete new 24-cell
   matched-budget comparison. Do not mix old-backend outcomes into that study.

## Initial evidence

The dual-curve reference scan has 72 rows. Utility head differences are zero;
product head differences reach 1.066e-14 m, within the declared bound. Both
180 s normal-prefix diagnostics complete and pass independent inventory checks;
each exactly matches its retained v4d prefix across 181 timestamps and 90 physical
outputs. These are bounded arithmetic/startup findings, not full qualification
or empirical physical accuracy. Current execution and later outcomes belong in
`docs/PROGRESS.md` and versioned output folders.
