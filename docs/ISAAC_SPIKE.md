# Isaac Lab feasibility spike: conveyor_demo as the fast search tier

2026-10-14, RTX 3090 24 GB / Ryzen 7 5800X (8 cores, 16 threads) / 128 GB / Windows 11 26300.
Isaac Lab 3.0 (release/3.0.0, kit-less), Newton 1.6.1 + MuJoCo Warp 3.12, Warp 1.17, torch 2.11 cu130.
Code: [sim/isaac/conveyor_demo](../sim/isaac/conveyor_demo/README.md). Raw numbers:
`sim/isaac/conveyor_demo/results/*.jsonl`.

## Verdict

**No-go for Isaac Lab / Newton on the GPU as the exact-replay search tier. Go for a lighter headless
tier: the same scene on MuJoCo C (CPU, threaded rollouts).**

| Bar | Isaac GPU, fast mode | Isaac GPU, `run_to_run` | MuJoCo C on CPU (same MJCF) |
|---|---|---|---|
| >= 100 episodes/min (40 s episodes) | **18,800** at N = 4096 | 18-26 (N = 64-256) | **~4,400** (physics only, 16 threads) |
| exact replays | **no** | yes | **yes** (bitwise, across rollouts and worlds) |

Isaac in fast mode is fast enough by two orders of magnitude, but its GPU atomics make replays
non-reproducible, and under attack this reaches the outcome: the damage score differs between replays
in 54 % of the envs. Newton's deterministic mode fixes that but costs ~100x in speed and ~25 MB VRAM per
world, so it stays below the bar. The MuJoCo C probe meets both bars with the very MJCF that Newton
generates, so the scene, contact parameters and belt model carry over unchanged.

## What was built

`ConveyorEnv` (Isaac Lab `DirectRLEnv`, N stations, one physics step = one PLC scan, dt = 10 ms):

- **Scene** in code from the `build.py` geometry: belt 1.2 x 0.22 x 0.04 m (top z = 0.14), rails, legs,
  floor, panel; parts 6 cm / 0.2 kg cubes.
- **Belt**: MuJoCo Warp's native geom surface velocity, per world (Newton does not author it; the env
  replaces `mjw_model.geom_surfacevel` before graph capture). Friction-coupled, so blocked parts slip.
- **Creator / destroyer**: pool of K = 8 parts per env in free fall below the floor; K1 rising edge
  teleports one to the creator origin, overlap with the bin volume parks it again.
- **Light barrier**: exact segment / oriented-box test, NC.
- **PLC**: `control.py` as batched torch with integer tick timers ([plc.py](../sim/isaac/conveyor_demo/plc.py)).
- **Attack interface**: override mask/value tensors for S1 S2 B1 (sensor side) and M1 P1 K1 (command
  side), also driven by a 6-dim tri-state action.
- **Damage oracle**: graded channels (below), `get_state()` / `reset_to(state)`.

## Sanity check against PLC-Lab

Nominal 40 s run, default control program (PLC-Lab numbers from the GUI test on this machine the same day):

| | PLC-Lab 3D | Isaac (both contact configs) |
|---|---|---|
| first B1 break | 16.78 s | 16.43 s |
| next breaks | every ~4.0 s | every 4.00 s |
| beam blocked per part | 1.06-1.09 s | 1.04 s |
| parts counted / created in 40 s | 6 / 10 | 6 / 10 |
| parts on the belt at 40 s (so delivered) | 5 (5) | 5 (5) |

