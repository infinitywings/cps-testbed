# OpenModelica factory, CIP and native handling results

Status: the combined engineering gate passed on 2026-10-19. The accepted artifact
is `outputs/processnet_factory_gate_v3/gate.json`: 25 aggregate checks, including
63 process checks, independent ledgers and two accepted native episodes. Nine
frozen process cases cover 19 simulated hours. Original failed experiments and
audits remain available; acceptance is limited to the declared configuration.

The implementation connects two production lines, finite supply and shared
utilities, IF97 concentration/condensation, finite CIP and packaged-product
handling. See [the contract](MODELICA_FACTORY_CONTRACT.md) for ownership, scan
clocks, physical assumptions and recovery definitions. RKA mission:
`mis_01M5B0WMMMPNYJV25NH51E1G1D` in local project
`prj_01M5315F5HGSWTYBAS18P17E7C`.

## Physical configuration and evidence

`CPSProcess.FactoryNetwork` adds branch 4 to the previously qualified three-branch
network. Branch 3 remains connected to concentration. All actual branch-4 water
flow, including closing-valve tails, enters a finite 6 kg CIP day tank. Signed
heat is settled from FMU cumulative outputs. The 12 kg waste tank physically
limits drains. Failed clean attempts retain their liquid and residual film and
keep the equipment lease closed until an explicit safe retry succeeds.

The new topology uses indirect heat exchange and once-through wash liquid.
Legacy wastewater-to-utility replacement is preserved as a separate topology;
it is not silently applied to FMU-owned stocks or credited as recovered water.

The actual FMI 2 Model Exchange artifact was built with OpenModelica 1.27.1 and
MSL 4.1.0. FMU SHA256:
`a3878f7caeda7558b8ce4b060b418fd48252b3a167bb35fab93afd4299aaa418`.
Build and source are retained in `outputs/processnet_factory_me_dev_v1`.
Campaigns use seed 200 and zero measurement-noise scaling. Source/configuration
snapshots and hashes accompany every run. Concurrent wall runtimes are not
algorithm-performance measurements.

The 4,800 s development pilot shipped 19.093251 kg with zero rejected product,
five successful CIP cycles and a completed phase-change cycle. Maximum sampled
mass/B-tracer/energy residuals were 1.49e-7 kg / 1.28e-12 kg / 2.91 J. Independent
reconstruction from saved physical stocks, custody and FMU work/heat counters
also passed. This pilot remains separate from frozen qualification.

## Matched production and CIP recovery

All rows below have the same 9,000 s horizon, initial state, model and seed.

| Campaign | Waste discharge blocked | Good shipment, kg | Successful CIP | Failed attempts | Unresolved failures |
|---|---:|---:|---:|---:|---:|
| Normal | none | 84.418793 | 10 | 0 | 0 |
| Short outage, no retry | 0–4,200 s | 84.418793 | 10 | 0 | 0 |
| Short outage, retry commands | 0–4,200 s | 84.418793 | 10 | 0 | 0 |
| Long outage, no retry | 0–6,000 s | 59.240256 | 4 | 2 | 2 |
| Long outage, safe retry | 0–6,000 s | 66.289014 | 8 | 2 | 0 |
| Downstream service paused | none; service paused 3,000–5,400 s | 59.231745 | 10 | 0 | 0 |

All six 9,000 s cases have zero rejected product and zero false-clean
releases. Their independent persisted-ledger reconstructions pass. The largest
recorded mass residual is 1.49e-7 kg and energy residual is about 2.93 J.
The energy boundary covers process liquids, utility/phase circuits and declared
thermal stores; it does not include robot electrical consumption or contact
dissipation. Sealed downstream packages retain their recorded sensible energy.

The short outage reaches waste capacity at 4,096 s, but discharge is restored
before the next drain becomes limiting. No clean times out and the retry
commands correctly do nothing. This is a useful no-production-loss disturbance,
not evidence of failed-cycle recovery. The original frozen study is retained
under `outputs/processnet_factory_qualification_v1`.

