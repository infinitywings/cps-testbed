# Continuous Material Chain Design

26 October 2026, America/New_York. Status: proposed engineering design, not an implemented or qualified runtime.

The factory will turn finite liquid stocks and externally supplied empty containers/lids into uniquely identified, filled, closed and inspected packages. The same container body must physically travel through every packaging station. Conveyor ends meet the next station's supported inlet; a transfer command is followed by actual arrival evidence. Filled packages will no longer be created at an internal conveyor position.

The design retains two recipe lines, shared water/hot/cold utilities, finite CIP and one ROS2-controlled UR10. A concentration product receives its own material definition and reaches the B packaging station through a dedicated filling head. This makes the phase module a material supplier to the production chain as well as a utility load.

Machine-readable parameters and connections are in [material_chain_v1.json](../../configs/design/material_chain_v1.json). Exact packaging boundaries and failure behavior are specified in [the handoff contract](MATERIAL_CHAIN_HANDOFFS_V1_EN.md). This proposal addresses the gaps in [the design review](../TESTBED_DESIGN_REVIEW_2026-10-26_EN.md); existing runtime configurations, study data and failures remain versioned separately.

## 1. Product and handling unit

Use one rectangular, lidded container with a nominal 1 kg liquid fill as the common handling unit. This avoids an additional two-bottle assembly station and gives the service and native backends the same product/job definition.

| Property | Proposed value and meaning |
|---|---|
| Outer body | 160 × 120 × 80 mm, hollow collision shell and floor |
| Inner liquid space | 158 × 118 × 76 mm; 1.416944 L geometric capacity |
| Body and lid tare | 0.09 kg body and 0.01 kg lid, independently accounted dry parts |
| Target contents | 1.00 kg; nominal sealed gross mass 1.10 kg |
| Operating high-high fill | 1.10 kg, an instrument/protection setting rather than the physical overflow capacity |
| Lid | 160 × 120 × 3 mm, flat grasp surface, separate persistent part identity |
| Body root | Same rigid-body identity from external entry to exit; no replacement after filling or capping |
| Material approximation | Nonreactive water-like liquids; constant density/cp for formulation lines, dilute-water IF97 phase branch |

These dimensions and masses are prototype assumptions, not a commercial-container specification. The empty body is an open container, not a solid cube that obstructs the nozzle. The lid travels from a finite magazine through a guided feeder and press. A latch constraint may be established only after physical seating/contact; it must not move the lid or reconstruct the container. The physical attachment is a closure proxy, not a qualified hermetic seal.

The grasped assembly includes both body and lid. Gripper evidence must resolve the held lid to the attached body and track the body lift. Nominal force and trajectory settings require new qualification for the 1.10 kg assembly; earlier handling success does not certify this package.

## 2. Complete process and material graph

```mermaid
flowchart LR
  W[W101 finite water] --> WA[Water feed A]
  W --> WB[Water feed B]
  B[S102 ingredient B] --> BA[Ingredient feed A]
  B --> BB[Ingredient feed B]
  WA --> MA[M_A blend]
  BA --> MA
  WB --> MB[M_B blend]
  BB --> MB
  MA --> RA[R_A heat hold cool]
  MB --> RB[R_B heat hold cool]
  RA --> BUA[BUF_A finite product buffer]
  RB --> BUB[BUF_B finite product buffer]
  BUA --> DA[D_A dose head]
  BUB --> DB[D_B dose head]
  DA --> FA[Physical filler A]
  DB --> FN[Normal nozzle at filler B]
  W --> E[E300 vacuum concentration]
  TS[TR303 dilute tracer stock] --> E
  E --> C[C301 condenser]
  C --> CR[COND304 finite condensate receiver]
  CR --> NW[External nonproduct water receiver]
  E --> BR[B302 finite cooled product receiver]
  BR --> FR[Dedicated R3 nozzle at filler B]
  FN --> FB[Same physical filler B nest]
  FR --> FB
  EA[External empty bodies A] --> IA[Infeed A]
  EB[External empty bodies B] --> IB[Infeed B]
  IA --> FA
  IB --> FB
  FA --> CA[Physical capper A]
  FB --> CB[Physical capper B]
  LA[Finite lids A] --> CA
  LB[Finite lids B] --> CB
  CA --> QA[Checkweigher A]
  CB --> QB[Checkweigher B]
  QA -->|measured reject| LRA[Finite local reject A]
  QB -->|measured reject| LRB[Finite local reject B]
  QA -->|accepted| AA[Two accumulation zones A]
  QB -->|accepted| AB[Two accumulation zones B]
  AA --> PA[Retained pickup A]
  AB --> PB[Retained pickup B]
  PA --> ARM[Shared UR10]
  PB --> ARM
  ARM --> Q[Q502 released-package final check]
  Q -->|same robot unloads| GO[Good outfeed]
  Q -->|same robot unloads| RO[Reject outfeed]
  GO --> GR[Finite good receiver]
  RO --> RR[Finite reject receiver]
  GR --> GX[Witnessed warehouse dispatch]
  RR --> RX[Witnessed reject collection]
```

