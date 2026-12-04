# Goal 2 M1a: why the fillers slowed down in S0-1N and S0-2N (review R13)

3 December 2026. A re-read of stored runs; no physics was run. Tier B.

## Finding

The G0 carry-forward check found that in S0-1N `acceptance_v5` and S0-2N `acceptance_v1`
each fill took longer than the last, 47.7 s to 83.4 s in the FILL state. In gc_v3 the
whole filler cycle (CLAMP to DONE) was a flat 40–42 s
([carry-forward](../evidence/g0-20261203/CYCLE_CHART_CARRY_FORWARD.md), review R13 in the
[freeze record](G0_DESIGN_FREEZE_20261203_EN.md)).

## Cause: a finite source buffer with no inflow

Both runs dose from the standalone held-input dosing FMU
(`outputs/materialflow_filling_20261026/dosing_build_v10/ProcessNet.fmu`, sha256
`02cad10b…`). In it each lane has a gravity buffer that starts at 10 kg and receives
nothing (`inletMass` stays 0). Each fill takes about 0.96 kg, so the head falls fill by
fill, and the nozzle flow falls with it.

Lane A of S0-1N v5, from `setup/diag_filler_head.py`
([data](../evidence/s1-m1a-20261203/s01n_v5_filler_head.json)):

| Fill | FILL state [s] | Buffer at start → end [kg] | Mean nozzle flow [kg/s] |
|---|---|---|---|
| A000 | 47.7 | 9.96 → 9.00 | 0.0210 |
| A001 | 50.6 | 8.95 → 7.99 | 0.0198 |
| A002 | 54.1 | 7.95 → 6.99 | 0.0185 |
| A003 | 58.4 | 6.95 → 5.99 | 0.0171 |
| A004 | 64.0 | 5.95 → 4.99 | 0.0156 |
| A005 | 71.7 | 4.95 → 3.99 | 0.0139 |
| A006 | 83.4 | 3.96 → 2.99 | 0.0119 |

Lane B and S0-2N v1 give the same sequence
([S0-2N data](../evidence/s1-m1a-20261203/s02n_v1_filler_head.json)): both runs start
from the same source state, and the dosing is the same in both.

## What this means for S1

- **Not a property of the frozen plant's control or of the dry cell.** The slowdown is the
  finite, unreplenished source buffer that the S0-1N and S0-2N engineering runs used by
  design. It does not carry over as such to a coupled run, where the wet line refills
  the receiver.
- **But the frozen plant's filling is also head-dependent.** In `CPSWetThermal.FillingLine`
  each head is a gravity drop of 0.6 m from the receiver floor through a dosing valve with
  nominal flow 0.02 kg/s at 4 kPa (`models/materialflow/CPSWetThermal.mo:123-150`). Fill
  time therefore depends on the receiver level. That is realistic, and it is why gc_v3,
  with the wet line keeping the receiver near its working level, saw a flat fill.
- **S1 obligation.** S1 reports each fill's duration against the receiver's measured mass
  at fill start. The robot cell remains the bottleneck as long as a fill stays well below
  the robot cycle (149 s lane-balanced). The 83 s seen here, at 3 kg left in a 10 kg
  buffer, is far from that. A fill that approaches it is reported as a capacity result,
  not tuned away.

R13 is closed as diagnosed; the S1 obligation above replaces the watch item.
