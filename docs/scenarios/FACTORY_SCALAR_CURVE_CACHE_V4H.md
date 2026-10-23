# Scalar coefficient arguments: v4h diagnostic and qualification

Predeclaration: RKA `jrn_01M5K323DC745EEFFMQD4TJ3A5`. This continues the
conditional finite-difference/caching choice `dec_01M5K0D52VQ0PN18YSSSTZKM32`.
The v4g paired gate remains failed: one complete world, one 8438.9 s timeout.

## Change and limits

`CPSFactoryScalarCurveCache` extends the retained all-curve-cache factory in a
separate package. It passes the same three computed coefficients as scalar
arguments. The polynomial and both linear-tail expressions are unchanged.
An explicit non-inlined Modelica function is used; actual generated NLS callbacks
must remain zero. No physical parameter, storage, permission, solver tolerance,
controller clock, intervention window, study budget or deadline is changed.

Actual v4g generated C constructs coefficient arrays at nine nonlinear-equation
sites and uses generic array access in curve evaluation. Removing that work is
a performance hypothesis. Static source changes are not a measured speedup.

## Required checks

1. Dynamic comparison for both curve families against MSL and the vector-cached
   form, including interpolation, both tails and both sides of each actual knot.
   Retain the MSL arithmetic bound of 1e-9 + 1e-12 times reference magnitude;
   additionally require exact scalar/vector values in the independent readback.
2. Inspect generated FMU code: four scalar curve functions, no coefficient-array
   construction at their nonlinear call sites, and zero analytic NLS callbacks.
3. Repeat canonical observed 180 s normal-prefix diagnostics for exposed seeds
   94000/94001, with the existing settings and 600 s diagnostic wall bound.
   Snapshot the actual observer/preparer before launch. These are not full gates.
4. Run all six unchanged 900 s component cases, independently reconstruct their
   invariants and apply existing volume/timestep criteria. Compare raw traces
   without assuming full dynamic equality from curve arithmetic.
5. An exploratory serial timing pair may run the unchanged closed nominal harness
   first on retained v4g, then on v4h, with one BLAS/OMP thread and no other research
   simulations/builds running. Preserve both results and compare physical traces.
   One ordered pair on a shared workstation is not a general end-to-end speedup
   result and cannot replace physical qualification.
6. Only after component qualification, repeat both full 9000 s original-failure
   regressions with pump-off 3600-4200 s and the unchanged one-hour integration
   deadline. Then the original effect/replay, fresh-data/detector and complete
   matched-budget study requirements still apply.

All failed, incomplete and null outcomes remain preserved. Current progress and
outcomes belong in `docs/PROGRESS.md` and versioned output directories.