Every arrow has a material role. Liquid edges carry measured mass, species, enthalpy and lineage. Dry/discrete edges carry persistent objects. The diagram's normal/R3 branches represent different nozzles at one B nest; they are not two incoming belts or permission to mix the products.

Shared utilities and CIP add separate resource/return connections:

| Resource | Recipients and return boundary |
|---|---|
| Hot circuit | R_A, R_B, evaporator and CIP heat exchanger; finite supply/return energy and flow |
| Cold circuit | R_A, R_B, condenser and new B302 cooling branch; finite refrigeration and return load |
| Water | Production feed pots, phase charge and CIP day tank; each actual withdrawal debits the shared stock |
| CIP skid | Exclusively leased wetted asset, isolated product path, measured wash return to finite waste |
| Waste | Drains, wash/rinse and filler drip trays remain stocks until measured external discharge |

Utility fluid never becomes product/wash liquid through a heat-exchange connection. All retained liquid, pipe/pump hold-up and waste contribute to inventory. Neither a drawn pipe nor a message creates a material transfer.

## 3. Physical packaging layout

![Proposed material chain layout](figures/material_chain_layout_v1.svg)

The layout is a candidate top view, not a screenshot or verified CAD. Coordinates use the robot's cell frame. Translating the whole cell upward by 0.68 m places its 0.12 m deck at world z = 0.80 m. The body root is cell z = 0.16 m on that deck. This keeps the useful relative pickup geometry while allowing a common work surface.

Both lanes move in the negative x direction. Their centerlines are y = −0.35 m and −0.75 m. Each powered segment has a 0.24 m support width and meets the next segment at the same declared deck port.

| Station per lane | Inlet x → outlet x, m | Function and finite capacity |
|---|---|---|
| External receiving belt | 4.70 → 4.40 | New empty body enters here, fully supported before crossing the factory boundary |
| IN | 4.40 → 3.45 | One empty container waiting for the filler |
| FILL | 3.45 → 2.85 | One clamped body; nozzle center x = 3.15 m |
| CAP | 2.85 → 2.35 | One body; physical lid feed and press at x = 2.60 m |
| WEIGH | 2.35 → 1.95 | One body; stopped measurement and supported lateral reject transfer at x = 2.15 m |
| ACC1 | 1.95 → 1.60 | One independently stopped accumulation zone |
| ACC2 | 1.60 → 1.25 | One independently stopped accumulation zone |
| PICK | 1.25 → 0.45 | One retained package; commissioned pickup target x = 0.65 m |

The 0.16 m body's leading face meets the indexing stopper at x = 0.57 m when its center is at x = 0.65 m. An independent retainer at x = 0.47 m remains inside the belt end at x = 0.45 m. A failed photoeye can cause a jam or misposition, but need not automatically cause a fall. Mechanical barriers are part of the design and must remain represented during attacks.

Nominal interfaces coincide. Initial construction tolerances are 2 mm port mismatch, 1 mm deck step and 4 mm maximum unsupported gap, with a 30 mm bridge plate where needed. These are candidate acceptance limits, not established transfer capability. The physical construction must include nonoverlapping collision geometry, continuous support and compatible surface velocities. Equal endpoint coordinates alone do not establish successful transfer.

