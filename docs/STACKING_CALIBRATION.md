# Stacking calibration against PLC-Lab 3D

2026-10-15, RTX 3090 desktop. Follows [SEARCH_TIER.md](SEARCH_TIER.md), recommendation 4: part stacking
(`stacked_s`) differed about 4x between MuJoCo C and Isaac (MuJoCo Warp) and dominated the damage score under
creator flooding. The user asked to settle it against PLC-Lab 3D before fixing the damage weights.
Code and raw results: [sim/calib/stacking](../sim/calib/stacking/README.md).

## Verdict

1. **Most of the gap is the creator model, not physics.**
   - PLC-Lab's Creator is level-triggered with `PauseInSecondsAfterCreate = 1.0`: while K1 is TRUE it makes
     one part per second, whatever K1 does in between.
   - Both simulated tiers make one part per rising edge, from a pool of 8 parts. A 5 Hz K1 toggle therefore
     creates 5 parts per second there and 1 per second in PLC-Lab.
   - Creator-flooding attacks are mostly an artifact of that. A 2 s K1 spam stacks 73 part-s in MuJoCo C and
     6 in Isaac, against 0-0.4 in PLC-Lab. With the PLC-Lab creator, all three tiers give 0.
2. **With the same creator, PLC-Lab lies between the two simulated tiers.**
   - Isaac stacks about 0.65x as much as PLC-Lab in both pile scenarios.
   - MuJoCo C stacks 1.6x (belt stop) to 3x (belt stop + spam) as much.
   - PhysX (PLC-Lab) ejects a part that spawns into another part: up into the air or off the belt.
     MuJoCo C's soft contacts push it up slowly, so it stays stacked. Isaac's MJWarp sits in between.
3. **Stacking magnitude cannot be calibrated with one contact knob.**
   - MuJoCo C's solref damping ratio moves stacking a lot.
   - 0.7 fits PLC-Lab on belt stop + spam, and 0.8 fits it on belt stop, but neither value fits both.
   - Below 0.5 the nominal run breaks.
   - Treat stacking as uncertain by about 2x across engines.

## Method

- **Same attack timing in all tiers.**
  - `sim/plclab/schedule_control.py` runs `models/conveyor_demo/control.py` in the soft-PLC with the tri-state
    overrides of a shared sequence (`sim/hybrid/schedules.py` format, 50 ms blocks on the PLC wall clock).
  - In the nominal scenario it reproduces the original program: first B1 break at 16.81 s, 6 counted.
- **Scenarios** (`scenarios.py`):
  - from the scripted set: nominal, `belt_stop_M1=0`, `creator_spam_K1_5Hz_2s`, `stop_belt_and_spam_K1`;
  - a creator probe: `k1_hold_10-15s`, K1 forced TRUE for 5 s with the belt running.
