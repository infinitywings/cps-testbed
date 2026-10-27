# Whole Factory Testbed Design Review

Review date: 26 October 2026, America/New_York. Code reviewed at commit `3e6fb8f11dab1e863a890c8aa0124fa84ba08a83`.

The architecture is a useful foundation for a configurable CPS benchmark. Finite shared utilities, production inventories, CIP leases, downstream custody, independent protection and actual robot control provide mechanisms worth retaining. The present implementation nevertheless falls short of a continuously connected production testbed. The most important gap is the transition from simulated filling to the physical conveyor: a completed product becomes a newly created rigid body on the belt. Its material identity and mass are accounted for, but its physical arrival, filling and discharge are not implemented in Isaac.

The immediate priority should be to specify and review every material handoff, then reconcile capacity and operating modes. Further attack-method comparisons should wait. The experiment goal is paused; this review does not change the frozen study, physics, controllers, models or failed records.

## 1. What currently connects

The two execution paths have different boundaries:

| Layer | Event service study | Native robot path |
|---|---|---|
| Supply and utilities | OpenModelica water, pumps, valves and hot/cold circuits | The same family of OpenModelica circuits |
| Batch production | Python finite-volume inventories, mixing, recipe sequences and lumped thermal balances | These production models continue running alongside Isaac |
| Concentration | Separate equilibrium water/tracer branch sharing utilities; external product receiver | Same branch; completed before the current recorded native interval |
| CIP | Finite water/waste, indirect heat, equipment leases and persistent film proxy | Continues with the process model; not a separate physical wash simulation in Isaac |
| Filling and container movement | Virtual container states and timed entry/release | Still virtual until the completed package is instantiated on an Isaac infeed |
| Downstream work | Two products per timed service job | One physical package per robot job, two finite infeed lanes, physical grip/lift/placement |
| Control | Python recipe/utility/CIP control | Same process control plus actual OpenPLC cell interlocks and ROS2 robot control |
| Final acceptance | Service completion plus private product-quality flag | Physical handling oracle plus the earlier process-quality flag |

```mermaid
flowchart LR
  W[Physical supply circuit] --> A[Line A blend and thermal process]
  W --> B[Line B blend and thermal process]
  U[Finite hot and cold utilities] <--> A
  U <--> B
  U <--> C[Finite CIP and film proxy]
  C <--> A
  C <--> B
  W --> V[Separate vacuum concentration branch]
  U <--> V
  V --> E[External phase product receiver]
  A --> FA[Virtual filler A]
  B --> FB[Virtual filler B]
  FA -. Completed item becomes a new actor .-> BA[Physical infeed A]
  FB -. Completed item becomes a new actor .-> BB[Physical infeed B]
  BA --> R[ROS2 controlled UR10]
  BB --> R
  R --> I[Physical fixture and logical inspection dwell]
  I --> O[Physical outfeed]
```

Solid arrows summarize material or resource exchange, not a claim that all depicted pipes have spatial fluid dynamics. The dashed arrows identify the specific missing physical handoff. The vessels and most visible process pipes in Isaac are schematic displays driven by process state. They are not automatically connected mechanical or hydraulic assets merely because they appear together.

## 2. The filling to conveyor handoff is incomplete

The implementation explains the apparent creation of blocks in the earlier videos:

1. `BatchLine._transport()` advances a virtual container through entering/present/leaving states. After the release timer, it moves the liquid packet to the product boundary.
2. `CoupledLine._product()` gives that product a line/batch record and enters it into downstream custody.
3. `NativeFactoryCell.spawn_products()` creates a new box at the configured belt spawn position, with product contents plus container tare as its rigid-body mass.

These steps preserve an accounting relationship. They do not show an existing empty container reaching a filler, receiving the liquid and moving from the filler outlet onto the belt. The displayed filler is a box near the infeed, not a working station with a connected outlet and transfer mechanism. Its display center is at x = 1.4 m; the product is created at x = 1.1 m. There is no modeled trajectory joining these positions. See [virtual container transport](../sim/batchline/plant.py), [product custody](../sim/plantwide/plant.py), and [actor creation and process displays](../sim/native_factory/cell.py).

