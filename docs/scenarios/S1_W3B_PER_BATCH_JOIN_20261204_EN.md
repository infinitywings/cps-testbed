# Goal 2 M1 W3b: per-batch join and release hold (4 December 2026)

Workstream W3b of the [S1 prerequisites declaration](S1_PREREQUISITES_DECLARATION_20261203_EN.md),
Amendment 2: the decision is **hold at release, not at charge**. It closes the per-batch coupling
gap that W3a found ([W3a report](S1_W3A_RUNNER_CAMPAIGN_20261204_EN.md), "Per-batch join and
downstream hold"): the coupled worker joined the dry cell only after a line's whole programme,
and the plant PLC ran with its batch hold forced off, so R1 and R2 would have mixed in the
receiver.

The design section below was committed before any implementation. Results follow it.

## Design

### Where the hold sits in the wet sequence

The wet sequence of a recipe step is (plan P, `plc/wet_line/WetLineControl.st` and its twin
`sim/materialflow/recipe_plc.py`):

`wait -> water -> stock -> mix -> transfer -> heat -> hold -> cool -> release -> next step`

and, independently of the phase, the buffer discharge (`StepDischarge`) opens buffer -> receiver
whenever the buffer holds at least 2 kg.

**Release hold.** The transition `cool -> release` (phase 7 -> 8) additionally requires that the
line's release hold is not set. While it is set, the cooled batch stays in the reactor in phase
`cool`. Nothing else changes:

- The cool phase's control continues: the cold jacket stays open, so the held batch moves from
  the release temperature (36 C) towards the cold skid (19-21 C). It is never reheated. The hold
  is in the reactor, which carries the batch through heat, hold and cool anyway; the buffer
  (20.4 kg high alarm against a 16-18 kg batch, the concern W3a raised) is not used for holding.
- Charging, CIP and the next recipe's production are not held. Under `R1,CIP,R2` the CIP and
  the R2 batch run while R1 is being filled; only R2's discharge waits.
- Because `reactor -> buffer` opens only in `release`, holding the transition holds the
  discharge into the receiver.
- The plant's head interlock (`LineOpen := Released > 0 AND Phase <> 8 AND NOT DOpen`, gate C)
  is unchanged: while the next batch is released and discharged, no package is filled, so every
  package sees a settled, fully mixed receiver.

**Hold condition, per line i** (evaluated at the top of each wet scan, before the line's recipe
scan, from this tick's receiver reading and the previous scan's discharge and head states):

```
RDrained_i := NOT DOpen_i AND head_i not dosing AND receiver_i < 0.74775 + 1.0 + 0.25
RHold_i    := Released_i > 0 AND NOT RDrained_i
```

- `head_i not dosing` means the line's mapped gate-C grant block (`W_GA1` for line 1, `W_GB2`
  for line 2) is not in state 2 (dose, head open) or 4 (tail, settling). States 1 (idle) and
  3 (requested, not granted) do not hold the release.
- The first batch of a line is never held (`Released = 0`).

**Declared heel.** The receiver is drained when it holds less than
`0.74775 + 1.0 + 0.25 = 1.99775 kg`: the receiver low switch (0.74775 kg, at which the local
protection closes the heads) plus one 1 kg package plus the 0.25 kg start margin. This is plan
P's own per-batch `Drained` threshold and the single-head grant threshold of the gate-C
`DoseGrant`: below it no further package can be granted, so the batch is finished as far as
packages go. Whatever is left (receiver about 1.0-2.0 kg, plus the buffer heel after its
discharge closed) is the changeover heel.

### Recipe changeover in the receiver: heel-compensated blend

**Mechanism declared: the next batch is planned to blend with the declared heel.** The receiver
is not drained or purged to waste. Reasons:

- The H-fix plant has no receiver drain to waste: waste is reachable only from the reactor
  bottom (`to_waste`). Adding one changes the plant model and voids the qualified
  `dual_build_v1`/`v2` identity.
- The filling start-up purge (RQ2 v2) dispenses 0.25 kg through a head into a purge cup. In the
  coupled cell the heads dispense only into dry-cell packages; there is no purge cup, and the
  coupled worker runs with `purge: false`. A purge also would not help: the receiver is one
  well-mixed volume, so the heel mixes with the whole next batch at once; only the hose holdup
  (about 0.035 kg) is unmixed old product.
- The filling plants already plan each batch against its downstream heel (declared after F1 v1:
  `s_b = s + (s - s_heel) * D / B`, D the buffer + receiver mass, B the delivered batch). Under
  the hold at charge, D was measured at charge time, when the receiver had just drained.

Under the hold at release the next batch is charged while the previous one is still being filled,
so the measured D at charge is not the heel at release. Declared change, active only with the
release hold: **for every batch after a line's first (`Released > 0`), the charge plan uses the
declared planning heel D = 1.75 kg** instead of the measured buffer + receiver. The first batch
keeps the measured D (the start-up water heels). 1.75 kg is the downstream heel measured at the
second charge of RQ-HFIX DC1 v1, which ran these programmes with the drained rule: 1.731 kg
(line 1, R2) and 1.760 kg (line 2, R1).

