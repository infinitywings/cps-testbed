# Two-tank thermal station (numpy ODE tier)

Design and rationale: [docs/TWO_TANK_DESIGN.md](../../docs/TWO_TANK_DESIGN.md). Batched over N worlds, exact
(bitwise replays, `get_state` / `reset_to`), CPU only, no dependencies beyond numpy.

| File | Content |
|---|---|
| `station.py` | constants: tanks, pumps, heater, cooler, sensors, recipe ranges, signals, damage channels |
| `rng.py` | counter-based noise: f(world seed, step, channel), so there is no RNG state to save |
| `plc.py` | batched PLC: recipe IDLE -> FILL -> HEAT -> HOLD -> DRAIN, level and temperature PI, cooler, interlocks |
| `env.py` | `TwoTankEnv`: sensors -> sensor-side tamper -> PLC -> command-side tamper -> actuators -> plant -> oracle |
| `attacks.py` | schedule format (mode/value per 1 s block and signal) and a scripted SWaT-style library |
| `run.py` | `sanity`, `attacks`, `determinism`, `bench` -> `results/<mode>.jsonl` |
| `generate.py` | GDN dataset (`list.txt`, `train.csv`, `test.csv`, `clean.csv`, `meta.json`, `damage.npz`); episode protocol by default |
| `downsample.py` | 10 s median downsampling, as the GDN paper did for SWaT/WADI |
| `eval_events.py` | per-attack evaluation: detected, delay, damage before alarm, false alarms per clean hour |

```bash
.venv/Scripts/python.exe sim/twotank/run.py sanity
.venv/Scripts/python.exe sim/twotank/run.py attacks
.venv/Scripts/python.exe sim/twotank/run.py determinism
.venv/Scripts/python.exe sim/twotank/run.py bench
.venv/Scripts/python.exe sim/twotank/generate.py --out outputs/twotank_gdn/v3      # ~3.5 min, git-ignored
.venv/Scripts/python.exe sim/twotank/downsample.py outputs/twotank_gdn/v3 outputs/twotank_gdn/v3_ds10
# GDN: see sim/detectors/gdn/README.md (cli.py fit-eval / score), then
.venv/Scripts/python.exe sim/twotank/eval_events.py outputs/twotank_gdn/v3_ds10 <scores.csv> --clean-scores <clean_scores.csv>
```

## Status (2026-10-15)

- **Nominal operation**: one batch takes about 10 min: FILL ~38 s, HEAT 100-300 s, HOLD 180-360 s, DRAIN
  ~39 s, IDLE 20-60 s. That is 6 batches per hour. No damage, apart from a noise floor of 0.2 (brief
  off-spec at the start of HOLD).
- **Determinism**: reset_to replays are bitwise equal (5/5). A world gives the same result alone as in a
  batch, and after a permuted restore.
- **Throughput**: 1 world runs at 108 world-s per wall-s; 1024 worlds at 63 k (~1,050 world-hours per wall
  minute). The step is Python-launch bound up to ~1000 worlds.
- **Scripted attacks** (seed 7, 30 min, with make-up water; `results/attacks.jsonl`):
  - LT2 spoofing alone is caught by the LSH2 interlock.
  - Blinding LSH2 and forcing P1 overflows 74.5 L; make-up water keeps refilling T1.
  - Forcing V_MU open overflows T1 by 70.8 L.
  - A TT2 bias of -30 K overheats T2: 362 K·s above 85 °C.
  - Heater on while P2 drains and LT2 is frozen: dry run, heater uncovered and boiling (score 265).
- **Make-up water** (V_MU): the PLC keeps the water inventory at 60 L. Without it, spills left the plant out of
  distribution for the rest of a run. 20 logged channels.
- **Datasets**: v3 (episode protocol) = 16 x 3 h clean train, 10 attacks x 4 fresh 45 min episodes, 8 x 3 h
  clean for false alarms. v1/v2 used the continuous protocol and are superseded.
- **GDN baseline**: [docs/GDN_TWOTANK_BASELINE.md](../../docs/GDN_TWOTANK_BASELINE.md).