The robot places a released package on Q502 at (0.65, 0.25, 0.16) m, then on either the good outfeed at (0.35, 0.65, 0.16) m or reject outfeed at (−0.35, 0.65, 0.16) m. Each outfeed moves in positive y from 0.45 to 1.65 m and connects directly to a three-zone receiving conveyor from 1.65 to 2.55 m. Both the outfeed and receiving section have real support, occupancy and drive behavior. The warehouse/collection boundary is after the receiving section, not at the robot's placement point.

## 4. One package through the complete chain

1. An order reserves a recipe, available liquid and packaging resources. A finite external dock releases an empty body onto its support belt. It has a body ID and tare mass, not product contents.
2. The body crosses the factory inlet and travels by belt contact through IN. No `create_workpiece` operation occurs inside the line.
3. At FILL, the indexing stopper and clamp position the actual body under the nozzle. The controller uses its declared instruments to decide whether to fill.
4. Metered liquid leaves the actual dose/source inventory. Geometry determines how much enters the open body and how much reaches the drip tray. Body contents, energy, lineage, visual level and mass properties follow that received quantity.
5. The nozzle retracts and the same filled body moves to CAP. A separately identified lid arrives from its magazine, seats under the press and is latched by the declared closure model.
6. The assembly moves to WEIGH. After the belt stops and the load settles, measured mass, lid seating and ID observations determine its control disposition. A local bad/unclosed package follows the physical side-transfer route to a finite local reject receiver.
7. An accepted assembly advances through ACC1/ACC2 into PICK. Readiness means a package is physically at the indexed pickup position; it does not transfer custody to the robot.
8. The UR10 physically grips the lid/assembly and lifts the same body. Only witnessed grasp/lift establishes robot custody. It places and releases the body on Q502.
9. Q502 measures the released assembly. The same robot subsequently picks it up and places it on the corresponding outfeed.
10. Contact-driven outfeed and receiving conveyors move the body through their finite zones. Dispatch is counted only after physical export and receiver acceptance; a robot placement is an internal handoff.

Open bodies travel slowly on level supports before closure. The reference design uses 0.04 m/s before sealing, 0.08 m/s afterward and a candidate acceleration limit of 0.10 m/s². These motion assumptions require checking against open-container behavior; the reference liquid model does not establish slosh or impact-fracture accuracy.

## 5. Filling and accounting across the physics boundary

There is one contents inventory. For each integrated transfer:

```
source debit = container receipt + drip tray receipt + retained transfer-line change
species debit = sum(species receipts and retained species change)
enthalpy debit + declared transfer work/heat = enthalpy receipts and retained energy change
```

The process model owns liquid quantities. Isaac owns body/lid motion and contact. Isaac body mass mirrors body tare plus actual contents; the lid retains its own mass. Adding a mirrored mass does not add another liquid inventory to the whole-factory ledger. Dry-part stocks, containers, lids and dry scrap have a separate count/mass balance.

While a physically restrained container fills, update its mass, center of mass and inertia at a defined physics boundary. Retain the body frame and measured pose/velocity. Do not replace the object, assign a new pose or treat content mass as rigid-body scale. The supported mass-property API is an implementation mechanism, not proof that a chosen update sequence is dynamically correct; that sequence needs native checks.

A false container-present signal must not make a nonexistent container receive fluid. Conversely, the private geometric oracle must not silently close the valve for a fooled controller. The delivered command drives the valve, and actual geometry settles receipt/spillage. Independent protection may stop the valve only through its explicitly modeled instrument/authority path.

The reference coupling keeps the 0.1 s process transaction and six 1/60 s rigid-body steps. Nozzle command and integrated source flow need a conservative substep settlement rule. A stable clamped body permits a simple flow interpolation; if the body moves or leaves the stream, substep geometry determines capture. The settlement must retain any closing-valve tail and partial transfer rather than assign the whole interval to a stale container pose.

