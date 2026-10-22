# Factory nonlinear-solver callback isolation

This is a numerical diagnostic within the supply-pump repair mission. It does
not qualify a physical backend, detector, attack effect or performance gain.
RKA predeclaration: `jrn_01M5JVVDD38Y54B5B5C739KYVE`.

## Motivation

The v4d finite-storage, cached-curve backend completed the original seed 94000
through 9000 s, including hydraulic restart and independent final ledgers.
Seed 94001 recovered flow but exceeded the 3600 s wall limit at 6496.2 s.
Both terminal records are retained. The supply nonlinear block has 14 iteration
variables and no analytic Jacobian. Enabling OpenModelica's
`-d=forceNLSanalyticJacobian` produced the v4e FMU and 24 analytic callbacks, but
both nominal component cases failed at internal time 0.02630617 s, before the
first completed communication step and before the pump-off action.

## Controlled intervention

The parent is the retained v4e FMU, SHA256
`080382ab15c61fcdc3bc6f467a02d3a85e139973e0e98d144ee4f01d69c1bfa6`.
The helper `setup/diagnose_factory_nls_selection.py` rebuilds separate copies
using the packaged CMake project. It locates supply blocks from their iteration
variable names; compiler equation numbers are not stable identifiers.

| Variant | Enabled analytic callbacks | Role |
|---|---|---|
| all | All 24 | Unmodified source-rebuild control |
| none | None | Finite-difference control |
| supply | Three supply blocks | Supply-only intervention |
| other | The other 21 blocks | Complementary intervention |

For each disabled block, only `analyticalJacobianColumn`,
`initialAnalyticalJacobian`, and `jacobianIndex` registrations are changed to the
runtime's existing null/-1 values. The helper independently strips those fields
and checks that the remaining generated C is identical. Residual equations,
physical Modelica sources, FMI master, commands and solver tolerances are not
changed. Every build has a new output/work directory, parent/source/binary
hashes, an exact diff, compiler logs and a driver source snapshot.

## Startup probe and interpretation

Each FMU gets a fresh 10 s diagnostic with 0.1 s communication/max step and
relative tolerance 1e-10. Inputs and refill hysteresis (0.7/1.1 m) follow the
existing component harness. The initial state and every completed 0.1 s sample
are retained. This shortened diagnostic is explicitly not the 900 s component
qualification. A fresh v4d run supplies the reference under the same schedule.

Before attributing a failure to callback selection:

1. The all-callback rebuild must reproduce the original startup failure.
2. The no-callback rebuild must complete and agree with the fresh v4d reference
   for all saved physical outputs (atol 1e-8, rtol 1e-10, unchanged replay bounds).
3. Read the supply-only and complementary outcomes separately. Their pattern
   may localize the problem; success alone does not establish correctness of a
   particular generated derivative.

If either control fails, attribution is inconclusive. Preserve every build and
probe failure. No candidate can replace the backend on this evidence alone:
unchanged stop/restart, volume/timestep sensitivity, original full regressions,
effect/replay gates and fresh detector qualification remain required.

The first `all` build snapshot predates a pre-probe correction of the helper's
refill upper threshold to 1.1 m and automatic source-snapshot creation. No probe
used the draft 1.3 m value. Its original build driver bytes remain preserved;
all actual startup probes use the corrected, separately hash-bound driver.

## Reproduction

Run inside the isolated OpenModelica Linux environment from the project root:

```text
python setup/diagnose_factory_nls_selection.py build outputs/NEW/all --variant all
python setup/diagnose_factory_nls_selection.py probe outputs/NEW/startup_all --fmu outputs/NEW/all/ProcessNet.fmu
```

Use the other declared variant names in distinct directories. Set
`OPENBLAS_NUM_THREADS=1` and `OMP_NUM_THREADS=1` for probes. Existing attempts
are exclusive and must not be overwritten.

## Selective candidate and volume qualification

The completed startup controls reproduced the all-callback failure, while the
no-callback control exactly matched v4d for 101 rows and 90 physical outputs.
Supply-only failed and other-only completed. Other-only has small recorded
differences beyond the strict replay comparison bound in four outputs, so it is
not claimed to be exactly equivalent to v4d. This localizes the startup issue to
the supply callback group, not an identified derivative defect.

The other-only candidate proceeds through the unchanged component protocol.
For the original 0.25 L and 1 L sensitivity cases, compile the corresponding
`QuarterLitre` and `OneLitre` classes with the same analytic flag, then pass the
explicit parent FMU and SHA256 through `--parent` / `--parent-sha256`. The helper
requires the declared model classes and identical physical source hashes.

`setup/package_factory_nls_variant.py` creates a provenance-bound copy for
subsequent gates. It checks the entire FMU member set and all bytes against the
parent. Only the NLS callback-registration source and rebuilt binary may differ;
after stripping the three registration fields, the remaining C must be identical.
The selection must retain exactly the non-supply callbacks. Packaged manifests
bind the original Modelica build, selective rebuild, binary and packager source.
Successful packaging is not physical qualification.

Negative tests using separate altered copies rejected a changed residual equation,
missing modelDescription.xml and supply-only policy before creating a published
directory. No original FMU was modified. Evidence is in
`outputs/factory_nls_packaging_negative_checks_20261022`.
