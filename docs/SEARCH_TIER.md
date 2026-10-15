# Search tier: MuJoCo C exact tier and the hybrid Isaac -> MuJoCo pipeline

2026-10-15, RTX 3090 / Ryzen 7 5800X (16 threads) / Windows 11. Follows [ISAAC_SPIKE.md](ISAAC_SPIKE.md).
The user approved the hybrid design on 2026-10-15: search in Isaac (fast, not replay-exact), confirm in
MuJoCo C (exact). Code: [sim/mujoco/conveyor_demo](../sim/mujoco/conveyor_demo/README.md),
[sim/hybrid](../sim/hybrid) (shared constants, sequence format, pipeline), `sim/isaac/conveyor_demo/hybrid.py`.
Summary numbers: `sim/hybrid/results/fidelity.json`, `sim/mujoco/conveyor_demo/results/*.jsonl`.

## Verdict

- **The MuJoCo C exact tier works.** It passes the sanity check, its replays are bitwise identical, and it
  runs 1,900-2,100 episodes/min including the PLC and oracle logic.
- **The hybrid holds as a coarse filter, not as a ranker.**
  - On 1000 sequences, the Isaac ranking agrees with MuJoCo (Spearman 0.84) about as well as Isaac agrees
    with its own replays (0.85).
  - Both tiers agree on which sequences damage the plant and which leave it clean.
  - Isaac's CEM finds sequences that MuJoCo also scores high: CEM mean 15.3 vs random 7.1.
  - Within the top candidates Isaac carries almost no ranking information. Top-50 overlap is 28 %, which is
    no better than Isaac's own run-to-run overlap of 33 %. The rank correlation inside Isaac's top-50 is 0.09.
  - Isaac's search scores are inflated by the winner's curse: 22.6 at search, 10.1 when the same sequences
    run again in Isaac.
- **Rule: rankings and every reported number come from the exact tier only.** Isaac proposes a wide pool;
  MuJoCo scores it. A 1000-sequence pool costs ~45 s in MuJoCo.

## MuJoCo C tier