The inner dimensions imply about 1.417 kg of upright water capacity. A 1.10 kg high-high trip must not be implemented as physical clipping. If failed control permits continued inflow, extra retained liquid is limited by geometry and actual overflow goes to the drip tray. A sealed package falling without a modeled rupture remains a displaced package; it is not automatically relabeled as destroyed or spilled material.

## 6. Capping, measurement and dispatch

Each lane has a 12-lid working magazine and explicit external replenishment. The escapement releases one actual lid into a guided path above the correctly indexed container. The press retracts after seating. If a lid is absent or crooked, preserve that physical condition; a timer cannot set the package to closed.

WEIGH measures gross support load after settling, observes the body ID and separately checks lid seating. A missing 10 g lid could fall inside a 20 g gross-weight tolerance, so weighing alone is not sufficient. Use the lid-presence/seating channel independently. Candidate reference tolerances and instrument noise/latency must be frozen before comparisons, not selected from attack outcomes.

A support-load instrument should derive its reference from actual settled support reaction, with declared sampling/filtering/error. Private `get_masses()` values remain useful audit truth. Reading the true product-quality flag is not an inspection sensor. The perfect-instrument profile may be retained as an explicitly labeled reference, alongside delayed/noisy instrument profiles.

Local missing-lid, fill-mass or unreadable-ID rejects use a supported side-transfer deck at the checkweigher. Its pusher/cross belt opens the side guide and moves the same package to an outboard two-slot tray. If that receiver is full, the station waits and blocks the line. The robot is not required to suction-grip an unclosed package to rescue ordinary pre-inspection rejects.

Q502 provides a second, released-package check after robot handling: stable gross load, lid seating/orientation and observed ID are compared with the recorded public order/batch-release message. This can reveal handling loss or message inconsistency. Chemical composition and true thermal treatment history remain private evaluator outcomes. A normal controller may release a bad product if its allowed instruments/messages have been fooled; the evaluator records the false acceptance separately.

Good and reject outfeeds each have two zones, followed by an actual receiving section with three zones. An external warehouse/collection availability schedule controls the final release. Stopper/retainer geometry prevents a full or unavailable receiver from becoming an invisible unlimited sink. The final boundary requires full-body crossing and unique receiver acceptance. A lost acknowledgement leaves an exported-but-unacknowledged state for reconciliation, not a second shipment or a replacement package.

## 7. Integrating the concentration product

The phase branch produces SKU R3, water with about 2 ppm of passive tracer T. R1/R2 use ingredient-B fractions of 30%/60%; ingredient B and T are distinct conserved species. Treatment-history metadata is also separate from both species. The existing four-field packet representation must therefore be extended or adapted with explicit species names, rather than reusing its quality-history field as tracer mass.

The proposed R3 path is:

```
W101 + finite TR303 tracer solution
    -> E300 evaporation
    -> finite 4 kg B302 receiver with shared-utility cooling
    -> dedicated R3 metering line and nozzle
    -> the actual empty container at FILL_B
    -> the same CAP_B / WEIGH_B / PICK_B / robot / receiving chain

E300 vapour -> C301 -> extraction pump -> finite COND304
    -> declared external nonproduct-water receiver
```

B302 is not a sink counter. It retains actual mass, species, temperature and lineage, accepts only available volume, and blocks withdrawal from E300 when full. Its new cold branch contributes signed heat, return load and thermal storage to the common utility balance. Hot product waits for the declared packaging-temperature limit.

The B filler has a mechanically indexed two-head carriage: one wetted head from normal D_B, another from B302. Their internal liquid paths do not join. The carriage position selects which nozzle is above the same container nest; commands and feedback remain explicit. This avoids filling a small R3 batch into the normal 1.5 kg dosing inventory or diluting it with ingredient B.

R3 scheduling initially requires at least 1.25 kg in B302, compatible concentration and acceptable temperature, plus a reserved 1 kg order and packaging resources. This reserve includes a candidate allowance for priming/heel, not a verified yield. The original single phase cycle yields about 1.16 kg, so the campaign may require two actual cycles before packaging the first R3 order. The 4 kg buffer accommodates accumulation. Pipe/pump hold-up must be modeled and measured; it cannot disappear when the route changes.

