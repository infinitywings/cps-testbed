# Literature: AI attackers for testing CPS anomaly detection

2026-10-15. Synthesis of three verified surveys (98 entries). Each entry was checked on a primary page and
marked "full text read" or "abstract only". The annotated bibliographies are in `docs/lit/`:

- [A_attacks_on_detectors.md](lit/A_attacks_on_detectors.md): evasion, concealment and poisoning studies of
  ICS / grid / GNN detectors, summarised by threat model, detectors, and how detection and consequence are
  measured (38 entries);
- [B_ai_attackers.md](lit/B_ai_attackers.md): RL, search/falsification, fuzzing and LLM attackers that drive a
  physical process (30 entries);
- [C_evaluation_methodology.md](lit/C_evaluation_methodology.md): benchmark critiques, metrics, adaptive-attack
  methodology, statistics, sim-to-real, with a 40-item checklist (30 entries).

Citations here use those files' numbering: [A n], [B n], [C n]. [RELATED_WORK.md](RELATED_WORK.md) (2026-10-14)
covers the closest systems and testbeds.

**2026-10-16 update:** the [full-text and artifact audit](THREAT_MODEL_RESEARCH_2026-10-16.md) revises the
positioning below. Earlier abstract-only gap statements are leads, not established novelty. The audit also
identifies differences between the local SIMPLE-like baseline and the published SIMPLE components.

## 1. The research target

The benchmark aims to combine the following ingredients. This list is a design target, not evidence that
their combination is absent from prior work:

1. a ground-truth damage oracle;
2. a plug-in learned detector in the loop;
3. an AI attacker that maximises damage before the first alarm;
4. declared capabilities varied one at a time, confirmed on fresh episodes.

The closest pieces:

| Work | Has | Lacks |
|---|---|---|
| Shereen, Kazari, Dán, IEEE TSG 2024 [B1] | PPO attacker vs ACE/UIO/learned detectors on AGC; reward = impact - stealth penalties; impact-before-detection vs time between false alarms | one plant (grid); capability varied only along a stealth weight |
| Urbina et al., CCS 2016 [B17] | the metric: worst-case stealthy impact vs time between false alarms | analytic attacker, no executable benchmark |
| Erba et al., arXiv 2410.11131 (2024) [B25] | RL agent (TRPO) in a Gym-wrapped ArduPilot SITL with snapshot/restore and damage+failsafe reward | one sensor target, no capability sweep |
| Pasikhani et al., "Baiting AI" (2026) [A26] | stealth score and physical impact reported separately, knowledge regimes and bounded timing actions; three-tank rig and Factory I/O | substantial capability/transfer overlap; public executable artifact not independently located, which does not establish a methodological absence |
| Biehler, Zhong, Shi, "SAGE", IISE Trans. 2024 [A25] | objective = maximise damage, avoid detection, minimise cost, obey physics | three case studies: a hot-rolling simulation and two image cases; distinguish their evaluation scope rather than calling the framework single-plant |
| Xaviar & Ardakanian, arXiv 2509.17987 (2025) [A16] | GDN/TopoGDN attacks with a protected target, limited writes, full feature-matrix reads and victim queries for a surrogate | audited experiments report dataset-based detector metrics; distinguish these from active plant trajectories and physical consequence scoring |
| PLCBench (2026) [RELATED_WORK] | LLM agents with physical impact on real PLCs | no detector evaluated |
| Evo-Defender, RAID 2025 [full-text ledger P08](lit/D_threat_models_fulltext_audit.md) | predictive-model-guided random/GA attacks coupled with incremental detector training on TE and a robotic workstation | distinguish fixed-detector evaluation from co-training; several proposed architecture elements already overlap |
| Erba et al., RICSS 2024 [full-text ledger P07](lit/D_threat_models_fulltext_audit.md) | configurable network-position constraints, physical manipulation, concealment, and detector evaluation | close framework overlap; the proposed capability study needs an explicit, experimentally supported distinction |

A candidate contribution is controlled evaluation of how explicitly enforced information/action permissions
change physical consequences and detector rankings at declared budgets. This remains a research hypothesis;
the full-text audit does not establish priority for a generic executable multi-plant benchmark.

## 2. What the literature says about building the test scenarios

**Threat model**

- Use Teixeira et al.'s (model knowledge, disclosure, disruption) axes [B19, A30]. Add adaptivity
  (open loop vs re-planning) and budget, and vary one at a time from a fixed base. Erba et al. ACSAC 2020 sweep
  the number of manipulable sensors [A2, C16]; LESSON reports success as a function of the declared bound
  [A20].
- Assume the attacker knows the detector exists and its type [C18]. Include realistic, cost-bounded attackers
  next to worst-case ones, because omniscient numbers can mis-rank real risk [A38].
