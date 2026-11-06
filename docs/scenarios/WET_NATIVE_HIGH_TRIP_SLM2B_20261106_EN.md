# Driven high-level and thermal trips on SLM-2b (plan H) — 6 November 2026

The PI chose the driven trips (reply "Driven trips") after plan P. TR1/TR2
drove every low-level cut-off of the adopted SLM-2b filling plant. Its
high-level switches and the reactor temperature-high switch had never been
driven: every earlier run stayed below them. Plan H drives each of them on
purpose. Evidence is in `outputs/native_trip_high_20261106/`. Preregistration RKA
`jrn_01M6S4PVWPZR37DQCY49HWJMCF`.

## The plant's switches (unchanged, read from the model)

The local switches are in `CPSNativeLine.CommandedLine`,
`CPSWetThermal.ProductionLine` and `CPSWetThermal.FillingLine`. They read the
physical apparatus, outside the controller's observation path, and set a
valve's effective command to 0 while true.

| Switch | Condition | Cuts |
|---|---|---|
| `inletHigh` | mix1 or mix2 level > 0.85 m | water and stock inlets |
| `reactorHigh` | reactor level > 0.85 m | mix → reactor |
| `bufferHigh` | buffer level > 0.68 m | reactor → buffer |
| `receiverHigh` | receiver level > 0.85 m | buffer → receiver |
| `wasteHigh` | waste level > 0.85 m | reactor → waste |
| `temperatureHigh` | reactor temperature > 343.15 K | reactor → buffer |

**They are permissives, not latches.** There is no hysteresis and no reset: a
cut lasts exactly as long as its condition. A low-level cut holds by physics,
because the drained vessel cannot refill through the valve it cut. A high-level
cut holds only while nothing draws the vessel down. If an outlet keeps drawing,
the switch turns into an on/off level hold and the valve chatters.

## Design

**Driver.** [`trip_driver.py`](../../sim/materialflow/trip_driver.py) is a
deliberate test driver, run closed-loop by
[`run_native_trip_driver.py`](../../setup/run_native_trip_driver.py) on the
native owner, with one epoch/receipt transaction per command change.
- It reads only the public instruments and knows the declared setpoints.
- **It never commands a vessel's inflow and outflow open together.** Each
  high-level switch is therefore driven with its vessel's outlets closed, and
  must hold the cut on its own.
- A stage ends once every watched public mass moves less than 3 g in 5 s
  (at least 10 s into the stage), or once its declared condition holds. The
  commands then stay unchanged for a dwell (20 s high, 60 s thermal). The next
  stage starts from every line valve closed.
- A transfer that moves less than 0.05 kg twice in a row abandons the program.
  A stage timeout is recorded as an event. Either one fails the gate.

**Program `high` (H1): a bucket brigade from the supplies.**
- First the mix tanks are filled until `inletHigh` cuts both feeds.
  Recirculation runs only above 4 kg, as in the legacy rule.
- Then the reactor, buffer, waste tank and receiver are each filled to their
  high switch.
- Whenever the upstream vessel runs short, the driver refills it to its own
  switch first. This repeats all upstream cuts many times.
- The waste tank has no public instrument, so the driver books the reactor's
  public drop during each waste transfer.
- Supplies, utilities and dosing heads otherwise stay idle (supply pumps 0.8).

**Program `thermal` (H2).**
- Charge 20 kg into the mix, transfer it to the reactor, and heat with the hot
  jacket. The utility thermostats are those of the recipe controller.
- At 338.15 K measured, open reactor → buffer at 0.1, a throttled hot release of
  about 0.01 kg/s, and keep heating. `temperatureHigh` must cut it.
- After the stall and a 60 s dwell, close the hot jacket and open the cold
  jacket, keeping the release commanded. The release counts as resumed once
  the buffer gains 0.05 kg.

**Toy check (not evidence).** On a gravity-only toy plant, H1 needs about 31
stages and 5,000 s and drives all five high-level switches. H2 needs 5 stages.

## Development (before the preregistration; not evidence)

Two capped smoke runs on the reused plant build `rq1_build_v1`, 600 s each
(`dev_high_smoke_v1`, `dev_thermal_smoke_v1`). Both completed with native exit 0.
They cost 57 s and 68 s of wall time, about 0.1 wall-s per simulated second.

- **Inlet-high cut works.** With recirculation running, `inletHigh` cut both
  feeds at 103.2 s (mix2 0.8505 m, mix1 0.665 m). It held until the driver
  withdrew the feeds at 129.3 s.