**How the contamination appears in package stock share (reported, never hidden).**
- With an actual heel `D_a` at release, the receiver share after release is
  `(s_b * B + s_heel * D_a) / (B + D_a)`. Its deviation from the recipe share `s` is
  `(s - s_heel) * (D_h - D_a) / (B + D_a)` with `D_h = 1.75`. For R1 <-> R2 (`|s - s_heel| = 0.3`,
  B about 15.8-17.8 kg) and `D_a` between 1.0 and 2.5 kg this is about +-0.013.
- The first package from each head after a changeover also takes the hose holdup of the old
  product: about 0.035 kg at a share difference of 0.3, about 0.01 of that package's share.
- Both are inside the filling reader's package share tolerance (0.03), but they are not zero.
  The PLC exports the measured heel at each release (`RQHeel`, below); the run reports carry, per
  batch, the heel mass and its assumed share, the planned batch share, and each package's true
  stock share and its deviation from the recipe share.

### Per-batch join: `first_batch`

`native_line.join_rule: "first_batch"` (added to `s1_campaign.SUPPORTED_JOIN_RULES`):

- The worker joins the dry cell once **every line has released at least one batch, its buffer
  discharge has closed and its receiver holds at least `join_receiver_kg`** (6 kg in S1). The
  previous rule (default, unchanged) waited for every line's whole programme (`phase == done`).
- There is one join. Every later batch is coupled through the release hold, in the plant PLC
  and in its twin.
- The bridge passes `join_rule` and `release_hold` to the worker only when the plan declares
  them, so earlier plans' worker payloads, and their journals, are unchanged.
