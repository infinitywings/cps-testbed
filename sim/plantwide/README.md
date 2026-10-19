# Coupled plant-wide ICS

The implementation starts with two existing S2 recipe-line components coupled to one finite hot-water
reservoir, one finite chilled-water reservoir, finite shared water supply and a finite downstream product
queue. `CoupledInventory` changes the component boundary ports; existing `sim/batchline` remains unchanged.

```powershell
.venv/Scripts/python.exe -m sim.plantwide.run --hours 8 --case nominal --seed 100 --output outputs/my_plant
.venv/Scripts/python.exe setup/qualify_plantwide.py --output outputs/my_plant_qualification
.venv/Scripts/python.exe -m sim.plantwide.cip_run --hours 8 --output outputs/my_cip_plant
.venv/Scripts/python.exe setup/qualify_plantwide_cip.py --output outputs/my_cip_qualification
```

Every output directory must be new. Runs retain resolved config/options, source snapshots/hashes, global
boundary ledgers, final physical inventory, PLC transitions, product identity/lineage, custody events and
whole-plant time series. These are trusted evaluator artifacts, **not permission-filtered attacker input**.

The M1 downstream backend is an explicitly labelled event service. A claim removes products from the
finite waiting queue into active custody; completion moves them to delivery/rejection exactly once.
`external-robot` mode disables event-service completion and requires a separate integration adapter.
M1 tests do not validate grasp physics or the proposed heavier carrier.

Runtime assumptions are versioned in `configs/scenarios/plantwide_runtime_v1.json`; architectural goals
remain in `docs/scenarios/PLANTWIDE_ICS_DESIGN.md`. The M1 physical model conserves process-liquid mass,
B tracer and sensible energy; its fourth packet field is thermally qualified mass, a history label.
Dry packaging geometry/thermal state, pressure networks, filter chemistry, CIP and actual robot completion
are not validated by M1. CIP now has its own implementation (`cip.py`), registry and
`docs/scenarios/PLANTWIDE_CIP_RESULTS.md`: finite water/heat/effluent, guarded CLEAN leases, persistent film
and non-product recovery. Its internal cleaning oracle is an uncalibrated proxy, not sanitation validation.
Real robot completion still requires the next integration stage.
