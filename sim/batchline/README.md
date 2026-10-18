# Nominal batch process (S1/S2)

Run from the CPS repository root with its existing Python environment:

```powershell
.venv\Scripts\python.exe -m sim.batchline --stage S1 --seed 100 --hours 4 --output outputs\my_s1
.venv\Scripts\python.exe -m sim.batchline --stage S2 --seed 100 --profile stop_resume --hours 4 --output outputs\my_s2
.venv\Scripts\python.exe setup\validate_batchline.py prepare outputs\my_qualification
.venv\Scripts\python.exe setup\validate_batchline.py run outputs\my_qualification --workers 2
.venv\Scripts\python.exe setup\validate_batchline.py audit outputs\my_qualification
```

Output directories must be new. A frozen study refuses changed source bytes. Each run saves its exact source,
resolved parameters/options, seed, Python version, telemetry, physical accounting, products, transitions,
final inventory and summary. Development/failing runs stay in their original directories. The default study
contains 41 runs and 184 simulated hours; this is a finite engineering sample, not a detector false-alarm
or statistical reliability certification.

Contracts: [P&ID / I/O / recipes / interlocks](../../docs/scenarios/BATCHLINE_SPEC.md),
[parameter provenance](../../configs/scenarios/batchline_v1.json),
[I/O table](../../configs/scenarios/batchline_io.csv).

`S1` supplies a metered continuous demand boundary from the product buffer. `S2` adds the small head tank,
container index/fill/settle/release sequence and queued demand. S1 unmet mass and S2 queued orders describe
different downstream interfaces. Use the separate saturated receiver profile to measure capacity, and
report startup-inclusive versus post-startup rates distinctly.

Available profiles: `nominal`, `cool`, `warm`, `stop_resume`, `downstream_block`, `capacity`. Recipes,
flow/thermal capacities, sensor noise and control gains are documented assumptions, not measured equipment
properties. Programmatic options and parameter overrides support sensitivity studies:

```python
from sim.batchline.plant import BatchLine
line = BatchLine(stage="S2", seed=100, profile="capacity",
                 overrides={"chiller_w": 1500}, options={"noise_scale": 0})
line.run(3600)
snapshot = line.snapshot()       # trusted in-process state; includes RNG and histories
line.run(600)
line.restore(snapshot)
line.run(600)                    # exact repeat with the same clocks/configuration
print(line.summary())
```

Implementation boundaries:

- `physics.py`: extensive mass, inert tracer, energy and qualified-material transfer; finite two-zone mixing
  and finite cooling. Heater protection is applied separately from normal PLC commands.
- `control.py`: virtual deterministic scan controller. Inputs are measured sensors and declared operator/
  inter-PLC states. It cannot read true chemistry, qualification flags or seeds.
- `plant.py`: clock scheduling, sensor models, transport events, independent treatment evaluator and product
  accounting. No hidden inventory reset is used at recipe changes.
- `spec.py`: parameter loading and I/O table generation. Regenerate the CSV after a contract change before
  freezing a new experiment.

No runtime PLC emulator, rigid-body engine, LLM, detector or attack adapter is invoked by these nominal runs.
The telemetry file deliberately contains private evaluator fields; it must not be passed directly to a
future attacker or detector. Their views require the existing permission gateway and an explicit adapter.
The existing two-tank runner and all historical comparisons are unchanged.
