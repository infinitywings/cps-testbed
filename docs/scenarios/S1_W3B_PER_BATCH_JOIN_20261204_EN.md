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

## Results

Implementation: commit `ecb9dce` (release hold, `first_batch`, S1 v2 plan, unit tests). Acceptance
tooling: `2d84ce6` and `20b5d61`. The acceptance launcher ran once (`launch_w3b_v1.ps1` at
`20b5d61`, 4 December 2026, 02:40-06:36 local). Each step wrote its own exit code; every
non-zero exit is kept below. Raw outputs are under `outputs/s1_w3b_20261204/` (not committed).
Summaries, build receipts, the variant manifest and the logs are in
[`docs/evidence/s1-w3b-20261204/`](../evidence/s1-w3b-20261204/); local paths are replaced by
`<repo>`.

| Item | Step | Exit | Verdict |
|---|---|---|---|
| 1 | unit tests (W3b, W3a, W1, S0-6P, S0-1N v4) | 1 | environment fault, see below; rerun 93/93 OK |
| 1 | every `tests/test_materialflow_*` | 0 | pass |
| 2 | variant manifest, generation, compile, build | 0 | pass, variant program `ad95c4f9...` |
| 3 | parity `hold` | 1 | 0 differences; one mis-specified check, see R2; re-read passes |
| 3 | parity `recorded` | 0 | pass, 0 differences |
| 4 | regeneration from the recorded manifests | - | equal to the committed programs |
| 5 | R4-P1 replay, gap, repeat; S0-6P x3; C2-P1 + denials; C3-P1 | 0 | every identity equals W1 |
| 5 | plant gate-C compile + build (default program) | 0 | pass |
| 6 | wet-only native run (Tier B) | 0 | pass |

### Item 1: unit tests

`unit_tests.log`: 93 tests, one failure,
`Programs.test_default_programs_compile_the_hold_off` (`plant_gc`: 0 occurrences of
`ReleaseHoldMode := FALSE`, 2 expected). Cause: before the launcher I had built and run a
development trial of the variant program (`outputs/s1_w3b_dev/`, not evidence), which
regenerates `plc/plant_gc` from the variant manifest. I left it in the working tree, and the
test reads the working-tree program. Launcher step 2 then regenerates the variant anyway, and
step 3 restores the committed program. That step reported the regenerated programs equal to
the committed ones.

The same 93 tests, rerun after the launcher on the restored tree (`unit_tests_rerun.log`): OK.

v1 launcher defect, kept as is: the unit tests run before the regeneration step, so they depend
on the state of the working tree. A later launcher should regenerate first.

`unit_tests_materialflow.log`: all `tests/test_materialflow_*` pass. Full discovery outside the
launcher still shows two errors that predate W3b and are environmental:
- `test_native_attack_path_media`: render import;
- `test_native_input_receipts`: `os.killpg` on Windows.

### Items 2-3: release-hold variant and PLC/twin parity

**Variant.**
- The variant manifest (`s1_w3b_variant_manifest.json`) is the recorded gate-C manifest plus S1
  v2's `native_line` wet keys.
- It generates the gate-C program `ad95c4f970297a7a...`.
- Its base is `3c0c0d0f6c5b5817...`, not the default gate-C base. The base comes from the
  manifest plan's programmes, and here those are S1's `R1,CIP,R2` / `R2,CIP,R1`.
- Compiled with STruC++ 0.7.0 (`fcccfbd`) and built on OpenPLC runtime `8d69d93`
  (`plant_gc_build_variant_receipt.json`).

**Waiting for the runtime.** The step waited 6,840 s before it could take the OpenPLC runtime.
W4's acceptance launchers (`launch_w4_v1.ps1`, then `launch_w4_v1_r2.ps1`) held it until then.
No other job's runtime was touched. My development trial had been refused twice by the
runtime's own socket check while W4 held it. That trial is also why the launcher waits for
other launchers, not only for `plc_main` (commit `20b5d61`).

**`recorded`** (the DC1 v1 rows unchanged, 63,000 ticks to 6,300 s): 0 protocol errors and 0
command, status, number, appended-word and grant differences. Chain `d95d9746306e3191...`.
- The hold condition is true on 11,907 ticks (line 1) and 10,211 ticks (line 2). These are
  receiver readings above the threshold while a released batch was filling.
- Neither line is held at its second release: in DC1 v1 both receivers had already drained
  (release at 5,678.7 s and 5,758.3 s, as recorded).
- The release heels exported by the PLC are 1.731 and 1.760 kg. These equal DC1 v1's downstream
  heels.

**`hold`** (synthetic receiver trace, 63,000 ticks): **0 differences** of any kind. Chain
`5ac424e8fea5bb14...`, runtime exit 0.
- Line 1:
  - held from 5,678.7 s to 5,992.3 s: 3,137 held ticks, `reactor -> buffer` closed on every one;
  - one episode;
  - released at 5,992.4 s on a tick whose hold word is 0.