- **Finding: the mix-low cut chatters.** In both smokes, mix → reactor drained
  the mix pair to its low switch. That switch reads mix2 only, while mix1 keeps
  refilling mix2 through the equalizer. Between 519.5 s and 528.6 s the
  to_reactor cut opened and closed nine times, until both tanks settled at the
  switch level.
  - TR1/TR2 never drove this switch: they closed mix → reactor by command first.
  - It is a property of the plant's low-level protection on the two-tank mix,
    not of the high or thermal switches. It is reported here and left for a
    later plant revision.
- **Declared revision before the gates.** The driver never drains the mix pair
  to that switch. mix → reactor now closes by command, without dwell, at the
  legacy 1.8 kg measured heel (`MIX_HEEL_KG`), unless a reactor-high stall ends
  the stage first. The toy check then gives 33 stages for H1.
- **Thermal rate.** The hot jacket heats the 20 kg reactor from 25.0 °C at about
  0.08 K/s (7.4 kW at first), with the thermostat holding the reservoir near
  74 °C. Extrapolated, the release attempt comes about 900 s into heating, and
  the switch about 400 s after that.

## Plan (preregistered before the gate runs)

**Frozen sources (SHA-256 prefixes):**
- driver `trip_driver.py` `25e0857d`;
- runner `run_native_trip_driver.py` `ca4227b7`;
- reader [`audit_native_driven_trip.py`](../../setup/audit_native_driven_trip.py)
  `246a5fcd`;
- launch `launch_h_v1.sh` `60c0399d`;
- replay generator `make_replay_reference.py` `e14fcc0e`, unchanged.

**Plant.** The adopted single-line `CPSWetThermalSLM.FillingLineInputSLT`,
reusing build `rq1_build_v1` (RQ1/TR1 identity). There is no plant or model
change.

**Runs.** One native owner at a time; each step has a 7,200 s wall budget, and
exhaustion is censoring, not a pass.
- **H1:** program `high`, horizon cap 9,000 s, tail 30 s.
- **H2:** program `thermal`, horizon cap 6,000 s, tail 30 s.
- Each run is followed by an offline replay reference of its consumed
  transactions on the same plant, to the run end.

**Verdict.** A run passes when `driven_trip_gate_passed` is true. The reader
checks the following.
- **Completion:** exit 0, the driver program finished with no stuck transfer and
  no timeout, and the rows continue to at least the driver's end plus the tail.
- **Carried from TR, unchanged:**
  - transport, with the BOOL-INIT rule;
  - receipts: every transaction consumed at its staging tick and first observed
    one tick later;
  - balances: mass 1e-5 kg, tracer 1e-10 kg, energy 5 J, utility water 1e-5 kg;
  - the replay reference within its frozen bounds, with identical applied
    commands;
  - row-wise protection logic (transfers, waste route, dosing heads);
  - commanded closures: |flow| ≤ 1e-4 kg/s from 2 s after the close until the
    valve is reopened.
- **New row check:** `temperatureHigh` equals reactor temperature > 343.15 K on
  every row, except t = 0 while every command is 0 (the B1/TR BOOL-INIT rule).
- **Every protection cut instance, of any switch.** An instance is a maximal run
  of rows with the valve commanded open and its effective command 0. Each must:
  - leave |flow| ≤ 1e-4 kg/s from 2 s after the cut to its end;
  - hold: end only by command withdrawal, at the run end, or after a declared
    release action began. The release actions are an outlet of the vessel
    opened (high switch), an inlet opened (low switch), or the cold jacket open
    with the hot jacket closed (thermal switch). Any other ending is chatter
    and fails;
  - for a high-level switch, keep the vessel level ≤ setpoint + 0.01 m.
- **Driven while flowing** (|flow| ≥ 1e-3 kg/s just before or at the cut):
  - H1: `inletHigh` on both feeds, `reactorHigh`, `bufferHigh`, `receiverHigh`
    and `wasteHigh`, at least once each;
  - H2: `temperatureHigh` on reactor → buffer.

**Report only:**
- the number of instances per switch, their timing, overshoot and post-cut decay;
- the reactor temperature after the thermal cut (the switch does not stop
  heating);
- the release of the thermal cut on cooling;
- movement, final levels and wall cost.