- **PLC-Lab measurement.**
  - PLC-Lab gives no part poses, so the run was filmed in the orthographic front view (camera button F) at
    5 fps (`capture.ps1`).
  - The front rail hides everything below z = 0.19 m, so only a stacked or airborne part shows more than the
    1 cm top strip of a belt part.
  - Metric: **V(t)** = part area above z = 0.215 m (the oracle's stacked threshold), divided by the area one
    stacked upright part shows there (6 x 4.5 cm). V_s is its integral over 40 s, in part-s.
  - Pixel calibration: from the rail band and the light-barrier emitter, which lands at x = 0.421 m
    (design 0.42).
  - The three pile scenarios ran twice each, to see PLC-Lab's own spread.
- **Simulated tiers.**
  - `run_mujoco.py` and `run_isaac.py` rasterize the same front projection from the part poses every 0.2 s.
    Occlusion and tilt therefore count the same way in every tier.
  - They also report the oracle's own `stacked_s`, which is 0-20 % below V_s (V also counts parts above the threshold beyond the belt ends).
  - Each scenario runs as 8 variants with the attack shifted by 0-70 ms, about PLC-Lab's own timing jitter.
  - Two configs:
    - `tier_default`: edge creator, 8 parts, the tiers as committed before;
    - `plclab_creator`: `creator="level_pause"`, pause 1.0 s, 32 parts.

## Results

V_s in part-s. PLC-Lab: one value per run. Simulated tiers: mean [min-max] over the 8 shifts.

| scenario | PLC-Lab | config | MuJoCo C | Isaac (fast) |
|---|---|---|---|---|
| nominal | 0.7 | both | 0.0 | 0.0 |
| k1_hold_10-15s | 21.4 | tier_default | 0.0 | 0.0 |
| | | plclab_creator | 19.1 [19.0-19.6] | 14.4 [0.2-22.3] |
| belt_stop_M1=0 | 28.7, 39.1 | tier_default | 52.1 [34.0-81.1] | 19.1 [8.3-29.0] |
| | | plclab_creator | 54.5 [33.9-75.0] | 22.0 [13.8-35.5] |
| creator_spam_K1_5Hz_2s | 0.0, 0.4 | tier_default | **73.4** [70.7-88.8] | 6.4 [2.8-23.3] |
| | | plclab_creator | 0.0 | 0.0 [0.0-0.1] |
| stop_belt_and_spam_K1 | 76.0, 91.5 | tier_default | 69.0 [42.3-108.5], 295 starved | 3.1 [1.3-5.6], 295 starved |
| | | plclab_creator | **253.8** [176.1-372.3] | 57.1 [45.3-85.0] |

The PLC-Lab nominal value of 0.7 is the noise floor: a freshly spawned part shows above the threshold for a
frame or two.

**Other observations**

- PLC-Lab counts parts at the barrier: 6 nominal, 8 with the K1 hold, 7 with the 2 s spam. The MuJoCo C
  creator probe gives 9 with the PLC-Lab creator and 6 with the edge creator.
- Parts below the belt at 40 s, a lower bound because parts beyond the capture window are not seen:
  - PLC-Lab: 1 and 4 (belt stop), 7 and 5 (belt stop + spam);
  - oracle `dropped`, PLC-Lab creator: MuJoCo C 0.5 and 6.9, Isaac 1.0 and 15.2.
- K1 hold: PLC-Lab makes parts at 10, 11, 12, 13 and 14 s, which is 5.8 cm of belt travel per part. Each new
  part spawns 2 mm into the previous one, and one of them was pushed on top of its neighbour and rode along
  stacked ([frames](../sim/calib/stacking/results/plclab_k1_hold_creator.jpg)). MuJoCo C reproduces this.
- Belt stop + spam in PLC-Lab ([frames](../sim/calib/stacking/results/plclab_stop_belt_and_spam.jpg)):
  - parts that spawn into the pile are flung up, and some land on top of the creator plate;
  - others go over the rails onto the table, where they collect in a row from 25 s on.

**MuJoCo C damping sweep** (`sweep_mujoco.py`, PLC-Lab creator)

| solref damping ratio | nominal | belt_stop V_s | stop_belt_and_spam V_s | dropped / lost (spam) |
|---|---|---|---|---|
| 0.3 | broken: parts bounce off, nothing counted | - | - | - |
| 0.5 | 16.43 s, 6 counted | 9.1 [8.3-12.4] | 29.5 [22.6-40.5] | 9.4 / 10.8 |
| 0.7 | 16.43 s, 6 counted | 19.6 [2.7-31.4] | **93.6** [54.8-146.6] | 9.4 / 4.0 |
| 0.8 | 16.43 s, 6 counted | **39.4** [10.5-53.9] | 193.0 [126.0-250.7] | 9.8 / 2.1 |
| 1.0 (current) | 16.43 s, 6 counted | 54.5 [33.9-75.0] | 253.8 [176.1-372.3] | 6.9 / 1.6 |
| PLC-Lab | 16.81 s, 6 counted | 28.7, 39.1 | 76.0, 91.5 | >= 5-7 below the belt |

The 1.0 values are bitwise the same as the `plclab_creator` run above.

## What was changed

- `sim/mujoco/conveyor_demo/conveyor_mj.py` and `sim/isaac/conveyor_demo/conveyor_env.py` gained
  `creator="edge" | "level_pause"` (with `creator_pause_s`) and a part pool of any size; the MuJoCo tier
  builds the larger pool from its MJCF.
- **Defaults are unchanged**. The MuJoCo determinism test gives the same trajectory hash as before
  (`c36c858b8ac534fd`), its scripted scenarios give the same numbers, and the Isaac sanity run still gives a
  first break at 16.43 s with 6 counted.
- The pool must be large under the PLC-Lab creator: belt stop + spam creates ~30 parts in 30 s.

## Recommendations

1. **Make `level_pause` (1.0 s) with a pool of 32 the default in both tiers**, then re-run the hybrid fidelity
   study and the CEM search.
   - With it, the K1-flooding attacks that dominated the search lose most of their effect, as they do in
     PLC-Lab.
   - The 1000-sequence fidelity numbers in SEARCH_TIER.md were measured with the edge creator, so they will
     change.
2. **Down-weight or redefine `stacked_s`**: its magnitude is engine-specific by about 2x.
   - One option is to count stacking events (parts that ever rest on another part) rather than part-seconds.
   - Report it as a separate channel next to the score, as `count_error` already is.
3. **The spawn-into-occupied-space event is unphysical in every tier.** The creator origin is 3 cm above the
   belt, inside the previous part when the belt is stopped.
   - Moving the spawn point higher, so that parts drop onto a pile instead of appearing inside it, would turn
     this into an ordinary contact problem where engines should agree better.
   - A creator that waits while its volume is occupied would also work.
   - Either needs a `build.py` change and a new PLC-Lab check.
4. If MuJoCo C has to match PLC-Lab more closely before then, a damping ratio of 0.7-0.8 is the range to
   test. Validate it on more scenarios and PLC-Lab repeats first: two scenarios with two runs each do not
   pin it down.