- Line 2:
  - held from 5,758.3 s to 6,092.3 s: 3,341 ticks, closed throughout;
  - one episode;
  - released at 6,092.4 s.
- Charges:
  - the first charge is planned on the measured heel (2.0 kg);
  - the second on D = 1.75 kg, while the measured heel was 1.731 and 1.760 kg;
  - the planned shares are 0.63324 and 0.27050.
- The exported heels (5.93 and 6.86 kg) equal buffer + receiver on the release tick. They are
  large because the buffer reading comes from the recorded rows (open loop), not from a drained
  plant.

The run's verdict is `passed: false`. Two checks failed:
`line{1,2}_second_release_after_drain`. These checks required the release at or after the end
of the drain ramp (6,000 / 6,100 s). The declared hold, however, releases once the reading is
below 1.99775 kg, and the ramp from 8 to 1.5 kg crosses that before its end. The PLC and the
twin both released on the first tick below the threshold. The check was wrong; the behaviour
was not.

**Revision R2** (declared here, after hold v1, before the re-read).
`check_s1_w3b_release_hold.py --reread` re-evaluates the stored hold run without the runtime:
- The second release must fall on the first tick whose quantized trace reading is below
  `0.74775 + 1.0 + 0.25`. Expected: 5,992.4 and 6,092.4 s.
- Every other check carries over unchanged.

Result `parity_hold_summary_r2.json`: all checks true, `passed: true`, source chain
`5ac424e8...`. The v1 summary stays as recorded.

The head-busy clause is not exercised open loop; it is covered by the unit tests and item 6.

### Item 4: regeneration

The launcher regenerated every program from its recorded manifest: robot cell, dry, plant,
plant C2 and gate C. The diff check over `plc` reported them equal to the committed ones.

The committed `program_sha256` values:

| Program | `program_sha256` | Changed by W3b |
|---|---|---|
| dry | `a63da29388ebf3e8...` | no |
| plant | `87dd22ab0fcb300b...` | yes |
| plant C2 | `6a5af1960341e73a...` | yes |
| plant gate C | `6c159f289f766f2c...` | yes |

`plc/plant_c3` is a superseded record and was not regenerated (W1 precedent); C3-P1 replays on
the C2 build.

### Item 5: identity replays

Every identity equals W1's recorded one
([W1 report](S1_W1_PLC_PARITY_20261203_EN.md), evidence `docs/evidence/s1-w1-20261203/`):

| Replay | W1 | W3b | Equal |
|---|---|---|---|
| R4-P1 replay (legacy projection / PLC trace) | `7795f3dd...` / `507a77f8...` | same | yes |
| R4-P1 gap | `dcbbc4c7...` / `b2d5682f...` | same | yes |
| R4-P1 repeat | `8ce16b66...` / `f96b5ee5...` | same | yes |
| S0-6P received / diverted / refused (rows) | `cea50506...` / `4c81f7b1...` / `23f9b3df...` | same | yes |
| C2-P1 chain | `91acad49...` | `91acad49...` | yes |
| C2-P1d (deny 1.5 kg) | `2b779e59...` | `2b779e59...` | yes |
| C2-P1d2 (deny 2.5 kg, B waits) | `b123a5a7...` | `b123a5a7...` | yes |
| C3-P1 (six restarts, 54,284 transactions) | `61221753...` | `61221753...` | yes |

The dry replays report 0 non-zero appended dry words. The plant replays read the wet image at
its earlier size (N_QW 112, N_QL 19). Their chains therefore show that every earlier wet word
is unchanged, with the plugin at 118/21.

The appended words of these programs are compiled inside `IF FALSE THEN`. The unit tests check
this in the generated text. No identity replay reads the appended words, so "they stay zero"
rests on the generated code, not on a runtime reading. The variant run reads them every tick
(`RQOn` = 1).

### Item 6: wet-only native run (Tier B, report only)

**Development trial and revision R1.** Before the launcher, one development trial ran the
runner as committed in its first form (`dev_wet_trial_summary.json`, from `outputs/s1_w3b_dev/`):
- Join, holds and releases behaved as in the final run.
- Line 2's first-ever package was 0.5686, while its receiver was at 0.5893 and the recipe at 0.6.
  The hose's initial contents explain this: about 0.035 kg at share 0, which is not a changeover
  effect.
- That breached the runner's own first-batch tolerance check.

Revision R1, declared then: each lane's first request is a 0.25 kg hose purge, as the dry
filler does (`fill_sequencer.PURGE_KG`). The purge is reported and excluded from the share
checks. It is in commit `2d84ce6`, before the launcher.

**Run `wet_v1`.**
- Setup:
  - build: the campaign H-fix build `dual_build_v2`;
  - worker: `NativeLine` with S1 v2's wet keys, `first_batch`, the release hold and `python_grant`;
  - synthetic consumer: 0.99 kg packages, 3 s index, 240 s gap until the line had been held 60 s,
    then no gap.
- Ran 810.7 s wall, to 6,936.6 s native. Stop reason `packages`; native exit 0.
- Summary sha256 `f807fa51af70e33d...`.