- Keep admissibility in the action space, not in the reward: bounded actions and a subset of signals
  [B1, A2]. Stealth belongs in the objective as a penalty on the detector's own statistic, or as the exact
  alarm rule [B1, B25, C19].

**Attacker families to compare**

- Search and falsification are strong and cheap when guided by the plant or oracle itself: PGFuzz, RVFuzzer
  [B9, B10]; Bayesian optimisation with local surrogates and priors is the strongest non-RL, budget-aware
  baseline [B12].
- RL beats random, cross-entropy and annealing at CPS counterexample search with a dense signal [B11]. PPO and
  TRPO are proven for stealthy CPS attackers [B1, B25]. Budgets are 10^5-10^6 steps per setting.
- Knowledge-free generic concealment attacks already break typical model-free detectors [A3, C17]. They are
  the mandatory low end, and the AI attacker must beat them on every episode.
- LLM attackers are emerging: GridStratLLM evades an IDS on a HIL grid [B27]; Cook et al. sweep target
  context [B26]. Lightweight LLMs are unreliable attack generators [B28].

**Consequence**

- Measure damage as a physical quantity, never as detector output alone. Examples: deviation of a critical
  variable [A27], throughput/quality/wear [A26], frequency excursion [B1]. Follow it into the downstream
  control action [A22].
- Impact depends on timing, so evaluate across attack timing [A29]. This is consistent with our first finding
  that time-triggered attacks are fragile across plants.

## 3. What the literature says about validating the results

These are the rules [EVAL_PROTOCOL.md](EVAL_PROTOCOL.md) turns into checks.

1. **Metrics.**
   - Never headline row-level or point-adjusted F1: a random score beats most methods under point adjustment
     [C2]; Fung et al. find point-F1 a poor fit for ICS [C11]; and SWaT/WADI/MSL/SMAP have documented flaws
     [C1, C7].
   - Report per-episode detection, delay, damage at first alarm, and false alarms per clean hour [C10].
     Add threshold-free VUS-PR as a secondary measure [C6].
2. **Thresholds.**
   - Calibrate on clean data only, per detector seed, at declared false-alarm budgets [C4, C11, C15-P5].
   - Report several budgets as Urbina curves [B17].
3. **Recovery tail.** Post-attack recovery is a documented SWaT/WADI flaw [C7]. Stabilisation time should not
   count as false positives [C10]; TaPR has an ambiguous zone for this [C4]. Our episode protocol and clean-only
   false-alarm counting follow this.
4. **Attacker strength** [C18, C19]. Five checks:
   - success rises with budget and capability;
   - saturation at unbounded capability;
   - no-detector and weak-detector controls;
   - beat random, replay and generic attacks per episode;
   - convergence plots and several attacker families; the reward equals the scored alarm pipeline, including
     preprocessing.
5. **Transfer.**
   - Score attacks against held-out detector seeds and architectures [A2, A11, B21].
   - Test detectors on attack types held out of their tuning [C9].
6. **Statistics.**
   - Use paired seeds and randomise every variance source [C22].
   - Report IQM with stratified-bootstrap CIs and probability of improvement [C20].
   - Choose seed counts by power analysis [C21].
7. **Sim to real.**
   - Write a fidelity statement per tier [C27].
   - Use domain randomisation during search [C30].
   - Confirm a pre-registered sample (not only the best) on a higher tier, and report transfer rates and
     failures [C28, C29, A6]. Independent re-runs of found attacks exposed configuration errors in ARCH-COMP
     [B16].
8. **Baselines.**
   - Detectors: SIMPLE (MinMax, Gradient, Steadytime, Histogram) matches complex detectors on SWaT [C10]; also
     random-score and raw-input baselines [C2, C7].
   - Attackers: none, scripted, replay, constant bias, ramp, generic concealment, random search.
9. **Pitfalls.** The reviewers' checklist is Arp et al.'s ten ML-security pitfalls [C15]. Also:
   - verify headline numbers against tables [A11, A16];
   - simulation-only results overstate attackers [A6].

## 4. Consequences for this project

- **Kept as is**: the episode protocol, clean-only false alarms, per-seed threshold calibration, consequence
  and alarm reported separately, and fresh-episode confirmation. These are now citable choices.
- **Added**:
  - SIMPLE/random/mean-distance baselines (`sim/bench/baselines.py`);
  - attacker-strength checks;
  - bootstrap statistics;
  - a disclosure axis (observing attackers);
  - the plan for BO and RL attacker families;
  - pre-registered higher-tier confirmation.
- **To watch**:
  - GDN's adversarial robustness (TopoGDN as a second graph detector [A16]);
  - DTW-certified robust detection [A15] as a defense baseline;
  - poisoning of online-retrained detectors [A8, A9], if detectors are retrained online.