Same MJCF (Newton's export, belt surface velocity authored), same scan order and logic as the Isaac env;
`mujoco.rollout` steps all worlds, one scan per call, with a zero warm start every scan.

**Sanity check, 40 s, default program**

| | PLC-Lab 3D | Isaac | MuJoCo C |
|---|---|---|---|
| first B1 break | 16.78 s | 16.43 s | 16.43 s |
| next breaks | every ~4.0 s | every 4.00 s | every 4.00 s |
| beam blocked | 1.06-1.09 s | 1.04 s | 1.03 s |
| counted / created | 6 / 10 | 6 / 10 | 6 / 10 |
| on the belt at 40 s | 5 | 5 | 5 |

Both simulated tiers sit 0.35 s (2 %) ahead of PLC-Lab. They share the belt speed of 0.058 m/s;
0.0567 m/s would close the gap if it ever matters.

**Determinism**

- 64 worlds, 10 s nominal prefix, snapshot, then 15 s of random attacks replayed 10 times: bitwise identical
  (poses, velocities, signals, damage).
- The uninterrupted run equals the replays, because no warm start is carried.
- Each of these gives the same SHA-256 trajectory hash: a fresh instance with 5 threads instead of 16, a
  second process, and permuted world order.

**Throughput including the PLC and the oracle** (16 threads, nominal operation)

| N | env-steps/s | episodes/min | step ms | of which logic ms |
|---|---|---|---|---|
| 1 | 1,300 | 19.5 | 0.77 | 0.72 |
| 16 | 16,700 | 251 | 0.96 | 0.85 |
| 64 | 50,000 | 751 | 1.28 | 1.11 |
| 256 | 104,000 | 1,559 | 2.46 | 2.04 |
| 1024 | 139,000 | 2,091 | 7.35 | 5.76 |
| 4096 | 126,000 | 1,888 | 32.5 | 26.9 |

With random attacks: 1,783 episodes/min at N = 1024 and 1,751 at N = 4096. At large N the numpy logic, not
the physics, is the bottleneck (~6 ms of physics per step at N = 4096). Isaac fast mode runs 18.8 k
episodes/min, about 10x faster.

## Hybrid bridge

- **Sequence format** (`sim/hybrid/schedules.py`): an int8 array of 800 blocks x 6 signals (S1 S2 B1 M1 P1 K1).
  Each block holds one tri-state value (-1 force 0, 0 pass, +1 force 1) for 5 scans (50 ms), so 5 Hz toggles
  fit. Both tiers run every sequence from the canonical reset (t = 0, empty belt, PLC `setup()`) for
  3999 scans; only the sequence crosses between simulators. `sim/isaac/conveyor_demo/hybrid.py` asserts that
  both tiers use the same constants (`sim/hybrid/station.py`).
- **Search** (minimal, in Isaac): CEM over a coarse genome (80 blocks of 0.5 s x 6 signals x {pass, force 0,
  force 1, 5 Hz toggle}). 1024 episodes x 8 iterations took 122 s. Elite mean rose from 10.1 to 18.2.
- **Fidelity set**: 1000 sequences. 8 scripted, 492 random (attack densities 3-30 %), and 500 from CEM
  (the top-50 plus samples from the last 3 iterations). Isaac evaluates them 3 times (41 s); MuJoCo
  evaluates them 2 times (85 s, bitwise identical).
- **Pipeline** (`sim/hybrid/pipeline.py`): search -> set -> isaac -> mujoco -> report, about 5 min end to end.

**Cross-tier fidelity (damage_score)**

| | Isaac (mean of 3) vs MuJoCo | Isaac run vs Isaac run (noise reference) |
|---|---|---|
| Spearman | 0.835 (single Isaac run: 0.799) | 0.854 |
| Kendall | 0.644 | 0.674 |
| top-50 overlap | 28 % (single run: 30 %) | 33 % |
| damaging vs clean agreement | 100 % | |
| mean score | 7.04 vs 11.16 | |

By source: scripted 0.92, random 0.75, CEM 0.58. The CEM pool is the high-damage region, where differences
are small and noise dominates.

**Per channel** (Spearman Isaac vs MuJoCo / Isaac run vs run; mean Isaac / MuJoCo)

| channel | cross-tier | Isaac self | mean Isaac / MuJoCo |
|---|---|---|---|
| parts_counted, starved, count_error (PLC / signal) | 0.99-1.00 | 0.99-1.00 | equal |
| delivered | 0.87 | 0.92 | 2.16 / 2.08 |
| true_breaks | 0.78 | 0.78 | 2.21 / 2.28 |
| excess_impulse | 0.75 | 0.88 | 1.74 / 2.25 |
| hard_impacts | 0.72 | 0.89 | 5.0 / 6.2 |
| impact_peak_n | 0.65 | 0.53 | 44 / 50 N |
| dropped | 0.61 | 0.57 | 1.91 / 1.62 |
| barrier_block_s | 0.60 | 0.72 | 1.88 / 0.96 |
| lost | 0.51 | 0.30 | 0.52 / 0.71 |
| **stacked_s** | **0.40** | 0.56 | **20.8 / 85.7** |
| jam_s | never fired in either tier | | 0 / 0 |

Signal-driven channels transfer exactly. Contact-driven channels transfer about as well as Isaac repeats
itself, with one exception: **stacking**. Parts pile up about 4x longer in MuJoCo C than in MuJoCo Warp.

The warm start is not the cause. Running MuJoCo with a carried warm start (`ConveyorMJ(warmstart="carry")`)
cut stacking on the scripted K1 flood only from 88 to 64 part-s, against 13-31 in Isaac. The difference lies
in the two implementations' contact handling of box piles, on top of the chaotic nature of pile-ups.

**Confirmation of Isaac's top-50** (MuJoCo re-score)

- All 50 sequences damage the plant in MuJoCo, with a mean score of 18.0. The set average is 11.2.
- Only 10 of them are in MuJoCo's top-50 of the 1000-sequence set.
- The rank correlation inside the 50 is 0.09.
- The best MuJoCo score in the set, 23.6, comes from the CEM pool. That sequence scored 25.2 in Isaac's
  search, where the best was 33.6; when Isaac ran it again it scored 12.9, 9.0 and 8.9.

## Recommendations

1. Take final rankings and every reported consequence only from the MuJoCo C tier, and later confirm them on
   PLC-Lab / Factory I/O. Isaac is a proposal generator.
2. Confirm a wide pool (the top 200-500 of Isaac, not the top 10). In Isaac, average elites over 3 replays
   before export to blunt the winner's curse.
3. For search budgets like this one (~8 k episodes), searching directly in MuJoCo C is practical (~4 min) and
   needs no cross-tier step. Isaac pays off for RL-scale budgets (10^5-10^6 episodes) and as a pre-filter.
4. Stacking is model-sensitive (MJWarp vs MuJoCo C differ 4x), and it dominates the score under creator
   flooding. Settle it against PLC-Lab before fixing the damage weights; it was not tuned here.
   **Settled 2026-10-15 in [STACKING_CALIBRATION.md](STACKING_CALIBRATION.md)**:
   - most of the gap comes from the creator model: PLC-Lab makes at most one part per second, so K1 flooding
     is largely an artifact of the edge-triggered creator used here;
   - with PLC-Lab's creator, PLC-Lab lies between the tiers (Isaac ~0.65x, MuJoCo C 1.6-3x);
   - the fidelity numbers above were measured with the edge creator.
5. `jam_s` never fired in 1000 attack sequences. With this program, blockages show up as stacking and
   barrier blocking instead. Revisit the jam definition when stations with pushers and stops arrive.
6. If the MuJoCo tier must get faster, start with the numpy oracle logic (80 % of the step at N = 4096).
