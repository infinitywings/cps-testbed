# Native multi-process factory: implementation and evidence contract

Status: the continuous material loop and all four declared matched recording
episodes passed their actual execution and independent audits on 24 October
2026. Final presentation artifacts are in
`outputs/project_showcase_native_en_v6_20261024`. Qualification is limited to
these configured finite tasks; it does not certify steady production capacity
or statistical attack/detector superiority.

## Runtime boundaries

```mermaid
flowchart LR
  FMU[OpenModelica: water / hot / cold / concentration / CIP]
  A[Line A: blend / thermal treatment / buffer / filler]
  B[Line B: blend / thermal treatment / buffer / filler]
  BA[Isaac physical infeed A]
  BB[Isaac physical infeed B]
  ARM[UR10: actual ROS2 / ros2_control]
  M[Inspection fixture and PLC dwell]
  O[Physical output conveyor]
  PLC[OpenPLC: IEC 61131-3 CellControl.st]
  GW[Declared event interception gateway]
  FMU <--> A
  FMU <--> B
  A -->|unique packaged item / mass / batch lineage| BA
  B -->|unique packaged item / mass / batch lineage| BB
  BA --> ARM
  BB --> ARM
  ARM <--> M
  ARM --> O
  BA -->|photoeye events| GW
  BB -->|photoeye events| GW
  GW -->|delivered sensor image / Modbus TCP| PLC
  PLC -->|belt commands| GW
  GW --> BA
  GW --> BB
  PLC -->|release permits / finite capacity| A
  PLC -->|release permits / finite capacity| B
  PLC <--> M
  O -->|independent physical delivery / custody| FMU
```

OpenModelica owns the liquid and thermal circuits. Existing recipe controllers
advance both production lines; the finite CIP model shares the physical water
and utility circuits. The new soft PLC owns downstream belt sequencing,
release permissions, grip admission and inspection interlocks. The actual
external ROS2 controller drives the Isaac articulation. This is a partitioned
control implementation, not a claim that every plant controller has already
been translated to IEC 61131-3.

The process vessels and gauges in Isaac display values from the process owner.
They are an operational view of those states, not a second liquid solver.
Isaac owns the rigid package dynamics, belt contacts, collisions and native
surface-adhesion constraints. The inspection operation is a logical dwell;
there is no cutting-force or clamp-force model. Packaging is a sealed, rigid
proxy with no fluid sloshing or vacuum-seal model.

## Material and custody

Each actual filler output creates one unique package actor, colored by source
line. Contents mass, tracer, sensible energy, recipe and batch lineage remain
in the process ledger. Isaac actor mass is contents mass plus declared dry tare;
inertia follows the declared uniform rectangular package geometry.

Scheduling a FIFO item does not transfer it to the robot. A custody claim
requires the expected actor to be reported by the native gripper and lifted
more than 0.1 m. Delivery requires that same item, completed inspection dwell,
physical release and a stable output placement with the correct mass. The
existing body then leaves on the output conveyor. Active items are never
teleported or recycled to manufacture a successful delivery.

There are two independent input buffers, each with capacity two, and a shared
finite queue of four items. Actual spawn-zone occupancy and remaining line
capacity feed the PLC. PLC release permissions stop the corresponding filler;
this finite backpressure can propagate into the dosing/buffer/recipe states.
The propagation magnitude and delay must be measured, not inferred from the
diagram. Strict FIFO is the initial robot scheduling policy and can create
cross-line starvation when its head item becomes unavailable.

The fresh startup uses the external-robot backend throughout. Before any
physical product exists, the process advances from cold start to the first
filler FILL state. No event-service completion occurs in this prefix.

## Clocks and I/O

* Isaac physics: 1/60 s, CPU PhysX.
* Process communication and authoritative PLC simulation tick: 0.1 s.
* Actual OpenPLC task scan: 20 ms wall time. Repeated scans do not advance a
  process dwell without a new committed I/O transaction and simulated tick.
