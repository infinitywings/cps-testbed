# Goal 2 M1, workstream W2: boundary supply actors (D4)

Implemented 3 December 2026 under decision D4 of the
[S1 prerequisites declaration](S1_PREREQUISITES_DECLARATION_20261203_EN.md). No native
run is part of W2 (declaration, "Workstreams and order"); nothing here has been run in
Isaac Sim. The native behaviour is exercised first by the M1e smoke.

## What D4 asks for

- **Container ingress.** An external supplier places one new empty body, with a new
  identity, at a lane's infeed staging position when that position is free. It draws
  from a counted external stock at a declared minimum interval.
- **Lid magazine refill.** When a lane's magazine holds no more than a declared low
  count and the capper is idle, an external refill tops it up to 6 new lids with new
  identities.
- Both actors sit outside every controller, like the scrap-tray exchange. Each act is
  logged with time, count and identity, and no actor moves an item inside the testbed.

## Design

### Pools beyond the boundary

The suppliers hand in parts from their own pools. The pools exist from reset as real
rigid bodies and are parked beyond the boundary. This is the boundary sink's parked
bodies in reverse.

**Bodies.**
- Each pool body is built by the same loop as the pre-placed bodies, so its prims, mass,
  centre of mass, inertia, walls, material and liquid visual are identical.
- Each rests on a static rack in line with its lane, at x = 10.5 + 0.5k m (cell frame).
  That is past the floor end (x ≤ 9) and past every staging zone.
- The rack top is at deck height, so a parked body sits at `aabb_min_z = 0.12`, as a
  staged one does.

**Lids.**
- `CapperScene` is built with `lids = 6 + pool`, so the refill lids (`LA006`, …) are the
  capper's own lid prims. They have the same structure, mass and contact reports, and
  belong to the same `RigidPrim` view as the magazine lids.
- Before any physics, the driver re-authors their initial translate onto a rack. The
  rack runs along the source-rail axis at s = 1.65 + 2.5 + 0.2k m, beyond the floor in y
  for both lanes, at `source_top_z`.

**After start.** Once the clock checks pass and before the plant origin is taken, every
pool part gets zero velocity, simulation off (`set_enabled_rigid_bodies(False)`) and is
made invisible (`boundary_supply.deactivate`). This is the boundary-sink mechanism.

**Custody.**
- Pool bodies are admitted at reset with owner `EXTERNAL_SUPPLY`, which is added to the
  custody ledger's external sources.
- Every custody observer leaves them alone. They are outside every zone footprint and
  never gripped.

### Container ingress (macro scan, after the inbound controller step)

1. **Confirm earlier hand-overs.** Each pending supplied body must rest fully inside the
   infeed zone, on its deck, with support above 0.25 of its weight. That is the ordinary
   arrival witness, `observe_arrival`. If it is not confirmed within `confirm_timeout_s`,
   the run stops with `boundary_supply_unconfirmed:<id>`.
2. **Free judgement.** It is native only.
   - The infeed zone is `dry_chain.topology`'s most upstream staging zone,
     `STAGE<bpl-1>_<lane>`, for example `STAGE08_A`.
   - Its footprint, widened by `free_clearance_m`, must intersect no AABB of any body
     inside the testbed.
   - The infeed belt's actual drive speed must be 0. This is the drive model's state
     (the actuator), not a controller variable.
3. **Supplier decision.** `BodySupplier.step` enforces the counted stock (identity
   order), the minimum interval, and logs `body_supplied` / `body_stock_exhausted`.
4. **Hand-over.** The hand-over is an ordinary physical transfer with id
   `supply_<id>`, sender `EXTERNAL_SUPPLY` and receiver the infeed zone.
   - `PhysicalCustody.observe_boundary_entry` is new and additive. It checks that the
     body is owned by the supplier, that the zone is a declared infeed zone, and that a
     registered-observer witness carries `crossed_source_boundary`, `infeed_zone`,
     `position_free` and `supplier_stock`. It then records the departure.
   - The witness also carries the parked pose and AABB, the placement pose, the belt
     speed, the clearance, any blocking ids, the stock remaining and the count.
   - Only then is the body enabled, posed at the declared staging pose (the zone's
     `stop_x`, lane y, `package_root_z`, identity orientation), given zero velocity and
     made visible (`boundary_supply.activate`), between physics steps.

