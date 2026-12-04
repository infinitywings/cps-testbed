# Material Handoff Contract

> **Superseded in part (3 December 2026, G0 review R1).** §3–4 no longer match the code. The
> current reservation and timeout semantics are in
> [G0_RESERVATION_TIMEOUT_SEMANTICS_20261203_EN.md](G0_RESERVATION_TIMEOUT_SEMANTICS_20261203_EN.md).

26 October 2026. Companion to [Continuous Material Chain Design](MATERIAL_CHAIN_V1_EN.md). This is a proposed interface contract; no runtime implements all of it yet.

## 1. Ownership and facts

Each physical body has an immutable body ID. Each lid has an immutable dry-part ID. The package/assembly ID links those parts and one liquid-contents record. Attaching/detaching a lid does not change or reconstruct the body ID. Component custody can be sender, a named transit section, receiving station, robot, quarantine or external receiver.

Separate three facts: the command/request, the controller's belief, and the actual physical transfer. A transport acknowledgement confirms a transaction. It does not prove a body arrived. The trusted inventory ledger accepts physical receipt and can record that a controller claimed receipt incorrectly. That distinction must not secretly veto otherwise admitted bad actuator commands.

Liquid-transfer packets include a unique transfer ID, source/destination ports, mass, species masses, enthalpy, lineage and the integration interval. Nonnegative species sum must be consistent with total mass. Treatment-history/quality information is a separate field. Dry bodies, lids and liquid are counted once each; the PhysX mass mirror is not another process inventory.

## 2. Boundary inventory

The x ranges below apply at the lane's fixed y and common deck z = 0.12 m. The package body center is 0.04 m above the deck.

| Boundary | Physical movement and support | Control condition | Independent receipt witness |
|---|---|---|---|
| External body dock → IN | Body starts supported at x = 4.55 m and travels across x = 4.40 m | Order/resource reservation and entry zone available | Trailing face crosses factory inlet; original body ID and tare retained |
| IN → FILL, x = 3.45 m | Contact belts plus supported bridge, then indexing/clamping at x = 3.15 m | Filler nest/route ready | Same body reaches nest, stops and physically clamps |
| Liquid port → body | Actual nozzle flow into open body | Selected SKU, delivered presence/clamp/nozzle instruments, available source | Geometric capture and metered mass/energy; missed stream enters finite drip tray |
| FILL → CAP, x = 2.85 m | Existing filled body travels over connected deck | Nozzle retracted, fill ended, capper receiving space | Same body enters capper nest; liquid closing tail stays accounted |
| External lid dock → magazine → body | Escapement/chute/press moves existing lid | Magazine/head/index feedback and body present | Lid at correct seating/contact; latch records actual IDs and masses |
| CAP → WEIGH, x = 2.35 m | Same assembly on connected belt | Press retracted, receiving zone available | Assembly physically arrives and settles on scale support |
| WEIGH → local reject | Open side guide, supported cross-transfer into outboard tray | Measured reject and receiver space | Original body enters a real finite reject slot; no destruction/recreation |
| WEIGH → ACC1, x = 1.95 m | Straight belt contact | Measured accept and ACC1 ready | Same assembly crosses to ACC1 |
| ACC1 → ACC2, x = 1.60 m | Two independently driven zones with bridge | ACC2 ready | Entry/exit evidence reconciled against same item |
| ACC2 → PICK, x = 1.25 m | Physical travel to stopper at body center x = 0.65 m | Pickup zone available | Indexed position/occupancy; retainer contains overrun |
| PICK → robot | Actual grip on attached lid, lift of original body | Selected observed-ready item, trajectory/grip permitted | Held assembly membership and actual body lift; scheduling alone does not claim custody |
| Robot → Q502 | Actual approach, placement and release | Fixture clear/ready | Released body stable on fixture; robot weight no longer contributes to scale |
| Q502 → good/reject outfeed | Robot regrips same body/assembly and releases it at named receiving zone | Inspection disposition and chosen outfeed ready | Same body stable on correct physical outfeed |
| Outfeed → receiver, y = 1.65 m | Continuous coplanar contact conveyor | Receiving zone available | Same body enters finite receiving section |
| Receiver → external destination, y = 2.55 m | Actual belt motion across declared final exit | External receiver available, valid transaction | Entire body crosses and unique named receiver accepts; reconcile lost acknowledgements |

Local reject receivers are endpoints of modeled internal transfer. Removing their contents requires explicit external collection at a declared recovery/collection port. A full tray blocks further local rejection; it cannot be cleared by changing a counter. Likewise, a fallen body remains in the scene until actual recovery or a recorded physical external-removal procedure occurs.

## 3. Handoff state machine

```mermaid
stateDiagram-v2
  [*] --> IDLE
  IDLE --> RESERVED: order and resource reservation
  RESERVED --> RECEIVER_READY: valid current readiness
  RECEIVER_READY --> IN_TRANSIT: sender actuator moves material
  IN_TRANSIT --> PHYSICALLY_RECEIVED: actual arrival or metered receipt
  PHYSICALLY_RECEIVED --> COMMITTED: unique ledger transfer accepted
  COMMITTED --> RELEASED: sender obligation cleared
  RELEASED --> IDLE
  RESERVED --> FAULT_HELD: timeout or cancellation
  RECEIVER_READY --> FAULT_HELD: permit expired before release
  IN_TRANSIT --> FAULT_HELD: jam or missing receipt
  FAULT_HELD --> IN_TRANSIT: explicit continuation with same object/transfer
  FAULT_HELD --> PHYSICALLY_RECEIVED: independent reconciliation
  FAULT_HELD --> RELEASED: actual quarantine/external disposal with recorded custody
```

