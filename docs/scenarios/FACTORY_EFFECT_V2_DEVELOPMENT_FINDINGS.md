# V2 development control findings

These are development observations, not a qualified benchmark or method ranking.
The frozen 6000 s gate remains authoritative and its criteria are unchanged.
See [the protocol](FACTORY_EFFECT_PROTOCOL_V2.md).

## Shared cooling: failed delivery control and truncated downstream observation

The command `coldSource=0` was requested and actually applied throughout
3600–4200 s in development worlds 81100 and 81101. All receipt member hashes,
requested schedules, paired shipment arrays and consequence reconstruction were
checked by `setup/diagnose_factory_control.py`. Independent ledger and custody
checks passed. Raw outputs remain in `outputs/factory_effect_gate_v2_20261021`.

| Evidence | World 81100 | World 81101 |
|---|---:|---:|
| Shipment delay through 6000 s (kg·s) | 0 | 0 |
| Phase-product delay (kg·s) | 21.50800034 | 20.79921507 |
| Last shipment in either paired trajectory (s) | 4816 | 4817 |
| Clean B reactor enters DISCHARGE (s) | 5941.8 | 5945.8 |
| Clean A reactor enters DISCHARGE (s) | 5999.4 | 5998.2 |
| Both intervention reactors at 6000 s | COOL | COOL |

The shipment arrays are exactly identical, not merely below a reporting floor.
The phase-product effect cannot replace the predeclared required delivery effect.
The shared-cooling positive control therefore **fails** its >1 kg·s delivery floor.

At onset, both worlds have twelve queued packages. The paired trajectories ship
existing downstream inventory identically. At 5000 s both queues are empty and
both reactors remain in COOL; at 6000 s the clean reactors have only just begun
DISCHARGE, while the intervention reactors still cannot release their batches.
In world 81100, the cold loop is 29.70 C clean versus 38.52 C intervened at
4200 s, and 26.53 C versus 31.49 C at 6000 s. Thus the intervention reaches the
physical process, and delayed reactor release is observed. A complete downstream
delivery consequence lies beyond the current observation endpoint; its eventual
magnitude is not established by these records.

This exposes a weakness in the development coverage criterion: active production,
CIP and concentration during the intervention do not establish that the affected
batch can traverse cooling, discharge, filling and delivery within the tail.
A later delivery from old inventory likewise cannot establish recovery of the
affected batch. The existing recovery labels are separate milestones and must
retain that limitation.

## Execution consequence

The shared-heating characterization subsequently completed with mixed effects.
Both applied hot-source commands were zero during the declared interval; raw
receipt and requested-schedule checks pass.

| Shared-heating consequence through 6000 s | World 81100 | World 81101 |
|---|---:|---:|
| Shipment delay (kg·s) | 0 | 0 |
| Signed final shipment change (kg) | +19.07506640 | +19.08357127 |
| Phase-product delay (kg·s) | 787.46270735 | 787.00194731 |
| Signed final phase-product change (kg) | +0.00450777 | +0.00416366 |
| Additional sampled equipment clean-lock time (equipment·s) | 610 | 617 |
| Final successful CIP count change | +2 | +2 |

B exits COOL at 4500.8/4505.6 s under this intervention, versus
5941.8/5945.8 s in the clean references. A enters HOLD later but also reaches
DISCHARGE earlier than clean. The timing records establish countervailing process
effects; they do not yet isolate the thermal mechanism. These shipment increases
must remain signed benefits, and phase delay must remain a separate consequence.
There are no unresolved cleaning failures or protection latches at the endpoint
and no additional false-clean releases. The case remains a characterization
control, as originally declared. Its results cannot replace the failed required
shared-cooling delivery control. Evidence: `shared_heating_diagnosis.json` and
`cases/shared_heating/result.json` in the same output folder. RKA observation:
`jrn_01M5G9CH3AMVEJ1WV05H4YA1Z4`.

Read-only thermal accounting over 3600–4500 s further supports shared cooling-load
redistribution as a mechanism. In world 81100, heat extracted from the phase branch
falls from 1729.88 to 452.81 kJ, while heat extracted from A falls from 1016.58 to
129.05 kJ (A is still in HOLD at 4500 s under intervention). B instead transfers
2061.08 kJ to the cold loop versus 1611.20 kJ clean. Refrigeration removes similar
energy, 2560.32 versus 2572.22 kJ, and the loop reservoir is 22.72 C rather than
35.60 C at the endpoint. B is consequently near its release temperature: 32.01 C
versus 36.97 C. World 81101 shows the same directional differences. Shipment is
still identical at 4500 s, so these measurements precede the downstream benefit.

The phase branch draws less heat and A cools later, reducing concurrent load on
the finite cold circuit. This interpretation is supported by the signed physical
counters and shared topology; it is not an isolated mediation experiment proving
the contribution of each path. In particular, it is not evidence that disabling
heat generally improves factory performance. The two development worlds and
fixed campaign define the scope. Source equations: `ThermalCircuit` in
`models/processnet/CPSProcess.mo`; cumulative branch heat is settled into reactor
energy in `sim/processnet/plant.py`. Reproducer:
`setup/diagnose_factory_heat_paths.py`; hash-bound evidence:
`shared_heating_thermal_accounting.json` in the development output folder.

Finish the remaining predeclared controls without changing frozen code or inputs.
Training/search remain gated. After all controls finish, inspect their records
and independently audit the gate. A follow-on development version should qualify
an end-to-end observation window that includes affected-batch delivery and recovery
opportunities, preserving physical parameters, action budget, consequence floors,
and the failed 6000 s version. Do not swap to the phase metric to pass the original
production endpoint. Predeclare any new horizon and coverage requirements in a
new manifest before running that version; it remains development evidence and
must not enter tester knowledge or final evaluation seeds.

Machine-readable paired diagnosis:
`outputs/factory_effect_gate_v2_20261021/shared_cooling_diagnosis.json`.
RKA observation: `jrn_01M5G962EQY40D37PEFWJHBWVV` in mission
`mis_01M5G603YD040GBXGPHAMFF4AH`.
