# G0 station-purpose table (3 December 2026)

G0 deliverable "station-purpose table" for the design-freeze review
([issue #9](https://github.com/infinitywings/plantarena/issues/9); record:
[`G0_DESIGN_FREEZE_20261203_EN.md`](G0_DESIGN_FREEZE_20261203_EN.md)). For each
procedure the PlantArena wet line or dry cell claims, this file gives:

- its purpose in production terms;
- its typed inlets and outlets;
- its finite source and receiver;
- the controller that commands it;
- what is native physics, and what is declared or abstracted.

Every entry is taken from the code or a frozen config at commit `5fd92c4` and cites it.
Where a design document and the code disagree, the code is stated. The disagreement is
listed in §4.

**Controllers.**

| Name | Code |
|---|---|
| Python cell control | `sim/materialflow/handling.py`, `unloading.py`, `receiving.py`, `q502.py`, `dry_chain.py` |
| Dry PLC | `plc/dry_line/*.st.in`, `plc/robot_cell/RobotCellControl.st.in`, run with `--cell-control plc_dry` or `plc_plant` (`sim/materialflow/native_robot_cycle.py:60`) |
| Wet PLC | `plc/wet_line/WetLineControl.st`, with Python reference twins `sim/materialflow/recipe_plc.py` and `wet_plc.py` |
| ROS 2 | Jazzy `ros2_control` joint trajectory execution for the UR10 (`--robot-control ros2_control`, `--robot-jobs plc_bridge`) |

**Native plants.**

- **Wet:** the OpenModelica SLM-2b dual-line plant `CPSWetHFix` (`models/materialflow/CPSWetHFix.mo`), exported as an FMU.
- **Dry:** Isaac Sim rigid-body physics.

**Units.** kg for liquid inventory; kg/s for flow; kW and °C for heat; "item" for a
discrete body or lid. Dry timings are 600 ticks/s (`sim/materialflow/dry_chain.py:14`).

## 1. Wet line (two production lines, shared supply)

Each wet row lists its procedure, purpose, inlets and outlets, finite source and receiver, controller, and physical boundary.

**Raw-water and ingredient-B supply (shared)**
- **Purpose:** Hold the two raw materials both lines draw: water and stock B.
- **Inlets and outlets:**
  - out: water [kg] to each line's mix1 (`waterFeed`);
  - out: stock B [kg] to mix2 (`stockFeed`).
- **Finite source and receiver:**
  - **Source:** shared water 150 kg (area 0.2) and stock 100 kg (area 0.15), `models/materialflow/CPSWetThermal.mo:28-101`.
  - **Refill:** none. The raw tank has only two ports (`CPSWetProduction.mo` SharedSupply, 193-232).
- **Controller:** Wet PLC opens the feed valves per recipe (`recipe_plc.py`).
- **Physical boundary:**
  - **Native:** tank levels, gravity and pump hydraulics, mixing.
  - **Declared:** a finite initial inventory. No external refill port is modelled (§4 item 8).

**Blend and mix (mix1, mix2 with recirculation)**
- **Purpose:** Prepare a recipe batch of water and B at the recipe B fraction. R1: 20 kg, 30 % B. R2: 18 kg, 60 % B (`recipe_plc.py`).
- **Inlets and outlets:**
  - in: water, stock B [kg];
  - out: blended batch [kg] to the reactor;
  - recirculation loop [m³/s].
- **Finite source and receiver:**
  - **Source:** the supply above.
  - **Receiver:** mix1/mix2, each 0.015 m² × 1 m. Recirculation pump 0.00008 m³/s, 0.6 m shut-off head (`CPSWetProduction.mo:236-310`).
- **Controller:** Wet PLC (charge, recirculate, transfer). The transfer closes if mix inventory falls < 0.05 kg in `TRANSFER_STALL_S` 60 s (`recipe_plc.py:19, 117-119`).
- **Physical boundary:**
  - **Native:** two-tank composition, pump curve, equaliser.
  - **H-fix (`CPSWetHFix.mo`):**
    - mix-low hysteresis;
    - isolating recirculation valve;
    - inlet-high hysteresis.

**Treatment / thermal (reactor)**
- **Purpose:** Heat and hold the batch. R1: 55 °C for 180 s. R2: 60 °C for 240 s. Release only at ≤ 36 °C (`recipe_plc.py`).
- **Inlets and outlets:**
  - in: batch [kg];
  - hot utility [kW];
  - out: treated batch [kg] to the buffer;
  - drain [kg] to waste.
- **Finite source and receiver:**
  - **Reactor:** 0.03 m² × 1 m.
  - **Hot utility:** 40 kg / 75 °C / 9 kW (`CPSWetThermal.mo:56-63`).
  - **Receiver:** the buffer.
- **Controller:** Wet PLC (heat, hold, release); release stops at `RELEASE_HEEL_KG` 1 kg (`recipe_plc.py:20, 157`).
- **Physical boundary:**
  - **Native:** energy balance, indirect heat exchange.
  - **Declared:** utility water is a separate closed medium. Its source temperature and power are finite and declared.

**Cooling**
- **Purpose:** Cool the treated batch to the release temperature before it leaves the reactor.
- **Inlets and outlets:** in: cold utility [kW]; out: heat removed from the reactor.
- **Finite source and receiver:** cold utility 30 kg / 20 °C / 3 kW (`CPSWetThermal.mo:56-63`).
- **Controller:** Wet PLC.
- **Physical boundary:**
  - **Native:** indirect heat exchange.
  - **Declared:** closed utility loop with finite capacity.

**Buffer**
- **Purpose:** Decouple batch release from continuous filling.
- **Inlets and outlets:**
  - in: treated product [kg];
  - out: product [kg] to the elevated filling receiver.
- **Finite source and receiver:**
  - **Buffer:** 0.03 m² × 0.8 m (`CPSWetProduction.mo:236-310`). Working inventory 10 kg; release pauses above it (`recipe_plc.py:21, 175`).
  - **Receiver:** 50 L, 0.05 m² × 1 m (`CPSWetThermal.mo:123-149`).
- **Controller:** Wet PLC. The discharge closes if the buffer falls < 0.02 kg in `DISCHARGE_STALL_S` 60 s (`recipe_plc.py:23, 108-112`).
- **Physical boundary:**
  - **Native:** gravity transfer.
  - **Declared:** the 10 kg working level is a configuration value.

**Filling heads (2 per line)**
- **Purpose:** Dose 1 kg of product into each container.
- **Inlets and outlets:**
  - in: product [kg] from the receiver;
  - out: product [kg] at the nozzle, 0.02 kg/s at 4 kPa, fill drop 0.6 m (`CPSWetThermal.mo:123-149`).
- **Finite source and receiver:**
  - **Source:** the 50 L receiver. Its low switch at 0.015 closes the heads.
  - **Receiver:** the dry-cell container. The head is released only when receiver headroom covers every open dose (`sim/materialflow/dose_grant.py:9`; §2 filler row).
- **Controller:**
  - Wet PLC: valve control, DoseGrant.
  - Python `fill_sequencer.py` (wet-only campaigns): target 1 kg, early close 0.99, settle 0.5 s, stall 5 s, purge 0.25 kg (`fill_sequencer.py:15-23`).
- **Physical boundary:**
  - **Native:** hydraulic head flow.
  - **Abstracted:** the nozzle is a `Boundary_pT` at atmosphere. The dry side receives the FMU packet as rigid mass (`native_filling.py`).

**CIP supply and return**
- **Purpose:** Clean the line between recipes: 3 rinses of 4 kg; the first is heated to 45 °C and circulated 60 s; each drains to waste; heel 0.6 kg (`recipe_plc.py:32-36, 179-185`).
- **Inlets and outlets:**
  - in: rinse water [kg] (from the shared water supply through mix1);
  - out: rinse [kg] through the reactor drain to waste.
- **Finite source and receiver:**
  - **Source:** the shared water supply, 150 kg in total for both lines.
  - **Receiver:** the per-line waste tank.
  - There is no separate CIP tank in the native plant. The design has CIP601, 6 kg (`configs/design/material_chain_v2.json`, `wet_production_realization_v1.json`); this is §4 item 8.
- **Controller:** Wet PLC phases `cip_fill` … `cip_drain` (`sim/materialflow/wet_plc.py`; `plc/wet_line/WetLineControl.st`).
- **Physical boundary:**
  - **Native:** rinse hydraulics and heating through the process vessels.
  - **Abstracted:** cleaning efficacy (no residue model).

**Waste**
- **Purpose:** Receive the reactor drain: CIP rinses and diverted product (`to_waste`).
- **Inlets and outlets:**
  - in: drain [kg];
  - out: none.
- **Finite source and receiver:**
  - **Receiver:** per-line 50 L, 0.05 m² × 1 m, initial 0.5 kg (`CPSWetThermal.mo:11-26`).
  - **Protection:** the drain closes if waste level > 0.85 or reactor level < 0.015.
  - **Discharge:** none (no discharge port).
- **Controller:** Wet PLC (`to_waste`), plus a hardware interlock in the model.
- **Physical boundary:**
  - **Native:** the tank fills.
  - **Declared:** no discharge. The design's shared WASTE602 (12 kg, 0.03 kg/s out) is not native (§4 item 8).

**Condensation / concentration (D3 stock recovery)**
- **Purpose:** Recover stock B from rinse or diverted product by concentration, the PI's D3 route (`docs/scenarios/MATERIAL_CHAIN_V2_EN.md:49-66`).
- **Inlets and outlets (design only):**
  - in: dilute product [kg], heat [kW];
  - out: concentrate [kg], condensate [kg].
- **Finite source and receiver (design only):** B302 4 kg and COND304 5 kg (`material_chain_v2.json`).
- **Controller:** none.
- **Physical boundary:** **Deferred as S0-5.** It is not part of the SLM-2b plant; it starts after S1 began (declared 24 November; PLAN S0 item 5, `docs/PLAN_NEXT_STEPS_20261109_EN.md:2516`). G1 stays open. S1/S2 claims exclude it.

## 2. Dry cell (two lanes A/B, one UR10 cell, GOOD/REJECT outbound)

Each dry row lists its station, purpose, inlets and outlets, finite source and receiver, controller, and physical boundary.

**Empty-container ingress (STAGE08…STAGE01, EXT)**
- **Purpose:** Present empty bodies to the line.
- **Inlets and outlets:** out: body [item] to IN.
- **Finite source and receiver:**
  - **Source:** pre-placed staging. `bodies_per_lane` 1..12, default 9, placed at reset. The zones are flagged `external_source=True` (`sim/materialflow/dry_chain.py:53-80`; `plc/dry_line/plan_constants.json:29, 133-165`).
  - **Open item:** no finite replenished source. This is **G2 "container ingress open"** (`ROADMAP.md:50`).
- **Controller:**
  - Python `dry_chain.py`, or the Dry PLC `Transport.st.in`.
  - Zone transfers use reservations (G0 reservation doc §2.1).
- **Physical boundary:**
  - **Native:** powered zones, contact transport.
  - **Not modelled:** how bodies arrive. A campaign is bounded by the initial stock.

**Filler outlet (FILL)**
- **Purpose:** Place 1 kg of product into a body held on the FILL zone.
- **Inlets and outlets:**
  - in: body [item];
  - in: product [kg] from the wet head (Gate C mapping: lane A ← line 1 head 1A, lane B ← line 2 head 2B, `dose_grant.py`);
  - out: filled body [item].
- **Finite source and receiver:**
  - **Source:** the wet receiver through DoseGrant. The grant requires receiver ≥ 0.74775 + 1.0 × (doses open + 1) + 0.25 kg (`dose_grant.py`). The initial accepted buffer is 10 kg per lane in standalone dry runs (`robot_packaging_commissioning_v3.json`).
  - **Receiver:** the body, plus a finite drip tray (`tray_capacity_kg` 1 kg default); overflow beyond it goes to the floor (`sim/materialflow/filling.py:73, 98-105`).
- **Controller:**
  - Python filling, or the Dry PLC `Stations.st.in` (settle 360 ticks, `plan_constants.json:21`).
  - Doses are requested from and granted by the Wet PLC with `--dose-coupling` (`native_robot_cycle.py:65`).
- **Physical boundary:**
  - **Native:** the body's position and clamp.
  - **Declared:** the liquid becomes rigid mass, CoM and inertia added to the body ("accepted prepared liquid is a finite commissioning boundary", `native_filling.py`).

**Lid source and capper (CAP)**
- **Purpose:** Place and press a lid on each filled body.
- **Inlets and outlets:**
  - in: filled body [item], lid [item];
  - out: capped body [item].
- **Finite source and receiver:**
  - **Source:** `lids_per_lane` 6 (`configs/design/capping_commissioning_v3.json`). It is finite and not replenished.
  - **Receiver:** the downstream WEIGH zone.
- **Controller:** Python, or the Dry PLC `Stations.st.in`. Center 180 ticks; platen hold 240 ticks; press qualification 5 N (`plan_constants.json:15-17`).
- **Physical boundary:**
  - **Native:** lid contact, the press force.
  - **Declared:** a loose-lid domain. Closure retention is tested at Q502, not at the capper.

**WEIGH (pre-robot check)**
- **Purpose:** Measure gross mass and confirm lid and identity before the robot picks.
- **Inlets and outlets:**
  - in: capped body [item];
  - out: body [item];
  - reported gross [kg] to the robot request.
- **Finite source and receiver:** a single-zone station. Hold 300 ticks; nominal 1.12601926 kg ± 0.02 (`plan_constants.json:22-24`).
- **Controller:**
  - Python `weighing.py` (`precheck_ok`, line 35).
  - Dry PLC `Stations.st.in:255` (`ClaimOk`).
- **Physical boundary:**
  - **Native:** support load from contact.
  - **Not routed:** `precheck_ok` / `ClaimOk` route nothing. A failed precheck does not divert the body. Only the gross reaches the robot (`dry_plc.py:234`) (§4 item 4).

**Pickup (ACC1, ACC2, PICK)**
- **Purpose:** Accumulate and present one body per lane for the robot.
- **Inlets and outlets:** in and out: body [item].
- **Finite source and receiver:**
  - **Source:** finite zones (`plan_constants.json:146-149`).
  - **Receiver:** the robot gripper. The grip reservation is PICK → ROBOT.
- **Controller:** Python or the Dry PLC (`Transport.st.in`); the robot cell decides the pick.
- **Physical boundary:** native zones and contact.

**UR10 with ledge gripper**
- **Purpose:** Carry a filled body from PICK to the Q502 nest and from Q502 to the outbound entry.
- **Inlets and outlets:** in and out: body [item], 1.10 kg filled.
- **Finite source and receiver:** the grip reservation, receipt deadline 12 s. The Q502 nest reservation (deadline 60 s, `robot_transfer_v2.json:74-75`).
- **Controller:**
  - Python `handling.py` / `unloading.py`, or the robot-cell PLC (`RobotCellControl.st.in`).
  - Motion runs through ROS 2 `ros2_control`.
- **Physical boundary:**
  - **Native:** arm dynamics, jaw contact, ledge grip.
  - **Declared:**
    - locked hold after a settled close: 2 N preload, 40 N limit (`grip_hold_lock_v2`);
    - rigid jaws and walls (S0-2N scope).

**Drop tray**
- **Purpose:** Receive a body released by a forced or unplanned drop during carry, so it is located, not lost.
- **Inlets and outlets:** in: body [item].
- **Finite source and receiver:**
  - **Receiver:** inner xy 0.47–0.83 × −0.22–0.15 m, floor 0.50 m, rim 0.72 m (`configs/design/drop_recovery_v2.json`).
  - Capacity is not declared beyond one recovery per run.
- **Controller:** Python only (`handling.py:104-137`; `native_robot_cycle.py:88`).
- **Physical boundary:**
  - **Native:** the fall and the tray contact.
  - **Detection:** grip load < 0.25 × mass for 0.1 s. Tray receipt is stable for 1.0 s (`drop_recovery_v2.json`).

**Q502 closure-retention check, with scrap tray**
- **Purpose:** Prove lid retention under a 2 N pull. PASS routes to GOOD. REJECT removes the lid to scrap and routes to REJECT. INDETERMINATE leads to FAULT_HELD (`sim/materialflow/q502.py`; `docs/scenarios/Q502_PHYSICAL_PROOF_PROGRESS_EN.md:18-31`).
- **Inlets and outlets:**
  - in: capped body [item];
  - out: body [item] to GOOD or REJECT;
  - out: rejected lid [item] to the scrap tray.
- **Finite source and receiver:**
  - **Nest:** 1 body.
  - **Scrap tray:** `scrap_capacity_lids` 3. A new proof starts only if `scrap_count < 3` (`q502_retention_v9.json:96`; `plan_constants.json:94`).
- **Controller:** Python `q502.py`, or the robot-cell PLC (the ProofControl port).
- **Physical boundary:**
  - **Native:** clamp contact, proof force and displacement: force 2.0 N, hold 1.0 s, max 0.5 mm (`q502_retention_v9.json:7-11`).
  - **Declared:** the scrap tray holds lids, not bodies.

**Outbound entry, dock zones and boundary sink (S0-1)**
- **Purpose:** Receive the released body from the robot and ship it past the 2.55 m export plane on GOOD or REJECT. Bodies leave the cell at a boundary sink after 60 s rest on the last zone.
- **Inlets and outlets:**
  - in: body [item] from the robot;
  - out: body [item] at the boundary.
- **Finite source and receiver:**
  - **Per route:** entry plus 4 powered zones (0.6, 0.6, 0.9 m), speed 0.04 m/s (`configs/design/outbound_receiving_v4.json`).
  - **Sink:** collection only when parked, fully inside, stopped and alone (`sim/materialflow/receiving.py:112-131`).
  - **Back-pressure:** `dock_full` refuses new robot reservations.
- **Controller:**
  - **Python:** `receiving.py` (all of it).
  - **Dry PLC:** `Outbound.st.in` has reservations, receipt and reconciliation, but no `dock_full` and no collection (grep of `plc/` finds no `dock_full`/`boundary_collection`; `native_robot_cycle.py:97`).
- **Physical boundary:**
  - **Native:** zone contact and support on every transit (S0-1N v5, `S0_1_BOUNDARY_SINK_20261201_EN.md:572-607`).
  - **Abstracted:** removal at the sink is a declared boundary. A body is recorded as shipped only when it is absent from every image.

## 3. Coverage against the G0 criteria

| Criterion | Wet | Dry |
|---|---|---|
| Production purpose | all rows | all rows |
| Typed inlet/outlet | all rows | all rows |
| Finite source | yes. No refill of the raw supply is modelled. | yes, except container ingress, which is open in G2 |
| Finite receiver | yes. Waste has no discharge. | yes. The outbound diverted label `SCRAP` has no finite body receiver (§4 item 3). |
| Realistic control boundary | Wet PLC (FMI) | Python, or the Dry PLC with the gaps in the parity table of the freeze record §5 |
| Deferred | condensation/concentration (S0-5) | — |

## 4. Disagreements found while compiling this table

Code is authoritative; nothing was changed. Numbers match the list in the G0 reservation
document §7.

3. The outbound diverted reconciliation uses `divert_to='SCRAP'` by default (`receiving.py:86-105`), but there is no finite body scrap receiver; the Q502 scrap tray holds 3 lids.
4. WEIGH `precheck_ok` (`weighing.py:35`) and PLC `ClaimOk` (`Stations.st.in:255`) route nothing. Several documents describe WEIGH as a reject check:
   - the freeze record §4 row 3;
   - S0-3;
   - `material_chain_v2` PRE_ROBOT_REJECT (2-slot tray).

   No pre-robot reject path exists.
8. The design nodes are not in the native SLM-2b plant:
   - CIP601 day tank;
   - shared WASTE602 with WASTE_OUT;
   - raw-material refill ports;
   - B302/COND304.

   The design nodes are in `material_chain_v2.json` and `wet_production_realization_v1.json`. Native: CIP uses the shared water through the process vessels; waste is per line with no discharge.
9. Empty-body ingress is pre-placed staging, not a finite replenished source (G2 open).