**Not covered:** dual-line high/thermal trips; high trips with a drawing outlet,
where the switch acts as a level hold; the mix-low chatter above; recipe, CIP,
PLC/ROS2; G0–G7.

## v1 results: H1 and H2 both FAIL

Both v1 runs were audited by the preregistered reader (`246a5fcd`).
**Both verdicts stand.**

### H1 v1 (`h1_run_v1`): FAIL (incomplete; two further criteria)

- **Censored by the build horizon.** The reused build `rq1_build_v1` stops the
  native plant at 7,200 s. The native process ended there, at driver stage 33,
  after 507 wall-s.
  - The program needed about 400 s more: the receiver held 40.91 kg against
    its 42.2 kg trip threshold.
  - The 9,000 s horizon cap had not been checked against the build's stop
    time, and the builder caps plant horizons at 7,200 s.
- **Overfill (5 of 11 `inletHigh` instances).** mix2 peaked 0.046 m above the
  0.85 m setpoint, at 0.896 m.
  - Each feed admitted at most 0.0009 m of equivalent level after its cut.
  - The rise came from the recirculation pump. No switch stops it, and it
    kept redistributing mix1 into mix2 after the cut.
- **Recirculation "closures" (9 of 9).** A stopped recirculation pump still
  passed up to 0.018 kg/s.
  - It is a pump with a forward check, not an isolating valve.
  - While mix → reactor draws mix2, gravity flows from mix1 through the idle
    pump.
  - TR's identical check passed only because the two tanks stayed level there.
- **Everything else passed:**
  - transport, receipts and balances (2.0e-8 kg / 2.9e-13 kg / 0.18 J / 0);
  - the replay reference (1.0e-6 kg, 1.6e-6 kg/s, applied commands identical);
  - protection and temperature row checks;
  - every one of the 34 cuts: |flow| ≤ 7.7e-6 kg/s from 2 s after the cut,
    and every cut held until its command was withdrawn, with no chatter;
  - the 34 cuts drove `inletHigh` 11 times on each feed, `reactorHigh` 8,
    `bufferHigh` 3 and `wasteHigh` 1. `receiverHigh` was never reached.

### H2 v1 (`h2_run_v1`): FAIL on one criterion

- **Recirculation "closure" at 86.8 s:** 0.017 kg/s, the same pump finding.
- **Everything else passed:**
  - completion at 1,761 s;
  - balances (2.0e-8 kg / 1.4e-13 kg / 0.38 J / 0);
  - the replay reference (5.0e-7 kg, 8.8e-7 K, applied commands identical);
  - protection and the temperature row check (0 violations).
- **The driven thermal cut passed every per-cut criterion:**
  - `temperatureHigh` cut the flowing hot release (0.0083 kg/s) at 1,643.7 s,
    with the reactor at 343.151 K;
  - |flow| was 2.4e-7 kg/s from 2 s after the cut;
  - the cut held until cooling released it at 1,724.2 s;
  - the reactor peaked at 343.83 K. The switch does not stop heating.

## Declared revision v2 (after the v1 results; RKA `jrn_01M6S5MR0PDHRK1QJ9Q1DFTCKH`)

The v2 runs are fresh, on the same plant build, with the frozen sources below.
- **Split program.** H1 becomes two runs, each under the 7,200 s build:
  - H1a, `high-a`: mix, reactor, buffer, waste;
  - H1b, `high-b`: mix, reactor, buffer, receiver;
  - each with a 7,100 s cap. Together they cover all five high-level switches.
  - `high` (H1 v1's program) is unchanged.
  - The runner now refuses a horizon beyond the build's `stopTime`.
- **Reader v2:**
  - Overfill is bounded by the mass the cut valve admits after the cut, at
    most 0.01 m over the vessel's area. That is the high switch's protective
    function. The peak tank level is reported only.
  - The recirculation pump is not an isolating valve. Its stops are reported,
    not checked as closures. Every valve closure stays checked.
  - Everything else is unchanged. The required switches are split as in the
    programs.
- **H2 v2:** program `thermal` unchanged, rerun fresh for the v2 reader.
- **Frozen v2 sources (SHA-256 prefixes):** driver `45ffc5b7`, runner
  `76aa83d0`, reader `74c62419`, launch `launch_h_v2.sh` `2beaa882`.
- **Development smoke of reader v2 (H1 v1 data; not evidence):** still fails on
  completion. All 43 isolating closures pass, and every cut admits ≤ 0.0009 m.