The appropriate boundary is explicit external ingress: empty containers, caps, raw material and empty carriers may enter the modeled factory there. Once admitted, an intermediate package should retain the same identity and physical body through the modeled stations. Destruction/recreation or a pose reset between stations must not stand in for a successful transfer.

This does not require liquid CFD throughout the plant. OpenModelica can own liquid mass, composition, pressure and energy. A visible fill level can be driven by its actual metered transfer, while Isaac owns the container, support contacts, conveyors and robot. The two representations describe one material quantity; they must not both add it to the plant inventory.

## 3. Handoff requirements for the next design

Each process edge needs a contract before an equipment model is considered connected:

| Requirement | Required meaning |
|---|---|
| Product and carrier identity | Persistent package/carrier IDs, batch lineage, contents and tare; no new package ID at an internal boundary |
| Physical ports | Sender outlet and receiver inlet transforms, transfer direction, elevation, support surface, permissible gap and approach envelope |
| Driving mechanism | Belt contact, pusher, gravity chute, robot motion or metered fluid flow actually moves the material |
| Receiver readiness | Capacity and occupancy, correct container/recipe, alignment, station availability and isolation state |
| Sender release | A ready receiver permits release; a command acknowledgement alone does not prove receipt |
| Material in transit | Material that has left the sender but not reached the receiver remains explicitly owned and accounted for |
| Completion | Independent physical arrival/occupancy or metered received quantity establishes receipt; commit is idempotent |
| Backpressure | A full or unavailable receiver prevents further release and eventually constrains upstream production through finite buffers |
| Abnormal outcomes | Jam, fall, spill, incomplete fill, misroute, lost acknowledgement and timeout have explicit states and physical destinations |
| Recovery | Clearing, rejection, rework or restart preserves actual objects and remaining inventory; it does not reset the consequence away |

Reservation, readiness, transfer, physical receipt and accounting commit must be separate states. A failed acknowledgement cannot reverse an actual physical transfer; a replayed acknowledgement cannot create a second item. Cross-boundary messages need item/transfer IDs and timestamps, but physical truth must remain independent of potentially manipulated messages.

The current interface inventory makes the missing connections concrete:

| Interface | Current implementation | Required revision |
|---|---|---|
| Empty-container supply to filler | A virtual arrival timer; no physical empty-container stream | Explicit container entry, transport, indexing and container-present evidence |
| Liquid buffer to container | Finite-rate liquid transfer into a virtual CAN inventory | Bind the metered transfer to the actual container at the nozzle; retain spills and incomplete fills |
| Filled container to infeed belt | New prefilled box created on the belt | Same container physically exits the filler through a specified discharge mechanism |
| Belt end to robot pickup | Actual belt contacts, geometric photoeye predicate and grip/lift | Retain physical transfer; define stop/support geometry and independent arrival sensing |
| Robot to inspection fixture | Actual placement, occupancy interlock and timed dwell | Retain handling; specify a measured inspection result or describe the station as a dwell fixture |
| Fixture to outfeed belt | Actual pickup, release and stable placement | Retain transfer; define receiving occupancy and jam/clear behavior |
| Outfeed to next process | Body crosses an outside marker after accepted placement | Declare a factory exit, or add an actual receiving station if this is an internal edge |

For fluid-to-fluid operations, continuity means a connected mass/energy transfer with consistent port states; it does not require tracking individual liquid particles. For the discrete packaging chain, continuity also requires the actual workpiece path. These are complementary requirements at different physical scales.

The main material chain should become:

```mermaid
flowchart LR
  EC[External empty container inlet] --> IN[Indexed container conveyor]
  IN --> F[Physical filling position]
  P[Process buffer and metered liquid port] --> F
  F --> S[Sealing and measured weighing station]
  S --> L[Physical line A or B discharge conveyor]
  L --> Q[Finite accumulation and pickup zone]
  Q --> R[Robot transfer]
  R --> I[Defined inspection or processing station]
  I --> SORT[Accepted or rejected route]
  SORT --> OUT[Outfeed receiving zone or declared factory exit]
```

