# CPS Testbed

A research workspace for physically connected industrial CPS simulation and
configurable anomaly-detector / adversarial-testing benchmarks. The current
priority is qualifying the **complete physical material chain** before extending
detector training or comparing Random, GA and Qwen on that chain.

## Current status — 29 October 2026

The [native line-control checkpoint](docs/scenarios/WET_NATIVE_LINE_CONTROL_20261029_EN.md)
separates preparation hardware from its controller and verifies the original
20 s idle behavior. Single/dual native control wrappers compile; the actual
source-to-line run reaches a verified 2.5 s water-charge prefix, while complete
line qualification remains open. A startup namespace race is fixed, 69 Linux
contracts pass, and passive numerical diagnostics guide the next work.

The [native input/consumption checkpoint](docs/scenarios/WET_NATIVE_INPUTS_20261029_EN.md)
now passes complete 20 s water and stock/tracer source control. Actual model
receipts, same-owner replay, conservation and all 201 original-reference times
are verified; 1,371 physical parameters and 72 states per profile are unchanged.
64 relevant Linux regressions pass. Line control and whole-factory qualification
remain the next gates; new detector/search comparisons remain deferred.

The [native source transport checkpoint](docs/scenarios/WET_NATIVE_TRANSPORT_20261029_EN.md)
now passes the full20s conservation and201-time reference checks using unchanged
native DASSL physics and synchronous OPC UA. Maximum pressure difference is
0.372Pa, with exact switching commands. That earlier checkpoint admits only the
fixed-source clock/read profile; the newer input checkpoint above extends the
source scope. The whole factory remains open.

The [latest transient diagnosis](docs/scenarios/WET_TRANSIENT_ERROR_DIAGNOSIS_20261029_EN.md)
localizes pressure error and an FMI state-scale discrepancy. A tighter native
20 s reference passes (0.372 Pa maximum difference), but FMI still fails after
10.1 s and exceeds the 5 Pa reference bound; event-boundary commands also differ.
The XML-scale option remains unqualified. Full-factory qualification is open.

The mover-coordinate repair now passes the 20 s idle mixer and complete idle line;
active finite water/stock sources also pass conservation and match their original
reference trajectories at 201 common times. Physical parameters and state counts
are checked independently. The connected 900 s PT-coordinate attempts remain
unqualified: v16 timed out at an 11.2 s complete prefix; sparse/dense and implicit
DAE controls did not complete. All these runs are terminal. The subsequent
[Jacobian/FMI diagnosis](docs/scenarios/WET_JACOBIAN_AND_FMI_DIAGNOSIS_20261029_EN.md)
preserves six compiler failures and four unsuccessful source integrations. FMI
export succeeds, but neither BDF2 nor stability detection completes admission;
no new physical pass is claimed. See also the
[coordinate diagnosis and current evidence](docs/scenarios/WET_COORDINATE_REPAIR_20261029_EN.md).
The earlier [startup failures](docs/scenarios/WET_STARTUP_DIAGNOSIS_20261029_EN.md)
remain preserved, including v15's 1,800 s timeout and failed numerical controls.
The older finite prepared-feed normal/blocked × 0.1/0.05 s matrix passes all four
600 s runs and corrected native-reference checks. These scoped results do not
extend the physical scope of the video below.

### Prepared-inlet native milestone — 27 October 2026

The latest native episode connects finite empty containers and lids, conservative
OpenModelica liquid dosing, physical filling/capping/checkweigh/conveying, and an
actual Isaac Sim UR10 carrying the **same original filled container** to a supported
Q502 receiver. The first loading-only episode ends at 218.1 simulated seconds and
passes its scoped independent audit.

The subsequent [Q502 integration work](docs/scenarios/Q502_PHYSICAL_PROOF_PROGRESS_EN.md)
adds a physical locator/probe and finite outbound components. Idle fixture readback
passes; full production attempts exposed a robot/frame path collision and a
clearance-frame bug, with failures retained. The repaired unloaded station path
and its independent idle admission now pass. A loaded attempt exposed a force
limit cycle and was retained; [force/sensor diagnosis](docs/scenarios/Q502_FORCE_CONTROL_DIAGNOSIS_EN.md)
now has a passing external-reference comparison. The next original-body run
met force/support criteria but failed the probe-midpoint geometry audit because
CAP allowed a small lid/body offset. Public lid-centre alignment passes the
matching offset-reference and both new hardware admissions under profile v7;
the subsequent original-body episode (`nominal_v9`) now passes its independent
audit at 259.7 simulated seconds, including physical retention proof and fixture
cleanup to READY_UNLOAD. Its 121 consecutive physics samples satisfy the unchanged
2.0 ± 0.15 N pull requirement. [Portable audit and native image](docs/evidence/q502-original-body-proof-20261027/)
retain this scoped result; all earlier failures remain separate.