The longer outage was separately frozen under
`outputs/processnet_factory_recovery_v2`, reusing the exact physical source and
FMU. It blocks A's reactor clean and B's mixer clean, producing actual timeouts
at 4,996 s and 5,896 s. Their film B fractions at failure are approximately
0.004418 and 0.006609, above the 0.001 cleaning limit. Restoring discharge alone
does not release either failed lease.

After resource recovery, an explicit request at 6,600 s retries both cycles.
They first drain their actual retained liquid, then perform complete fresh
wash/rinse sequences. The original failed attempts remain in `cip_cycles.jsonl`.

| Recovery event | A reactor cycle | B mixer cycle |
|---|---:|---:|
| Failed attempt, s | 4,996.0 | 5,896.0 |
| Successful retry, s | 6,912.8 | 7,137.4 |
| Equipment production resumed, s | 6,913.8 | 7,138.4 |
| Next-batch product observed, s | 8,542.6 | censored at 9,000 |

Retry adds 7.048758 kg of shipment relative to the matched no-retry case. It
does not erase the 18.129779 kg campaign loss relative to normal operation.
Both affected equipment units resume processing, but the next B batch has not
produced a recorded container by the horizon. These results do not establish
recovery of nominal steady throughput.

The downstream pause propagates beyond the product queue. B's second reactor
cycle waits in READY for 150.4 s (5,921.6–6,072.0 s), versus zero waiting in the
matched normal run. Delivery resumes at 5,460.1 s after service restoration at
5,400 s. Later reactor waits remain censored at the 9,000 s endpoint. This
separates resumed service from complete removal of upstream backlog.

## Observation and recovery labels

The evaluator's fixed visibility thresholds are 0.5 K for utility temperatures,
1 kPa for supply pressure and 0.5 kg for the additional waste measurement.
These labels are not detector alarms and do not grant an attacker extra data.

With the CIP waste measurement, both outages first become observable at 593 s.
On the default resource channels, the short outage remains below the thresholds;
the longer outage first becomes observable at 4,432 s. For the long outage,
the resource condition passes a 60 s dwell at 6,127 s, before the retry request
and before equipment recovery. Fault application/removal, visibility, a binding
capacity limit, failed cleaning, equipment resume and later product are recorded
separately in the versioned label artifacts.

## Native ROS2/Isaac integration

A persistent local WSL worker owns the Linux FMU. Native Windows Isaac Sim and
external ROS2 Jazzy ros2_control exchange ordered transactions with it. Each
physical job carries actual FIFO contents plus separately accounted dry tare.
The physical oracle requires arrival, holding the expected body, lift,
inspection, release, stable placement and correct payload mass before shipment.

The first full native episode and its matched hold control passed. The fresh
FMU prefix ends at 3,890.3 s with a full queue and active reactor CIP. Four
event-service jobs / 4.023245 kg from that prefix are excluded from native credit.
During the 141.3 s native window, two physical jobs delivered 2.006324 kg. All
three native processes exited normally. Maximum clock lag was 0.083333 s,
below the 0.1 s process communication step; dry-packaging mass residual was zero.

The control reran the entire FMU prefix, claimed the same first payload and held
it through the identical process end time. Full prefix records and physical
stocks matched. The robot's additional queue release allowed 1.002589 kg more
upstream production. Both queues are full at the end, so final queue occupancy
alone would miss this propagation effect. This is task-window evidence, not a
sustained native capacity estimate.

The first infeed-repair episode failed and is retained in
`outputs/processnet_robot_recovery_v1`: the repair request was accepted, but the
settled payload remained stationary and the client timed out. No native shipment
was credited; custody and process accounting remained valid. Its first audit
also incorrectly equated actor births with completed deliveries even when one
job remained active. The corrected audit counts completed plus active payloads;
both audits remain, and the actual recovery verdict remains failed.