The chain specifies the required behavior, not a claim that sealing and weighing are already implemented. A compact first implementation can use one transfer mechanism per boundary and a logical sealing operation, provided occupancy, timing, acceptance and physical exit are explicit. The station should be called a dwell fixture until it actually measures or processes something relevant to product acceptance.

For each modeled boundary, require an uninterrupted trace of the same item crossing from sender to receiver. Video alone is insufficient: pair it with transforms, contact/occupancy observations, actuator commands, mass transfer and custody events. Include a receiver-blocked case and a transfer-failure case in its eventual qualification. These are proposed acceptance requirements; no new runs were started for this review.

## 4. Existing mechanisms worth retaining

The shared-resource architecture is reasonable. Two production lines let one line heat or clean while the other produces, so local actions can propagate through water, thermal capacity or downstream congestion. CIP consumes real modeled resources and keeps equipment unavailable after a failed cleaning attempt. Finite inventories and downstream custody prevent an unlimited sink from hiding congestion.

The native robot path also contains real integration. OpenPLC release permits affect the continuing process model. Conveyor motion and gripping use PhysX; actual grip and lift precede the custody claim; placement and stable release precede delivery acceptance. This is more than an independent robot animation. The missing filler handoff and finite task limit still prevent calling it a fully connected sustained production line.

The capability gateway, separate knowledge provider, immutable source identities, paired clean references and preserved failures are useful benchmark infrastructure. Keep them while revising the plant. They address reproducibility and experimental fairness, although they do not establish industrial realism by themselves.

## 5. Capacity must agree across backends

The downstream abstractions currently change the job as well as the simulator:

| Setting | Event service | Native recordings |
|---|---:|---:|
| Products per job | 2 | 1 |
| Typical contents per job | About 1 kg | About 0.5 kg |
| Service timing | Declared 60 s, plus integration scheduling | Two normal deliveries at 96.5 and 156.1 s |
| Queue limit | 12 queued products | 4 total, with 2 outstanding products per lane |
| Continuous production qualification | Finite 9000 s campaigns | Two-delivery task |

The recorded 59.6 s interval corresponds to about 30.2 kg/h if a 0.5 kg job repeated at that rate. This is an illustrative estimate from two deliveries, not a measured sustained capacity. It is below the configured 50 kg/h order demand, while the event service's approximate nominal capacity is 60 kg/h. See [process configuration](../configs/scenarios/processnet_runtime_v1.json), [native override](../sim/native_factory/process_worker.py), and the [saved native comparison](../outputs/native_video_suite_v3_20261024/comparison_final/comparison.json).

Select the handling unit deliberately: one bottle, a two-bottle carrier or another defined package. Then align mass, dimensions, gripper contact, task time, queue units, container ingress and demand across backends. Adding another arm is a later capacity option; it does not repair a missing transfer or mismatched job definition.

The saved normal training data also require a careful capacity interpretation. Across six 9000 s runs, shipment is 83.33–84.42 kg against 250 requested 0.5 kg containers. Startup accounts for part of the difference. In seed 191000, the 3600–4200 s output rate is 60.27 kg/h, then 33.14, 38.17 and 52.20 kg/h over the following inspected windows; the queue moves between full and empty. Outstanding unstarted orders are 49 at 3600 s and 71 at 9000 s. This finite trace does not establish stable long-run capacity or prove permanent overload. It does show why one successful batch or a final mass balance cannot qualify the nominal production envelope. The hash-checked readback is in [review evidence](../outputs/testbed_design_review_20261026/review_evidence_v3.json).

Normal qualification should distinguish startup backlog, planned batching, temporary starvation, sustainable demand and deliberate saturation. Buffers should absorb short variability, not disguise a persistent service deficit.

## 6. The concentration branch needs an operational role

The current concentration model has genuine pressure-dependent phase change and condenser load. Its output is nevertheless an external receiver, rather than material feeding the two batch lines, packaging or robot. The sequence ends at COMPLETE; it has no repeated batch, discharge/condensate capacity cycle or CIP/restart sequence. It is presently a finite shared-utility process fixture.

A shared-utility branch can be a legitimate industrial coupling. Every unit need not sit in one serial chain. The problem is that the present product/campaign contract does not explain how this branch's production and maintenance relate to plant orders or downstream acceptance. Two options remain defensible: explicitly keep it as a separate product/process module with its own demand and outcome, or give its output a real upstream/downstream material role. The latter requires a proper intermediate store and composition/energy mapping.

