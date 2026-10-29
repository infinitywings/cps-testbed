# Native process inputs and actual model consumption — 29 October 2026

This is the preceding source-only checkpoint. The later
[line-control report](WET_NATIVE_LINE_CONTROL_20261029_EN.md) refines its next
steps; these original source results retain their stated scope.

The unchanged native wet-process source now accepts typed pump/valve commands
through a reusable owner. Both finite water and stock/tracer profiles complete
20 s and pass independent conservation and original-reference checks at all
201 observation times. This qualifies the source input path. The connected
whole factory, actual external PLC/ROS2 operation and new attack demonstrations
remain open.

## Why the first input attempt failed

`input_contract_probe_v1` preserves the original failure: OPC UA writes returned
success, but the model's consumed epoch and applied pump command remained zero
through 0.2 s. The motor did not respond. Generated-code inspection confirms
that the five input indices were mapped correctly.

The installed OpenModelica 1.27.1 implementation has two relevant boundaries:

1. Startup waits for a step before entering the first server-update call.
   Releasing that first wait does not copy the pending input buffer.
2. Subsequent server updates publish the current values, wait for release, then
   copy pending inputs. The native caller stores pre/old values and restarts
   its solver without invoking the generated input function and discrete
   event iteration at that boundary.

Published input nodes also read a snapshot, rather than the pending-write
buffer. An immediate input echo is therefore an invalid consumption test.
The upstream writer compares a new value with the applied input, rather than
the pending buffer: cancelling an unconsumed pending write back to the applied
value can be ignored. The admitted owner permits one pending transaction and
does not offer that cancellation operation.

