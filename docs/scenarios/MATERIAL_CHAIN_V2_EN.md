# Material Chain Revision Two

26 October 2026, America/New_York. Engineering design and initial interface implementation; whole-testbed qualification is incomplete.

This revision resolves the direction of the second review: add actual external receiving support, carry the container through its body rather than its lid, give the robot-loaded station a distinct mechanical task, derive station timing from travel and operations, and distinguish controller reservations from actual material custody. The earlier [v1 proposal](MATERIAL_CHAIN_V1_EN.md) remains historical. The governing outcome is [whole-testbed closure](../GOAL_TESTBED_CLOSED_LOOP_V1_EN.md), not completion of these individual components.

Current design configuration: [material_chain_v2.json](../../configs/design/material_chain_v2.json). Legacy runtime configurations and recorded outcomes are unchanged.

27 October component update: [reference-package-v3](../../configs/design/reference_package_v3.json)
revises the candidate body/lid shell dimensions and derives their masses from
the declared 900 kg/m³ reference material. Its nominal 1 kg sealed gross mass
is 1.12601926 kg. The 1.10 kg load calculation below is historical candidate
arithmetic, not a current robot acceptance result; the new tool must be tested
with actual filled masses and inertia. See [capper commissioning](CAPPING_INTEGRATION_PROGRESS_EN.md)
for measured component scope. No whole-design gate is complete.

## 1. Continuous material path

The main packaging sequence stays continuous:

```
external empty body -> IN -> FILL -> CAP -> WEIGH -> ACC1 -> ACC2 -> PICK
    -> body-gripping robot -> Q502 closure-retention fixture
    -> same robot -> good/reject OUT -> RCV -> supported external dock
```

The body and lid retain separate identities throughout. CAP seats and closes an actual supplied lid. WEIGH checks gross fill mass, package ID and lid presence. Q502 subsequently checks mechanical closure retention while the body is clamped and the robot is clear. A missing or weak closure is an observed physical condition, not a timer-generated pass flag.

## 2. External dock fixes the unsupported exit

The internal RCV sections end at y = 2.55 m. Each now joins an external powered support extending to y = 3.05 m at the same width, deck height and direction. Full-body export still uses the factory plane at y = 2.55 m, but acceptance occurs only when the complete body is outside and supported on the receiving dock. Candidate acceptance and final external-hold body centers are y = 2.70 and 2.90 m. A 0.12 m long body is fully supported at both positions.

The external dock has one physical position, a declared 60 s collection-service assumption and a finite 160-package acceptance budget. Readiness and occupation therefore constrain the internal receiving line. A full or unavailable dock holds material; it is not an unlimited sink.

The bounded scene may retire an exported actor only after explicit external custody acceptance and supported arrival inside an occluded external collection region. Record its final pose, mass, ID, receipt and time first. This is an external modeling boundary; no internal station can retire or reconstruct a body. Native component checks do not retire the body at all.

## 3. Body load path and robot fixture

The candidate tool is a parallel-jaw body gripper with a 140 mm opening for the 120 mm container span. It contacts reinforced, dry body handling faces. The lid no longer carries the 1.10 kg assembly's lifting load. Candidate forces are 40 N per jaw with a minimum reference friction coefficient of 0.4 and a 0.5 m/s² bound on the carried body's acceleration magnitude.

The available friction-force arithmetic is 2 × 40 × 0.4 = 32 N. A provisional factor-two load at 1.10 kg is 2 × 1.10 × (9.81 + 0.5) = 22.682 N. This checks only a candidate force budget. It does not validate container deformation, jaw contact, tool mass/inertia, friction under contamination or a collision-free trajectory. Actual acceleration and grip reactions must be measured in the new native tool. A reduced-friction case can fail; the software must not substitute a hold constraint to force success.

SCHUNK's [general gripper notes](https://schunk.com/gb/en/gripping-systems/parallel-gripper/mpg/mpg-20-fps/p/000000000000340069) distinguish force-fit and capture gripping and separate base-jaw motion time from valve/PLC/application delays. Those are functional design references; this prototype is not that product and does not borrow its force/stroke rating.

Q502 becomes a robot-loaded closure-retention proof fixture. Its body clamp secures the package; an independent lid probe applies a bounded load and measures lid-to-body displacement. The candidate sequence is receive/clamp, verify robot clearance, engage, ramp load, hold/measure, unload/retract, then release for robot pickup. Candidate values are 2 N, a 1 s hold and 0.5 mm maximum displacement. They require characterization before freeze. A failed proof can leave the lid displaced or detached and must retain that outcome.