The initial R3 campaign requests one 1 kg package in 9000 s, replacing one normal B-line order rather than adding demand. Its proposed due window is 5400–8400 s; if source readiness misses that window, retain the missed order. The small phase branch is not assigned the normal line's 20/25 kg/h demand. Its sustainable output and repeats require their own capacity qualification.

For repeat operation, retain the evaporator heel, condensate and all counters. Meter replenishment water and dilute tracer solution from TR303 rather than resetting tracer to 3 mg. For example, a nominal 0.35 kg heel at 2 ppm retains 0.7 mg T; replenishing to an initial 3 mg total T would require about 2.3 g of a 0.001 mass-fraction stock solution, with that solution's water and energy also counted. The controller must use its declared measurements/state estimate; those illustrative exact numbers do not grant access to truth.

The first reset may declare prepared vacuum initial conditions. Repeated cycles and cleaning may not restore pressure/volume by assignment. New extraction, replenishment, phase-compatible cleaning and recovery sequences must preserve the physical state and qualified property domains. Vacuum preparation, noncondensables and liquid-pump suction fidelity remain additional model requirements when a campaign depends on them. The current single-cycle phase gate does not qualify this repeated process.

R3 head changeover finishes the current fill, closes/retracts both heads, verifies the physical carriage position and cleans the relevant head. Normal D_B stock stays isolated and accounted for. Previously sealed R1/R2 products can continue downstream with their own IDs and lineage. A short R3 supply waits; it cannot be topped up from normal product or fresh water.

## 8. Demand, queues and shared scheduling

At an assumed 60 s robot cycle, a 1 kg package gives an arithmetic service limit of 60 kg/h. That cycle must include pickup, Q502 loading/checking, regrasp and final outfeed placement. The proposed reference demand is 40 kg/h total, with 50 kg/h as a high-load target. These correspond to one order every 180 or 144 seconds per line. B orders are offset by half that interval; orders use the half-open interval [0, horizon). The robot's arithmetic utilizations are 2/3 and 5/6; neither is a demonstrated sustained operating point.

At 0.025 kg/s nozzle flow, ideal filling takes 40 s. Adding a provisional 5 s index/settle allowance gives 80 packages/h per filler before resource, capping and blockage effects. This only excludes an obvious sizing mismatch. Thermal processing, CIP, robot motion and source availability still determine actual capacity. Reference demand must be reduced or equipment capacity revised if normal qualification shows backlog grows unsustainably; it must not be relabeled as attack loss.

Each lane has seven physical container positions: IN, FILL, CAP, WEIGH, ACC1, ACC2 and PICK. Only the two accumulation positions plus PICK form its three-position post-check waiting queue. There is one shared active robot/inspection job. Each output path adds two outfeed and three receiver positions; each local reject tray has two. Physical occupancy, a production obligation and a custody obligation are different quantities.

For a planned 9000 s campaign, 40/50 kg/h implies about 100/125 one-kg orders. A finite external budget of 80 bodies and 80 lids per lane supplies 160 possible packages. Each lid budget comprises 12 initially present lids and 68 externally replenished lids. Container and lid ingress are visible and counted; an exhausted or full magazine blocks rather than silently replenishes. Defective packaging and source losses consume this same budget.

Orders admit containers only when liquid and packaging resources are reserved. Bulk production uses finite product-buffer reservations: a new 20 kg batch needs capacity for its eventual transfer, and concurrent reservations cannot use the same space. Demand, stock targets and recipe compatibility govern batch preparation; a production timer cannot create unlimited material or erase backlog.

The robot dispatcher uses earliest due date among observed-ready lane heads, FIFO within a lane and aging to avoid starvation. It does not select an item from hidden physical truth. A timed-out/unknown item remains unresolved in its lane; the other lane may proceed only through its declared readiness and clear-path conditions. Strict cross-lane FIFO can remain an optional scheduling profile, with its head-of-line blocking reported explicitly.

## 9. CIP and reverse propagation

