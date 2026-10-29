# Wet-production implementation checkpoint — 28 October 2026

Current follow-up: [29 October startup diagnosis](WET_STARTUP_DIAGNOSIS_20261029_EN.md).
Its source-cut results and current next steps supersede the startup investigation
instructions below. The original results and failures here remain evidence.

The whole-factory goal and all G0–G7 gates remain open. This checkpoint advances
the physical wet material graph; it does not qualify thermal product, sustained
production, native robot equivalence, cleaning or attack outcomes.

## Closed finite-feed numerical study

The four V6 cases (normal/receiver blocked, communication steps 0.1/0.05 s)
completed their frozen 600 s horizons. Independent full-matrix conservation,
source-debit/destination-credit, pressure feedback, clock/command, closing-tail,
source-hash and communication-step checks all pass. Both blocked cases also
pass comparison with the complete, corrected native Modelica reference at
6,000 common observation times each. The normal cases passed the same reference
comparison previously.

| Quantity | Result |
| --- | --- |
| Maximum step difference, normal transferred mass | 2.598e−9 kg |
| Maximum step difference, blocked transferred mass | 2.862e−11 kg |
| Supply reduction caused by receiver blocking | 1.36920852 kg per lane |
| Maximum blocked source/reference mass difference | 1.618e−8 kg |
| Maximum blocked source/reference energy difference | 0.002128 J |
| Maximum global mass residual across the four runs | 5.086e−10 kg |
| Maximum global tracer residual across the four runs | 5.310e−16 kg |
| Maximum global declared-energy residual | 0.000663 J |

The change was an explicit CVODE internal work budget of 20,000 steps per output
request, rather than 10,000. Physical equations, geometry, stocks, commands,
accuracy, maximum internal step, horizon and acceptance limits were retained.
This does not establish general solver scalability or whole-factory stability.
The earlier internal-work-limit failures, wall-budget timeouts, failed
co-simulation attempt and invalid zero-command reference remain failures.

Frozen readbacks are in `outputs/materialflow_upstream_20261027/` under
`work_budget_matrix_frozen_audit_v1` and `work_budget_blocked_*_frozen_audit_v1`.
The complete closed study and six audits are stored as a 15,321,408-byte archive,
SHA-256 `07bd577a1bfa2e9f45323981307d9a0dcbdac8691cbcb791ee7c3da16747588c`.
RKA verified reassembly manifest: `src_01M6228Z47SETMQB108Z1YTRJ2` (all 56
member hashes checked against actual managed bytes).

## New connected raw-material graph

[`CPSWetProduction.mo`](../../models/materialflow/CPSWetProduction.mo) now composes
actual MSL fluid/trace connections instead of prescribing a ready-made dosing
inflow. The new commissioning path is:

```mermaid
flowchart LR
  W[Finite W101 water] --> WP[Finite pump / filter / retained shared header]
  S[Finite S102 aqueous stock] --> SP[Finite pump / filter / retained shared header]
  WP --> WA[Metered A water branch]
  WP --> WB[Metered B water branch]
  SP --> SA[Metered A stock branch]
  SP --> SB[Metered B stock branch]
  WA --> A[Two-zone mixer A / pump and passive return]
  SA --> A
  WB --> B[Two-zone mixer B / pump and passive return]
  SB --> B
  A --> RA[Reactor inventory A]
  B --> RB[Reactor inventory B]
  RA --> BA[Finite buffer A]
  RB --> BB[Finite buffer B]
  BA --> XA[Finite cold-test receiver A]
  BB --> XB[Finite cold-test receiver B]
```

The temporary finite receivers are commissioning boundaries. Their contents are
not accepted product, packages or exports. Reactor heat ports are adiabatic in
this cold test; the next thermal realization must connect actual shared hot/cold
circuits before the heat/hold/cool procedure can qualify. CIP, drains, waste and
recovered-stock loops remain required by the full design.

All downstream tanks, mixer return pipes and circulation pumps start with
declared water heels. Only the raw stock and its own pump/header/bypass contain
initial passive tracer. Pump volumes and every transfer/return pipe retain actual
mass, trace and internal energy. Public instrument dynamics drive the initial
charge/mix/transfer procedure; no evaluator-grade signal repairs control.

The cold-admission plan was saved before running: fixed 900 s, tolerance 1e−9,
mass/tracer/declared-energy residual limits of 1e−5 kg / 1e−10 kg / 5 J,
positive finite stocks and geometric capacity, and at least 5 kg actual receiver
gain and 1e−6 kg tracer gain per line. A new independent reader reconstructs the
34 individual physical inventories, rather than trusting aggregate outputs.

## Preserved implementation failures and targeted repairs