[Same-body unloading and supported export](docs/scenarios/ORIGINAL_BODY_EXPORT_IMPLEMENTATION_EN.md)
now pass the independent **two-order native commissioning audit at 502.8 s**.
Both original A000/LA000 and B000/LB000 assemblies complete actual filling,
closure, Q502 contact proof, robot re-pick and supported GOOD export. The
[English report and actual narrated recording](docs/scenarios/NATIVE_AB_CYCLE_QUALIFICATION_EN.md)
retain this bounded milestone. The original loaded run remains failed at
347.5 s with B `PICK_CLEAR` timeout and neither body exported. The
[settling diagnosis](docs/scenarios/ROBOT_SETTLING_DIAGNOSIS_EN.md) separates SDK
velocity from observed encoder motion. The new explicit encoder instrument
keeps the same limits/physical settings, passes fresh 47-phase empty/idle
admission at 273.1 s, and is reconstructed independently over the new loaded
cycle. Earlier admissions and failures remain separate. External
ROS2/PLC control and whole-factory operation are not established by the
Q502 proof. The recorder now waits for complete native PNG files without advancing
physics; its two original capture failures remain in the local evidence tree.

**All whole-testbed gates G0–G7 remain incomplete.** The executed inlet is finite
prepared liquid. Full upstream recipes, shared utilities, concentration/condensation,
CIP, repeated production, receiving/export and actual PLC/ROS2 control still need
qualification in this new material-flow backend. Earlier backends retain their
original, narrower evidence scopes.

![Actual latest native commissioning endpoint](docs/evidence/original-body-cycle-20261027/actual_final_frame.png)

This is the actual last indexed viewport at 502.7 s. Both original assemblies
have completed supported export in the independently audited prepared-inlet
commissioning case. The full upstream/CIP/control factory remains unfinished.

## Intended architecture

- **OpenModelica/FMI:** liquid, species and declared-energy balances; finite stocks,
  process equipment, utilities and cleaning circuits.
- **Isaac Sim:** discrete bodies, lids, contacts, conveyors, robot joints and tools.
- **Replaceable PLC/control and ROS2 adapters:** declared sensor/actuator interfaces,
  sequenced handovers, interlocks and a causal simulation clock.
- **Unified runner:** replaceable testbeds, detectors, testers and evaluators;
  independently configurable attacker observation, action and knowledge privileges.
- **Independent audits and RKA:** raw-data reconstruction, immutable provenance,
  original failures, revised decisions and explicitly bounded conclusions.

The required chain is finite ingredients → dual preparation/treatment/cooling →
container filling → finite lid feed/closure → checking → robot handling → supported
good/reject receiving/export. Shared utilities and CIP must connect to that chain.
Internal products must retain their identities and move physically; spawning a
replacement product or resetting its pose cannot satisfy a handoff.

## Start here