Do not simply feed its output into the recipe-B input. The phase model tracks a few ppm of a passive tracer in water, whereas the batch recipes use 30% and 60% of an inert ingredient B. Those are different material definitions. Linking their counters would create a false process connection.

The current native recording further limits what the video can show. Its phase cycle completes at plant time 2894.2 s; native handoff begins at 3623.3 s. CIP is IDLE at handoff and active by the saved final state. Thus the recording demonstrates continuing process/handling coupling, but not simultaneous active evaporation, condensation and robot production throughout. Future campaign design should make the intended interactions occur naturally in the observation window, without resetting states for a shot. See [native handoff](../outputs/native_video_suite_v3_20261024/normal/server/warmup_boundary.json) and [final process state](../outputs/native_video_suite_v3_20261024/normal/server/plant_final/summary.json).

## 7. Physical accuracy and measurement boundaries

| Component | Current defensible use | Gap relevant to research conclusions |
|---|---|---|
| Supply and utility circuits | System-level pressure, flow, finite energy and actuator dynamics | Pump, valve, wall and loss coefficients are mostly engineering assumptions; no equipment calibration |
| Batch mixing and treatment | Finite two-zone mixing and lumped thermal/material dynamics | Constant water-like properties; heat/hold quality is a benchmark specification, not a chemical or biological process validation |
| Phase module | IF97 equilibrium water model with dilute passive tracer | Prepared vacuum initial condition, no vacuum preparation/noncondensables model or multicomponent separation claim |
| CIP | Resource competition, exclusion, persistent residual and recovery | Fixed exchange proxy and ideal liquid measurements; no wash hydraulics, spray coverage or validated cleaning chemistry |
| Rigid packages | Contact, belt travel, grasp, lift, placement and collision | Sealed-package proxy; no liquid slosh, seal integrity or package thermal exchange |
| Inspection | Occupancy, robot-clear and timed handshake | No independent quality measurement at the station; handling success and product quality are different outcomes |

Independent conservation audits, property reconstruction and solver-domain repair are valuable numerical verification. They do not calibrate a real plant. A conservative but wrong heat-transfer coefficient can still produce an excellent energy balance. Validate the quantities that drive the research conclusion: relative process delays, resource competition, buffer depletion, package transfer and recovery.

Use a parameter registry with units, bounds, source, uncertainty and owning backend. Some JSON utility fields describe the inherited low-order model while the FMU owns the actual circuit parameters. An accepted JSON override is not evidence that the corresponding FMU equipment changed. A resolved manifest should expose which values affect the compiled FMU, which affect Python control/production, and which only affect scene geometry. Unknown or inactive overrides should fail clearly.

A visual consistency issue also deserves repair: current vessel gauges normalize several production inventories by 8 kg, while process capacities are 30 kg. They clip at full scale. Visible pipe placement and gauge scales should derive from the same component/port specification as the runtime, so the display cannot imply a connection or saturation that the model does not contain.

## 8. Control, protection and material recovery

Process/utility protection is a sensible layer, including independent measurements and latched reset conditions. It currently uses ideal physical truth, and most process control executes in Python. OpenPLC controls the downstream cell, not every plant controller. These are acceptable reference configurations when stated explicitly.

The observation model should be separate from both the process and evaluator. Batch instruments already have filtering/noise; utility and CIP values often come directly from physical state, and several robot occupancy signals are geometric predicates. Extend measurement latency, resolution, staleness and fault behavior where they affect detection or attack feasibility. Give protection an explicit measurement profile rather than silently assuming either perfect protection or a shared compromised sensor.

CIP should retain the distinction between controller completion and true residual cleanliness. Its current scope covers mixer/reactor equipment, not every displayed pipe, buffer, filler and phase vessel. Define which wetted assets require cleaning and why. Either route the shared skid to those assets with isolation rules, or state their separate cleaning boundary. Do not depict universal plant cleaning based on the presence of one CIP vessel.

