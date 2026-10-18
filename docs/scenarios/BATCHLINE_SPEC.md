# Batchline v1: S1/S2 executable process contract

2026-10-18. PI approved the [scenario proposal](../CPS_SCENARIO_DESIGN.md). This specification precedes its nominal implementation. All numeric parameters are explicit **engineering assumptions**, with units, rationale and exploration bounds in [the registry](../../configs/scenarios/batchline_v1.json). These bounds are not uncertainty distributions or validated hardware limits. No chemical reactions, food sterilization, pressure vessels, boiling or contact-damage model is claimed.

## P&ID and ownership

This is a logical simulation P&ID, with instrument tags and protection boundaries; it is not a fabrication drawing. Lines carry mass, tracer-B mass, sensible energy and thermally qualified mass. Water-property feeds A (B fraction 0) and B (B fraction 1) have identical density/heat capacity. The coolant is a separate closed circuit.

```mermaid
flowchart LR
  EA[External A supply] -->|XV101 refill| A[T101 / LIT101]
  EB[External B supply] -->|XV102 refill| B[T102 / LIT102]
  A -->|P101 / FIT101 / check valve| M[M201a,b / LIT201 / AG201]
  B -->|P102 / FIT102 / check valve| M
  M -->|P201 / XV201 / FIT201| R[R301 / LIT301 / TIT301]
  H[H301 / independent LSL301 and TSHH301] --> R
  R <-->|J501 / P501; no mass exchange| U[U501 / TIT501 / C501]
  R -->|P301 / XV301 / FIT301| BUF[B401 / LIT401 / TIT401]
  BUF -->|P401 / FIT401| D[D402 / LIT402]
  D -->|XV402 / FIT402| F[Container / WIT403 / PE403 / STOP403]
  F -->|M403 index/release| O[Product ledger]
  M -->|DV201| W[Metered waste]
  R -->|DV301| W
  BUF -->|DV401| W
  D -->|DV402| W
```

PLC-A owns recipe dosing/mixing and P101/P102/P201/AG201. PLC-B owns thermal treatment, transfer, coolant circulation and chiller. PLC-C owns buffer admission, supply head and container sequence. A utility supervisor meters source replenishment using measured levels. Nominal communication is synchronous and loss-free, with explicit handshake state/recipe ID; delays/losses are not hidden model fidelity changes. No PLC emulator/hardware connection is claimed for this Python scan controller.

S1 replaces D402/container hardware with a metered downstream demand boundary from B401. Its output has the same composition, temperature and treatment accounting as S2 product. S2 runs the dosing tank and container event machine. Both retain finite buffers, batches, cooling and changeover.

## Instrument contract

The complete machine-readable I/O table is generated as `configs/scenarios/batchline_io.csv` from `sim.batchline.spec`. Every tag specifies unit, owner, direction, sampling, delay/lag, failure behavior, and source. Sensors update at 0.2 s independently of the 0.1 s plant integration; telemetry is saved each 1 s. Events retain 0.2 s timestamps. Level tags report calibrated inventory in L (equal to kg only under the declared rho), flow in kg/s, temperature in degC. No uncalibrated physical sensor claim.

The normal controller receives a sensor dictionary, operator schedule and inter-PLC handshake state only. It never reads true mixture fraction, treatment qualification, plant seed or conservation residuals. Separately export requested commands, independently protected commands, applied power/flow, measured values and private physical state. Future attack/read gates must bind to these positions explicitly. No attack adapter or detector is added by this nominal stage.

Telemetry rows describe the just-completed interval; `command_issued_s` identifies the most recent scan/sample. Command and sensor values are held from that scan, while true state is sampled at row `time_s`. Product/transport events are stamped at the physical interval end. The CSV is a trusted evaluator artifact containing marked private fields, not a ready-made detector/attacker view. `accounting.jsonl` records extensive boundary/inventory totals each minute; all products and transitions are retained.

| Group | Tags |
|---|---|
| Inventory transmitters | LIT101, LIT102, LIT201, LIT301, LIT401, LIT402 |
| Temperature transmitters | TIT301, TIT401, TIT501 |
| Flow transmitters | FIT101, FIT102, FIT201, FIT301, FIT401, FIT402 |
| Container | PE403 presence, WIT403 measured contained mass |
| Independent protection | LSL301, TSHH301; true dedicated switches, separate from ordinary TIT/LIT paths |
| Commands | P101, P102, P201, AG201, H301, P501, C501, P301, P401, XV402, M403, STOP403, DV201, DV301, DV401, DV402, XV101, XV102 |