The first builds exposed a reserved identifier and illegal modification of a
protected library state attribute. Wrapper subclasses now explicitly allow zero
trace metadata without adding fictitious chemical mass.

The first executable graph stalled near 1.07e−8 s. A bounded, output-disabled
event diagnostic and generated-C inspection identified repeated flow-sign events
in the tank trace flux at passive mixer returns. The complete original
828,870,048-byte interrupted CSV is preserved losslessly, with raw SHA-256
`eb4402a4a367ce791ae8c032c7b0d702453f0ef4e6f41c6f9951a2d383abc099`.
The fix uses an attributed private MSL vessel adaptation with `noEvent` around
the complete continuous flow-times-`actualStream` trace-flux product. This use is
explicitly described in [Modelica Language Specification 3.6, section 15.3](https://specification.modelica.org/maint/3.6/stream-connectors.html#actualstream).
The installed MSL is unchanged; no global physical event suppression is used.

A later diagnostic identified stopped circulation-pump stream events and
inconsistent initial source/header pressures. The current candidate has actual
pump discharge checks and initial pressures derived from finite vessel heads.
These are new, separately tracked candidates; hardware or initialization changes
do not retroactively validate earlier runs. All build folders and diagnostics are
retained. Until the independent full-horizon reader passes, the new connected
graph remains unqualified.

The later bounded diagnostics trace a pump pressure-derivative solve through the
internal-energy/enthalpy identity. Changing state selection alone did not pass:
v10 failed initialization, and v13 exhausted its owned 600 s wall budget. A
separate v11 execution was externally interrupted; its missing handle and empty
owned-process scan were verified before preserving the raw CSV, executable and
generated equations. Its exit cause is unknown, and no completed run is inferred.

The graph now exposes replaceable pump models. An additional
[`CPSWetPump`](../../models/materialflow/CPSWetPump.mo) candidate retains the
declared MSL head curve (including extrapolation), efficiency/work, 0.5 L storage,
actuator, speed floor and physical discharge check, with direct conserved-state
coordinates. A preregistered forward/inverse property check at 24 unique points
(20–65°C, 97–150 kPa) passes: maximum errors 0 K, 2.654e−7 Pa and
1.019e−10 J/kg. The three CSV logging rows are not replicate experiments. This
qualifies the declared linear-medium inversion only; neither dynamic pump
equivalence nor empirical water properties follow from it.

The fresh conservative-pump graph v14 also exhausted its independently enforced
600 s wall budget before reaching the 900 s simulation horizon. Its independent
readback is **inconclusive**, with receiver gains and conservation outcomes
explicitly unknown. Its source snapshots match the ownership receipt. Removing
the earlier flow-sign events and pivot warnings did not establish full startup
stability. No cold material-chain pass is claimed. The original 900 s horizon,
1e−9 tolerance and physical limits remain unchanged; all thermal, cleaning,
native and campaign gates remain required. The next diagnostic must isolate
startup dynamics and remaining algebraic coupling before another full-horizon
attempt, rather than infer success from the property identity check.

Closed development versions v1–v13, their full interrupted CSVs, exact source
snapshots, generated diagnostic equations and the property identity check are
archived separately: 241,651,415 bytes, SHA-256
`014a50704fa572eabb49e883656c3310cc55ddae3f18a0ff083e81f835bd6d43`, six required
parts / 170 verified members. RKA reassembly manifest:
`src_01M62MQB9WPB94KBF3E7VYVSDF`. The later v14 trial was excluded from this
archive and is preserved in a separate closed supplement.
That supplement is 2,737,846 bytes / 57 verified members, SHA-256
`e99a660625989e60e4a128b5c76111412a2baa597f1a976a8a65f9361b5728b9`, managed
reassembly manifest `src_01M62N06HWG0DVZPP8C8C72BRP`. Both bounded development
jobs are now terminal; no new whole-graph run is inferred to be active.
[Curated independent readbacks and archive references](../evidence/wet-production-20261028/manifest.json)
are committed alongside this report; large raw data remain in verified RKA storage.

## Remaining work in the unchanged whole-factory goal

Connect and qualify shared heat/cold and measured heat/hold/cool procedures;
physical drains, rinse/CIP, waste and repeated concentration/recovery; trace-aware
dosing and fresh native admissions; actual open PLC/ROS2, independent protection
and causal restart; repeated full campaigns, demand/capacity and controlled fault
recovery. Detector training and Random/GA/Qwen matrices remain deferred.

The [qualified A/B native packaging video](NATIVE_AB_CYCLE_QUALIFICATION_EN.md)
still shows the earlier prepared-inlet packaging/robot segment. It is not footage
of this new wet graph, and no new whole-plant recording is claimed here.