The inbound controller then discovers the new tag in an external-source zone
(`external_tag_discovered`), exactly as it does for a pre-placed body. No controller
code changed. The positioner's hold time keeps the release well after the arrival
confirmation, which follows one scan later.

### Lid magazine refill (same macro scan)

- **Magazine.** The lane's non-pool lids that the capper's native read still reports as
  `EXTERNAL_LID_SOURCE`, meaning they have not departed onto the pusher.
- **Idle.** `capper_idle_native` reads the capper's instrument image, computed from its
  native raw state: pusher home and up, head up, fingers in, source stop up, and no lid
  in `TRANSIT`.
- **Refill.** If the count is no more than `low_count` and the capper is idle,
  `LidRefill.step` tops up to the capper plan's `lids_per_lane` (6). It is bounded by the
  free declared slots and the pool, and respects its own minimum interval.
  - Slots are the initial lid placement, s = 0.55 + 0.2i. A slot is free when no magazine
    lid lies within a lid length (0.127 m) plus `slot_clearance_m` of it.
  - The refill does not require the source belt to be stopped. In `CapControl` the
    source belt runs whenever the source is not ready, so it may run with an empty
    magazine; the pre-placed lids also start on a running belt.
- **Placement.** Each lid is enabled and placed at its slot at rest.
- **Ledger.** A `lid_boundary_supply` event (frame, tick, lid, sender `EXTERNAL_SUPPLY`,
  slot, s, placement and parked poses, magazine count before, idle) is appended to the
  capper's lid ledger. That ledger is `lid_events.json`, and the event also appears in
  the capper witness stream.

### What did not change

- `dry_chain.py` is untouched. External-source zones already accept a newly seen tag.
- `native_capping.py` is untouched. The capper reference admission
  (`native_robot_cycle.py`) pins its SHA-256 to `capping_commissioning_v3`'s validation
  runs. Editing it would refuse every future cycle run, supplied or not, until the capper
  is requalified. The pool lids therefore use the existing `lids` parameter, and the
  driver re-authors their initial pose.
- No controller, PLC program, `dry_io.py` or `plc/` file changed.

## Profile `configs/design/boundary_supply_v1.json`

| Key | Value | Meaning |
|---|---|---|
| `container_ingress.external_stock_per_lane` | A 15, B 15 | counted stock: A009–A023, B009–B023 |
| `container_ingress.minimum_interval_s` | 30 | per lane |
| `container_ingress.free_clearance_m` | 0.02 | footprint widening |
| `container_ingress.confirm_timeout_s` | 2 | arrival confirmation bound |
| `container_ingress.require_belt_stopped` | true | infeed actual drive speed must be 0 |
| `container_ingress.pool_rack` | first x 10.5 m, spacing 0.5 m | cell frame, in line with the lane |
| `lid_refill.pool_per_lane` | A 18, B 18 | LA006–LA023, LB006–LB023 (three refills) |
| `lid_refill.low_count` | 1 | refill when ≤ 1 lid remains |
| `lid_refill.minimum_interval_s` | 60 | per lane |
| `lid_refill.slot_clearance_m` | 0.02 | slot overlap clearance |
| `lid_refill.pool_rack` | 2.5 m beyond `source_outer_s_m`, pitch 0.2 m | along the rail axis |
| `pool_simulation_disabled` | true | pools are not simulated while parked |

The positions come from existing keys, cited in the profile's `sources_of_positions`:

- **Infeed zone.** `dry_chain.topology`.
- **Lane and body geometry.** `material_chain_v2.json` `lanes[].y_m`,
  `frame.package_root_z_m`, `lanes[].segments[0].deck_z_m` and `package.body_size_m`.
