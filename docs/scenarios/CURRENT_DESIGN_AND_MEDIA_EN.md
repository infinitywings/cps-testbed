# Design and native video checkpoint — 29 October 2026

This is the current entry point for the English design diagrams, engineering
reports and actual native footage. The whole-factory goal remains active; all
G0–G7 gates are incomplete. Historical layouts and failed episodes remain in
their original files and commits.

Latest: [29 October native line control and numerical diagnosis](WET_NATIVE_LINE_CONTROL_20261029_EN.md).
Hardware/controller separation preserves the complete legacy idle behavior;
one/two-line input wrappers compile. The actual connected prefix reaches2.5s
and real water charging, while complete line/whole-factory qualification remains
open. The report includes an English chart of accepted native data; it adds no
whole-factory or attack-effect video.69Linux regressions pass.
Earlier: [29 October native process inputs and consumption](WET_NATIVE_INPUTS_20261029_EN.md).
Water and stock/tracer complete20s with actual model receipts, independent
conservation and201-time reference checks. All1371physical parameters and72states
per profile are unchanged;64Linux regressions pass. Line/full-graph control,
PLC/ROS2, repeated campaigns and whole-factory media remain open.
Earlier: [29 October native source transport admission](WET_NATIVE_TRANSPORT_20261029_EN.md).
The native DASSL/OPC UA source passes20s conservation/reference checks with explicit
calibration event phases. Its source input extension is above; whole-factory,
PLC/ROS2 and media gates remain open.
Earlier: [transient error and FMI diagnosis](WET_TRANSIENT_ERROR_DIAGNOSIS_20261029_EN.md).
The native tighter reference passes; FMI source admission still fails. No new
whole-factory physical qualification or recording is claimed.
Earlier: [Jacobian and persistent FMI diagnosis](WET_JACOBIAN_AND_FMI_DIAGNOSIS_20261029_EN.md).
Export succeeds; four source integrations fail. The point probe is diagnostic
only. No new physical pass or video is claimed. The earlier
[coordinate diagnosis](WET_COORDINATE_REPAIR_20261029_EN.md) retains its scoped results.
Idle mixer/line and active source cuts pass their scoped audits and parameter or
reference checks. Connected PT-coordinate and DAE attempts remain unqualified;
their jobs are terminal and full-horizon physical outcomes are unknown. The
original failures remain preserved; these results do not
change the scope of the native video below.

## Material chain

![Current whole-factory material-chain design](figures/whole_factory_material_chain_checkpoint_20261027.png)

[Vector diagram](figures/whole_factory_material_chain_checkpoint_20261027.svg).
This functional schematic follows the current material-chain v2 design, including
recovered stock returning through B302 to S102. It does not introduce a separate
R3 packaging line. It is not a scaled layout, a complete P&ID or a screenshot of
executed whole-factory operation. Dashed blocks require integration into the new
native material-flow backend. Earlier v1 layout drawings remain historical
design candidates; their geometry, tool and process assumptions do not override
the newer admitted runtime profiles.

## Simulation and control

![Current runtime and authority boundaries](figures/testbed_runtime_authority_checkpoint_20261027.png)

[Vector diagram](figures/testbed_runtime_authority_checkpoint_20261027.svg).
OpenModelica supplies the conservative wet process; Isaac Sim supplies discrete
body/contact/robot dynamics. The executed controller currently requests direct
native motor actions. Loading a ROS2 extension is not evidence of an external
ROS2/PLC control loop. Independent readers reconstruct physical outcomes without
issuing corrective control actions. The diagrams are reproducible using
[`plot_testbed_checkpoint.py`](../../setup/plot_testbed_checkpoint.py).

## Actual English-narrated native recording

The newer [qualified A/B commissioning recording and report](NATIVE_AB_CYCLE_QUALIFICATION_EN.md)
show both original bodies/lids through supported export at 502.8 s, with English
narration. This is the current normal-segment evidence. The earlier failed clip
below remains preserved as a separate diagnosis.