| Loop | PV → controller → MV | Target / enable |
|---|---|---|
| FIC101/FIC102 | FIT101/FIT102 → branch PI → P101/P102 | Recipe flow fractions during DOSE; measured integral terminates each dose |
| TIC301 | TIT301 → temperature PI → H301 | Recipe heat setpoint in HEAT/HOLD; independent cutouts act after the requested duty |
| LIC402 | LIT402 → inventory PI → P401 | 1.5 kg equivalent head, with source/destination permits |
| TC501 | TIT501 → proportional cooling duty → C501 | Utility target; physical heat removal cannot cool below target |
| Batch/fill sequencing | LIT/PE/WIT and handshake state → state machines → transfer/nozzle/transport | Recipe, receiver capacity, presence and measured fill mass |

Controller gains and noise amplitudes are in the registry. Logic guards are nominal engineering assumptions: 0.5 kg source-feed reserve; 0.25 kg buffer admission margin; 0.1 kg receiving freeboard; 0.005 kg dosing-pump source cutoff; 1e-5 kg measured drain-completion threshold; 0.5 K heat-to-hold entry margin. Flow-trim integral is bounded to ±0.2 duty, head integral to ±1 duty. WAIT/READY deliberately have no timeout (backpressure); nominal active phases have no automatic watchdog reset. Experiment-level horizon/progress checks expose a stall rather than inventing a recovered batch. These guards are not equipment-certified thresholds.

Pump values are normalized speed/duty; isolation valves XV201/XV301 follow their pump permissive in this nominal version, so they are not additional independent commands. Check valves prohibit reverse mass flow. Pump models have finite flow bounds and donor availability; pressure/head/deadheading dynamics are outside this version. D402 nozzle flow is proportional to sqrt(inventory / target inventory), with a bounded valve command. No robot or contact solver is required for nominal positioning; containers have explicit presence, index/release timing and accounted mass.

## Recipe and controller state machines

Recipes R1/R2 are in the registry. Campaigns contain two batches of each recipe, alternating unless configured otherwise. A next batch can be mixed while R301 processes its previous batch. A ready batch waits if R301 is occupied. B401 accepts a batch only with adequate capacity and compatible recipe; stale material is drained through the waste boundary rather than relabelled.

| Controller | Transition | Guard / action |
|---|---|---|
| A | IDLE → DOSE | Reserve next recipe; source inventory sufficient; zero measured dose counters after flow tail settles |
| A | DOSE → MIX | Both integrated measured feed totals reach recipe charges; close feed and mix for recipe time |
| A | MIX → READY | Mixing timer complete; wait for B handshake |
| A/B | READY + B.IDLE → TRANSFER/RECEIVE | Only one recipe reserved; P201 enabled, heater off |
| A/B | TRANSFER/RECEIVE → CLEAN/HEAT | Measured mixer below heel; stop transfer, explicitly drain heel; R stores received recipe |
| B | HEAT → HOLD | Measured temperature enters heat setpoint band |
| B | HOLD → COOL | Continuous in-band measured duration reaches hold_s; reset counter whenever outside band |
| B | COOL → READY | Measured temperature at or below cool_c |
| B/C | READY → DISCHARGE | Buffer recipe compatible or empty; measured capacity admits whole received batch plus margin |
| B | DISCHARGE → CLEAN → IDLE | Measured R inventory below heel; meter residue to waste, reset PLC recipe and timers |
| C (S2) | WAIT → INDEX → FILL | An order exists, compatible product in supply, presence established after index interval |
| C (S2) | FILL → SETTLE → RELEASE → WAIT | Measured container mass reaches recipe target; close nozzle; settle measurement, release to product ledger |
| C | changeover purge | Different next recipe waiting and remaining B+D cannot fill a whole container; drain residues to waste, then clear recipe identity |

A normal operator stop sets material pumps, heater, nozzle and conveyor to zero and freezes sequence/mixing/index timers; physical cooling/losses and sensors continue. Thermal hold eligibility must restart after interruption/out-of-band temperature. On resume the same material/order remains. A downstream block pauses filling/release and demand service while upstream can continue until finite buffer backpressure stops discharge. Demand orders are queued, never silently dropped. Capacity mode instead models continuously available receivers explicitly, with no finite-demand service-level claim.

Source replenishment starts on measured inventory below refill_low, stops at refill_high, and has finite external flow at feed temperature. Every incoming kg, tracer mass and joule is logged. Emptying never resets temperature or composition of nonzero inventory.