- **Lid slots and lid rack.** `capping_commissioning_v3.json` `source_first_s_m`,
  `source_pitch_m`, `source_outer_s_m` and `source_top_z_m`.
- **Lid length.** `reference_package_v3.json` `lid_size_m`.
- **Boundary.** `robot_packaging_commissioning_v3.json` `factory_floor_center_m` and
  `factory_floor_size_m`.

The stock sizes and intervals are declared engineering values for the smoke; W3 (the
campaign runner) owns the S1 values.

### Driver use

`--boundary-supply configs/design/boundary_supply_v1.json` on
`sim/materialflow/native_robot_cycle.py`.

- **Admission.**
  - The flag is refused with a hardware preflight.
  - Container ingress (stock > 0) is refused under `--cell-control plc_dry/plc_plant`
    (see the PLC findings below). Lid refill alone is admitted there.
- **Manifest.** `manifest['boundary_supply']` records the profile path and contents, the
  supplier, the entry zones, the body and lid pool ids, the lid capacity and the
  transfer-id prefix. The profile and `boundary_supply.py` join the hashed and copied
  sources.
- **Outputs.**
  - `result.json` gains `boundary_supply_*`: the entries, pending hand-overs, supplier
    and refill summaries, and parked lids.
  - `boundary_supply_events.json` holds every supplier and refill decision, including
    exhaustion.
  - `physical_transfers.json` holds the `supply_<id>` transfers.
  - `physical_events.json` holds the `boundary_entry` events.
  - `lid_events.json` holds `lid_boundary_supply`.
- **Without the flag.** No pool, rack, custody source, supplier or step exists. The
  stage, manifest and every output are as before.

## Ledger and reader changes

Each reader change applies only when `manifest['boundary_supply']` exists, so stored
runs re-read identically.

**`sim/materialflow/transfers.py`.** `PhysicalCustody.observe_boundary_entry` is
additive and delegates to `observe_departure`.