* ROS2 uses the published simulation clock; external ros2_control remains the
  actual trajectory executor.

Outputs sampled at a communication boundary drive the next interval. Each
Modbus transaction commits the sensor image before its sequence register. The
PLC acknowledges the sequence and echoes the simulated tick. A discontinuity
greater than one simulated second latches safe outputs. The coordinator clock
is trusted in the currently declared attacker profiles.

The Modbus adapter exposes holding-register addresses HR0-15 for the simulator
input image, mapped to IEC IW0-15, and read-only HR64-76 for IEC QW0-12 on
loopback port 15202. Output reads use a mutex-protected image captured by the
official runtime's cycle_end callback after the complete scan output journal
is committed. A network-thread read of the live journal was found to expose
a new acknowledgement with an old clock echo; the original failed episode
is retained. The adapter performs protocol and I/O snapshot work; control
executes in the compiled IEC program inside official OpenPLC.

## Attack surfaces and causal footage

The initial gateway exposes five application interfaces:

| Surface | Original producer | Actual consumer |
|---|---|---|
| `sensor.pick.A` | Physical lane A photoeye | PLC IW5 |
| `sensor.pick.B` | Physical lane B photoeye | PLC IW6 |
| `command.belt.A` | PLC QW3 | Isaac lane A belt surface velocity |
| `command.belt.B` | PLC QW4 | Isaac lane B belt surface velocity |
| `command.gripper.close` | Admitted ROS2 gripper service | Isaac native surface gripper |

The threat profile independently declares observable interfaces, allowed
actions and knowledge. A reactive attack cannot use an undeclared observation.
An unauthorized write is rejected before a run. The gateway has no actor,
FMU-state, private evaluator or custody-ledger handle.

Event modification changes a declared Boolean payload. Event interception
drops the interface update and retains the last delivered value. Every event
records its original and delivered values and hashes, source, destination,
rule, sequence and simulated timestamp. This is an application-level I/O
interception experiment; it does not claim a real network exploit or MITM.

The requested demonstration set is:

1. Normal two-line production, physical pickup, inspection and delivery.
2. A bounded belt-command modification: original PLC run command versus
   delivered stop, actual stalled package, release-permit/backpressure changes,
   restoration without pose changes, and physical recovery.
3. A photoeye event interception: original physical detection versus the
   missing PLC event, resulting belt command and actual package path. Show
   overshoot, transport loss, safe abort or no effect only as observed.

Each attack clip must show the entry surface and a common timeline:
original event → interception/modification → PLC observation → command →
physical motion → queue/upstream state → delivery consequence. A same-condition
clean run supplies the comparison. Solver errors, ineffective attacks and
protection rejections remain part of the evidence.

### Timestamped attack-path presentation

`setup/make_native_attack_path_media.py` builds a supplementary English narrated
set from the preserved, audited native recordings. It does not execute or
reconstruct physics. Its ingress strip identifies the actual source, admitted
gateway surface, operation, original payload and receiver payload. The first
changed event is explicitly pinned; a separate indicator reports whether its
bounded attack window is pending, active or ended. A crop magnifies the same
captured PNG, rather than substituting another view or generated pose.

Five propagation nodes reveal their witnesses only after the corresponding
recorded simulation time. Evidence includes the actual PLC input/output image,
actor identity and position or failed holding check, and a process-owner
`step(fill_permits.A=false)` acknowledgement with filler A in `RELEASE`.
Original/delivered payload hashes, exact witness file/row, input-file hashes,
every selected PNG hash and output-frame timestamp are retained in JSON. A
future observation cannot be displayed as an earlier reached node.

The common delivery comparison ends at 240 s. The belt case additionally shows
the existing A item delivered at 247.4 s, 91.3 s after its matched clean
delivery; that recovery is outside the common window. Release-blocked-time
differences are censored at clean task completion (156.1 s), since deliberate
post-task scheduling caps also block release. These are finite-task matched
single runs; no attack-strategy superiority is inferred.