S1 demand is continuous from t=0, including startup/stops/blocks; unserved mass is counted and not queued. S2 creates discrete queued orders from t=0 even during stops/blocks. These are different service boundary models, so their backlog metrics are not directly compared. Saturated capacity profiles explicitly have unlimited receivers; report product output, not an order-service success rate.

## Cause-and-effect interlocks

| ID | Trigger / source | Final effect | Reset / scope |
|---|---|---|---|
| I01 | Independent R mass < heater_low or R T >= heater_high_c | H301 actual power immediately zero, regardless of ordinary PLC request | Auto clears once actual switch safe; no stored-element heat is modeled |
| I02 | Measured source low or destination high | Disable corresponding normal pump | Auto clears; exact donor availability and overflow ledger remain physical boundaries |
| I03 | Transfer into R / recipe RECEIVE | Heater request zero, invalidate whole-batch thermal qualification on any actual inflow | Requires a fresh continuous true-temperature hold before qualified mass is restored |
| I04 | Buffer full or recipe mismatch | Hold P301 at zero | Downstream consumes/purges and compatible capacity returns |
| I05 | No container / index or release in progress | Nozzle request zero | Presence and FILL phase restore permissive; no invisible deletion of spillage |
| I06 | D inventory insufficient | Pause fill request, supply tank replenishes | Auto resume; keep container and order |
| I07 | Operator stop | Stop material movement/heating; retain physical state | Explicit scheduled resume; cooling utility remains enabled |
| I08 | Measured mixer/R transfer complete | Stop pump; drain remaining heel through named DV valve | Drain completion then next cycle; no instantaneous reset |

These are declared software/controller and separate-device boundaries, not an IEC safety certification. The future action policy may expose PLC outputs while retaining independent I01. Breaking I01 would require an additional explicit capability.

## Physical and quality accounting

State is extensive `[mass, tracer_B_mass, energy_J, thermally_qualified_mass]`. Transfers remove a proportional packet from the donor and add the exact same packet to receiver or boundary ledger. Each mixer zone holds half of its inlet stream (separate A/B feeds feed separate zones); counterflow exchanges equal mass, with analytic exponential relaxation between flow steps. This preserves total composition and energy while giving a finite mixing rate.

R301 is well mixed. Thus R can erase mixer concentration heterogeneity; no claim is made that AG201 alone necessarily creates a downstream quality failure. The finite-mixing effect must be measured at M outlets and reported as an intermediate mechanism, not invented as a product-damage mechanism.

Temperature uses energy/mass with constant cp. Heater lag is lagged delivered electrical power; actual delivered energy is the heat input. Jacket exchange is signed and added with opposite signs to R/U, bounded by conductance and maximum exchange power; C501 removes explicitly metered energy from U. Ambient exchange is separately accumulated. The low/high heater protection cuts actual power directly.

Actual inflow into R invalidates the **whole** previous treatment certificate. A separate evaluator accumulates continuous true-temperature exposure against the active treatment recipe; once completed, all current mass is qualified. PLC uses its own measured timer and never sees this certificate. Transfers preserve the qualified fraction. Mixture/thermal/packaging pass criteria use true product packets; PLC release is independently logged. Any incomplete batch/container at simulation end remains work-in-process, not success or discarded loss.

## Sizing and validation contract

20 kg × cp × 30 K = 2.512 MJ; ideal 9 kW heating is 279 s. Cooling the same mass by 25 K releases 2.093 MJ; finite utility heat storage and 3 kW rejection determine repeated-batch capacity. Two 120 s transfers, hold and preparation also consume time. Measure sustained product output after startup separately from startup-inclusive output; measure recipe changeover waste and demand backlog. Capacity testing uses continuously available downstream receivers; finite-demand cases use the same plant under explicit order intervals.

Before final validation, save the source/config hash and list of conditions/seeds/horizons. Development attempts are never overwritten. Engineering checks: mass/tracer residual <=1e-6 relative to processed mass, energy <=1e-3 relative to exchanged energy; nonnegative states; no nominal overflow/protection cutout; both recipes processed; product quality; refill/changeover/stop and downstream-block recovery; exact snapshot replay; refinement with fixed sensor/PLC clocks. Report discontinuous event/count changes separately from continuous numerical error. Later detector clean-FAR qualification (e.g. 32 × 8 h) is a separate experiment, not claimed by these nominal checks.