**`setup/audit_native_filling.py`.**
- **Persistent bodies.** These are the initial bodies plus `supplied_body_ids(m)` (the
  pools, in the driver's order).
- **Custody replay.** It admits the pools to `EXTERNAL_SUPPLY` and replays each
  `supply_<id>` departure through `observe_boundary_entry`.
- **Hand-over geometry.**
  - The parked pose must lie beyond the infeed inlet.
  - The placement pose must lie inside the infeed zone on its deck.
  - The id, receiver and transfer id must match the manifest.
  - The arrival gets the same geometry and support check as a dry arrival.
- **Step exemption.** The macro step across the hand-over (between the departure row and
  the next) is not judged.
- **New check `boundary_supply_rejudged`.**
  - At each departure row, the infeed footprint is free of every body inside the
    testbed, and the infeed drive speed is 0 when required.
  - Hand-overs follow the pool's identity order, respect the minimum interval and fall
    on macro ticks.

**`setup/audit_native_packaging.py`.**
- The lid census is `lids_per_lane` + pool.
- The sampled lid step across a hand-over frame is not judged.
- **New check `lid_boundary_supply_onto_magazine`.** The lid sits on the declared slot in
  the witness row after the event, it is a pool lid, the sender is `EXTERNAL_SUPPLY`, the
  magazine count before was ≤ `low_count`, and the capper was idle. The logged set must
  equal the refill summaries.

**`setup/audit_robot_cycle.py`.** The body census includes the supplied ids. The jaw
contact matrix is indexed in the same order as the driver's body view.

## Re-read regression

Both recorded acceptance runs were re-read with the revised readers:

```
pixi run python setup/audit_robot_cycle.py <folder> --output <json>
```

This used PYTHONPATH = this worktree and the robot-platform pixi environment. Each
output was compared field by field, recursively, with two references:

- **The baseline.** The same command run from an exported copy of base commit `9ee5f4f`.
- **The stored readbacks.**

| Run | Revised readback | vs base `9ee5f4f` | vs stored readback |
|---|---|---|---|
| `outputs/s01n_20261201/acceptance_v5` | passed | identical apart from 3 hashes | identical apart from 3 hashes (`outputs/s01n_20261201/acceptance_v5_cycle_readback.json` and `docs/evidence/s02n-20261203/acceptance/s01n_v5_cycle_regression_v2.json`) |
| `outputs/s02n_20261203/acceptance_v1` | passed | identical apart from 3 hashes | identical apart from 3 hashes (`docs/evidence/s02n-20261203/acceptance/acceptance_v1_cycle_readback_v2.json`) |

The only differing fields are `auditor_sha256` for `audit_native_filling.py`,
`audit_native_packaging.py` and `audit_robot_cycle.py`, the three revised readers.

- **Check set.** No check was added or removed. `boundary_supply_rejudged` and
  `lid_boundary_supply_onto_magazine` appear only when the manifest carries a profile,
  and neither stored run does.
- **Content.** Every verdict, count, margin and witness is byte-equal in JSON value.

The recorded runs were made without the flag, so this regression shows the revision is
inert on them. It does not exercise the supplied-item paths; those are covered only by
the unit tests until the M1e smoke.

## PLC findings: fixed counts and identities on the dry line

Nothing in `plc/` or `dry_io.py` was edited (W1 owns them). These are the places that
assume 9 bodies per lane or 18 bodies in all.

**Identity image.**
- **`sim/materialflow/dry_plc.py` (the twin and register image).** It sets `BODIES = 9`.
  `idx()` raises `ImageRefused` for index ≥ 9 and maps `lane*9+n+1`. `item_of()` inverts
  that. `unmask()` reads 32-bit sets.
- **`plc/dry_line/DryLineProgram.st.in`.** `CodeOf` and `IdxOf` use `$bodies_per_lane$`
  as the modulus.
  - For a supplied `A009`, the code from `cell_plc.item_code` is 1010, and
    `IdxOf(1010) = 10`, which is `B000`'s dense index.
  - The program would silently alias a supplied body with B000. The entry tag path
    (`ETagArr[Lane] := IdxOf(VCEntryTag[Lane])`) is the first place it bites.

**Arrays and counters.**
- **`plc/dry_line/Transport.st.in`.** Items are dense indices 1..18. Zone identity sets
  are DWORD bitmasks (at most 32 items). `LocZone`, `ATid`, `AItem` and the like are
  `ARRAY[1..32]`.
- **`dry_io.py`.** The location and outbound images (`SLoc`, `OLoc`, `ORState`) are 18
  words. The availability and presence words are sized for 32 inbound zones at 9 bodies
  per lane.
- **`plc/dry_line/Stations.st.in`.**
  - The capper's `ClaimBody[1..16]` fills under `NClaims < 16`, with a silent stop and no
    overflow flag.
  - The filler's `DoneItem[1..16]` is also silent.
  - The weigher's `ClaimItem[1..16]` sets `Overflow`, and its `Gross[1..64]` is indexed
    by item.
- **`Outbound.st.in`.** It has 32 pending entries, with `Overflow`.
- **Robot cell.** It has `Completed[1..4]`, `NCompleted >= $order_count$` (giving
  `ORDERS_COMPLETE`) and `QCompleted1..4`. `order_count` is baked in by
  `setup/gen_dry_plc.py` and `setup/gen_plant_gc_plc.py` (4).
- **Generators.** `setup/gen_dry_plc.py` refuses `bodies_per_lane != 9`.
- **`cell_plc.item_code`.** It refuses index 999.

**Lids.** Lid identities reach the PLC only as item codes in words (`KSrcLid`/`KLid`
through `lid_code`). New lid ids up to `L?998` are representable, so lid refill is
PLC-compatible.

**What an unbounded supplied body stream needs.** This is a W1 or later redesign, not
done here.
1. A slot-recycling identity image. The dense index must be decoupled from the identity
   number:
   - a per-lane slot table that maps a live item code to a recycled slot;
   - at least as many slots as the maximum bodies alive at once (staging, stations,
     robot, docks);
   - a slot freed at the boundary exit;
   - `CodeOf`/`IdxOf` replaced by a table lookup with an explicit "unknown code" fault
     instead of modular arithmetic;
   - `dry_plc.idx`/`item_of` mirrored in the twin.
2. Bitmask and array widths sized to the slot count, not to 2 × 9.
3. Ring buffers or retirement for station claims (`ClaimBody`, `DoneItem`, `ClaimItem`,
   `Gross`) and outbound pending entries, keyed by slot and cleared at exit, with an
   overflow flag everywhere.
4. A cell order counter that is not capped at a baked `order_count` (or a declared S1
   order count large enough), and `gen_dry_plc.py` accepting the redesigned image.

Until then the driver refuses container ingress under the dry-line PLC. That is the
only part outside `plc/` that W2 could implement.

## Tests

`tests/test_materialflow_boundary_supply.py` (unittest, no Isaac) covers:

- **Profile.** Validation, and the infeed zone being the most upstream external staging
  zone of the actual topology.
- **Identities.** Pool identities continue each lane's sequence, are disjoint from the
  pre-placed ones, and are refused beyond 998.
- **Racks.** Both racks lie beyond the floor and the staging zones.
- **Free judgement.** An empty zone is free and parked pool bodies never block. Bodies
  on, leaving within clearance, or downstream behave as expected, and the other lane
  never blocks.
- **`BodySupplier`.** It places only when the zone is free and the belt stopped (unless
  declared otherwise). It respects the minimum interval and the clock. Exhaustion is
  logged once, identities come in order and an empty stock never places.
- **`LidRefill`.** Slots match the initial placement and the free-slot geometry holds.
  There is no refill above the low count or with the capper busy. A refill tops up to 6,
  bounded by free slots and pool. The interval holds, exhaustion is logged once, and an
  invalid low count is refused.
- **`capper_idle_native`.** It reads only the native image fields and lids in transit.
- **Custody.** The hand-over is a `supply_<id>` transfer from `EXTERNAL_SUPPLY` that
  completes with an ordinary arrival. It is refused for a missing check, a non-infeed
  zone, a body already inside, or a ledger without the supplier source.
- **Stub views.** `deactivate` zeroes velocity, disables and hides, and does nothing for
  an empty pool. `activate` enables first, then sets the pose and zero velocity, then
  shows the part.
- **No profile.** The readers' `supplied_body_ids` is empty without a profile, and every
  driver supply path is gated on the parsed profile, which has no default.

All 206 `tests/test_materialflow_*` tests pass in the workspace `.venv`.

## What is not claimed

- **No native run.**
  - The hand-over, the parked pools and the refill have not run in Isaac Sim.
  - Re-enabling a body disabled through `set_enabled_rigid_bodies(False)` is unverified
    natively. The boundary sink only ever disabled, never re-enabled.
  - Whether a teleported body or lid settles within one macro scan is unverified.
  - The M1e smoke must show both, along with the arrival confirmation.
- **No PLC path for container ingress.** It is refused under `plc_dry/plc_plant` until
  the identity image is redesigned (above). Under `--cell-control python` and
  `plc_iec`, supplied bodies run through the Python dry-line controllers.
- **No downstream sizing.**
  - The cell's `order_count` still ends the episode.
  - Supplied bodies beyond it accumulate in staging and stations.
  - Long-episode behaviour, horizons and performance belong to W3. Pool bodies add
    O(N) snapshot cost and O(N²) to the overlap sweep and the readers.
- **No wet supply refill.** S1 declares none.
- **A lid that departs the magazine and never reaches the nest stays `TRANSIT`.** The
  capper then never reads idle and the refill never fires. That is a stall the run's
  other checks expose; it is not masked.
- Nothing here qualifies the whole testbed.