These findings come from the full versioned
[OPC UA implementation](https://github.com/OpenModelica/OpenModelica/blob/v1.27.1/OMCompiler/SimulationRuntime/opc/ua/omc_opc_ua.c),
[solver startup](https://github.com/OpenModelica/OpenModelica/blob/v1.27.1/OMCompiler/SimulationRuntime/c/simulation/solver/solver_main.c),
[simulation loop](https://github.com/OpenModelica/OpenModelica/blob/v1.27.1/OMCompiler/SimulationRuntime/c/simulation/solver/perform_simulation.c.inc),
[discrete iteration](https://github.com/OpenModelica/OpenModelica/blob/v1.27.1/OMCompiler/SimulationRuntime/c/simulation/solver/model_help.c)
and [event implementation](https://github.com/OpenModelica/OpenModelica/blob/v1.27.1/OMCompiler/SimulationRuntime/c/simulation/solver/events.c).
Exact source snapshots are retained with the experiment archive.

## Implemented mechanism

[`CPSNativeIO.mo`](../../models/materialflow/CPSNativeIO.mo) reuses the original
source hardware. Requested pump/feed values and an exact Real64 transaction
epoch are staged independently from a Boolean commit edge. The Modelica latch
accepts the next epoch with a valid complete payload, holds an identical replay,
and rejects an old epoch with a conflicting payload. Its consumed epoch,
consumption time and actual applied commands are model variables.

[`native_io.py`](../../sim/processnet/native_io.py) checks XML causality/type and
separate process permissions. It denies physical-state/parameter writes, tag
collisions and malformed or nonfinite payloads. The native endpoint is private
to the owner; attacker permissions must be enforced at this boundary. Direct
access to the stock server's wider writable namespace is outside this profile.

[`native_input_bridge.c`](../../sim/processnet/native_input_bridge.c) is a
separately loaded library, forwarding the unchanged installed OPC UA server.
It obtains the real solver thread context through forwarding callbacks and
applies the generated input function plus the native discrete event update
before the caller stores new pre-values. Native DASSL still owns integration,
event restart and state history. The adapter assigns no physical state,
parameter, simulation time or receipt. Installed libraries are not replaced.

The supported process has one model/server and one solver thread. Build v3
binds 141 compiler ABI/header/runtime dependencies. Its binary is identical to
the v2 binary used in the full experiments: SHA-256
`ac73966d280f703150457ca7e65af6e11c08479cdaa01dfc08bf41e6ae87d9a7`.

```mermaid
sequenceDiagram
    participant C as Controller / permitted client
    participant O as Native owner
    participant U as Private OPC UA server
    participant M as Modelica latch + DASSL
    C->>O: Prepare payload + transaction ID
    O->>U: Write typed payload and next epoch
    Note over U,M: Published values unchanged; no consumption yet
    C->>O: Commit
    O->>U: Write commit edge
    O->>U: Release one native step
    U->>M: Copy input buffer at current physical time
    M->>M: Generated inputs + discrete iteration
    Note over M: Latch records actual epoch/time/commands
    M->>M: Integrate to next output boundary
    M->>U: Publish physical outputs and model receipt
    U->>O: Read actual published snapshot
    O->>C: Return immutable first-consumption receipt
```

Startup includes a recorded physical zero-command step from 0 to 0.1 s. Ready
time is 0.1 s; it is never relabeled as zero. In the full program, commands
are prepared/committed at 1, 2 and 10 s. The model consumes them at those actual
times; their first public receipt arrives at 1.1, 2.1 and 10.1 s. Thus the
published row at a command boundary is its pre-input phase. Native private CSV
also retains the post-input phase. Independent comparisons use matching phases
and keep every original timestamp.

Same-owner retries return the existing transaction without more writes or
native steps. First receipts are immutable; a changed payload or consumption
time at the same model epoch fails closed. Uncertain transport writes are held
for explicit reconciliation, rather than automatically replayed. Reconnection,
owner/process restart and robot-delivery recovery remain separate gates.

## Actual validation

Both profiles use 72 continuous states, nine event indicators and the same
physical components. Separate native initialization readers verify all 1,371
physical parameters and the identical 72 selected states against each original
source model, including computed parameters absent from XML. These explicitly
zero-duration introspection runs do not replace production evidence.

| Measurement | Finite water | Finite stock/tracer |
|---|---:|---:|
| Completed physical horizon / public observations | 20 s / 201 | 20 s / 201 |
| Native requests / process exit | 200 / 0 | 200 / 0 |
| Maximum mass residual | 1.49e−11 kg | 3.12e−11 kg |
| Maximum tracer residual | 0 kg | 1.75e−17 kg |
| Maximum declared-energy residual | 0.000183 J | 0.000291 J |
| Maximum pressure difference, same-latch reference | 0.010743 Pa | 0.006848 Pa |
| Maximum pressure difference, original timed reference | 0.007966 Pa | 0.417428 Pa |
| Receiver A / B mass gain | 1.639460 / 0.771517 kg | 1.611576 / 0.759765 kg |
| Receiver A / B tracer gain | 0 / 0 kg | 3.17303e−6 / 1.46941e−6 kg |
| Observed wall duration | 80.6279 s | 64.6317 s |

All original limits remain: mass 1e−5 kg, tracer 1e−10 kg, energy 5 J,
pressure 5 Pa and flow 1e−4 kg/s. Both references match all 201 grid times and
actual switching commands. Audits reconstruct live rows from raw frames,
check live/native publication phases, actual model receipts, runtime-copy hashes,
positive finite stocks and independent primary M/T/E. Receiver gains are finite
calibration-vessel accumulation, not packaged/exported production. Declared
fluid energy excludes robot/electrical/contact mechanics. Wall durations are
observations, not a cross-method speed comparison.

The final actual short probe passes all seven checks: safe boot, staging without
consumption, actual model consumption, motor response, retry without duplicate
effect, client ID conflict denial and model-side conflicting replay rejection.
The final Linux numerical/interface regression passes 64 tests with no failures
or errors. The [portable evidence index](../evidence/wet-native-inputs-20261029/manifest.json)
links exact observations, readers, source snapshots and failure records.

The full closed archive contains 1,261 members / 23,494,824 bytes, SHA-256
`7f10a45c4bd3f4e847534defa64b9669741432113a0b241fa4cad24ff9a4ef71`.
RKA managed reassembly `src_01M6416J148AHGZSYH2VN1ENKC` verifies the actual stored
archive bytes and every member. The exact preceding mission is preserved as
`src_01M640VT2GPF5E11J9VNQMQQKX`. Source-scoped input decision:
`dec_01M640Z4FF3YFVCYW45BQWW281`. The portable selection contains 149 exact
payloads / 3,373,807 bytes; full binaries and generated sources remain archived.

## Preserved failures and remaining scope

The original input probe remains failed. The first adapter compilation failed
on ABI compile definitions and callback-table/helper declarations; the corrected
separate build passes strict warnings. The first inherited-input reference was
overdetermined; the corrected reference composes the same input-controlled
plant as a component. The failed Windows audit could not resolve the producer's
Linux path; a fresh Linux readback passes. None is relabeled as a physical pass.
Water full-run v1 retains its original latest-seen receipt bookkeeping; the
separate first-observation field records the correct latency. Subsequent stock
and probe runs use immutable first receipts. Both versions and sources remain
available. Changes to unused reference fixtures explain package-file hash
differences; physical parameter/state identity is independently checked.

Next qualify line-level native commands, physical stock/temperature sensing,
independent protection and arbitrary event-boundary handling. Then connect the
full liquid/dry material chain, thermal utilities, CIP/recovery and supported
packaging/robot/export across repeated campaigns and fault recovery. The old
900 s graph remains numerically unqualified. New detector training and
Random/GA/Qwen comparisons stay deferred. The existing native A/B video remains
a prepared-inlet packaging/robot result; this checkpoint adds no whole-factory
or attack-effect footage.
