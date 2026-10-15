# Topic B — AI / automated attackers that drive a CPS to physical impact

Literature survey for the executable CPS anomaly-detection benchmark (two-tank thermal process +
conveyor line, ground-truth damage oracle, plug-in detectors such as GDN, AI attacker that maximises
physical damage before the detector alarms, with declared bounded capabilities varied one at a time:
signals touched, magnitude bounds, adaptivity). Scope covered: deep RL for stealthy CPS attacks
(power grid, water/ICS, vehicles/drones, robotics), adversarial RL against detectors, attacker–defender
games/co-training, CPS fuzzing and falsification (PGFuzz, RVFuzzer, falsification with RL/BO,
ARCH-COMP), LLM agents for ICS/OT attack synthesis, and Bayesian/evolutionary attack search.

Compiled 2026-10-15. Every entry below was opened on its source page (arXiv / USENIX / DBLP /
Crossref / publisher). Read status is marked per entry. Items the caller already had
(PLCBench 2608.26882, Baiting AI 2601.08481, Chen/Poskitt smart fuzzing ASE'19 + active fuzzing
ISSTA'20, AttackLLM 2504.04187, Cook et al. TOPS 2026, Zhou et al. Isaac-Sim 2308.00055) are not
re-listed as new, except Cook et al. which surfaced here and is confirmed under its full title.

---

## 1. Annotated bibliography

### A. Deep RL for stealthy attacks on CPS (power grid, inverters, water/ICS)

**[1] E. Shereen, K. Kazari, G. Dán. "A Reinforcement Learning Approach to Undetectable Attacks
against Automatic Generation Control." IEEE Transactions on Smart Grid, 15(1):959–972, 2024.**
URL: https://people.kth.se/~gyuri/Pub/ShereenKD-TSG23-AGCattackRL.pdf (DBLP: Trans. Smart Grid 15(1))
Verified. Full text read.
RL attacker against automatic generation control (AGC) in a 3-area power system. Capability: injects
false data on tie-line power-flow and area-frequency measurements, with per-measurement magnitude
bounds and a sum-near-zero constraint; attacker knows system matrices and whether the operator runs an
ACE detector, a UIO detector, both, or neither. Problem is a multi-objective POMDP solved with PPO.
Reward = weighted sum of target-area frequency deviation (impact) minus UIO-residual norm and max ACE
(two stealth penalties); the (ρr, ρa) weights trace a Pareto front of impact vs detectability. Detectors
*in the loop*: ACE threshold, unknown-input observer (UIO), plus supervised DNN and unsupervised
autoencoder detectors trained post-hoc. Metrics: max frequency deviation, 2-norm of UIO residual,
max|ACE|, AUC per detector, and "highest impact before detection vs time-between-false-alarms."
80,000 episodes/agent; robustness tested under slightly inaccurate plant parameters; 10 agents/setting
for training-stability. **Gap vs ours:** single plant (grid), no damage oracle (frequency excursion is
the proxy), capability varied only along the stealth-weight axis, not the knowledge/access/adaptivity
axes separately; this is the closest methodological template for our reward and our
"impact-before-alarm" metric.

**[2] Y. Chen, S. Huang, F. Liu, Z. Wang, X. Sun. "Evaluation of Reinforcement Learning-Based False
Data Injection Attack to Automatic Voltage Control." IEEE Transactions on Smart Grid,
10(2):2158–2169, 2019. DOI: 10.1109/TSG.2018.2790704.**
URL: https://doi.org/10.1109/TSG.2018.2790704 (metadata confirmed via Crossref)
Verified (Crossref + secondary summary). Abstract only (paywalled full text).
Early, seminal RL-FDI work: an RL agent learns an FDI strategy that distorts automatic voltage control
(AVC) of a power system, evaluated for how AVC security holds under heavy loading. Objective is
operational disruption of voltage regulation. Detector-in-the-loop role is limited (the framing is
impact evaluation rather than detector evasion). **Gap vs ours:** no explicit detection constraint or
stealth reward, no damage oracle; useful as the origin point of "RL as attack generator for grids."

**[3] R. Prasad, M. Hassanaly, X. Zhang, A. Sahu. "Discovery of False Data Injection Schemes on
Frequency Controllers with Reinforcement Learning." arXiv:2408.16958, Aug 2024.**
URL: https://arxiv.org/abs/2408.16958
Verified. Abstract only.
RL agent manipulates smart-inverter settings that provide primary frequency control, "discerning
optimal FDI methods." Objective: destabilise inverter-based frequency control. Detector/stealth and
simulator not stated in the abstract. **Gap vs ours:** no detector in the loop described, no graded
capability sweep; relevant as an inverter-domain instance of learned FDI.

**[4] A. S. Mohamed, S. Lee, D. Kundur. "Reinforcement Learning for Supply Chain Attacks Against
Frequency and Voltage Control." IEEE ICMLA 2023 (7 pp.). arXiv:2309.05814.**
URL: https://arxiv.org/abs/2309.05814
Verified. Abstract only.
RL used to synthesise adaptable physical-layer attacks on generation-control devices affecting
frequency and voltage, framed as supply-chain malware that bypasses network defences. Disturbances
simulated (environment unnamed in abstract). **Gap vs ours:** detection constraint not modelled;
conceptually supports "RL discovers attacks a hand-crafted red team would miss."

**[5] M. Z. Haider, A. K. Podder, P. Mali, A. Chakrabortty, S. Paudyal, M. A. Rahman. "PHANTOM:
Physics-Aware Adversarial Attacks against Federated Learning-Coordinated EV Charging Management
System." ACM ASIACCS 2026, pp. 263–276. DOI: 10.1145/3779208.3785395. arXiv:2512.22381.**
URL: https://arxiv.org/abs/2512.22381
Verified. Abstract only.
Multi-agent RL (DQN + soft actor-critic) crafts adversarial FDI strategies against an EV-charging
management system, trained against a physics-informed-neural-network digital twin (federated-learning
trained). Stealth: attacks "bypass conventional detection mechanisms" (detector unnamed). Simulator: a
transmission–distribution co-simulation; shows distribution-level EV disturbances propagating to
voltage instability in the bulk transmission system. **Gap vs ours:** detector is asserted, not a
measured alarm-vs-consequence curve; capability not swept one-variable-at-a-time; strongest recent
example of multi-agent RL + digital-twin attacker.

**[6] A. Khazraei, S. Hallyburton, Q. Gao, Y. Wang, M. Pajic. "Learning-Based Vulnerability Analysis
of Cyber-Physical Systems." arXiv:2103.06271, 2021 (rev. 2022).**
URL: https://arxiv.org/abs/2103.06271
Verified. Abstract only.
Two feed-forward NNs generate stealthy sensing attacks in real time; trained offline with a cost that
combines estimation-error impact and the residual signal used by a residual-based anomaly detector.
Grey-box attacker (knows part of runtime info); low-level control uses an EKF; robotics given as the
example domain. **Gap vs ours:** detector modelled only through its residual term, attacker not
re-planning on observations in an RL sense; shows the "train a network to emit attack online" pattern
as an alternative to per-episode RL.

### B. Adversarial RL / robust RL and attacker–defender co-training

**[7] K. Chen, T. Nguyen, A. Sahu, M. Hassanaly. "Adversarial Multi-Agent Reinforcement Learning for
Proactive False Data Injection Detection." arXiv:2411.12130, Nov 2024 (rev. Jan 2026).**
URL: https://arxiv.org/abs/2411.12130
Verified. Abstract only.
MARL co-training: adversary agent "simulates and discovers various FDIA strategies"; defender agent
detects/locates FDIAs while continuously trained against the adversary's freshly generated attacks;
transfer learning combines the MARL defender with a supervised offline defender. Tested on a
distribution and a transmission system. **Gap vs ours:** detector-centric (goal is better detection, not
measuring damage-before-alarm); but the co-training loop is directly relevant to how we might harden
GDN against our attacker and check the attacker does not merely overfit one detector.

**[8] L. Pinto, J. Davidson, R. Sukthankar, A. Gupta. "Robust Adversarial Reinforcement Learning."
ICML 2017, PMLR 70:2817–2826. arXiv:1703.02702.**
URL: https://proceedings.mlr.press/v70/pinto17a.html
Verified. Abstract only.
Seminal minimax RL: a protagonist policy is trained against a jointly-learned adversary that applies
destabilising disturbance forces (zero-sum). MuJoCo continuous-control tasks; motivated by H-infinity
robust control. Not a CPS-security paper and no detector, but it is the canonical template for
attacker–defender co-training and for treating the attacker as a learned disturbance within declared
bounds. **Gap vs ours:** generic control tasks, no stealth/detection notion, no physical-damage oracle.

### C. CPS fuzzing and falsification (RL-, BO-, and search-guided)

**[9] H. Kim, M. O. Ozmen, A. Bianchi, Z. B. Celik, D. Xu. "PGFUZZ: Policy-Guided Fuzzing for Robotic
Vehicles." NDSS 2021.**
URL: https://www.ndss-symposium.org/ndss-paper/pgfuzz-policy-guided-fuzzing-for-robotic-vehicles
Verified. Abstract/paper-page read.
Fuzzes RV control software (ArduPilot, PX4, Paparazzi) against 56 safety/functional policies expressed
as metric temporal logic with time bounds. Search minimises a distance metric measuring closeness to a
policy violation; static+dynamic analysis prunes to the commands/parameters/environment factors that
affect each policy's truth value. Found 156 previously-unknown bugs (106 acknowledged). No learned
anomaly detector; the "oracle" is the temporal-logic policy. **Gap vs ours:** finds policy-violating
inputs, not stealthy damage under a detection budget; our damage oracle is the analogue of its MTL
policies, and its distance-metric guidance is a cheap alternative to RL for our conveyor station.

**[10] T. Kim, C. H. Kim, J. Rhee, F. Fei, Z. Tu, G. Walkup, X. Zhang, X. Deng, D. Xu. "RVFuzzer:
Finding Input Validation Bugs in Robotic Vehicles through Control-Guided Testing." USENIX Security
2019, pp. 425–442.**
URL: https://www.usenix.org/conference/usenixsecurity19/presentation/kim
Verified. Paper page read.
Control-guided input mutation: a control-instability detector observes simulated physical operation
under the RV control model and feeds results back to steer parameter mutation. Attack surface is a
single innocuous ground-control command (no code injection / sensor spoofing). Found 89 input-validation
bugs, 87 zero-day. **Gap vs ours:** impact = control instability, not a graded damage oracle under a
detection constraint; strong model for using the plant model itself to guide the search cheaply.
(Follow-ups: PGPATCH, IEEE S&P 2022; ConTest, Lyapunov-guided, 253 bugs.)

**[11] T. Akazaki, S. Liu, Y. Yamagata, Y. Duan, J. Hao. "Falsification of Cyber-Physical Systems Using
Deep Reinforcement Learning." FM 2018, LNCS, pp. 456–465. Extended: Y. Yamagata, S. Liu, T. Akazaki,
Y. Duan, J. Hao, IEEE Trans. Software Engineering 47(12):2823–2840, 2021.**
URL: https://arxiv.org/abs/1805.00200
Verified. Abstract only.
Casts robustness-guided falsification (search for inputs violating an STL spec) as an RL problem; tests
A3C and double-DQN against random sampling, cross-entropy, and simulated annealing on three CPS
benchmarks. Objective: minimise simulations needed to find a spec counterexample (STL robustness is the
reward). No detector. **Gap vs ours:** falsification against a fixed spec rather than damage under a
learned detector's alarm budget; establishes that RL beats random/CE/SA at CPS counterexample search —
directly relevant to whether RL is worth it over search for our attacker.

**[12] Z. Ramezani, K. Šehić, L. Nardi, K. Åkesson. "Falsification of Cyber-Physical Systems using
Bayesian Optimization." Accepted, ACM Trans. Embedded Computing Systems; arXiv:2209.06735 (rev. 2025).**
URL: https://arxiv.org/abs/2209.06735
Verified. Abstract only.
BO builds a surrogate from input-signal parameters to STL specification robustness; contributions are
local surrogate models and injecting user prior knowledge, plus a comparison of acquisition functions.
Local surrogates help on hard benchmarks; priors help most when the simulation budget is small. No
detector. **Gap vs ours:** sample-efficient search for a spec violation, not damage-vs-stealth; the
budget-aware BO is the right tool when each two-tank/conveyor episode is expensive and we want an
attacker baseline that is not RL.

**[13] R. Lee, O. J. Mengshoel, A. Saksena, R. Gardner, D. Genin, J. Silbermann, M. Owen,
M. J. Kochenderfer. "Adaptive Stress Testing: Finding Likely Failure Events with Reinforcement
Learning." JAIR 69:1165–1201, 2020. DOI: 10.1613/jair.1.12190.**
URL: https://jair.org/index.php/jair/article/view/12190
Verified. Abstract only.
Adaptive Stress Testing (AST): formulate "find the most likely path to a failure event" as an MDP and
solve with RL (MCTS variant for partial observability using only the simulator's RNG). Black-box,
no system internals. Applied to ACAS X collision avoidance; DAST variant finds failures in one system
but not a baseline. **Gap vs ours:** finds *likely* failures, not *stealthy damaging* ones; the
likelihood-weighted objective is a template if we later want "realistic" rather than worst-case attacks,
and DAST maps onto comparing a plant with vs without a detector.

**[14] A. Corso, R. J. Moss, M. Koren, R. Lee, M. J. Kochenderfer. "A Survey of Algorithms for
Black-Box Safety Validation of Cyber-Physical Systems." JAIR 72:377–428, 2021.
DOI: 10.1613/jair.1.12716.**
URL: https://jair.org/index.php/jair/article/view/12716
Verified. Abstract only.
Survey of simulation-based black-box safety validation: falsification, most-likely-failure, and
failure-probability estimation, via optimization, planning, RL, and importance sampling; covers scaling
and existing tools. **Gap vs ours:** survey, not a benchmark; the single best map of the search-algorithm
design space for our attacker (which family to pick given budget and observability).

**[15] J. Song, D. Lyu, Z. Zhang, Z. Wang, T. Zhang, L. Ma. "When Cyber-Physical Systems Meet AI: A
Benchmark, an Evaluation, and a Way Forward." ICSE-SEIP 2022, pp. 343–352.
DOI: 10.1145/3510457.3513049.**
URL: https://arxiv.org/abs/2111.04324
Verified. Abstract only.
Public benchmark of industry-level CPS across seven domains with deep-RL controllers vs traditional
controllers; finds (i) AI controllers do not always win, (ii) existing CPS testing (especially
falsification) is inadequate for AI-enabled CPS, (iii) hybrid AI/traditional switching helps. **Gap vs
ours:** benchmarks AI *controllers*, not AI *attackers*, and has no detector/damage oracle; a useful
precedent for how to structure a multi-domain executable CPS benchmark and report it.

### D. Falsification-competition / baselines

**[16] G. Ernst, P. Arcaini, I. Bennani, A. Chandratre, A. Donzé, G. Fainekos, G. Frehse, K. Gaaloul,
J. Inoue, T. Khandait, L. Mathesen, C. Menghi, G. Pedrielli, M. Pouzet, M. Waga, S. Yaghoubi,
Y. Yamagata, Z. Zhang. "ARCH-COMP 2021 Category Report: Falsification with Validation of Results."
EPiC Series in Computing 80:133–152, 2021. DOI: 10.29007/xwl1.**
URL: https://easychair.org/publications/open/F4kf
Verified. Report page read.
Annual falsification competition across tools (S-TaLiRo, Breach, falsify-style) on a common benchmark
repository; the 2021 novelty is independent validation of falsifying inputs, which exposed configuration
errors and computational discrepancies. **Gap vs ours:** falsification against temporal-logic specs with
no detector and no stealth; the field's reference point for benchmark design, result validation, and
why independently re-running found attacks on fresh conditions matters (we already plan confirmation on
fresh episodes — this is the community precedent).

### E. Stealthy-attack foundations and attacks against learned detectors (context for the detector-in-loop)

**[17] D. I. Urbina, J. Giraldo, A. A. Cardenas, N. O. Tippenhauer, J. Valente, M. Faisal, J. Ruths,
R. Candell, H. Sandberg. "Limiting the Impact of Stealthy Attacks on Industrial Control Systems."
ACM CCS 2016, pp. 1092–1105. DOI: 10.1145/2976749.2978388.**
URL: https://users.soe.ucsc.edu/~alacarde/papers/ccs16.pdf
Verified. Full text (partial) read.
Foundational: for sensor/control manipulation, defines a new security metric — the *impact of a stealthy
attack for a chosen upper bound on false alarms* — plotting worst-case attack impact against expected
time-between-false-alarms, and compares stateless vs stateful (CUSUM) detectors on linear-dynamical-
system / AR residual models. Attacker assumed to have complete knowledge of the test and thresholds.
Evaluated on a real water-treatment testbed, real-world data, and simulations. **Gap vs ours:** analytic
worst-case attacks rather than a learned AI attacker; but this *is* the metric our "consequence vs alarm,
reported separately" design is built on — the single most important conceptual reference for the
benchmark's scoring.

**[18] A. Ghafouri, Y. Vorobeychik, X. Koutsoukos. "Adversarial Regression for Detecting Attacks in
Cyber-Physical Systems." IJCAI 2018, pp. 3769–3775. DOI: 10.24963/ijcai.2018/524.**
URL: https://www.ijcai.org/proceedings/2018/0524.pdf
Verified. Abstract only (reference list indicates Tennessee Eastman).
Stealthy sensor-reading manipulation that causes damage while staying under regression-based detectors;
models the defender (threshold choice) vs attacker (stealthy response) as a Stackelberg game and gives a
heuristic for a near-optimal threshold that raises resilience without much false-alarm cost. **Gap vs
ours:** closed-form/optimization attack, not an RL/search agent, but the Stackelberg framing is exactly
the "detector sets threshold, attacker best-responds" structure we vary.

**[19] A. Teixeira, I. Shames, H. Sandberg, K. H. Johansson. "A Secure Control Framework for
Resource-Limited Adversaries." Automatica 51:135–148, 2015. arXiv:1212.0226.**
URL: https://arxiv.org/abs/1212.0226
Verified. Abstract only.
Defines the attack space by three adversary resources — model knowledge, disclosure (what it can read),
and disruption (what it can write) — and analyses DoS, replay, zero-dynamics, and bias-injection on LTI
systems, with impact measured via safe sets; demonstrated on a quadruple-tank process over a wireless
network. **Gap vs ours:** analytic, not learned; but the knowledge/disclosure/disruption decomposition
is precisely the capability taxonomy we vary one-at-a-time, and the quadruple-tank is a close cousin of
our two-tank plant.

**[20] M. J. Khojasteh, A. Khina, M. Franceschetti, T. Javidi. "Learning-Based Attacks in Cyber-Physical
Systems." IEEE Trans. Control of Network Systems 8(1):437–449, 2021. arXiv:1809.06023.**
URL: https://arxiv.org/abs/1809.06023
Verified. Abstract only.
Attacker *learns* LTI plant dynamics, then overrides sensors and actuation to damage the plant without
tripping a variance-based authentication test (controller shuts down on detection); derives bounds on
deception probability and studies a privacy-enhancing signal the controller injects, plus Gaussian-
process learning on nonlinear scalar plants. **Gap vs ours:** theoretical bounds on scalar/vector LTI,
no benchmark; formalises "attacker explores to learn the plant, then strikes," i.e. the knowledge axis
and the exploration cost of our adaptive attacker.

**[21] A. Erba, R. Taormina, S. Galelli, M. Pogliani, M. Carminati, S. Zanero, N. O. Tippenhauer.
"Constrained Concealment Attacks against Reconstruction-based Anomaly Detectors in Industrial Control
Systems." ACSAC 2020. DOI: 10.1145/3427228.3427660. arXiv:1907.07487.**
URL: https://arxiv.org/abs/1907.07487
Verified. Abstract only.
Evasion of reconstruction-based ICS detectors under a realistic constraint: the attacker can modify only
a *subset* of features (replay fails below ~95% feature coverage because hidden correlations break). Two
attacks: white-box optimization with a detection oracle, and a black-box autoencoder that maps anomalous
data to normal-looking data; transfers across autoencoder/LSTM/CNN detectors. On WADI, detector recall
falls 0.68 → 0.12 when 4 of 82 sensors are manipulated; real-time feasible on a physical testbed. **Gap
vs ours:** evades detection but does not optimise *physical damage*, and no adaptivity sweep; the
subset-of-features constraint is exactly our "which signals it may touch" capability axis, and its
transfer test is the model for checking our attacks are not detector-specific.

**[22] A. Erba, N. O. Tippenhauer. "Assessing Model-free Anomaly Detection in Industrial Control Systems
Against Generic Concealment Attacks." ACSAC 2022 (Distinguished Paper + Artifact award).**
URL: https://publications.cispa.de/articles/conference_contribution/24614487
Verified. Abstract only.
Analyses six model-free (process-data) ICS detectors against generic concealment attacks needing *no*
knowledge of the physical process or the detector; most are vulnerable, and attacks designed against NN
detectors transfer across architectures. (Earlier preprint: "No Need to Know Physics," introduced
"Synthetic Sensor Spoofing.") **Gap vs ours:** detector-robustness study, not damage maximisation; tells
us a zero-knowledge attacker can already break typical detectors — the low-knowledge end of our sweep —
and warns that detector choice (GDN) needs a concealment-attack stress test.

**[23] Y. Jia, J. Wang, C. M. Poskitt, S. Chattopadhyay, J. Sun, Y. Chen. "Adversarial Attacks and
Mitigation for Anomaly Detectors of Cyber-Physical Systems." Int. J. Critical Infrastructure Protection
34:100452, 2021. DOI: 10.1016/j.ijcip.2021.100452. arXiv:2105.10707.**
URL: https://arxiv.org/abs/2105.10707
Verified. Abstract only.
Attacker crafts noise over sensor/actuator values to evade *both* a neural-network anomaly detector and
rule/invariant checkers simultaneously; gradient-based attack seed refined by a genetic algorithm over
actuator values; two real critical-infrastructure testbeds (same group as SWaT/WADI work). Cuts detector
accuracy >50% on average while passing rule checks; also studies adversarial-training mitigation. **Gap
vs ours:** evasion is the objective, physical damage incidental; the GA-over-actuators evasion and the
dual-detector (NN + invariant) setup are relevant since our damage oracle acts like an invariant checker
the attacker must also respect.

### F. Vehicles / robotics stealthy attacks (learned or automated)

**[24] P. Dash, M. Karimibiuki, K. Pattabiraman. "Out of Control: Stealthy Attacks Against Robotic
Vehicles Protected by Control-based Techniques." ACSAC 2019. (Extended: ACM Digital Threats: Research
and Practice, 2020.)**
URL: https://blogs.ubc.ca/karthik/files/2019/09/acsac19.pdf
Verified. Full text read.
Three attack types — controlled false-data injection, artificial delay, and switch-mode — that evade
control-based intrusion detection (Control Invariants, EKF) on RVs. Key insight: imperfect control
models force the detector to set a *high* threshold; the attacker automatically reverse-engineers the
detection threshold and monitoring window and keeps control-output deviation just under it. Automated
algorithms need little RV-specific knowledge. Demonstrated on ArduPilot simulators *and two real
vehicles* (drone + rover). Impact: crash, >50% longer rover mission, large path deviation. **Gap vs
ours:** attacks are hand-designed templates (not RL/search) and impact is not a continuous damage oracle,
but the "learn the detector's tolerance, then ride just under it" principle is the core mechanic our
attacker should discover automatically, and the sim+real validation is the transfer check we want.

**[25] A. Erba, J. H. Castellanos, S. Sihag, S. Zonouz, N. O. Tippenhauer. "Sensor Deprivation Attacks
for Stealthy UAV Manipulation." arXiv:2410.11131, Oct 2024.**
URL: https://arxiv.org/abs/2410.11131
Verified. Full text (HTML, partial) read.
Attack-synthesis framework with an **RL agent (TRPO, ~1M iters / ~19 h)** in an OpenAI-Gym environment
wrapping ArduPilot SITL (UDP; CRIU snapshots to restore mid-flight state). Action: per-step boolean
whether to attack/deprive the IMU; 25-dim continuous observation; reward rewards reaching the randomized
goal and staying upright, and *penalises triggering the EKF failsafe* and following the planned path.
The learned policy deviates the drone without tripping the EKF failsafe; separately, M2MON accuracy drops
and process-based detectors are delayed; crash or >30 m deviation reported. RL synthesis is SITL-only;
hardware tests done separately. **Gap vs ours:** single actuator/sensor target (IMU), stealth encoded
only as a failsafe penalty, capability not swept; but this is the closest existing RL-attacker design
to ours — Gym-wrapped simulator, snapshot/restore for episodes, and a damage+stealth reward.

### G. LLM agents for ICS/OT attack synthesis (2024–2026)

**[26] M. Cook, A. Stoica, A. Shah, D. Pezaros. "With Power comes Responsibility: Attack Synthesis for
Industrial Control Systems using Large Language Models." ACM Trans. Privacy and Security, 2026 (listed
29(3)). DOI: 10.1145/3815116.** (This is the caller's "Cook et al. TOPS 2026," confirmed under full title.)
URL: https://eprints.gla.ac.uk/384885/ (open-access manuscript)
Verified. Abstract only (publisher full text 403).
LLMs generate MITRE ATT&CK-aligned attack techniques against PLCs from multiple vendors; evaluates five
off-the-shelf LLMs under varying levels of attacker context on a representative physical testbed (motor
cooling system). General-purpose models can already work out steps to affect real PLCs; success scales
with the amount of target context — argues for limiting early-stage OT reconnaissance. **Gap vs ours:**
measures attack-script generation and PLC effect, not optimised damage under a detection budget; the
context-level sweep is a knowledge-axis analogue for an LLM attacker.

**[27] N. Kellerer, V. Hagenmeyer. "GridStratLLM: Agent Framework for Coordinated Cyberattacks on the
Smart Grid with Large Language Models." ACM Sustainability Week 2026, pp. 110–123.
DOI: 10.1145/3765611.3815147. Code: github.com/nbke/GridStratLLM.**
URL: https://publikationen.bibliothek.kit.edu/1000194714
Verified. Abstract/repository page read.
LLM agent framework orchestrates multiple malware instances, selects signals/deltas, and executes
data-modification attacks over S7 and Modbus, steering the grid toward an unsafe state *while evading an
IDS*; evaluates attack plans from four frontier LLMs against Zeek and a commercial network monitor.
Releases a 24-h hardware-in-the-loop dataset (436 attacks, 212 coordinated) for training defences. **Gap
vs ours:** IDS evasion is network-level and the physical-impact measure is "reaches unsafe state," not a
graded damage oracle; the clearest example of an LLM attacker with an explicit evade-the-detector goal
and HIL validation.

**[28] O. Sen, C. Pohl, I. Hacker, M. Stroot, A. Ulbig. "AI-based Attacker Models for Enhancing
Multi-Stage Cyberattack Simulations in Smart Grids Using Co-Simulation Environments." IEEE CSR 2024.
DOI: 10.1109/CSR61664.2024.10679448. arXiv:2412.03979.**
URL: https://arxiv.org/abs/2412.03979
Verified. Abstract only.
Autonomous agent runs modular multi-stage attacks in a configurable co-simulation to generate
reproducible training data; virtual-attack effects validated against a physical smart-grid lab; also
tests whether LLMs can automate attack generation and reports that consumer-hardware models are
unreliable for this. **Gap vs ours:** data-generation focus, detector only as motivation; relevant as a
reality check that today's lightweight LLMs are shaky attack generators, and as a sim-vs-physical
validation precedent.

**[29] M. Takaronis, A. Kollarou, V. Kampourakis, V. Gkioulos, S. Katsikas. "ICSSPulse: A Modular
LLM-Assisted Platform for Industrial Control System Penetration Testing." arXiv:2602.20663, Feb 2026.**
URL: https://arxiv.org/abs/2602.20663
Verified. Abstract only.
LLM-assisted ICS pen-testing platform with protocol-aware Modbus/OPC-UA read/write and scanning; the LLM
mainly does reporting/mitigation (ICS MITRE ATT&CK), not exploitation. Discovers services, enumerates
process assets, and manipulates process variables in simulated environments (synthetic Modbus servers,
Factory I/O water-tank, OPC-UA line); no real-world physical impact, no quantitative metrics. **Gap vs
ours:** process-variable manipulation shown only in simulation and not optimised for damage-vs-stealth;
example of the Modbus-interaction tooling an LLM attacker would use against our stations.

**[30] B. Ning, X. Zong, K. He. "MALF: A Multi-Agent LLM Framework for Intelligent Fuzzing of Industrial
Control Protocols." arXiv:2510.02694, Oct 2025.**
URL: https://arxiv.org/abs/2510.02694
Verified. Abstract only.
Multi-agent LLM fuzzer (RAG + QLoRA fine-tuning) for Modbus/TCP, S7Comm, Ethernet/IP; metrics: test-case
pass rate, exception triggers, seed coverage, mutation entropy; reports vulnerabilities on a power-plant
attack-defence range. **Gap vs ours:** targets *protocol* robustness, not the physical process or a
detector; relevant only as the protocol-layer sibling of our process-layer attacker.

---

## 2. Lessons for designing our attacker and test scenarios

**Search algorithms — what actually worked.**
- RL beats random sampling, cross-entropy, and simulated annealing at CPS counterexample search when
  guided by a dense robustness/impact signal (Akazaki/Yamagata [11]); PPO handles the grid-FDI
  multi-objective POMDP well (Shereen [1]); TRPO works for the UAV sensor-deprivation agent [25].
  For our two plants, PPO (discrete/continuous mix) is the safe default; TRPO is a proven alternative.
- When each episode is expensive, **Bayesian optimization with local surrogates + prior knowledge**
  (Ramezani [12]) is the strongest *non-RL* baseline and is budget-aware — use it as the attacker
  baseline we compare RL against, so we can show RL earns its cost (cf. the search-family map in Corso
  [14]).
- **Model/policy-guided search is cheap and effective**: PGFuzz's temporal-logic distance metric [9] and
  RVFuzzer's control-instability feedback [10] both steer search using the plant/spec itself rather than a
  learned agent. Our damage oracle can play the same guidance role; we should try a guided-search
  attacker before committing to RL.
- Co-training the attacker against the defender (Pinto RARL [8]; Chen MARL [7]) is the route to an
  attacker that does not overfit one detector — relevant once we want to harden GDN.

**Reward shaping for damage + stealth.**
- The dominant, working recipe is a **weighted scalarisation**: reward = impact − λ·(detector signal),
  where the detector term is the residual/score the detector thresholds on. Shereen [1] uses
  frequency-deviation − ρr·‖UIO residual‖ − ρa·max|ACE|; the UAV agent [25] uses goal-progress minus an
  EKF-failsafe penalty and a planned-path penalty. For us: reward = Δdamage(oracle) − λ·detector_score,
  with λ swept to trace an **impact-vs-alarm Pareto front** (exactly Urbina's metric [17]).
- Encode stealth as a *penalty on the detector's own statistic*, not a hard constraint, so the agent
  learns the margin — this is the mechanism Dash [24] exploits manually (ride just under the threshold).
- Magnitude/feature bounds belong in the action space, not the reward: bound the action set (Shereen's
  per-measurement caps and sum-near-zero [1]; Erba's subset-of-features [21]) so every rollout is
  admissible by construction. This cleanly realises our "magnitude bounds" and "which signals" axes.

**Budgets and capability axes.**
- Training budgets are substantial but tractable: ~80k episodes/agent (grid PPO [1]), ~1M env steps/~19 h
  (UAV TRPO [25]). Plan for 10^5–10^6 steps per capability setting; snapshot/restore of the simulator
  (CRIU in [25]) makes per-episode resets cheap — worth replicating for PLC-Lab/Blender episodes if
  resetting the sim is slow.
- The capability taxonomy is well-established: Teixeira's **(model knowledge, disclosure/read,
  disruption/write)** triple [19] is the canonical decomposition and maps one-to-one onto our axes
  (knowledge, which signals it may read/touch, magnitude of what it writes). Add **adaptivity**
  (open-loop attack sequence vs re-planning on observations) — Khojasteh [20] formalises the
  explore-then-strike cost of a knowledge-limited adaptive attacker. Vary exactly one at a time, as we
  plan.
- Erba [22] shows a **zero-knowledge** concealment attacker already breaks typical model-free detectors —
  so include a no-knowledge, no-adaptivity corner as the easy baseline, and expect GDN to need its own
  concealment stress test.

**Validating that found attacks are real / transferable.**
- **Re-run on fresh conditions.** ARCH-COMP 2021 [16] added independent validation of falsifying inputs
  and it caught configuration errors and numerical discrepancies — direct support for our
  "confirmation on fresh episodes" rule. Lee's AST [13] and DAST (plant-with vs plant-without a feature)
  are templates for differential confirmation.
- **Transfer across detectors.** Erba [21] and Erba/Tippenhauer [22] both test whether an attack tuned
  against one detector still works against other architectures (autoencoder/LSTM/CNN). We should report,
  per attack, its consequence against a *held-out* detector, not just GDN, to show it is damaging the
  plant rather than exploiting one model.
- **Sim-to-real / sim-to-sim.** Dash [24] validated on ArduPilot sims *and* a real drone+rover; Sen [28]
  validated co-sim attacks against a physical lab; GridStratLLM [27] used a HIL testbed. We cannot go to
  hardware, but the analogue is: confirm attacks across independent simulator seeds/initial conditions
  and, ideally, across our two different plants where applicable.
- **Report consequence and alarm separately** (Urbina [17]): never collapse damage and detection into one
  score. The impact-before-first-alarm vs time-between-false-alarms curve is the field-standard way to
  present it and should be our headline plot.

**Net positioning.** No existing work combines all four of our ingredients — a *ground-truth damage
oracle*, a *plug-in learned detector in the loop*, an *AI attacker that maximises damage before alarm*,
and *capability levels varied one at a time with confirmation on fresh episodes*. The closest single
references are Shereen [1] (reward design + impact-before-alarm, one plant, one axis), Urbina [17]
(the metric, but analytic attacks), and the UAV RL agent [25] (Gym+simulator+damage/stealth reward, one
sensor). Our contribution is the executable, multi-plant benchmark that turns these scattered pieces into
a controlled, one-axis-at-a-time evaluation.

---

## 3. Unverified leads (surfaced but not opened on the source page — treat as to-confirm)

- **"Query-based Targeted Action-Space Adversarial Policies on Deep RL Agents"** (arXiv:2011.07114) —
  adversarial policies against RL agents; possibly relevant to attacking an RL *controller*. Not opened.
- **"Hierarchical Adversarially-Resilient Multi-Agent RL for Cyber-Physical Systems Security"**
  (arXiv:2506.22445) — attacker trained in tandem with defenders as a repeated POSG; co-training lead.
  Metadata not verified on source page.
- **"Study of Adversarial Attacks on Anomaly Detectors in Industrial Control Systems"** (Shaik, Das,
  Palleti; SSRN 5126158) — possible SWaT detector-evasion study; SSRN preprint, not verified.
- **"Adversarial Attacks and Defenses in Fault Detection and Diagnosis: A Comprehensive Benchmark on the
  Tennessee Eastman Process"** (arXiv:2403.13502) — TEP adversarial benchmark; author/venue not confirmed.
- **"Practical Evaluation of Poisoning Attacks on Online Anomaly Detectors in ICS"** (Computers & Security
  2022, DOI 10.1016/j.cose.2022.102901) — training-time poisoning on SWaT/TEP; abstract not opened.
- **"Automation-Exploit: Multi-Agent LLM Framework ... Digital-Twin-Based Risk-Mitigated Exploitation"**
  (arXiv:2604.22427, Apr 2026) — LLM offensive-security with a digital-twin "debug before one-shot"
  step; confirmed *not* ICS/OT-specific (enterprise binaries), so likely out of scope but noted.
- **"Indirect Prompt Injection Against LLM Copilots in Industrial Control Systems"** (Springer chapter,
  2026) — attacks the defender's LLM copilot, not the plant; tangential, not opened in full.
- **"Evaluating Cascading Impact of Attacks on Resilience of Industrial Control Systems"** (arXiv:1905.03156)
  — design-centric impact modelling on SWaT; could inform a damage oracle, not verified.
- **Yamagata et al., IEEE TSE 47(12):2823–2840 (2021)** — journal extension of [11]; pages from DBLP
  snippet, DOI not independently confirmed via Crossref.
- **ARCH-COMP falsification reports for 2023/2024/2025** — the series continues yearly (Ernst, Arcaini et
  al.) but only the 2019–2022 reports were confirmed; newer editions likely exist (EPiC Series) — check
  before citing a specific year.