Native infeed capacity is currently based on outstanding unclaimed items. A fallen item remains outstanding, even if it no longer occupies belt space. That can be a valid production obligation, but it is not a geometric full-belt sensor. Model physical occupancy, unresolved material and scheduling obligations separately. A fall needs a collection/quarantine/rework route and an explicit clearing action.

Strict FIFO also makes a missing head item block reachable items from another lane. That is a scheduling policy, not an unavoidable property of the robot. Keep FIFO available for order-preserving campaigns, and consider a separately declared work-conserving dispatcher. Report which policy creates a cross-line blockage. Similarly, justify railings, end stops and jam protection from the chosen equipment layout instead of omitting them simply to make an attack visible.

## 9. Benchmark validity and configurable threat models

The existing separation of information, action authority and knowledge is worth keeping. The main study still covers a narrow profile: fixed-onset SET schedules, limited observations, optional private-objective feedback during search, and no online replanning. Native Boolean modification/drop is an application I/O gateway; drop holds the last value. It does not establish generic packet interception, delay, reordering, PLC compromise or network exploitation.

Define each attack at its actual receiving boundary. For example, falsifying a filler-ready sensor, altering a belt command and replaying a transfer acknowledgement have different prerequisites and effects. A physical empty-container shortage is a disturbance, not automatically the same threat as a forged ready message. Preserve these differences in permissions, event semantics and causal labels.

The oracle should separate intervention, local response, physical transfer failure, quality/delivery consequence and recovery. A command being modified is not by itself a harmful attack. A fallen package, unchanged production or a disturbance absorbed by inventory are all valid outcomes.

The current objective integrates shipment deficit up to the first later detector alarm. No response controller acts at that alarm. It therefore measures delayed shipment before detection, not harm prevented by the detector. Buffered propagation may occur after an early alarm, yielding little pre-alarm loss but substantial later loss. Report fixed-horizon consequences, detection timing and recovery separately. If actual mitigation is a future question, implement and specify the response policy as another module.

Primary spill/reject weights are currently zero. That is a declared delivery task, but cannot serve as the sole measure of general physical risk or quality failure. Use a published outcome vector and task-specific objectives rather than an unexplained mixture of kg, seconds and cycle counts.

Equal logical episode budgets, matched seeds and frozen knowledge support a fair pilot. Equal episodes do not equal compute, signal-seconds of physical disturbance, or ability to use text. The two-repeat, eight-candidate study is an integration pilot; it cannot settle broad strategy rankings. Keep model-call/token cost, invalid plans, simulation failures, wall time and query feedback visible.

## 10. Normal campaigns and scalable execution

The current factory worker varies seed-dependent pump wear, ambient phase and measurement noise. It holds the nominal order interval, recipe rotation, initial configuration and phase-start schedule fixed. Disjoint seeds protect run-level data separation, but do not establish generalization to unseen campaigns or plant topologies.

The already saved first-four-run coverage records all expected phase and CIP states. Joint two-line/CONCENTRATE/nonidle-CIP exposure is only 132–148 of the 600 intervention seconds, and zero in the inspected post-intervention windows. These are sampled state-overlap predicates, not measured simultaneous resource flux. They show the need to design campaigns around actual resource use and transfer opportunities rather than the number of displayed components.

The next design should specify startup, sustainable nominal load, staggered lines, recipe change, one-line CIP, planned pause/restart and near-capacity operation. Treat out-of-envelope overload separately. Partition whole campaigns and operating configurations before collecting new benchmark data. Include a mode-aware threshold and a simple dynamic/residual baseline alongside MinMax and GDN when evaluating whether added complexity tests useful dependencies.

Scalability remains a property to measure. Saved normal runs take roughly 1250 wall seconds for 9000 simulated seconds; pump-stop controls previously approached the 3600 s RPC deadline. Fork/cache reuse reduces repeated prefix work without changing the physical model, but native ROS2/OpenPLC/Isaac coordination is a different workload. Headless batch execution and selected native confirmation remain reasonable, provided the service and native paths share a qualified handling contract and their outcomes are not pooled without evidence.

## 11. Lessons from original testbed sources

