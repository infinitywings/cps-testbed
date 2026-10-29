# Native source transport admission — 29 October 2026

This is the preceding read/step checkpoint. The later
[native input checkpoint](WET_NATIVE_INPUTS_20261029_EN.md) completes source
input/consumption validation; its status supersedes the next-step instructions
below. These original transport results and limitations remain historical evidence.

The unchanged OpenModelica water source now completes its full 20 s experiment
under synchronous native DASSL/OPC UA control. All 201 delivered observations pass
the original conservation, pressure, flow and exact-command reference checks.
This admits a **fixed-source step/read transport**, not the whole factory, plant
actuation, PLC/ROS2 integration or a general event-clock contract.

The full material-chain goal and all G0–G7 gates remain open. No detector/search
matrix or new whole-factory video was produced. The existing English video still
shows the earlier prepared-inlet A/B native episode.

## Evidence that changed the implementation direction

The [previous diagnosis](WET_TRANSIENT_ERROR_DIAGNOSIS_20261029_EN.md) identified
missing per-internal-step notifications in the FMI master. An opt-in
`CV_ONE_STEP` master now localizes roots, commits actual time/states, sends the
requested completed-step callback, handles step events/termination and retains
a total work count across event restarts. Independent API instrumentation records
288,408 notifications matching the observed native calls/accepted steps.
The repaired path nevertheless exhausts its 25,000-call request budget at
10.1772 s. Its 10.1 s prefix still exceeds the 5 Pa reference limit, reaching
17.0333 Pa, and has event-boundary command differences. Protocol correctness
alone did not solve this numerical failure. Legacy code and every failure remain.

