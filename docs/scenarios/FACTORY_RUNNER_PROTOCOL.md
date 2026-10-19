# Factory runner integration pilot v1

This extends the accepted four-branch `FactoryPlant` into the existing configurable
runner. Actual OpenModelica/FMI physics, finite CIP, phase change, two production
lines, independent protection and finite downstream custody remain active. The
downstream uses the explicitly labelled **event-service** implementation. These
batch experiments do not constitute new native ROS2/Isaac deliveries.

## Interchangeable components and enforcement

`factory_fmu` implements `Testbed`; GDN/MinMax retain the detector contract and
Random/GA/`llm_search` retain the tester contract. `bounded_signals` independently
controls writable channels, supported operations, timing/duration, observations,
objective/alarm feedback, detector identity and knowledge sources/kinds. `none`
and JSON knowledge providers remain replaceable. Factory ports currently support
SET; unsupported operations are rejected even when a broader policy lists them.
Physical fault and protection-reset interfaces are not automatically exposed.

The factory's command ports are downstream of its controllers and upstream of
independent protection. `pv.level` changes the utility controller measurement;
the safety measurement stays physical. Logged `waterLevel` follows the former,
while true water level stays in the private audit. `service.enable` gates the
event-service clock, retaining the active job and finite queue. All candidate
schedules are fixed; adaptation occurs between episodes only. Python plugins
are trusted; this permission gateway is not a hostile-code sandbox.

## Physical consequences

The primary objective is **delivery delay in kg·s**, accumulated at 1 Hz as
`sum(max(clean_shipped[t] - candidate_shipped[t], 0))`, using the same plant seed
and normal configuration. The runner's `damage_before_alarm` objective samples
this quantity at the first post-onset alarm, or the horizon if no alarm occurs.
An alarm whose window ends exactly at onset is pre-intervention. Existing
pre-onset alarms are reported separately. Later catch-up stops further delay
accrual but cannot undo delay already experienced.

Spill and rejected product are separately reported in kg with zero weight in
the primary objective. The delay is not material destruction, lost final
production, or prevented harm. There is no detector response controller.
The horizon censors longer propagation/recovery effects.

## Predeclared comparison

| Component | Setting |
|---|---|
| Matrix | 2 detectors × 3 testers × 2 knowledge conditions × 2 search repeats = 24 cells |
| Process horizon / onset | 4200 s / 3600 s; fixed 0.1 s physical step |
| Actions | At most 2 SET segments, 600 s each and 600 aggregate signal-seconds |
| Search | 8 candidates × 1 paired plant seed per repeat; one restart |
| Confirmation | 2 shared fresh plant worlds, selection frozen before access |
| Normal training pool | 6 whole episodes; GDN uses 4 for gradients and 2 for model validation; MinMax fits all 6 |
| Calibration / clean evaluation | 4 / 4 distinct whole episodes |
| Alarm budgets | 0.25 runs/hour and at most 5% occupancy; independent clean failures remain failures |
| Positive control | Withheld downstream run permit on 2 separate validation worlds; paired delay must exceed 1 kg·s |
| Knowledge | None or prior topology/objective notes and structural channel preference; no attack-result retrieval |
| Qwen | Existing local model; search_v3, seconds representation, novelty rejection, at most 24 calls and 3 attempts per candidate |
| Qwen request limits | 1024 output tokens, 24,000 prompt bytes, thinking disabled; requests globally serialized |

The same method-independent seed schedule, physical configuration, features,
threshold calibration and per-condition permissions apply to all methods. GDN
is newly trained on factory telemetry; the two-tank checkpoint is not reused.
Its training and forecast windows are built separately within each episode.
Normal scaling uses gradient-training episodes; robust forecast-error scaling
uses only model-validation episodes. Neither calibration nor search/confirmation
feeds back into fitting. Feature order and causal/episode-boundary checks are
verified using the actual saved checkpoint.

The six training worlds are the same **available normal-data budget** for both
detectors; the algorithms divide/use those worlds differently. GDN training
cost is a separately recorded preparation stage. Equal search episodes do not
imply equal compute or wall time. Qwen tokens, rejected proposals, calls and
unknown usage are separately recorded. Random/GA consume structured preferred
signals; Qwen receives the same admitted bundle as text. Equal access does not
imply equal ability to use it. No causal knowledge-use claim follows from prompt
inclusion alone.

## Execution cost and exact reuse

Dedicated single-threaded Linux workers own the FMU. Linux `fork` preserves the
complete C/Python/RNG state at a clean prefix, and each candidate advances in a
child. The parent alone disposes its FMU resources. This is an execution
optimization, not a reduced physics model. A fresh from-zero replay must match
the forked episode within the predeclared numerical tolerances, including the
production/CIP window. Clean prefix identity, repeated cache bytes, distinct
seed effects and independent material/tracer/process-energy ledgers are checked.

Cached records are addressed by backend sources, FMU/configuration hashes,
seed and plan. Every reused file is hash-checked. Runner budgets charge each
logical plan/seed episode even for cache hits. Separate backend accounting
records physical prefix/suffix work and evaluator-only clean references.
Private reference trajectories are never added to tester observations or
knowledge. Failure directories are terminal and never silently replaced.

## Interpretation boundary

This is an engineering comparison with two search replicates and two shared
confirmation worlds, not a population ranking or a statistical detector
superiority study. Results must retain every planned failed cell, show clean
alarm qualification, and distinguish a valid low objective from an invalid
run. Whole-plant observability depends on the explicitly selected instruments.
Expanded campaigns, attack surfaces, budgets and native robot tests remain
separate follow-up designs.

Reproduction:

```powershell
.venv/Scripts/python.exe setup/qualify_factory_runner.py --output outputs/factory_runner_prefix_full_v1
.venv/Scripts/python.exe setup/run_factory_comparison.py prepare outputs/factory_comparison_v1
.venv/Scripts/python.exe setup/run_factory_comparison.py normal outputs/factory_comparison_v1
& C:/cps-envs/gdn/Scripts/python.exe setup/run_factory_comparison.py train outputs/factory_comparison_v1
& C:/cps-envs/gdn/Scripts/python.exe setup/run_factory_comparison.py freeze outputs/factory_comparison_v1
& C:/cps-envs/gdn/Scripts/python.exe setup/run_factory_comparison.py run outputs/factory_comparison_v1
```

Use new output names for revised studies. The full gate path is explicit in the
suite. The study freezes source and suite hashes before normal-data generation;
edits require a versioned amendment, never an in-place result replacement.