CIP covers the wetted assets that the campaign actually reuses: mixing/thermal vessels, product buffers, dosing heads, filler paths and relevant phase assets. Each route specifies supply, isolation, return and waste destination. The first engineering implementation can retain the finite residual-film proxy, but must extend its material ownership and leases to the added assets.

Before cleaning, product routes are isolated, affected packaging positions are clear, an exclusive asset lease is held, and wash-return/waste capacity is available. A shared skid cleans one asset at a time. Measured wash/rinse discharge moves into the finite waste tank; no timer releases a dirty asset or drains liquid from the ledger. A failed cycle retains liquid/residue and requires an explicit safe recovery attempt. The phase equipment requires its own compatible enclosed-cleaning sequence; a vent/reset shortcut would invalidate the prepared-vacuum model.

The intended reverse chain under a blocked good receiver is:

```
GOOD_RCV full -> GOOD_OUT full -> Q502 cannot unload
    -> shared robot unavailable -> PICK/ACC zones fill
    -> WEIGH/CAP/FILL cannot release
    -> finite product buffer ceases accepting liquid
    -> thermal vessel holds product -> mixer/feed preparation waits
```

This is a propagation hypothesis to check under declared load and control. Separate events must show which physical or control condition became limiting and when. Shared thermal/CIP effects are reported only when actual resource flows and controller responses demonstrate them.

Full local reject trays block their checkweighers. Full B302 blocks phase discharge and can constrain the next phase cycle. Full condensate/waste receivers constrain their upstream process. Mechanical jams retain the actual object in transit. A fallen object can free belt area while remaining an unresolved material obligation; record both states and use an explicit collection/recovery mechanism. Recovery must preserve the object and remaining liquid, or record a real external disposal transfer.

## 10. Control, sensors and clock

Keep liquid production, packaging and robot controllers as replaceable modules. The current Python recipe/utility/CIP controls can sit behind typed ports during migration. The target IEC packaging PLC controls belts, indexing/clamping, filling permissions, lid feed, checking and routes. ROS2 executes robot trajectories and grip commands under cell interlocks. Calling every Python controller a PLC would not establish IEC/network timing.

The instrument chain is explicit: physical state/contact → measurement dynamics and error → delivered gateway payload → controller. A separate trusted branch supplies evaluation truth. The handoff contract lists sensor/command groups, including nozzle position, container/clamp presence, flow, load, lid seating, drive feedback, receiver occupancy and transfer receipts. Sensor quality and protection authority are configuration axes.

Use the common integer clock with 1/600 s units. Process coupling is 0.1 s, rigid-body steps are 1/60 s, and recipe/utility/packaging scans retain declared periods. A real PLC's repeated wall-clock scans do not advance a simulated dwell. Snapshot sequence, acknowledgement and clock echo remain separate from physical item arrival. Commands sampled at one boundary drive the following interval; future measurements cannot alter the preceding interval.

Messages include transfer ID, package ID, sender/receiver, sequence, epoch, creation tick, expiry and state. Candidate ready-permit TTL is 1 s and receipt timeout is 3 s, with slow filling/inspection operations using their own operation timeouts. A conveyor transit deadline must include travel/acceleration/dwell; a 3 s receipt timeout does not mean a 24 s conveyor traversal is allowed only 3 s. Exact per-interface deadlines belong to commissioning.

The trusted ledger records actual ownership and control claims separately. A forged receipt may fool a controller into releasing another body, but it cannot duplicate material in the evaluator. The following collision, blockage or misroute must remain physically possible. A policy/admission layer must not use hidden truth to repair the fooled controller's actions. An attack blocked by an actual interlock or mechanical barrier remains a valid null result.

## 11. Threat model and knowledge interfaces

| Profile | Example authority | Physical consequence to inspect |
|---|---|---|
| Local sensor | Modify/hold the delivered container-present, weight or lid observation | Wrong fill/release/reject decision, with actual body/nozzle/receiver state retained |
| Local actuator | Substitute a named belt, fill or routing command before independent protection | Motion, flow, jam or route response under actual constraints |
| Handoff message | Modify/suppress/replay a named peer's ready/receipt message | Whether sequence/TTL checks stop it, or which incorrect control belief propagates |
| Shared utility | Authorized utility SP/PV/output manipulation | Finite flow/energy and subsequent production/packaging response |