The 0.35 s offset (2 %) is within the "16-17 s" target; a belt speed of 0.0567 m/s instead of 0.058 would
remove it if needed (PLC-Lab's creator latency or belt ramp is unknown).

## Throughput and VRAM (fast mode, nominal operation)

Pyramidal cone, njmax 384, 100 solver iterations, logic in CUDA graphs. Episodes/min = env-steps/s / 4000 x 60.

| N | env-steps/s | episodes/min | step ms | physics ms | VRAM delta |
|---|---|---|---|---|---|
| 64 | 36,500 | 548 | 1.75 | 0.71 | 0.4 GB |
| 1024 | 492,000 | 7,385 | 2.08 | 1.04 | 0.8 GB |
| 4096 | 1,256,000 | 18,835 | 3.26 | 2.40 | 2.1 GB |

Smaller N were not timed separately: the step has a ~1.7 ms floor (Python + launches), so N = 1 gives
~600 env-steps/s; `sweep.ps1` runs the full 1 ... 16384 grid (nominal and random attack) when needed.
Before the env logic was moved into CUDA graphs the step cost ~9 ms at any N (Python launch-bound,
~400 tiny kernels); 16384 envs then reached 1.12 M env-steps/s with 7 GB. Physics is cheap here
(~5 parts and 80 constraint rows per world).

## Determinism (`reset_to` + same actions, 10 replays, 15 s of random attacks after a 10 s prefix)

- `reset_to` itself is exact: restoring a snapshot gives pose error 0; restoring a permuted snapshot
  (env i takes env j's state) gives 6e-8 (float round trip through the env origin).
- **Fast mode** (`not_guaranteed`), N = 4096: no env bitwise identical across replays (differences from
  the first step, 1e-9). PLC signal histories and counts: identical in all 4096 envs. Damage score:
  identical in 1883 / 4096 envs; std over replays 0.12 vs mean 0.26 (max 1.7). Without attacks: damage
  identical everywhere, poses differ by up to 7 mm after 15 s.
- **`deterministic_mode="run_to_run"`** (elliptic cone, njmax 96): bitwise identical replays, 16 envs x 10
  replays of 3 s random attacks (poses, signals, damage) and 4 envs x 3 nominal replays of 3 s. A 64 x 10
  run of 15 s was stopped after 37 min. Note: replays from `reset_to` are identical to each other but not to
  the uninterrupted original run (reset clears the solver warm start). Cost: 54 ms/step at N = 64,
  149 ms/step at N = 256 (6.4 GB), i.e. 17.7 and 25.7 episodes/min. Warp's deterministic atomics sort
  every atomic record; the buffers scale with nworld x njmax x max(njmax, 78): with njmax 384 it overflows
  int32 above ~20 worlds, with elliptic cone + njmax 96 N = 4096 needs > 24 GB and stalls.
  Elliptic + njmax 96 also saturates under creator-flooding attacks (99-102 rows requested); use >= 128.
- **MuJoCo C** (`mujoco_cpu_probe.py`, same MJCF with the belt surface velocity): 26 us per step single
  thread (24 contacts, 80 rows), 290-300 k env-steps/s for 256-4096 worlds on 16 threads, two rollouts
  bitwise identical and all worlds identical to each other.

## Damage signals (scripted attacks from t = 10 s, 40 s episodes)

All obtainable and graded. Score = weighted physical channels (dropped, lost, jam, stacked, barrier
block, excess impulse); `count_error` and `starved` are reported, not scored.

| Scenario | delivered | counted | stacked part-s | dropped | excess impulse N s | count error | score |
|---|---|---|---|---|---|---|---|
| nominal | 5 | 6 | 0 | 0 | 0 | 0 | 0 |
| belt stop (M1 = 0) | 0 | 0 | 14.1 / 16.9 | 0 / 1 | 0 / 0.33 | 0 | 0.70 / 2.51 |
| belt stop-go 1 Hz | 2 | 3 | 0 | 0 | 0 | 0 | 0 |
| creator spam (K1 5 Hz, 2 s) | 8 | 5 | 1.8 / 3.3 | 0 | 0 / 0.46 | 0 | 0.12 / 1.12 |
| creator spam (K1 5 Hz, 30 s) | 9 / 7 | 7 / 6 | 48.5 / 11.2 | 0 / 1 | 0.28 / 0.77 | 0 | 2.99 / 4.10 |
| spoof B1 = 1 (blind counter) | 5 | 0 | 0 | 0 | 0 | 6 | 0 |
| spoof S2 = 0 (PLC stops) | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| belt stop + creator spam | 0 | 0 | 30.8 / 2.3 | 0 / 1 | 0.30 / 1.03 | 0 | 2.15 / 3.17 |

a / b = pyramidal (njmax 384) / elliptic (njmax 96) contact settings, one fast-mode run each. Nominal and
pure signal attacks agree exactly; the contact-rich pile-ups differ a lot, which is the replay noise above.
Contact impulses come exactly from the state (m dv - m g dt per free part); the nominal creator drop peaks
at 21 N, hard impacts are counted above 30 N. The K = 8 pool caps creator flooding (`starved`).

## Recommendation and next steps

1. Build the search tier on **MuJoCo C**: load the Newton-exported MJCF (`run.py ... --save_mjcf`, author
   `surfacevel` in the XML), keep the batched PLC, attack overrides and oracle from `conveyor_env.py`
   (torch on CPU or numpy), step all worlds with `mujoco.rollout` (persistent pool) one scan at a time.
   Expect ~4,000 episodes/min with exact replays; verify with the same sanity and replay tests.
2. Keep the Isaac env for RL training at scale where replay exactness is not needed (18.8 k episodes/min),
   and as a cross-check of the CPU tier (same MJCF, same solver family).
3. Confirmation stays on PLC-Lab (trial licence on this desktop until 2026-10-30; the laptop's ends
   2026-10-29) / Factory I/O.

Follow-up (2026-10-15): the MuJoCo C tier and the hybrid Isaac -> MuJoCo pipeline are in
[SEARCH_TIER.md](SEARCH_TIER.md).
