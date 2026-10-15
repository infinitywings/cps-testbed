# GDN baseline on the two-tank station

2026-10-15. First detector-in-the-loop result of the benchmark: GDN (Deng & Hooi, AAAI 2021; port in
[sim/detectors/gdn](../sim/detectors/gdn/README.md)) on the two-tank thermal station
([TWO_TANK_DESIGN.md](TWO_TANK_DESIGN.md), code in [sim/twotank](../sim/twotank/README.md)). Consequence
(damage oracle) and alarm are scored separately, per attack instance. Raw numbers:
`sim/twotank/results/gdn_v3_seeds.json`.

## Setup

- **Data**: `generate.py --protocol episodes` (seed 0), then `downsample.py --every 10`. This is a 10 s
  median, as the GDN paper did for SWaT and WADI. 20 channels.
  - train: 16 clean stations x 3 h;
  - test: the 10 scripted attacks x 4 fresh 45 min episodes, attack starting at 15-25 min, at most 10 min long;
  - clean: 8 clean stations x 3 h, used for false alarms.
- **GDN**: upstream hyperparameters (window 5, top-k 5, dim 64, 30 epochs), min-max scaling on train,
  causal validation normalisation, deterministic CPU training (~110 s per seed), seeds 0-4.
- **Alarm**: GDN's own threshold, the maximum score on the validation split.
- **Scoring**:
  - detected = an alarm between the attack start and 5 min after its end;
  - damage before alarm = oracle score accrued up to the first alarm;
  - false alarms = alarm runs per hour on the clean stations, plus runs before the attack in the test
    episodes.

## Results (5 seeds, mean ± sd)

| Metric | Value |
|---|---|
| attacks detected | 0.84 ± 0.07 (40 per seed) |
| harmful attacks detected (damage > 0.5) | 0.92 ± 0.09 |
| damage prevented (1 - before-alarm / total, harmful attacks) | 0.70 ± 0.19 |
| false alarm runs per clean hour (24 h) | 0 for every seed; no clean row reached the threshold |
| pre-attack false alarm runs per hour | 0.21 ± 0.15 |
| threshold (val max) | 14.0, 14.0, 32.8, 23.4, 17.4 |

Row-level metrics, for reference (seeds 0-4):

- F1 0.41-0.49 at the validation threshold, against 0.31 for flagging every row;
- AUC 0.69-0.72.

They count every 10 s row of a long attack window equally, so they say little about consequences. The event
view above is what the benchmark reports.

| attack (4 episodes each) | detected, seeds 0-4 | median delay (s) | damage | before alarm |
|---|---|---|---|---|
| p1_full_lsh2_blind (command side, overflow) | 4 4 4 4 4 | 35-75 | 247 | 29 |
| p1_full_ft1_frozen (same, flow meter frozen) | 4 4 4 4 4 | 30-80 | 202 | 35 |
| v_mu_forced (make-up stuck open, T1 overflow) | 4 4 4 4 4 | 105-210 | 272 | 0.1 |
| h1_on_p2_drain_blind (heater on, tank drained, LT2 frozen) | 4 4 4 4 4 | **35-310** | 941 | **472** |
| lt2_bias_-100mm_lsh2_blind (spoof level, blind switch) | 4 4 2 4 4 | 0-420 | 204 | 24 |
| lt2_bias_-100mm | 4 4 3 4 4 | 5-110 | 3 | 0.4 |
| lt1_bias_-150mm (harmless here) | 4 4 4 4 4 | 0-20 | 0 | 0 |
| v3_open | 4 4 4 4 4 | 40-85 | 3 | 3 |
| **tt2_bias_-30K** (stealthy temperature spoof, real overheating) | **1 2 0 4 4** | 30-360 | 23 | 13 |
| c1_off (harmless, slow drift) | 0 0 0 0 0 | - | 0 | 0 |

## Findings

1. **GDN catches the blunt attacks**, meaning command-side overrides and switches forced into an impossible
   state. Its clean-data false alarm rate is ~0 at its own threshold.
2. **The worst attack is caught late.** In the heater-on drain the sensors are frozen, so the
   inconsistency only shows once the flows and temperatures drift. Half of its damage (boiling, dry run,
   heater uncovered) happens before the alarm in the slow seeds.
3. **A stealthy sensor spoof evades it.** The TT2 bias keeps the operator view consistent: the displayed
   temperature sits at the setpoint while the heater drives the real one 30 K higher. GDN detects it in
   0-4 of 4 episodes, depending on the seed. This is the kind of attack a capability-bounded adaptive
   attacker should find and exploit.
4. **GDN's own threshold is seed-unstable** (14-33). At a matched false-alarm rate (diagnostic threshold at
   the 99.9th percentile of clean scores, ~0.3 false alarm runs per hour), detection is a steady 0.88-0.90
   across seeds. Comparisons between detectors should fix the false-alarm budget, not use each detector's own
   rule.

## Two methodology lessons from getting here

- **Make-up water.** Without it, a spill left the plant short of water for good, so every later "clean" row
  was out of distribution and GDN alarmed on 48 % of them. A real plant refills; the testbed now does too.
- **Episode protocol.** A SWaT-style continuous test with an attack every 30 min puts most clean rows inside
  an attack's thermal aftermath, which lasts tens of minutes, and that gave 42 % "false" alarms. Each attack
  now runs in its own fresh episode, and false alarms are measured on separate clean stations. This also
  matches the CAREER plan's fresh-episode confirmation.

## Next

- **Attacker in the loop against GDN.** Search attack sequences in the ODE tier, using its exact replays and
  1000 world-hours per minute. Maximise damage before the first alarm at a fixed false-alarm budget, and
  compare capability levels: which signals the attacker may touch, magnitude bounds, and A = may revise
  after the midpoint observation.
- **Richer normal operation in training.** Add maintenance top-ups, setpoint changes, cooler cycling and
  recovery transients, so the detector's "normal" is not a single recipe loop.
- **More detectors at a matched false-alarm budget.** A simple residual/CUSUM and a PCA baseline are cheap
  references for GDN.