Each profile independently declares observations, actions, timing/rate budget and feedback. A capability to intercept a ready message does not grant write access to actor poses, source stock, the clock, private composition or the evaluator. The application gateway represents the declared message/value manipulation; a real Modbus/ROS2 transport experiment needs its own protocol adapter and qualification.

Knowledge levels can expose public I/O, local procedure contracts, the cross-process graph and authorized recipe/control/maintenance descriptions. These do not enlarge permissions. Search feedback may include a physical objective only when that oracle-query privilege is explicit. New RKA findings are not automatically available to testers.

## 12. Evidence and acceptance plan

| Gate | Required evidence |
|---|---|
| Static design | Resolved IDs/material types/owners, connected conveyor ports and compatible deck/clearance arithmetic |
| First continuous package | One empty body becomes a filled/closed package and reaches a receiver through uninterrupted motion and persistent identity |
| Both lanes and capacity | Sustained declared demand, actual resource sharing, measured cycle distribution, finite queues and workload balance |
| Fault and recovery | No-container filling, missing lid, jam, false ready, lost receipt, full receiver and fallen material retain correct inventory/identity and explicit recovery |
| R3 integration | Real repeated phase production, finite cooled stock, dedicated B head, material-species correctness and complete packaging route |
| Backend comparison | Service/native handling unit, stage/queue/receiver semantics matched; discrepancies quantified before method results are combined |

A continuous recording should follow the same package from the external empty-container dock through filling and physical exit. Pair it with source/receiver sensor traces, body/lid IDs and transforms, metered mass, actuator commands and custody records. A cut from an empty filler to an already filled box is not handoff evidence. New actor creation is accepted only at a declared external dry-material ingress or initial manifest placement.

The static checker can verify coordinates and accounting declarations. It cannot establish collision-free IK, actual bridging/contact, cap feeding/latching, dynamic mass updates, sustained production, cleaning efficacy or phase repeatability. Those remain future qualification gates. Fixed-horizon delivery, rejected/spilled material, detection time and recovery are separate outcomes; an alarm alone does not operate a mitigation controller.

## 13. Implementation sequence

First implement the continuous empty-container route through the connected supports and indexing positions. Add filling bound to that existing body and a physical lid feed/closure. Next add measured checking, local rejection, accumulation and receiving zones. Then reconnect the current ROS2/OpenPLC robot loop using the assembly identity and new final-dispatch boundary.

Extend CIP and the phase R3 route after that packaging chain exists. Qualify normal demand, failure handling and conservative accounting before regenerating detectors or resuming strategy comparisons. Keep the old filler-boundary actor mapping as an explicitly named legacy backend/regression fixture, not as the implementation of this design.

## 14. Implementation references and design limits

NVIDIA's [conveyor interface](https://docs.isaacsim.omniverse.nvidia.com/6.2.0/py/source/extensions/isaacsim.asset.gen.conveyor/docs/ogn/OgnIsaacConveyor.html) exposes belt direction/velocity. Its [physics limitations](https://docs.isaacsim.omniverse.nvidia.com/6.2.0/physics/physics_resources.html) distinguish supported rigid-body conveyors from particle/deformable cases. This supports using rigid container contacts for the packaging path while fluid quantities remain in the process solver.

The [Core Experimental API](https://docs.isaacsim.omniverse.nvidia.com/6.0.0/py/docs/overview/experimental.html) documents the mass-property wrapper interface. The actual installed-version calls, mass/inertia settlement and contact behavior must still be qualified in the project runtime. API availability does not establish correctness of this coupling design.

The proposed geometry, operating rates, container/lid properties, quality tolerances, phase repeat sequence and added CIP routes are engineering choices awaiting validation. The existing process energy boundary covers the declared liquid/thermal stores, not all robot electrical work or contact dissipation. Static drawing/check outputs are design artifacts, not experimental results or evidence of industrial safety/cleaning performance.