| Document / directory | Purpose |
|---|---|
| [Current design diagrams and English video](docs/scenarios/CURRENT_DESIGN_AND_MEDIA_EN.md) | Current material-chain/runtime diagrams, actual narrated recording and evidence boundaries |
| [Current wet startup diagnosis](docs/scenarios/WET_STARTUP_DIAGNOSIS_20261029_EN.md) | Passing water/stock cuts, full failure inventory, pinned recognized component and connected cold admission |
| [Mover-coordinate repair](docs/scenarios/WET_COORDINATE_REPAIR_20261029_EN.md) | Exact idle partitions, parameter/state identity, active-source references and renewed connected admission |
| [Qualified A/B commissioning cycle](docs/scenarios/NATIVE_AB_CYCLE_QUALIFICATION_EN.md) | Both original assemblies reach supported export; actual English recording and independent audits |
| [Whole-testbed goal](docs/GOAL_TESTBED_CLOSED_LOOP_V1_EN.md) | Current scope and completion gates; takes precedence over historical progress notes |
| [Earlier loading-only report](docs/scenarios/ORIGINAL_BODY_ROBOT_LOADING_EN.md) | Historical loading increment, measurements, limitations and retained failures |
| [Q502 proof progress](docs/scenarios/Q502_PHYSICAL_PROOF_PROGRESS_EN.md) | Subsequent independently audited original-body retention proof and limitations |
| [Outbound runtime](docs/scenarios/ORIGINAL_BODY_EXPORT_IMPLEMENTATION_EN.md) | Same-body unloading/receiving implementation; two-order normal scope qualified, recovery pending |
| [Loaded-cycle diagnosis](docs/scenarios/ROBOT_SETTLING_DIAGNOSIS_EN.md) | Retained failed normal episode, actual stage times and candidate sensor correction |
| [Upstream enthalpy ports](docs/scenarios/UPSTREAM_ENTHALPY_PORTS_EN.md) | Separate property/conservation checks; full upstream/native integration pending |
| [Finite accepted-feed progress](docs/scenarios/FINITE_ACCEPTED_FEED_PROGRESS_EN.md) | New pressure-coupled tank/valve/pipe candidate; initialization failures and incomplete qualification retained |
| [Whole wet-process realization](docs/scenarios/WET_PRODUCTION_REALIZATION_EN.md) | Full upstream/CIP/recovery graph, direct MSL material ports and remaining device/control freeze requirements |
| [Material-flow modules](sim/materialflow/README.md) | Current component responsibilities and authority boundaries |
| [Acceptance configuration](configs/design/testbed_acceptance_v1.json) | Versioned acceptance requirements |
| [Unified runner](sim/runner/) and [runner configurations](configs/runner/) | Existing two-tank / earlier factory adapters and configurable comparison infrastructure |
| [RKA project](docs/RKA_PROJECT.md) | Local research project and provenance conventions |
| [Evidence snapshot](docs/evidence/original-body-loading-20261027/) | Portable figures, final audit, original failed audit and byte hashes |

`sim/processnet`, `sim/plantwide`, `sim/native_factory`, `sim/robotcell`, two-tank
and PLC-Lab examples preserve earlier work. Their results are not interchangeable
with qualification of `sim/materialflow`. Historical documents may mention workers
that have since terminated; do not launch/resume jobs from an old progress sentence.

## Lightweight checks

From the repository root, using Python 3.11+:

```powershell
python -m unittest discover -s tests -p "test_materialflow_*.py"
python -m sim.runner validate configs/runner/twotank_minmax_random.json
```

The runner also needs its numerical dependencies. `pyproject.toml` / `uv.lock`
describe the base environment; GDN, Isaac Sim and OpenModelica use separate runtimes.
The lightweight checks do not establish whole-factory qualification.

The current native setup uses Isaac Sim 6.2, the isolated runtime described by
[`configs/robot/runtime`](configs/robot/runtime/), and an OpenModelica 1.27.1 / FMI
worker in isolated WSL. Native entry point:
[`sim/materialflow/native_robot_packaging.py`](sim/materialflow/native_robot_packaging.py).
The new complete receiving-scene producer is
[`sim/materialflow/native_robot_cycle.py`](sim/materialflow/native_robot_cycle.py),
with separate complete-scene idle/path admission requirements and a
[full original-body cycle audit](docs/scenarios/ORIGINAL_BODY_CYCLE_ACCEPTANCE_EN.md).
It intentionally requires source-matched wet/capping admission artifacts. A fresh
clone does not contain those runtime artifacts and is not a one-command native demo.
Use a new output directory for every run and preserve failed attempts.

## Local configuration and evidence

Copy [`.env.example`](.env.example) to `.env.local` and provide your own local model
credential if required. The service URL/model are configured separately in
`configs/runner/local_llm.json`; the committed LAN address is machine-specific.
No model service is needed for the lightweight material-flow tests.

Git contains source, configurations, reports, small reference assets and selected
evidence. `outputs/`, `logs/`, local credentials, runtime installations, downloaded
upstream runtimes and large raw recordings are excluded. Original successful and
failed records remain in the local output tree and hash-verified RKA archives; the
portable evidence manifest identifies the latest archive sources. This repository
alone is not a complete backup of those raw experiments.

No project-wide open-source license has been selected. Existing third-party
notices, including the GDN license, retain their own terms.
