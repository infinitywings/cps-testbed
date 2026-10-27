# Material Flow Implementation Progress

26 October 2026, America/New_York. Whole-testbed Goal active; G0 and G2 work in progress. No whole-testbed qualification or strategy-comparison result is claimed.

## Implemented work

The new [v2 design](MATERIAL_CHAIN_V2_EN.md) adds supported external docks, a body-gripping tool direction, a distinct robot-loaded closure-retention fixture, event-derived filler timing and a stock-recovery role for concentration. These are engineering directions awaiting load/contact/process validation. The v1 proposal and all old runtime/results remain preserved.

[Transfer primitives](../../sim/materialflow/transfers.py) now run as code. Receiver readiness freshness and in-transit reservation lifetimes are separate. A timeout or an empty-sensor report cannot release a started reservation. Late receiver acknowledgement can reconcile it. A control receipt changes controller belief; a separate physical witness ledger retains actual identity/custody. Request replay preserves the original result, including a denial or an uncertain error after a possible action. Checkpoint restore retains unresolved movements and rejects an epoch advance that would discard them.

The combined unit suite passes 34 cases, including corruption/duplicate-slot checks, false/lost receipts, stale epochs, replay conflicts, uncertain execution and regressions for the original design's support/timing/material errors. Witnesses in those unit scenarios are synthetic. They establish protocol behavior only.

## Native receiver experiment

The actual installed Isaac Sim 6.2 PhysX runtime moves one empty 0.09 kg hollow container over powered contact supports. The body is an explicitly declared reset fixture item, has no lid or contents, and receives no pose/velocity assignment after physics starts. The only paired change is whether external receiving support exists after the factory exit.

Saved data include full pose/quaternion/velocity traces, filter-specific contact forces, source snapshots, USD scenes and screenshots. The independent readback reconstructs world bounds from the pose/quaternion and body dimensions, checks support forces and actual transport speeds, and replays actual boundary/contact observations through the physical-custody interface.

| Attempt | Observed result and retained interpretation |
|---|---|
| Native supported v1 | USD child name containing a minus sign was invalid; no physics trace. Fast shutdown returned zero despite the failure file. Preserved and not accepted. |
| Native supported v2 | Velocity API returns linear/angular arrays as a tuple; adapter attempted array access. No valid experiment. Source/traceback retained. |
| Native supported v3 | Contact reporting was not enabled before creating the contact view. No support result; failure/traceback retained. |
| Local-frame pair v4 | Supported dock held the body; missing dock caused a fall after full exit. Actual speeds were 0.096/0.072/0.040 m/s instead of 0.080 because local-space velocity folded in each prim scale. Support observations remain valid; intended SI-speed behavior did not pass. |
| Explicit world-frame pair v5 | Both paired expectations and saved-byte/source/pose/contact/speed readback pass within this diagnostic scope. Supported body is received on the dock; missing-support body crosses the marker and falls. |

On the corrected supported run, the final dock reaction is about 0.883 N, consistent with empty-body weight. The three fully supported, constant-drive intervals have median y speeds approximately 0.0799999, 0.0799995 and 0.0799995 m/s. The body remains supported outside the exit plane. Without the dock, it still passes the marker but falls and has no supported receiving event. The custody replay keeps that negative body in the unresolved transfer rather than crediting a receiver.

The 5% velocity diagnostic was added after inspecting the v4 scale discrepancy; it is not presented as a pre-registered factory acceptance test. All trials, failures and the partial v4 interpretation remain separate. V5 uses the same source/design identity in its two cases. The runtime now passes an explicit failure exit code to fast shutdown, but acceptance still requires saved evidence rather than a process code alone.

## Scope and remaining work

This is an exploratory empty-container support/transport component check. It does not establish filling mass updates, closure/gripper force, robot IK, actual PLC/ROS control, full-chain operation, sustained throughput, CIP or repeated phase recovery. A post-run custody replay is not an online control loop.

The original conveyor code also authors scaled geometry and does not explicitly select world-space velocity. That is a source-level reason to inspect its command-unit interpretation, not a fresh measurement of every legacy lane. Historical actual-motion evidence stays under its original source identity; the old backend has not been patched or relabeled.

The follow-up [connected empty-container commissioning](DRY_CHAIN_COMMISSIONING_EN.md) implements actual dual-lane transport with online reservations and declared instrument inputs. The newer [same-body filling integration](FILLING_INTEGRATION_PROGRESS_EN.md) binds conservative Modelica dosing, actual roller/nozzle mechanics and native mass/COM/inertia, with a matched command-replacement/spill diagnostic. The [finite lid/capper commissioning](CAPPING_INTEGRATION_PROGRESS_EN.md) now adds separate physical lid identities, actual feed/press and reference retention tests on an explicitly prefilled component body. These remain separate evidence sets. Connected filling/capping/WEIGH/PICK integration is underway; body gripping/retention fixture/export and complete upstream/recovered-stock/CIP integration remain required. G0–G7 are incomplete and detector/search comparisons stay deferred.

Evidence directory: `outputs/materialflow_g0_v2_20261026`. Principal readback: `native_support_pair_readback_v5_final.json`, including independent pose-displacement speed and physics-clock cadence checks. The earlier readback is retained. Original local-frame diagnostic: `velocity_scale_diagnostic_v4.json`. Initial unit failure: `initial_unit_failure.json`; passing combined log: `combined_unit_tests.log`.