Capacity is the admission/custody limit on outstanding infeed actors, including
fallen actors still awaiting explicit recovery. The spawn-clear signal uses
geometry; capacity is not a geometric belt-full measurement. The recorded
photoeye failure therefore retains the fallen item's occupied admission slot.
The short clips establish interface, handling, release-permission and delivery
effects. Shared utility, CIP and detector effects require separate evidence.

Generate an immutable edited candidate, then add labelled four-second terminal
evidence holds in a separate delivery directory:

```text
python -m setup.make_native_attack_path_media --suite outputs/native_video_suite_v3_20261024 --output outputs/new_attack_path_candidate
python -m setup.make_native_attack_path_media --suite outputs/native_video_suite_v3_20261024 --base outputs/new_attack_path_candidate --output outputs/new_attack_path_delivery
```

The second step verifies source/media hashes and requires all five final
witnesses to be visible. It retains the complete candidate rather than
overwriting it. This prevents accelerated playback's last sampled frame from
silently falling just before the 240 s outcome boundary. Narration and captions
remain those of the actual edited recording; the silent hold is explicitly
labelled as a captured-frame still.

## Validation and recording

The actual PLC passed twelve commissioning checks in
`outputs/native_factory_plc_qualification_v2_20261024`. These cover independent
photoeyes/backpressure, empty-fixture rejection, admissible start, wall-clock
pause behavior, exact simulated dwell, robot-entry abort, E-stop latch/reset,
clock discontinuity and rejected output writes. The initial loader failure is
preserved separately as qualification v1.

Whole-factory acceptance additionally requires independent process ledger
reconstruction, unique actor/item bindings, mass/inertia/lineage checks,
physical custody timing, actual PLC/event correspondence and clock bounds.
`setup/audit_native_factory.py` reads the saved artifacts without trusting the
online `passed` flag. Nondeterministic robot paths are not silently treated as
bitwise reproducible physics.

Recording captures the actual Isaac viewport while the runtime executes.
Frame indices retain request and completion simulation timestamps: the image
is the next published render, not a claim of zero render latency. Remotion,
if used, adds editing, evidence panels, English narration and subtitles after
capture. It never supplies the testbed physics or substitutes animated poses
for runtime footage.

## Pinned third-party runtime

* OpenPLC Runtime: `8d69d935a7915bef9b67bbea46cf87c68d112246`, official
  [source](https://github.com/Autonomy-Logic/openplc-runtime/tree/8d69d935a7915bef9b67bbea46cf87c68d112246).
* STruC++: `fcccfbdf53704fad1f5e71dd2a05d440b9028b47`, version 0.7.0,
  official [source](https://github.com/Autonomy-Logic/STruCpp/tree/fcccfbdf53704fad1f5e71dd2a05d440b9028b47).
  The public API emits the required debugger table; the release CLI alone
  omitted it in the retained first attempt.
* Isaac Sim 6.2 and ROS2 Jazzy: isolated Pixi runtime and captured inventory.
* Process FMU SHA-256:
  `5c90285c428bff4d5f612107bdcd4adc8c8fe06543375c2c559d12a3c9b74290`.

Compiler source is GPL-3.0-only. Its runtime library has the upstream Runtime
Library Exception; retain `COPYING`, `COPYING.RUNTIME` and `LICENSE` from the
pinned source when redistributing it. OpenPLC core source identifies MIT
licensing. NVIDIA source adaptations retain their existing Apache-2.0 notices.

Build entry points are `setup/compile_native_plc.mjs` (Node >=22; locked
compiler dependencies and `tsc` built first) and `setup/build_native_plc.py`
(inside the dedicated WSL distro). Source pins, compiled library hashes and
the ST source hash are checked again before runtime startup.