A separate actual PhysX fixture reproduced the cause: after the payload slept,
restoring contact surface velocity produced zero movement. Calling the documented
simulation `wake_up` operation changed its sleep state without changing pose,
then contact motion carried it 0.445204 m. The revised repair uses this operation
on the existing actor and records sleep/pose before and after. It does not set
payload velocity, position, mass or gripping force. See the
[NVIDIA API reference](https://docs.omniverse.nvidia.com/kit/docs/omni_physics/107.3/extensions/runtime/source/omni.physx/docs/api/python.html)
and `outputs/processnet_conveyor_wake_probe_v1`.

Full recovery v2 subsequently passed, with the failed v1 retained. The actual
repair records sleeping true → false and identical before/after positions.
Input readiness returns at Isaac time 41.5167 s after detection at 28.1667 s.
The same active job proceeds through physical handling; two deliveries ship
2.006324 kg over a 169.7 s window. The matched hold audit passes full prefix,
initial stock, transaction, clock, actor identity, wake-state and continuous
position checks. Upstream production again differs by 1.002589 kg.

There are four accepted physical deliveries across two independent episodes,
not four jobs from one continuous plant campaign. Seeded prefix identities repeat
intentionally. All prefixes and the zero-delivery failed recovery remain separate.

## Refinement and retained limitations

The original fine run changed both physical step and CIP control/exchange rate.
It is retained as a composite-step diagnostic. A corrected pair fixes CIP at
0.1 s while refining the FMU/line physical step from 0.1 to 0.05 s. Its default
path must reproduce the original full nominal prefix within 1e-9 numerical
tolerance. Original product, clean-completion and phase-transition tolerances
remain 0.1 kg, 2 s and 1 s. The pair and its source are frozen in
`outputs/processnet_factory_clock_v2`; all checks passed. The default 0.1 s path
reproduces all 4,801 trace records, five clean cycles and 19 jobs exactly.
At 0.05 s, shipment differs by 0.012964 kg, CIP completion by at most 0.2 s,
and phase transition times are identical. Across the frozen process cases,
maximum sampled mass and energy residuals are 2.20e-7 kg and 4.575 J.
These bounds apply to this campaign, not all parameter regimes or arbitrary
attack timing near a switching threshold.

The original combined audit remains failed because the short outage did not
produce a failed clean; no failure/retry benefit could be asserted from that
case. The accepted audit uses the longer matched outage and the corrected clock
pair, checks their source/FMU hashes and parent plan, and retains all original
physical thresholds. Reproduction commands are in `sim/processnet/README.md`.

## Post-run runtime health

After all experiments completed, three cold-start probes of the dedicated WSL
distro returned `HCS_E_CONNECTION_TIMEOUT`; a scoped stop did not resolve it.
Those diagnostics remain in `outputs/processnet_runtime_health_v1`.

The user then explicitly authorized a full WSL restart on 2026-10-19. Shutdown
succeeded, and both the CPS distro and the previously running Ubuntu distro
started successfully. The actual four-branch FMU completed a fresh 10 s run;
independent mass/energy residuals were 1.095e-8 kg / 0.137 J. After another scoped
stop, a cold Windows-to-WSL bridge launch again loaded the FMU and correctly
rejected an intentionally premature handoff. Current cold-start availability is
restored. Both distros subsequently returned to normal idle stopped state;
this does not assert that prior interactive Ubuntu jobs resumed automatically.

`outputs/processnet_runtime_recovery_v2/completion_audit.json` passes all 12 checks:
40 runtime files match qualified snapshots, the FMU hash is unchanged, and the
original accepted evidence hashes remain intact. These startup checks supplement
the 19 h qualification rather than replacing it.

No empirical cleaning efficacy, slosh, vacuum-seal accuracy, complete motor-energy
balance or certified robot safety is claimed. Earlier backend failures and
qualifications remain separate. Whole-factory detector/search comparisons are
not part of these physical-integration results.