- The worker refuses `first_batch` without the release hold, and the release hold without
  `first_batch`. It requires one mapped head per line (gate C). On the PLC path it requires the
  dose coupling (the hold reads the PLC's grant states); the only other path admitted is an
  explicit Python-grant mode (`python_grant`, below) for wet-only evidence. The S1 driver never
  sets it.

### Plan key (opt-in)

`native_line.release_hold`, exactly:

```
{"declaration": "docs/scenarios/S1_W3B_PER_BATCH_JOIN_20261204_EN.md#design",
 "hold_point": "cool_to_release",
 "drained_receiver_kg": 1.99775,
 "planning_heel_kg": 1.75,
 "changeover": "heel_compensated_blend"}
```

Any other value is refused (as with the S1 caps, the values are declared constants, not tuning
knobs). `s1_campaign.check_batch_coupling` admits a multi-batch programme only when
`join_rule` is `first_batch` and this key is valid, with gate C's `lane_heads`
(`A -> line 1 head A`, `B -> line 2 head B`). It still refuses every other multi-batch plan.

**S1 plan: new file `robot_packaging_native_line_hfix_s1_v2.json`.** v1 stays as W3a's record:
W3a's admission probes and tests are pinned to v1's identity (its lineage test fixes v1's
changed `native_line` keys), and v1 remains refused, as before, because it declares
`first_batch` without a release hold. v2 differs from v1 only in `id`, `lineage`,
`native_line.basis`, `native_line.release_hold` and `s1_campaign.refusals_pending`.

### Plant PLC: templates and generator

`plc/wet_line/WetLineControl.st` (plan P, frozen; the standalone wet PLC and its identities) is
not edited. As with C1's external-dosing patches, the plant generators patch the lifted wet text:

1. **`LineRecipe` (every plant program, `setup/gen_plant_plc.py` `wet_parts`).** `Scan` gains
   inputs `ReleaseHold` and `ReleaseHoldMode`; the cool -> release transition waits while
   `ReleaseHold`; with `ReleaseHoldMode` and `Released > 0` the charge plan uses the planning
   heel; new outputs `RHeldNow` (at the release point and held this scan), `RHeldEpisodes`
   (releases held for at least one scan) and `RHeelKg` (buffer + receiver at the last
   cool -> release transition).
2. **Program body (every plant program).** `W_RHold1 := FALSE; W_RHold2 := FALSE;` and the
   mode literal `FALSE` in both `Scan` calls; the appended output words are written inside
   `IF FALSE THEN ... END_IF`. Programs generated from the recorded R4 and gate-C manifests
   (none declares the key) therefore compile the new code and never run it: their behaviour, and
   their earlier register words, are unchanged, and the appended words stay zero.
3. **Gate C, opt-in (`setup/gen_plant_gc_plc.py`).** When the manifest's plan declares a valid
   `native_line.release_hold` (and `first_batch`, gate-C lane heads), the generator writes the
   mode literal `TRUE`, writes the appended words, and replaces `W_RHold1/2 := FALSE` with the
   hold condition above (`W_GA1` for line 1, `W_GB2` for line 2). Without the key it generates
   the constant `FALSE`.

The generator refuses to write if any anchor is missing or repeated. Generated files are never
hand-edited.

### Appended registers (wet channel; plant offsets +400 / +200)

| Wet word | Plant word | Name | Meaning |
|---|---|---|---|
| QW111 | QW511 | `RQOn` | 1 when the program was generated with the release hold |
| QW112-113 | QW512-513 | `RQHold1/2` | release hold condition of line 1/2 this scan |
| QW114-115 | QW514-515 | `RQHeld1/2` | line held at its release point this scan (cooled batch waiting) |
| QW116-117 | QW516-517 | `RQEp1/2` | releases that were held for at least one scan |
| QL19-20 | QL219-220 | `RQHeel1/2` | buffer + receiver at the last cool -> release, 2^-40 kg |

- Wet plugin sizes in `setup/build_plant_plc.py`: N_QW 112 -> 118, N_QL 19 -> 21. Every earlier
  word keeps its offset.
- `sim/materialflow/wet_plc.WetPLCClient` reads the appended words only when constructed with
  `release_hold=True`, so the standalone wet PLC (N_QW 112) and every earlier client are
  unaffected.
- The W3a planned-stop design placed its wet words "after QW111"; they move after QW117.

### Twin

- `sim/materialflow/release_hold.py` (new): the declared constants, the plan-key check, the hold
  condition (`update`, the same statement order and doubles as the PLC, reading the `DoseTwin`
  states of the previous scan), the twin image of the appended words, and the changeover
  arithmetic used by the reports.
- `RecipePLC(lines, release_hold=None)`: with the key, the cool -> release gate and the planning
  heel; per line `held_now`, `held_episodes`, `release_heel_kg`; log events `release_held` and
  `release_hold_released`. Without the key every statement and log entry is as before.
- Worker, PLC path (`wet_scan`): the hold flags are computed on the quantized row before the twin
  scan; the PLC's appended words must equal the twin's every tick (heel within one 2^-40 step);
  `RQOn` must be 1 when the plan declares the hold. Any difference ends the run, as every other
  wet divergence does.
- Worker, Python-grant mode (`python_grant: true`, no wet PLC): the worker's `DoseTwin` grants
  the heads from the requests passed to `step`, exactly as the plant program's grant blocks do,
  so the hold reads the same head states. This mode exists for wet-only evidence; the bridge
  never sets it.

### Acceptance (launcher `docs/evidence/s1-w3b-20261204/launch_w3b_v1.ps1`)

Every step logs its exit code and the launcher continues on failure.

1. **Unit tests**: `tests/test_s1_w3b_join.py` (new), `test_s1_w3a_runner`, `test_s1_w1_parity`,
   `test_s06p_registers`, `test_s01n_v4`, and every `tests/test_materialflow_*`.
2. **Parity build**: a declared variant manifest (the recorded gate-C manifest with S1 v2's
   `native_line` wet keys: programmes, join rule, release hold), generated, compiled and built
   as the gate-C plant program.
3. **PLC/twin parity of the release hold** (`setup/check_s1_w3b_release_hold.py`, open loop, wet
   channel only): the recorded DC1 v1 rows (the S1 programmes and starts) drive the PLC and the
   twin tick by tick; every non-head command, line status, planned number and appended word must
   be equal. Variants:
   - `hold`: each line's receiver reading is replaced by a synthetic trace that stays above the
     heel through its second batch's cool end, then drains below it. Required: 0 differences;
     each line held at its release point for a positive number of ticks with `reactor -> buffer`
     closed throughout; its cool -> release only on a tick whose hold condition is false; one
     held episode per line; the second charges planned with D = 1.75 kg and the first with the
     measured heel.
   - `recorded`: the rows unchanged. Required: 0 differences.
4. **Regeneration**: every committed program regenerated from its recorded manifest (robot cell,
   dry, plant, plant C2, plant gate C) equals the committed one (`git diff --exit-code plc`).
5. **Identity replays**, with the appended words at zero: R4-P1 replay, gap and repeat; S0-6P end
   to end (received, diverted, refused); plant C2 build, C2-P1 and both denials; C3-P1 with its
   six restarts; plant gate-C build. Each identity must equal W1's recorded one.
6. **Wet-only native run (Tier B, report only, at most 30 min wall)**: the campaign dual H-fix
   build `dual_build_v2` under the worker (`NativeLine`) in Python-grant mode, with the S1 v2
   wet keys and a synthetic paced consumer that requests packages slowly until a line's hold has
   engaged, then quickly. Reported: the `first_batch` join, the hold on each line, the release
   only after the receiver drained, the heel at release, and every package's true stock share by
   batch. It is evidence about the mechanism, not a gate; a failure is kept and reported.

Not claimed: no Isaac run, no coupled closed-loop run with the dry PLC, no planned stop, no
whole-testbed gate. The S1 plant-PLC regeneration with order count 56 still waits for W4.