Cancellation before movement releases reservations, not material. After movement, cancellation/timeout cannot restore the sender's stock. Partial liquid transfer records actual quantities; partial discrete transfer retains the body in a named transit section. A receipt repeated with the same identity is idempotent. A reused identity with a different payload is rejected and retained as an invalid request.

## 4. Message and clock fields

| Field | Meaning |
|---|---|
| transfer_id | Unique operation, retained across retries/reconciliation |
| package_id or liquid_batch_id | Material identity, not just a queue index |
| sender and receiver | Explicit typed ports; cross-zone routing does not grant attack rights |
| sequence and epoch | Per-peer ordering plus reset generation; old-episode messages are stale |
| created_tick and valid_until_tick | Integers on the common 1/600 s time base |
| state | Reservation, ready, request, accepted, receipt or fault; not an ambiguous done Boolean |
| quantity | Mass/species/enthalpy or count/assembly identity with units |
| cause/status | Instrument/controller status; private evaluator truth stays separate |

A 1 s candidate ready TTL limits stale release permissions. Transit/operation deadlines are specific to distance and operation. The 3 s candidate receipt timeout applies after an expected arrival/receipt transaction, not to all physical travel. A slow or failed receiver remains physically occupied regardless of whether software times out.

## 5. Minimum station I/O

The JSON design supplies reusable station templates. Instrument channels pass through selectable sampling, filtering, resolution/noise, latency and staleness models before reaching the controller.

| Station | Inputs to control | Commands |
|---|---|---|
| Filler | Nest photoeye, stopper/clamp feedback, nozzle position, load, fill flow, source/dose level, CIP isolation, receiver ready | Belt, index stop, clamp, nozzle motion, fill valve, abort request |
| Capper | Body presence, lid available, press home/down, contact load, seated lid, receiver ready | Belt/index stop, lid escapement, press/retract |
| Checkweigher | Body present, gross load, stable-load indication, lid seating, observed ID, local reject space | Belt/index stop, side gate and reject pusher |
| Accumulation/pickup | Entry/occupancy/exit beams, drive feedback, next-zone ready | Belt and stopper |
| Robot/fixture | Ready lane heads, joint encoders, assembly-held indication, fixture occupancy/result, outfeed space | Lane selection, trajectory, grip/release, start check |
| Receiving section | Zone occupancy, entry/exit beams, external ready and receipt sequence | Zone drives and exit stopper |

Safety/protection sensors, mechanical retainers and process protections are named separately. The reference attacker cannot write them unless a distinct profile grants that authority. Physical geometry determines liquid capture and contact response; it is not a controller observation by default.

## 6. Failure and recovery semantics

| Failure | Retained state and consequence | Recovery requirement |
|---|---|---|
| No body under open nozzle | Source flow enters finite tray or remaining transfer path; no ghost filled item | Stop/isolate via modeled control/protection, collect actual spill, re-establish indexed empty body |
| Underfill/overfill | Actual contents and body persist; measured disposition may differ from true quality | Explicit reject or separately authorized metered rework; no mass reset |
| Missing/crooked lid | Body remains open/incorrectly closed; cap stays where it physically is | Local supported reject or physical closure retry; no timer-only seal flag |
| Conveyor jam | Body remains in transit, adjacent zones fill | Stop/reverse/clear with actual actuation or declared operator mechanism |
| Drop/lost grasp | Original body/lid and liquid state remain; lane obligations and space recorded separately | Actual recovery/quarantine; otherwise retain/censor unresolved loss |
| False ready/receipt | Controller belief and physical ownership diverge | Journal reconciliation; preserve any subsequent collision/blockage/flow effect |
| Wrong destination | Body reaches actual wrong receiver, not requested receiver | Record misroute; no teleport back to intended output |
| Full waste/local/output receiver | Stock remains; upstream release/cleaning eventually waits | Actual discharge/collection with capacity and custody evidence |
| Process or controller restart | No implicit clearing of liquid, bodies or completed IDs | Reconcile epoch, sensor state, reservations and actual inventories before controlled restart |

Fault injection, physical response, propagation, consequence and recovery receive separate timestamps. Neither source-command modification nor an early alarm establishes product damage or successful mitigation. A disturbance absorbed by control, protection or physical retention remains a valid null result.

## 7. Replacement backend obligations

A service backend may abstract rigid motion, but must retain the same 1 kg package/assembly definition, lid/resource consumption, named stages, finite waiting/receiver slots, route decisions, relevant timing distributions and final-dispatch boundary. It may not complete two products per job while the native backend completes one and call that a fidelity change alone.

Each backend publishes which physical outcomes it can represent. A service path may model queue delay but cannot certify contact stability, cap seating or a collision consequence. Native-confirmation selection and workload are predeclared, with disagreement retained. New continuous-chain evidence does not retroactively change legacy recorded failures or the older filler-boundary mapping.