An alternative [Radau IIA method](https://docs.scipy.org/doc/scipy/reference/generated/scipy.integrate.Radau.html)
was evaluated with the installed SciPy 1.17.1 implementation. Analytic stiff ODE,
switched-derivative, root-ordering and domain tests pass, but the actual FMU fails
inside mixed nonlinear system 2643 while constructing an adaptive numerical
Jacobian at 0.0078045101 s. A fresh instrumented execution reproduces the failure.

The captured probe changes only `receiver[1].stock.level` from 0.033432 m to
742,340,491,306.6635 m. The physical receiver height parameter is 1 m; the XML
state declares a lower bound but omits a finite upper bound. The installed
adaptive differencer carries factor growth between Jacobian calculations for
weak/zero columns. The frozen residual identifies the receiver-port/check-valve
coupling, distinct from the earlier filter/discharge-check derivative block.

**This enormous value is an unaccepted numerical Jacobian probe, not a physical
tank overflow or an observed attack consequence.** It explains this Radau
evaluation failure, not the original CVODE work-limit problem.

Two targeted alternatives preserve physical equations and states: fixed local,
bound-aware probes, and a reset-factor variant retaining SciPy's original local
sign/scale rule. Both exhaust their 180 s wall allowance. The first produces only
the initial and 0.1 s rows. The second produces only the initial public row; its
last persisted internal observation is 0.071445 s / 17,000 accepted notifications.
Their full endpoints and unrecorded final counters remain unknown. Neither is
promoted, and no further custom-Radau grid is selected here.

## Native DASSL and a separate OPC UA client

The native source already had a complete 20 s DASSL reference at tolerance
1e−10, consistent with its original 1e−9 reference. The installed OpenModelica
1.27.1 `libomopcua.so` exposes synchronous step/read control. The versioned
[OpenModelica guide](https://openmodelica.org/doc/OpenModelicaUsersGuide/v1.27.1/omedit.html#interactive-simulation)
describes this interface as experimental; admission is established by the
executed checks below, not by library presence.

A separate Python 3.13 client environment uses asyncua 2.1.0 with 13 pinned,
hash-recorded wheels. The qualified solver environment is not used as the package
installation destination. The native transport library and upstream implementation
are preserved. Bootstrap is offline and refuses to overwrite a differing client
environment. The owner uses a fresh exact runtime copy and an isolated process
group; only that simulation's control nodes are written. No physical state,
parameter or plant input is written in these experiments.

```mermaid
flowchart LR
  S[Declared calibration schedule] --> C[Native clock coordinator]
  C -->|step / pause / terminate| U[Local OPC UA interface]
  U --> D[Exact native DASSL executable]
  D -->|committed values| U
  U --> L[Live snapshot CSV and raw phase frames]
  D --> N[Independent native result CSV]
  L --> A[Conservation and reference audits]
  N --> A
```

## Event phases are not ordinary time advances

The first five-step probe reaches 0, 0.1, 0.2, 0.3, 0.4 and 0.5 s, with the clock
stable during each pause and normal process exit. The first full-source attempt
then reveals two native outputs around the first programmed switch: 1.0 s with
the pre-event command, followed by 1.0000000000000273 s with the post-event
command. It fails its original one-request/one-observation assumption and is
preserved as a failed transport attempt.

The admitted calibration coordinator handles the publicly declared program
events at 1, 2 and 10 s with one same-time acknowledgement each. It drives only
from time and this declared schedule. It never advances until a desired plant
value appears. Every raw pre/post frame remains recorded, actual times are not
rewritten, and any unexpected future time fails admission. Same-owner retries
of an acknowledged epoch return the cached result without another native step.

This is deliberately scoped to the frozen calibration program. Unknown internal
events at an observation boundary and process-restart recovery require a broader
contract before using this coordinator for the complete factory. Process-input
write/consumption acknowledgement has not yet been exercised.

## Full 20 s source results

`full_source_v2` completes 203 native requests: 200 time advances plus three
declared event-phase acknowledgements. It retains 204 raw frames and delivers
201 observations through 20.0 s. The owned native process exits normally;
wall duration is 73.9048 s. No cross-method speed claim is inferred.

| Independent check | Result |
|---|---|
| Maximum primary mass residual | 4.18e−11 kg |
| Maximum tracer residual | 0 kg |
| Maximum declared-energy residual | 0.000421 J |
| Actual receiver mass gains | 1.639460 / 0.771517 kg |
| Common original-reference times | All 201 |
| Maximum pressure difference | 0.372340 Pa; original limit 5 Pa |
| Maximum reference mass difference | 2.76e−9 kg |
| Maximum reference tracer difference | 0 kg |
| Maximum reference energy difference | 0.000431 J |
| Maximum reference flow difference | 8.54e−8 kg/s |
| Exact commands at switching boundaries | Pass |
| Live/native same-run CSV agreement | Pass at round-trip precision |

Independent readers also verify exact runtime-copy hashes, the complete raw
sequence, monotonic time, no overshoot, declared phases and exact reconstruction
of delivered rows from retained raw frames. Receiver gains refer to finite
calibration vessels, not packaged or exported product. Declared fluid energy
does not claim robot/electrical/contact-mechanical energy coverage.

The [portable evidence index](../evidence/wet-native-transport-20261029/manifest.json)
contains exact readers, trial evidence, failed/censored outcomes, raw/live source
observations and native admission results. Final Linux verification passes
55 numerical, protocol, domain and clock tests. The initial Windows sandbox
async-test invocation hung and was stopped only after matching its exact command
and process identities; the actual clock tests subsequently pass in Linux.
Earlier failed attempts and unsupported assumptions are not rewritten as passes.

Full raw archive: 14,620,174 bytes, 492 members, SHA-256
`8369d93f977c21fc0cd64bdc186cbd86f8ab40e867a07ca83ba499ffff28bf9f`;
managed reassembly `src_01M63W6ZCEAGH91HXNTET5Z2TJ`. All stored archive bytes and
member hashes were verified. Exact preceding mission/context is preserved as
`src_01M63W71ZMEGBNSP57YEWD7D8N`. Source-scoped transport choice:
`dec_01M63W2X117REV1W7532X4SFD6`.

## Next integration gates

Use native DASSL/OPC UA as a source-ready transport candidate, while retaining
the FMI alternatives. Next implement a reusable native owner with typed plant
inputs and a genuine consumed-transaction/epoch receipt; verify same-time
input acknowledgement and idempotent retries without physical-state writes.
Generalize the event-boundary contract rather than applying the known-source
schedule to arbitrary plant events. Then qualify stock/tracer and line controls
before extending to the connected whole-plant candidate.

The full 900 s graph remains unqualified. Shared thermal/CIP/waste/recovery,
continuous native filling/closure/robot/export, actual PLC/ROS2 and independent
protection, repeated campaigns/capacity, all required fault/recovery cases and
actual normal/attack recordings remain required. Source admission cannot finish
the goal or unlock new detector/search comparisons.
