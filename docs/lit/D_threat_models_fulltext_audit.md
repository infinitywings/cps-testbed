# Configurable CPS threat models and artifact evidence

Checked 2026-10-16. Companion synthesis: [research overview](../THREAT_MODEL_RESEARCH_2026-10-16.md). This ledger records targeted reading of original methods, assumptions, experiments, and limitations; it does not claim cover-to-cover reading or numerical reproduction. PDF page numbers are one-based file pages unless printed page numbers are stated.

Evidence classes: **F** = relevant original full-text sections inspected; **A** = public artifact inspected, with scope specified; **M** = metadata/abstract only, excluded from novelty exclusion claims. A paper describing a capability is prior work even when its code is unavailable. An unlocated feature is not proof that a framework cannot support it.

## Foundational threat models and consequences

### P01 Teixeira et al. A Secure Control Framework for Resource-Limited Adversaries

Automatica 2015, DOI 10.1016/j.automatica.2014.10.067; [original preprint PDF](https://arxiv.org/pdf/1212.0226). **F:** §§3.2–3.4, PDF pp.6–7, equations (8)–(9).

Prior plant/controller/detector knowledge, disclosed sensor/actuator histories, and disrupted channels are distinct resources. Reading and writing use separate incidence matrices. This directly precedes the proposed information/action split. Our contract should preserve that distinction rather than reduce it to a black/grey/white label. No runnable artifact was independently established in this audit.

### P02 Urbina et al. Limiting the Impact of Stealthy Attacks on Industrial Control Systems

CCS 2016; [author PDF](https://users.soe.ucsc.edu/~alacarde/papers/ccs16.pdf). **F:** metric discussion, PDF pp.5–6; actuation analysis and controller effects, pp.10–11.

The paper relates stealthy physical impact to time between false alarms. Its actuation experiment explicitly lets the detector see the legitimate command while the plant receives a manipulated action; it also discusses an omniscient future-load assumption. This motivates explicit telemetry provenance and knowledge conditions. It already establishes that detector effectiveness depends on controller dynamics and attacker access. It is not evidence that our empirical search certifies an upper bound.

### P03 Erba et al. Constrained Concealment Attacks against Reconstruction-based Anomaly Detectors in ICS

ACSAC 2020; [original PDF](https://arxiv.org/pdf/1907.07487); [code](https://github.com/scy-phy/ICS-Evasion-Attacks). **F:** §§3.1–3.2 and §5.7; PDF pp.3–4 and 10–11. **A:** repository tree and README.

The attacker model separates constraints on reading, writing, and benign training data. The black-box generator uses benign process data without querying the victim classifier. Most comparative experiments use recorded datasets, but §5.7 also describes real-time WADI tests with replicated actuator anomalies and simulated concealment of sensor values. Therefore, an unqualified “offline only” classification is incorrect. The public repository contains generation code and trained models; no explicit repository license was identified.

### P04 Li et al. ConAML

AsiaCCS 2021; [original full text](https://arxiv.org/html/2003.05631). **F:** §§3.1–3.2 and constraint formulation.

The attacker observes and changes compromised sensor measurements, but cannot observe uncompromised sensors. Alternative historical data supports a surrogate, while linear equality/inequality constraints restrict perturbations. This differs materially from full-read, limited-write assumptions. It is a source for physical-consistency constraints and restricted observations, not evidence that a statistically plausible adversarial row produces a harmful closed-loop trajectory. The RICSS study P07 separately critiques feasibility of its data/knowledge assumptions; that critique is attributed to P07, not treated as a replication result here.

### P05 Biehler et al. SAGE

IISE Transactions 56(1), 2024; DOI 10.1080/24725854.2023.2184004; [author-hosted publication PDF](https://bpb-us-e1.wpmucdn.com/sites.gatech.edu/dist/4/216/files/2023/10/SAGE-Stealthy-Attack-Generation-in-cyber-physical-systems.pdf). **F:** §3.2.1–3.2.3; §4.1 and case-study procedure, printed pp.57–62.

SAGE separates knowledge of the process from knowledge of the detector, and optimizes damage under detection, cost, and physical constraints. It includes a Simulink hot-rolling case and two image-based cases, rather than three equivalent closed-loop plants. The mathematical formulation and solution procedure are substantial prior art for the proposed objective. Publisher supplements are referenced; their completeness and executability were not checked. No general-purpose plug-in benchmark conclusion is inferred from a missing repository.

### P06 Shereen et al. Undetectable Attacks against Automatic Generation Control

IEEE TSG 15(1), 2024; DOI 10.1109/TSG.2023.3288676; [author PDF](https://people.kth.se/~gyuri/Pub/ShereenKD-TSG23-AGCattackRL.pdf). **F:** §III-C, §IV-A/B, §V; equations (18), (22), (24), (25), PDF pp.5–10.

The RL attacker knows system matrices and detector details, observes specified measurements/history, and perturbs bounded power-flow/frequency readings. The POMDP distinguishes latent state, observation and reward; impact and detector statistics enter the training objective. It evaluates physical impact and detection, including false-alarm tradeoffs. This is a close methodological baseline, not merely generic RL. Code availability remains unverified; do not conflate the mathematical observation restriction with absence of privileged training reward.

## Closed-loop attacks and detector evaluation

### P07 Erba et al. On Practical Realization of Evasion Attacks for ICS

RICSS 2024; DOI 10.1145/3689930.3695213; [institutional full-text record](https://publications.cispa.de/articles/conference_contribution/On_Practical_Realization_of_Evasion_Attacks_for_Industrial_Control_Systems/27612720); [PDF download](https://ndownloader.figshare.com/files/50219631). **F:** §§2–4.5, §5.2–6, PDF pp.2–9. **A:** [DHALSIM](https://github.com/Critical-Infrastructure-Systems-Lab/DHALSIM), [analysis artifact](https://github.com/Critical-Infrastructure-Systems-Lab/Practical-Evasion-Attacks), [dataset](https://zenodo.org/records/13692004).

Placement at different Purdue levels restricts visible and mutable traffic. The framework separates data that changes PLC decisions from data concealing effects at SCADA, supports configuration and multiple strategies for the same physical anomaly, and extends synchronization for learned concealment. Its critique includes future-information and past-editing assumptions in offline attacks. Packet replay may behave differently from payload replay. This is direct overlap with a configurable closed-loop evaluation framework. It does not support the older local claim that this work has no physical manipulation.

### P08 Hu et al. Developing a Strong CPS Defender An Evolutionary Approach

RAID 2025; [original full text](https://arxiv.org/html/2512.08320v1); [Evo-Defender artifact](https://github.com/StoodCoronet/evo-defender). **F:** §II threat model, §III-A/B/C, evaluation discussion. **A:** repository tree, README and environment.yml.

Spear combines predictive modeling with random/GA search, seeks diverse unsafe behavior, and passes missed examples to an incrementally trained Shield. The threat model grants ground-truth sensor access and broad manipulation privileges. TE and a robotic assembly workstation are evaluated. This overlaps both model-informed attackers and attacker–detector feedback; our fixed-detector study must be distinguished from co-training. Artifact: Apache-2.0, datasets/checkpoints/test code/infrastructure; MATLAB 2023b is specified for TE. Full search/training reproduction was not established; no performance multiplier is used in this comparison.

### P09 Pasikhani et al. Baiting AI

2026 preprint; [original full text](https://arxiv.org/html/2601.08481v1). **F:** §III-A, implementation/evaluation sections, Appendix C, F and H.

Appendix C specifies grey-box knowledge, related-process benign data, noisy alarm feedback, bounded numbers of delayed channels, and timing limits without payload edits. Appendix H reports Factory I/O extensions; the paper separates operational impact proxies and detection measurements. These precede several proposed capability axes and cross-process experiments. The broad main-text capability description and narrower grey-box contract require regime-specific reading. Appendix F claims public artifacts, but this audit did not locate a verifiable download/repository. Lack of an artifact link does not negate the paper's contribution; numerical findings remain unreproduced.

### P10 Xaviar and Ardakanian Budgeted Indirect Adversarial Attack on Graph-Based Anomaly Detection

2025 preprint, current full text checked 2026-10-16; [original](https://arxiv.org/html/2509.17987). **F:** §§4.1–4.2, 6.4 and 7.

BETA reads the complete feature matrix by exploiting segment timing, but changes only budgeted influencer nodes; the target sensor is protected. The grey-box setting includes graph knowledge and victim query access for surrogate training. Evaluation uses recorded SJVAir/SWaT/WADI data and detector metrics. It directly motivates independent read, write, protected-target and query fields. Victim gradients and surrogate gradients must not be conflated. Linked GDN/TopoGDN implementations are dependencies; an independently published BETA implementation was not established.

### P11 Ghosh et al. FEVA-ICS

CPSS 2026; DOI 10.1145/3775042.3807884; [institutional record](https://publications.cispa.de/articles/conference_contribution/FEVA-ICS_Benchmarking_Adversarial_Robustness_of_Machine_Learning-based_Intrusion_Detection_Systems_in_Industrial_Control_Systems/32778579); [original PDF](https://ndownloader.figshare.com/files/65817330); [artifact](https://github.com/Madhurima-Ghosh/FEVA-ICS-Framework). **F:** §§3–8, printed pp.49–58 / PDF pp.3–12. **A:** complete tree and notebook sources inspected without execution.

The framework targets label-query and surrogate-based evasion/alert fatigue, with protected features, per-feature perturbation limits and overlapping-window consistency. §3.3 explicitly approximates physical relationships from data rather than modeling the entire plant. §6 wraps each IDS with its preprocessing/postprocessing, and §8 limits results to public datasets. Thus its documented experiment is dataset-based; a new active plant trajectory and physical damage metric are a distinct task. Artifact: 168 notebook cells, result workbook, no license or requirements file found in the three-file tree. Reuse readiness is partial, not a completed reproduction.

### P12 Cook et al. With Power Comes Responsibility

TOPS 29(3), 2026; DOI 10.1145/3815116; [original publication PDF](https://eprints.gla.ac.uk/384885/3/384885.pdf); [artifact](https://github.com/andreimihaistoica/ICS-Attack-Synthesis). **F:** §3.1/Table 3, experimental setup and §5.1–5.2; PDF pp.8–9, 13–14, 27–28. **A:** repository tree and README.

Three nested context levels add vendor/model information, then controller source and tag mappings, while holding the stated attack objective fixed. Evaluation concerns generated scripts and subsequent testing, including human correction/assessment stages, rather than interchangeable implementations of our episode objective. It is direct precedent for knowledge/context ablation. The paper acknowledges evaluator-LLM limitations and model-version reproducibility problems. Public prompts and generated scripts exist; they do not by themselves provide a closed-loop runner. No repository license was identified. Specific live PLC procedures were not executed.

### P13 Zhou et al. PLCBench

2026 preprint; [original full text](https://arxiv.org/html/2608.26882v1). **F:** §3, §4, §5.5, §6.2, Appendices C.6 and N.2.

The post-foothold agent receives bounded process feedback while target bindings, controller details and evaluator evidence remain hidden. Verified reset/admission and independent flags distinguish a write from sustained physical impact. Richer-observation experiments directly overlap the information axis. The inspected evaluation centers on agent capability and discusses defensive strategies separately; it is not evidence for our proposed detector-ranking result. Appendix N.2 describes a planned artifact release. A public runnable release was not independently located, despite stronger release wording in other summaries. Record this status, not “no code exists.”

### P14 Sahin et al. ICSFlux

IEEE S&P 2026; DOI 10.1109/SP63933.2026.00178; [author PDF](https://davidoygenblik.github.io/pdfs/ICSFlux.pdf). **F:** §§2–3, §4, implementation and §6; PDF pp.2–3 and 8.

The setting fixes controller internals and restricts interference to valid supervisory commands, with physical models and live state feedback guiding the search. The evaluation spans eleven controller cases in six domains and scores physical security violations. This is strong prior art for model-guided physical falsification; it also shows why bypassing a controller at the actuator boundary is not equivalent to an HMI command. A first-party runnable ICSFlux release was not located in the inspected paper/author pages. Do not interpret that availability gap as a methodological gap.

### P15 Keppler et al. CritBench

2026 preprint; [original full text](https://arxiv.org/html/2604.06019v1); [current repository](https://github.com/GKeppler/CritBench). **F:** §§3.1–3.4, §4, §6. **A:** tree, current README and two GRFICS task YAML files.

The paper defines task configurations, filtered tools, resource bounds and out-of-band state grading. The current repository additionally includes GRFICS reactor tasks, beyond the paper's main IEC 61850 corpus. Inspected task scoring verifies a declared register/state target; it should not be described as a measured damage-before-alarm objective. MIT license; execution not tested. The availability of general shell tools means a tool-name allowlist alone is not evidence of signal-level policy enforcement. Any comparison must identify both paper version and artifact snapshot.

## Supporting components and evaluation methods

### P16 Wolsing et al. IPAL

RAID 2022; [original PDF](https://arxiv.org/pdf/2111.03438); [framework](https://github.com/ipal-ids/ipal_ids_framework); [transcriber](https://github.com/ipal-ids/ipal_transcriber). **F:** §4 architecture/representation and §5 reproduction, PDF pp.6–9. **A:** repository trees, README and SIMPLE sources.

IPAL separates industrial protocol transcription, state aggregation and detector implementations. Its paper already studies protocol-independent detector reuse. Both inspected repositories use MIT. Some methods listed in the README are available only on request, so the method list is not a downloadable-baseline inventory. This is the most immediate detector-interface reference for our harness; it supplies neither our attacker permission contract nor a claim of universal physical semantics.

### P17 Wolsing et al. Can Industrial Intrusion Detection Be SIMPLE

ESORICS 2022; [original PDF](https://www.spice.rwth-aachen.de/assets/pdf/wolsing2022simple.pdf). **F:** §4.2, PDF pp.7–9; page 8 rendered and inspected. **A:** official IPAL steadytime.py and histogram.py read.

Steadytime defaults to low-cardinality channels and learns state-specific timing ranges. Histogram counts occurrences of distinct values over a window, also on low-cardinality channels. Both official implementations expose a discrete-threshold default of 10. Our local steady-run-on-all-features and change-count “histogram” are different. Existing results must be attributed to the local SIMPLE-like variant until a faithful baseline is evaluated. Calibration changes should also be labeled; this audit does not predict the corrected ranking.

### P18 Dehlaghi-Ghadim et al. ICSSIM

[Original full text](https://arxiv.org/html/2210.13325); [author repository](https://github.com/AlirezaDehlaghi/ICSSIM). **F:** §§3–4 design and component descriptions. **A:** tree and README.

ICSSIM provides extensible plant/control/network components and a bottle-filling example. It is relevant to network realism and component adapters; real-time/container orchestration requirements differ from a batched numerical search environment. The canonical author repository, not an unrelated fork surfaced by search, was audited. MIT license. No standalone comprehensive capability policy or new detector-comparison result is inferred from the platform description.

### P19 Kim et al. PLCWorld

2026-10-02 preprint; [original full text](https://arxiv.org/html/2610.02982v1); [project page](https://yunji0516.github.io/PLCWorld/). **F:** §§3.1–3.3, §5 and Appendix A.

PLCWorld evaluates generated Structured Text with plant feedback, separately reporting task completion and safety violations. It is a candidate source of discrete-manufacturing workload ideas, not a direct attacker-versus-detector experiment. Appendix A explicitly leaves broader physical-equipment validation as future work. The project page was inspected, but a runnable source release was not independently located. Neither “real PLC-equivalent fidelity” nor artifact completeness should be assumed.

### P20 Erba et al. Sensor Deprivation Attacks for Stealthy UAV Manipulation

2024 preprint; [original full text](https://arxiv.org/html/2410.11131). **F:** §§4.2, 5.3, 6.1 and reward appendix.

Absent, default, erroneous and stale measurements produce distinct control behaviors. ArduPilot SITL and a Gym interaction support evaluation and attack synthesis; deviation is measured before failsafe/crash. This is relevant prior art for timing/missingness actions and simulation interfaces. It does not justify assuming that a freeze-value primitive faithfully represents dropped messages. The paper-specific artifact was not independently located; general ArduPilot availability is not equivalent to release of these experiments.

### P21 Carlini et al. On Evaluating Adversarial Robustness

2019; [original full text](https://arxiv.org/html/1902.06705). **F:** §§2.2–2.3, checklist and §4.8.

Threat models define the meaning of the defense claim; attacks must remain within those conditions, and attack strength/convergence must be checked. For this project, use declared total budgets, multiple search families/restarts and held-out confirmation. Finite-budget non-monotonicity is diagnostic, not permission to repeat tests until a favored capability wins. Empirical search results are not a certified upper bound on possible harm.

### P22 Agarwal et al. Deep Reinforcement Learning at the Edge of the Statistical Precipice

NeurIPS 2021; [original full text](https://arxiv.org/html/2108.13264). **F:** §§4.1–4.3 and bootstrap appendix.

The paper develops interval estimates, performance profiles and robust aggregates for few-run evaluations. Its resampling units are tasks and independent runs, not arbitrary time-series rows. For our design, attacker searches, detector seeds and plant episodes must be handled according to the estimand and their dependence. Bootstrapping the sixteen plant outcomes of a single selected attack does not cover search/model variability. No universal sufficient seed count is imported from the Atari example.

## Additional artifact evidence and unresolved leads

### A01 Grid2Op opponent interfaces

[Official documentation](https://grid2op.readthedocs.io/en/latest/user/opponent.html); [source](https://github.com/Grid2op/grid2op). **A:** opponent configuration documentation, tree and baseOpponent.py.

Action type, attackable lines, budget, cooldown and duration are configurable. The base interface receives observation, agent_action and env_action; documentation describes potentially stronger information access than the regular agent. Borrow interface decomposition, but apply a separate observation policy before using it for a restricted attacker. MPL-2.0. This is engineering prior art, not proof of our proposed threat-model experiment.

### A02 ICSSPulse

[Author repository](https://github.com/r3dsh3rl0ck/ICSSPulse). **A:** README and tree; MIT. The repository provides protocol handlers and reporting, and explicitly scopes out physical-disruption modeling. It is an adapter reference; no novelty exclusion is made from the paper abstract. No commands were run against a PLC.

### A03 HAI and Practical Evasion datasets

[HAI repository](https://github.com/icsdataset/hai); [Practical Evasion record](https://zenodo.org/records/13692004). **A:** landing pages/README only. The latter lists a 20.9 GB archive and checksum; it was not downloaded. HAI's README license section says CC BY-SA 4.0 while embedded dataset metadata says CC BY 4.0; verify the selected release's terms. Recorded data can support detector/label checks but does not execute a new closed-loop attack.

### M01 GridStratLLM

DOI 10.1145/3765611.3815147; [KIT record](https://publikationen.bibliothek.kit.edu/1000194714); [data record](https://radar.kit.edu/radar/en/dataset/bx5337kcykte438h); [repository](https://github.com/nbke/GridStratLLM). **M** for the paper, **A** for the complete repository tree.

The indexed metadata describes coordinated attacks and IDS evaluation, making it a high-priority potential overlap. Full text was not obtained through the checked institutional/publisher routes. The audited code tree contains only LICENSE; the indexed data record lists traffic/process/agent records, but download contents were not validated. Therefore neither the strength of physical scoring nor absence of capability configuration is asserted. Obtain the original before making an exclusion claim.

### M02 Further screening leads

- [Partial-Information Longitudinal Cyber Attacks on LiDAR / AVsec](https://arxiv.org/abs/2303.03470): pertinent observation restrictions; full-text fetch unsuccessful in this pass, so no novelty judgment.
- [AI-Driven Problem Solving for CPS Security An Assessment Framework](https://www.mdpi.com/1424-8220/26/17/5412): recent broad framework; full text not retrieved, excluded from the comparison claims.
- LLM-GridEval and INVARLLM are mentioned in this repository's internal project context. Their original manuscripts/artifacts were not independently read in this pass; no comparison against the PI's own papers is inferred from memory notes.

## Consequences for earlier repository notes

1. Retract universal absence claims based on ingredient combinations; P07–P09 are close overlaps, and P13/P15 precede multiple architecture elements.
2. Correct ACSAC 2020 “offline only” and RICSS 2024 “no physical impact” descriptions using P03/P07.
3. Replace the unqualified SIMPLE attribution for local results with a local-variant label, using P17 and official source.
4. Do not classify SAGE as one generic simulated plant; distinguish its three actual case studies.
5. Distinguish planned release, code stub, partial artifact, inspected implementation and executed reproduction. None of this pass's artifacts reached executed-reproduction status.
6. The candidate contribution is a testable evaluation method with explicit capability enforcement and measured consequences, not a demonstrated first-of-its-kind platform.
