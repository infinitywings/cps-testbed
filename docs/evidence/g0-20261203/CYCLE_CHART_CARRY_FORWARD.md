# Cycle chart carry-forward: gc_v3 to S0-1N v5 and S0-2N v1

Generated 3 December 2026 for the G0 design-freeze review (issue #9). Read-only:
no simulation was run. Numbers come from
`docs/evidence/g0-20261203/cycle_chart_carry_forward.json`, written by

```
.venv/Scripts/python.exe setup/cycle_chart_carry_forward.py
```

The script reuses the S0-4 reader (`setup/cycle_chart_gc_v3.py`) unchanged. It
first recomputes the gc_v3 chart and checks it against the stored
`docs/evidence/s0-20261124/cycle_chart_gc_v3.json` (all checks pass). It then
applies the same definitions to the recorded events of
`outputs/s01n_20261201/acceptance_v5/` and `outputs/s02n_20261203/acceptance_v1/`.
The Gantt figure of the gc_v3 chart is `docs/figures/cycle_chart_gc_v3.svg`
(`setup/cycle_chart_gc_v3.py --figure`; it reads the stored JSON only, so the
JSON output does not change).

## Per-stage comparison (measured; seconds; mean, n)

| Stage (definition) | gc_v3 | S0-1N v5 | S0-2N v1 | Change |
|---|---|---|---|---|
| Filler A, CLAMP to DONE | 40.5 (4) | 65.8 (7), 52.2 to 87.7 | 65.8 (7), same sequence | slower, +25.3 |
| Filler B, CLAMP to DONE | 41.3 (4) | 65.8 (7), 52.2 to 87.7 | 65.8 (7), same sequence | slower, +24.5 |
| FILL zone dwell, minimum | 51.2 / 52.0 | 63.5 | 63.5 | slower, +12 |
| Capper A / B, CENTER to DONE | 23.15 / 23.18 | 23.15 / 23.16 | 23.15 / 23.15 | unchanged |
| CAP zone dwell, minimum | 32.0 | 31.9 | 31.9 | unchanged |
| WEIGH zone dwell, minimum | 6.8 | 6.8 | 6.8 | unchanged |
| Robot load leg (leave IDLE to WAIT_PROOF) | 50.20 | 48.20 | 48.20 | 2.0 faster |
| Q502 dwell, lane A (REJECT) | 74.61 | 73.31 | 73.30 | 1.3 faster |
| Q502 dwell, lane B (PASS) | 64.17 | 62.86 | 62.91 | 1.3 faster |
| ROBOT load hand-over dwell | 16.81 | 16.31 | 16.32 | 0.5 faster |
| ROBOT unload hand-over dwell | 22.36 | 21.62 | 21.62 | 0.7 faster |
| Proof and unload leg, lane A / B | 109.00 / 98.55 | 106.46 / 96.02 | 106.45 / 96.08 | 2.5 faster |
| Robot cell cycle, lane A | 159.20 (2) | 154.66 (5) | 154.65 (2) | 4.5 faster |
| Robot cell cycle, lane B | 148.75 (1) | 144.22 (5) | 144.28 (2) | 4.5 faster |
| Robot cell, as sampled | 155.72 (3) | 149.44 (10) | 149.46 (4) | |
| Robot cell, lane-balanced (A+B)/2 | 153.98 | 149.44 | 149.46 | |
| Robot capacity, lane-balanced [per h] | 23.38 | 24.09 | 24.09 | |
| Utilisation at 18.5 per h | 0.791 | 0.768 | 0.768 | |

Robot idle gaps between cycles are 0.05 s in all three runs: the robot cell is
still the limit, and bodies queue at PICK (in S0-1N v5 for about 270 s).
Upstream zone dwells (FILL, CAP, WEIGH, PICK) include waiting for the next
stage, so they are compared on their minimum, not their mean.

## Verdict

- **Bottleneck.** The robot cell is still the bottleneck (capper pair about
  310 per h, filler pair at its slowest recorded fill 82 per h). Its nominal
  cycle is shorter than in gc_v3, so the S0-4 figure of 155.7 s is now a
  conservative upper bound, not a current measurement. About 1.7 s of the
  155.7 s is lane mix: gc_v3 sampled 2 lane-A and 1 lane-B cycle.
- **Demand.** The frozen demand of 18.5 per h (0.8 x 23.1; interval 194.6 s)
  still holds, with utilisation 0.768 against 0.791 in gc_v3. It is kept as
  declared; recomputing it from the shorter cycle (19.27 per h) is not proposed.
- **Stages that got slower.** Only the fillers (and with them the FILL zone
  dwell). Each fill takes longer than the last, 52.2 to 87.7 s over 7 fills per
  lane, identical in S0-1N v5 and S0-2N v1, against a flat 39.9 to 41.9 s in
  gc_v3. Even the slowest recorded fill leaves the fillers far above the robot
  cell, but the trend must not be extrapolated beyond the 7 recorded fills.

## Measured and inferred

- Measured: every number in the table; the 0.25 s shortening of each of the 8
  timed load-leg arm motions (for example PICK_HOVER 5.55 to 5.30 s, PICK_LOW
  6.55 to 6.30 s), equal in S0-1N v5 (no arm velocity feedforward) and S0-2N v1
  (with it), so the feedforward did not change measured cycle times.
- Inferred, not verified: the filler slowdown. gc_v3 fed the fillers from the
  PLC-controlled wet plant (`actual_PLC_wet_control` true); S0-1N v5 and S0-2N v1
  use the held-input FMI wet source (`actual_PLC_wet_control` false), whose
  delivery is assumed to slow as it drains. The wet transaction stream was not
  checked here.
- Not determined: why each gc_v3 arm motion ended 0.25 s later.

## Cycles excluded from the nominal means

- Right-censored cycles (record ends inside the cycle) are not counted, as in
  S0-4. Completed from the cell-order `reported_order_receiving_complete` tick
  (which equals the robot return in every uncensored cycle) they would be
  gc_v3 B001 148.8 s, S0-1N v5 B005 144.2 s and S0-2N v1 B002 144.25 s; these
  are listed separately in the JSON and agree with the lane-B nominal values.
- S0-1N v5 A004 is a back-pressure cycle (216.15 s): the dock was full and the
  robot was refused 30 times between 1478.95 and 1538.4 s. Its Q502 dwell
  (134.8 s) is also excluded. S0-1N v5 removed 12 packages at the boundary in
  2196.2 s (19.67 per h over the whole run, not a service rate).
- S0-2N v1 A001 is the deliberate drop of the declared drop-recovery test:
  forced release at 499.9 s, grip loss detected and DROPPED at 500.9 s
  (latency 1.0 s), body reconciled into the drop tray at 547.4 s, order closed
  as dropped at 555.7 s. The cycle (81.15 s) is classed `drop` and is not a
  nominal cycle; from detection to a free cell took 54.8 s. Because the drop
  shortens one cycle, the S0-2N start-to-start mean (135.85 s) is not a service
  time.

## Scope

Three recorded runs, one attempt each; lane-A cycle counts are small (2, 5, 2).
The comparison covers the dry packaging cell only and uses no configured
duration. It does not re-qualify any gate.