HAI supports coupling real processes through an explicitly modeled HIL system. Its original paper describes the water-to-water boiler proxy and signal-level generator interaction; the 2021 paper describes changed coupling factors, retuned control and varied benign setpoint schedules. The relevant lesson is to define the coupling and its operating envelope, not to count equipment. See [HAI 2020, section 2](https://www.usenix.org/system/files/cset20-paper-shin.pdf) and [HAI 2021, sections 2 and 3](https://cset21.isi.edu/papers/cset21-1.pdf).

NoBOOM is a collection of real chemical-process datasets, not a single executable whole-factory simulator. Its main paper separates induced cause, recognized effect and recovery labels, and describes the exclusion of startup/shutdown for the relevant datasets. Our planned inclusion of those phases therefore needs its own protocol. See [NoBOOM, sections 3 and 4](https://papers.nips.cc/paper_files/paper/2025/file/96f8c5e879c339dae55e6c2188b02a33-Paper-Datasets_and_Benchmarks_Track.pdf).

The batch-distillation companion gives equipment roles, a P&ID, instrumentation uncertainties, operating conditions and matched experiments. That is the level of traceability to adopt; adding an evaporator icon does not recreate its separation plant. See [companion paper v2, plant description and measurement tables](https://arxiv.org/pdf/2510.18075v2). The local original PDFs and extracted full-text sections were inspected; [retrieval records](../outputs/testbed_reference_review_v1/retrieval.json) retain their hashes. This review makes no new novelty-exclusion claim.

## 12. Recommended revision order

| Priority | Design deliverable | Completion criterion before new comparisons |
|---|---|---|
| P0 | Process/material graph and boundary inventory | Every inlet, outlet, internal handoff, waste and external source/sink has an owner and role |
| P0 | Spatial handoff map | Conveyor endpoints, filler position, fixtures and robot approach regions actually meet; transfer mechanism and support are specified |
| P0 | Continuous package lifecycle | Empty-container ingress through filling, discharge, robot transfer and exit uses persistent identity/body and actual physical receipt |
| P0 | Common handling unit and capacity budget | Event/native mass, products/job, queue units, demand and cycle semantics agree, or are explicitly different benchmark tasks |
| P0 | Campaign and recovery specification | Intended shared-resource interactions are reachable; sustainable nominal operation and all failure destinations are defined |
| P0 | Measurement, control and protection map | Each controller sees declared instruments; trusted truth is reserved for accounting/evaluation; protection assumptions are explicit |
| P1 | Resolved parameter/scene registry | Physics, control and visual ports/scales derive from declared owners; inactive overrides cannot silently pass |
| P1 | Phase and CIP scope revision | Repeated production/cleaning or an explicit separate-module boundary; no false material mapping |
| P1 | Evaluation task families | Delivery, quality, transfer failure, detection and recovery have compatible but distinct outcomes |

The strongest research direction remains a question about dependencies: under explicit local information and action authority, when does an intervention remain local, when does it propagate through real transfers/shared resources, and how do control, protection, scheduling and detector placement change that outcome? A related question is whether conclusions survive replacing a service approximation with native handling. These are candidate questions, not established novelty.

The next concrete work should be the port-by-port process layout and handoff specification. The current prototype should remain available as a versioned regression baseline. No historical failures or nulls should be rewritten, and any later physical/control change requires a new qualification and data identity.

## 13. Evidence and current execution status

The read-only companion script [read_saved_evidence.py](../outputs/testbed_design_review_20261026/read_saved_evidence.py) records hashes for 26 implementation/configuration/document sources, six training summaries, one normal trace, the native comparison and actual native timing/configuration files. It does not instantiate a simulator, read holdout contents, retrain a detector or inspect search outcomes. Earlier local evidence files are retained. The final [review_evidence_v3.json](../outputs/testbed_design_review_20261026/review_evidence_v3.json) includes native process timing and distinguishes the design file byte hash from its canonical JSON identity.

Existing v5 normal/train/threshold-lock stage exit receipts report success. The existing independent calibration audit reports all 20 declared worlds completed. Holdout-start markers exist, but no full holdout/matrix qualification is established here. The old driver sessions are absent and its status file is stale. The experiment goal remains paused for this design review. Historical architecture/results documents describe different versions and should be read with their artifact identities, not as a single current readiness statement.