[Watch / download the native failed-normal clip](../evidence/robot-settling-20261027/native_failed_normal_EN.mp4)
and [read the English transcript](../evidence/robot-settling-20261027/narration_en.md).
The 89.52 s MP4 is committed directly in Git (3,022,431 bytes). Its SHA-256 is
`09edec7fa3da0f2f65b87fe84dd5899ac74c68354bbd0c56a7078a9fc1996025`.

![Actual native endpoint of the retained failed normal cycle](../evidence/robot-settling-20261027/failed_native_endpoint.png)

This clip uses the 1738 original native simulator PNGs at 5× playback, followed
by a labelled diagnostic freeze frame, with English narration and captions.
It shows finite prepared-liquid filling, closure, checking and actual UR10/Q502
handling. No attack was applied. The original episode stops failed at 347.5 s:
A000 reached GOOD_02 before export; B000 timed out in PICK_CLEAR. The harness
stops at its predeclared absorbing fault, censoring later export and recovery.
That stop is not a validated industrial emergency-stop/recovery procedure.

## Latest closed evidence and pending work

| Item | Result and boundary |
|---|---|
| Original-body loading | Scoped independent pass at 218.1 simulated seconds |
| Original-body Q502 proof | Scoped independent pass at 259.7 s; contact retention, not a seal/leak test |
| First full A/B loaded cycle | Failed at 347.5 s; no completed physical export |
| Encoder-sensor candidate | Fresh 47-phase empty-arm admission and independent idle readback pass at 273.1 s; no payload/export credit |
| Fresh loaded cycle | `nominal_cycle_v2` passes frozen full-cycle and recording audits at 502.8 s; both original GOOD exports, not sustained or whole-factory qualification |
| Enthalpy ports | Separate property/reference and finite-inlet conservation checks pass; not the wet FMU used in these native episodes |
| Finite accepted-feed hydraulics | V6 normal/blocked × 0.1/0.05 s, all four complete 600 s runs and corrected native-reference checks pass; original failures retained |
| Raw-source startup | Water/stock each complete 20 s with independent mass/tracer/energy/command checks; connected 900 s cold graph remains under commissioning |
| Full factory / recovery / PLC–ROS2 | Incomplete; no new detector/search comparison qualified |

The new empty admission retains the same physical settings, velocity limit and
continuous settling dwell. It explicitly selects consecutive encoder positions
as the velocity instrument and preserves the SDK-reported velocities. It cannot
retroactively change the failed loaded episode.

## Engineering reports and provenance

- [Whole-testbed goal and G0–G7](../GOAL_TESTBED_CLOSED_LOOP_V1_EN.md)
- [Qualified two-order original A/B cycle](NATIVE_AB_CYCLE_QUALIFICATION_EN.md)
- [Same-body receiving/export implementation](ORIGINAL_BODY_EXPORT_IMPLEMENTATION_EN.md)
- [Loaded stop, root evidence and sensor correction](ROBOT_SETTLING_DIAGNOSIS_EN.md)
- [Separate upstream enthalpy-port validation](UPSTREAM_ENTHALPY_PORTS_EN.md)
- [Finite accepted-feed hydraulics and solver diagnosis](FINITE_ACCEPTED_FEED_PROGRESS_EN.md)
- [Portable empty encoder-admission records](../evidence/robot-encoder-admission-20261027/)

Large original records are excluded from Git but preserved in verified managed
RKA sources. The loaded failure/media archive has 26 required parts, 2227 members,
SHA-256 `8a7efb0769ff61dd8835d69432e1cd0909c5898a2e9b790dbe7a51c20181eea5`,
reassembly manifest `src_01M5ZGYQVV85H5YFMD650ACVEE`.
The new empty encoder-admission archive has six required parts, 762 members,
SHA-256 `3bb1ae82beac9a499a5eb49eb1c20f677ad22abd79b783c3330619b503b58fc4`,
reassembly manifest `src_01M5ZJ5PZ0KTD2ZCQRT8RBNG8R`.
Both were reassembled from actual managed bytes and checked member by member.
Neither archive contains the newer live loaded candidate. This Git checkpoint
does not claim to back up an unfinished run or all local raw data.
