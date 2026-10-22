# Prospective factory calibration amendment v3

Declared on 2026-10-22 UTC, before generating the new calibration or holdout
worlds. RKA decision: `dec_01M5GTY9FCNPV4JZB0YY29KCMD`; active mission:
`mis_01M5G603YD040GBXGPHAMFF4AH`.

## Evidence motivating the amendment

The v2b study completed all 14 normal worlds and trained the actual GDN for
30 epochs. Material, tracer, energy, custody and data-isolation checks passed.
MinMax then failed independent clean qualification: eight alarm runs in ten
hours (0.8/hour), above the predeclared 0.25/hour ceiling. GDN had two runs
(0.2/hour). Neither strategy search nor a final comparison plan was launched.

Exact MinMax score reconstruction identified legitimate pressure transients
and normal discharge flow outside the six training worlds' extrema. This is
a failure of the declared operating point to generalize, not evidence of an
attack or a telemetry/scoring implementation error. The original data, model
files, thresholds, scores and failure logs remain in
`outputs/factory_comparison_v2b_20261021`. The failed attempt is archived
separately; its exposed evaluation set is retired from prospective acceptance.

## Frozen prospective design

| Partition | World seeds | Use |
|---|---|---|
| Training | 91000–91005, unchanged | Original MinMax fit; GDN uses four fit and two model-validation episodes |
| Calibration | 92000–92003 plus new 92010–92025 | 20 complete 9000-second worlds; 50 hours |
| Fresh clean evaluation | 93010–93017 | Eight new 9000-second worlds; 20 hours |
| Retired clean evaluation | 93000–93003 | Failure diagnosis only; no prospective acceptance |
| Search | 94000, 94001 | One world per declared repeat |
| Confirmation | 95000, 95001 | Independent confirmation after candidate selection |
| Physical validation | 96000, 96001 | Paired controls |

The trained GDN checkpoint and MinMax fit data remain unchanged. Ten existing
normal physical records (six training, four calibration) are copied only after
source, backend, seed, plan, raw-file hashes and scope verification. New worlds
use the same qualified FMU backend and full 9000-second horizon.

Both detectors use the named `finite_calibration_envelope_v1` rule: threshold
equals the largest finite score over all declared calibration worlds, with
strict greater-than alarms. Scores are not transformed. Declared GDN warmup
NaNs are excluded; infinity or missing finite episode coverage is rejected.
The observed calibration alarm count is therefore zero by construction.
This is an empirical envelope, not a population false-alarm guarantee.

After all calibration worlds finish, both thresholds, scores, data and model
hashes are saved in a calibration lock. Only then are the eight fresh clean
worlds generated. Acceptance remains at most 0.25 alarm runs/hour and 5%
alarm occupancy for each detector. A failed fresh clean gate stops search and
is retained; it does not authorize changing the threshold in this version.

## Execution and interpretation

The separately source-bound adapter installs the same calibration callable in
the qualification suite and common runner for the lifetime of its subprocess.
All concurrent cells use this one policy. It restores the prior callables on
exit. It does not modify the frozen physics, core runner, old qualification
dependencies or raw detector scores. Stage bindings and the source ZIP are
verified against the new design; the audit reconstructs the locked rule and
compares calibration scores across qualification and completed cells.

The full matrix remains GDN/MinMax × none/manual knowledge × Random/GA/Qwen ×
two repeats: 24 cells, eight logical search plant episodes per cell, two
independent confirmation worlds, and the original separate Qwen call budget.
Threat permissions, allowed knowledge, objective and recovery interpretation
remain unchanged. Null results and terminal failures remain reportable outcomes.

More calibration coverage and a maximum-score threshold may reduce sensitivity.
Passing the fresh clean gate would establish only the declared empirical
operating-point qualification. It would not prove better detection, a universal
false-alarm rate, or a population ranking of search methods. Native ROS2/Isaac
robot attack validation remains outside this event-service comparison.