**Join.** 2,931.8 s. Both lines had released one batch and their discharges had closed.
Receivers held 19.78 kg (line 1) and 17.80 kg (line 2). The releases themselves began at
2,254 / 2,469 s. The rule also waits for each buffer discharge into its receiver to close,
which is why the join is later.

| Line | Programme | Held from - released | Held ticks (`to_buffer` open) | Heel at release (receiver + buffer) | Receiver share after release (recipe / predicted) |
|---|---|---|---|---|---|
| 1 | R1,CIP,R2 | 5,678.7 - 6,131.7 s | 4,530 (0) | 2.073 kg (1.578 + 0.495) | 0.5886 (0.6 / 0.5952) |
| 2 | R2,CIP,R1 | 5,762.1 - 6,291.3 s | 5,292 (0) | 2.088 kg (1.598 + 0.491) | 0.3065 (0.3 / 0.3046) |

- One held episode per line. The second charges are planned on D = 1.75 kg, with measured
  buffer + receiver at charge of 19.0 and 16.0 kg: the previous batch was still being filled,
  as declared.

Packages, by the release count when the grant opened the head:
- **Line 1, first batch.** 18 packages at 0.29419 (recipe 0.3). The purge was 0.2542.
- **Line 1, second batch.** 8 packages.
  - The first after the changeover is 0.5782 (hose holdup of R1).
  - The rest are 0.5886.
- **Line 2, first batch.** 16 packages at 0.58930 (recipe 0.6). The purge was 0.5093.
- **Line 2, second batch.** 3 packages.
  - The first after the changeover is 0.3165.
  - The rest are 0.3065.

Every share check passes at the 0.03 tolerance (`passed: true`).

**What this shows, and its limits:**
- The hold engaged at both second batches, kept the cooled batch in the reactor until the
  receiver was below the declared threshold with the head idle, and released once.
- Charging, CIP and the next batch's production were not held.
- The packages from each batch are separated: no package mixes two batches beyond the declared
  heel and the hose holdup.
- The worst post-changeover deviations from the recipe share are:
  - first package -0.022 / +0.017;
  - receiver -0.011 / +0.007.
  Both are inside 0.03 but not zero.
- The actual heel (2.07-2.09 kg) is larger than the declared planning heel (1.75 kg). The
  buffer keeps about 0.49 kg after its discharge closes, and the receiver ends at 1.58-1.60 kg:
  below 1.99775 kg, because the last package can only start above it.
- The measured receiver share is 0.0066 below the heel-compensated prediction on line 1 and
  0.0019 above it on line 2. The prediction uses the recipe batch mass and the recorded heel. It
  does not model the reactor's residual or the planned-versus-delivered batch, so it is a guide
  only.
- Tier B, Python grant, synthetic consumer. No wet PLC, no dry PLC, no robot cell, no Isaac. It
  is not a coupled or whole-testbed result.

### Not done

- **No closed-loop run with the plant PLC's release hold.** That would be the coupled worker
  with `wet_plc_port` and `dose_grant`, the dry PLC and the robot cell. The hold has been
  checked against its twin open loop (item 3) and run natively with the Python grant (item 6).
- **No S1 plant-PLC regeneration with order count 56.** It needs W4 merged, then a
  driver-written manifest with S1's arguments and v2's wet keys. W3b's generator path accepts
  those keys; the resulting program has not been built.
- **No planned stop** (W3a's design). Its wet words now start after QW117 (updated in the W3a
  report).

## Merge into the W4 line (4 December)

W3b was merged on top of W4 (merge c5971a9). The auto-merged `PlantControl.st` files equal the
generators' output on the combined templates; only the `plan_constants.json` hashes were
regenerated. The dry and robot-cell programs are byte-identical to W4's accepted ones, so W4's
dry identities, slot parity and S0-6P runs stand. Dry and wet register ranges stay disjoint (dry
QW 0–365, wet QW 400–517). The plant-level merge check
([evidence](../evidence/s1-w3b-merge-20261204/)):

| Item | Result |
|---|---|
| Unit tests (W1, W3a, W3b, W4, S0-6P, S0-1N v4; materialflow) | pass |
| Release-hold variant of the combined gate-C program: hold parity | first summary `passed:false`, the same checker fault as W3b's R2; the R2 re-read of the stored run passes |
| Release-hold parity on the recorded DC1 rows | pass |
| Every program regenerated from its manifest equals the committed one | true |
| C2-P1 replay, C2-P1d, C2-P1d2 | pass; chains 91acad49…, 2b779e59…, b123a5a7… (equal W1/W3b) |
| C3-P1, six restarts | pass; chain 61221753… (equal W1/W3b) |
| Gate-C default program compile and build | pass |

The check ran in two launchers. v1 stopped in a wait cycle: its per-step wait treated W5's
launcher as busy while W5 waited for v1. v2 ran the three remaining steps under the shared
runtime lock (`setup/runtime_lock.ps1`); its first start aborted on a regular-expression error
before any runtime step, and that log is kept.