Container-holder fixtures for pull-off/closure testing are described in the [Mecmesin supplier datasheet](https://www.mecmesin.com/sites/default/files/datasheet/2024/ds-1107-06.pdf). That supports the task's purpose, not our values or an inline/non-destructive rating. The supplier text was retrieved; direct PDF retrieval was unavailable in the web reader. This fixture is not a pressure-leak, hermetic-seal or sterilization test.

## 4. Concentration now reconditions feedstock

The v1 special R3 package/head is replaced by a stock-recovery role. The product family is an aqueous reference-fluid demonstrator. Feed stream B is an accepted dilute tracer solution; a 30% or 60% B feed share is not a 30% or 60% pure-solute concentration.

```
external same-grade 2 ppm stock ---------------------------> S102
finite dilute rework RW103 -> E300 -> cooled finite B302 ---> S102
S102 -> both B-feed meters -> blend/thermal/buffer/dose -> same main fillers
E300 vapour -> C301 -> finite condensate receiver -> external nonproduct water
```

Actual physical species are water and passive tracer T. Recipe feed-share/origin bookkeeping and thermal-history labels are separate. Do not add an origin-label mass to the chemical species balance. With 2 ppm stock, 30%/60% mixing gives nominal 0.6/1.2 ppm tracer products. These are synthetic benchmark material specifications, not a claim of a particular industrial formulation or chemistry. The temperature programs remain declared thermal-conditioning procedures, not biological or chemical validation.

External same-grade B stock supplements recovered stock. The small phase unit is not expected to supply both lines' entire B demand. Its accepted recovered mass must actually enter S102 and reach the existing formulation/filling chain. B302 retains four kilograms of finite storage and obtains cooling from the shared utility through a separately metered branch. Receiver headroom, temperature and instrumented stock quality control the recovery transfer; evaluator truth is not a secret quality interlock.

The rework receiver supplies approximately 1 ppm incoming T. Repeat cycles retain their heel, tracer, condensate and pipe/pump stocks; tracer enters with measured rework flow instead of a state reset or a fixed 3 mg injection. Current phase qualification did not implement that incoming-tracer path or repeated recovery. It remains new G1/G4 work, including prepared-vacuum operating bounds, extraction/cleaning, off-spec handling and independent species/energy checks.

This removes the special B filler carriage/head and the low-rate R3 package order. It keeps concentration connected to both production lines through real material supply and shared thermal demand. Accepted-recovery benefits and utility competition may oppose each other; neither a delivery loss nor a delivery benefit is guaranteed.

## 5. Complete filler timing

The FILL section is 0.60 m long. A 0.16 m body consumes a conservative full-body occupancy travel distance of 0.76 m, including entry by its leading face and exit by its trailing face. The centered nest splits that into two 0.38 m moves.

At 0.04 m/s and 0.10 m/s², each rest-to-rest trapezoidal move takes distance/speed + speed/acceleration = 9.9 s. Total travel is 19.8 s. Add clamp close 0.5 s, nozzle lower 0.5 s, 1 kg fill at 0.025 kg/s = 40 s, settle 0.6 s, nozzle raise 0.5 s and clamp open 0.5 s. The isolated-stage candidate cycle is 62.4 s, or about 57.7 packages/h per filler.

These operation times are assumptions. This calculation replaces the optimistic v1 5 s indexing allowance and 80 packages/h estimate; it is not measured plant capacity. Concurrent station motion and stage reservations must follow the same body-clearance semantics. The new tool and proof fixture invalidate use of the old 60 s robot service as a measured rate, so robot capacity is explicitly unresolved. The 40/50 kg/h scenarios remain targets pending complete normal qualification.

## 6. Reservation and physical truth implementation

[transfers.py](../../sim/materialflow/transfers.py) implements separate namespaces:

- ReceiverReservations tracks reported readiness, slot/item reservations and controller receipt claims. Freshness expires before movement; after departure, timeout holds the slot and item. Reported-empty sensing alone cannot erase an in-flight reservation.
- PhysicalCustody tracks immutable body paths and actual observer departure/arrival witnesses. Controller receipt claims can disagree with this ledger without moving the body or repairing the controller.
- SequencedCommands caches exact outcomes, including denials and uncertain execution errors. An action followed by a lost/failed response is not executed again merely because the same request arrives twice.

The protocol has no actor, actuator or solver handle. It does not replace native sensing or enforce a hostile-code sandbox. Native adapters must derive witnesses from actual geometry/contact. A forged report can change controller belief and permit subsequent physical congestion; the independent audit cannot silently prevent that by controlling belts from hidden truth.

Reservation checkpoints retain unresolved movement across restore. Advancing epoch while an unresolved transfer exists is rejected until explicit reconciliation. This is not a guarantee of exactly-once actuation across an arbitrary process crash; complete bridge journal/restart reconciliation remains required.

## 7. Evidence scope for this work slice

The unit suite exercises expiry, timeout, late/lost/forged receipt, dual-line allocation, checkpoint corruption, replay and uncertain execution using synthetic witnesses. It does not prove native contact, robot gripping, closure force or whole-factory operation. Its original test-helper duplicate-keyword failure is retained separately from the repaired passing run.

The native receiver experiment places one empty body in a declared component fixture at reset. It uses actual PhysX belt contact and records poses, full-body bounds and specific support forces. The paired negative omits only the external dock. It is a component support experiment, not a normal production campaign, fluid/robot/PLC integration or whole-testbed acceptance.

The first valid support pair exposed a separate units error: the default local-space surface velocity was multiplied by the conveyor prim's authored scale. A nominal 0.08 m/s produced approximately 0.096, 0.072 and 0.040 m/s on 1.2, 0.9 and 0.5-scaled axes. The corrected component explicitly authors surfaceVelocityLocalSpace=false. Independent readback checks actual steady speeds as well as support; the original scaled-speed pair is retained and cannot qualify the intended world-speed behavior. The [NVIDIA schema](https://docs.omniverse.nvidia.com/kit/docs/omni_physics/107.3/dev_guide/schemas/physxschema.html) documents the local/world frame option, and [the population reference](https://nvidia-omniverse.github.io/PhysX/ovphysx/0.7.0/population/PhysxSurfaceVelocityAPI.html) describes local-frame scale folding. Current observed trajectories, not the source setting alone, determine whether the correction works.

G0 remains in progress until the load/contact/task/reference criteria are satisfied. All downstream whole-plant gates remain unqualified. The next physical work is connected dry-container stations, followed by actual filling/closure, body-gripping robot/fixture integration, wet stock recovery/CIP and sustained whole-system campaigns.
