# Topic A — Adversarial / evasion attacks on ML anomaly & intrusion detectors for CPS/ICS

Bibliographic and evaluation-methodology summary. Survey date 2026-10-15.

This is a reference-and-evaluation summary: it records what each work targets, what it measures, and what it
implies for evaluating a detector fairly. It deliberately does **not** describe how any attack is constructed.
Threat models are reported only at the level of attacker *knowledge* and *access*.

Verification legend:
- **full text read** — paper body read via arXiv HTML / ar5iv; numbers taken from there.
- **abstract only** — publisher / arXiv / proceedings / OpenAlex / Crossref record opened; details limited to the abstract.
- **metadata only** — bibliographic record confirmed, no abstract text available.

Every entry was opened at the URL shown. DOIs are from the arXiv page, Crossref or OpenAlex.
Works the team already flagged as known are marked *(team anchor)* and kept short.

---

## 1. Evasion / concealment of learned ICS process detectors

**[1] "A Deep Learning-based Framework for Conducting Stealthy Attacks in Industrial Control Systems." C. Feng, T. Li, Z. Zhu, D. Chana. arXiv:1709.06397, 2017 (preprint; no peer-reviewed venue located).**
URL: https://arxiv.org/abs/1709.06397 — DOI 10.48550/arXiv.1709.06397. Status: full text read.
(a) Attacker observes a subset of sensor/actuator channels for a period; the detector is treated as a black box (no stated query access to it); only partial process knowledge. (b) Baseline forecasting detectors (AR, linear state-space, LSTM) with residual-threshold and CUSUM decision rules; a gas-pipeline SCADA dataset and a SWaT-stage simulation. (c) Reports fraction of time steps meeting a deviation goal and alarm rate vs. the detector's nominal false-alarm rate; at very low false-alarm settings the spoofed traces were close to undetectable, and the physical consequence is argued, not measured (data-only / simulated). (d) Shows that a low-knowledge attacker can defeat single-model residual detectors, so detectors should be stress-tested beyond the attacks present in their training data.

**[2] "Constrained Concealment Attacks against Reconstruction-based Anomaly Detectors in Industrial Control Systems." A. Erba, R. Taormina, S. Galelli, M. Pogliani, M. Carminati, S. Zanero, N.O. Tippenhauer. ACSAC 2020 (precursor arXiv:1907.07487).** *(team anchor)*
URL: https://arxiv.org/abs/1907.07487 — DOI 10.1145/3427228.3427660. Status: full text read (precursor).
(a) White-box and black-box (learning-based, no detector queries) variants; attacker limited to a subset of sensors. (b) Reconstruction-based autoencoder/LSTM/CNN detectors; BATADAL and WADI water datasets plus a real testbed. (c) Detection measured by recall; headline recall drop 0.68→0.12 while manipulating 4 of 82 WADI sensors, BATADAL accuracy 0.6→0.14, and the black-box attack transfers across detector architectures. (d) Replay is easy to flag whereas subset manipulation that respects learned correlations is not — fair evaluation must include partial-coverage, correlation-respecting concealment and must test cross-architecture transfer.

**[3] "No Need to Know Physics: Resilience of Process-based Model-free Anomaly Detection for ICS" / (ACSAC'22) "Assessing Model-free Anomaly Detection in ICS Against Generic Concealment Attacks." A. Erba, N.O. Tippenhauer. arXiv:2012.03586 (2020/2023); ACSAC 2022, pp. 412-426.**
URLs: https://arxiv.org/abs/2012.03586 ; https://dl.acm.org/doi/10.1145/3564625.3564633. Status: full text read (arXiv version).
(a) Attacker needs no knowledge of the process physics or the detector thresholds; can manipulate all or a subset of the readings the detector sees. (b) Model-free detectors — PASAD (SSA), invariant mining (Feng et al.), autoregressive+CUSUM (Urbina et al.), and an SVM pair detector (Chen et al.); SWaT and BATADAL. (c) Recall is the primary metric (lower = stealthier); most detectors collapse to near-zero recall, but the Chen et al. detector that combines spatial *and* temporal features stayed at recall 1.00 against several attacks — removing either feature family made it vulnerable; physical impact is explicitly out of scope. (d) Strong clean-data scores do not prove a detector learned the physics; evaluation should probe temporal + spatial + statistical consistency and note that public datasets lack concealment attacks.

**[4] "Adversarial Attacks on Time-Series Intrusion Detection for Industrial Control Systems." G. Zizzo, C. Hankin, S. Maffeis, K. Jones. IEEE TrustCom 2020 (arXiv:1911.04278).**
URL: https://arxiv.org/abs/1911.04278 — DOI 10.1109/TrustCom50675.2020.00121. Status: full text read.
(a) White-box access to the detector plus a model of the dynamics; attacker compromises as few sensors as possible and the underlying physical attack is assumed to proceed. (b) An LSTM forecasting detector with a sliding-window cumulative-sum rule; SWaT, in continuous-only (12 sensors) and mixed discrete/continuous (26 sensors) settings. (c) Success measured as how many real attacks could be hidden and how many sensors that required — on average 2.87 of 12 (continuous) and 3.74 of 26 (mixed) sensors; roughly 18/23 and 15/27 hidden attacks still transferred to a retrained detector. (d) Concealing ICS attacks needs more manipulation than image-domain evasion and depends on an accurate physical model and on unknown sensor noise — reporting the required access budget and transfer rate is more informative than a single detection number.

**[5] "Adversarial Attacks and Mitigation for Anomaly Detectors of Cyber-Physical Systems." Y. Jia, J. Wang, C.M. Poskitt, S. Chattopadhyay, J. Sun, Y. Chen. Int. J. Critical Infrastructure Protection 34:100452, 2021 (arXiv:2105.10707).** *(team anchor)*
URL: https://arxiv.org/abs/2105.10707 — DOI 10.1016/j.ijcip.2021.100452. Status: abstract only.
(a) Attacker aims to evade a neural-network detector and a rule/invariant checker simultaneously. (b) NN anomaly detectors plus rule checkers on two real critical-infrastructure testbeds (SWaT-class). (c) Reports classifier-accuracy drop of over 50% on average while the rule checkers still did not fire; also studies adversarial training as mitigation. (d) ICS detectors are often paired with invariant checks, so an honest evaluation must show an attack defeats *both* layers, and should test whether adversarial training recovers robustness.

**[6] "On Practical Realization of Evasion Attacks for Industrial Control Systems." A. Erba, A. Murillo, R. Taormina, S. Galelli, N.O. Tippenhauer. RICSS 2024 (best paper).** *(team anchor)*
URL: https://cispa.de/en/research/publications/84340 — DOI 10.1145/3689930.3695213. Status: abstract only.
(a) Maps attacker options by the position from which the evasion is mounted and the constraints each position imposes. (b) An ICS emulation environment with anomaly detection. (c) Reports that practical, setting-dependent constraints degrade attack performance relative to idealized data-only studies. (d) Evaluations run only on recorded datasets overstate attacker capability; benchmarks should model realization constraints (e.g. network effects) to be fair to the defender.

**[7] "Adversarial Sample Generation for Anomaly Detection in Industrial Control Systems." A. Mustafa, M.T. Khan, M.A. Umer, Z. Masood, C.M. Ahmed. MoVe4SPS '25 (CPS-IoT Week), 2025 (arXiv:2505.03120).**
URL: https://arxiv.org/abs/2505.03120 — DOI 10.1145/3735948.3736158. Status: abstract only.
(a) Considers ML-based IDS vulnerable to adversarial samples; used here mainly on the defender side (hardening via adversarial samples). (b) An IDS on the operational SWaT testbed. (c) Reports ~95% detection on unseen real attack data after the IDS is trained with the generated samples. (d) Supports adversarial-sample-augmented training as a robustness check and shows generalization to unseen attacks should be measured explicitly.

---

## 2. Poisoning / training-time attacks on online ICS detectors

**[8] "Poisoning Attacks on Cyber Attack Detectors for Industrial Control Systems." M. Kravchik, B. Biggio, A. Shabtai. ACM SAC 2021 (arXiv:2012.15740).**
URL: https://arxiv.org/abs/2012.15740 — DOI 10.1145/3412841.3441892. Status: full text read.
(a) White-box attacker controlling one or a few sensors, exploiting periodic retraining; cannot reach the protected PLC-SCADA link. (b) An undercomplete autoencoder detector; synthetic signals and seven SWaT sensor-spoofing attacks. (c) Measures how much manipulation (sample count / magnitude) is needed to make a later attack pass undetected; some attacks resisted at longer context windows, and the authors conclude ICS detectors are comparatively hard to poison because the required poisoning is long and conspicuous. (d) Online retraining is an attack surface; mitigations evaluated — lower thresholds, longer context windows, dual short/long detectors — cost little detection performance and raise poisoning cost, so they belong in a robustness checklist.

**[9] "Practical Evaluation of Poisoning Attacks on Online Anomaly Detectors in Industrial Control Systems." M. Kravchik, L. Demetrio, B. Biggio, A. Shabtai. Computers & Security 122:102901, 2022.**
URL: https://www.bgu.ac.il/researcher/asaf-shabtai/publications/326318327/ — DOI 10.1016/j.cose.2022.102901. Status: abstract only.
(a) Same retraining-exploitation threat model as [8]. (b) Autoencoder detectors on synthetic data, a real ICS testbed dataset, and a Tennessee-Eastman simulation. (c) Reports the general difficulty of poisoning dynamically controlled systems and studies generalization across NN parameters/architectures plus mitigations. (d) Confirms [8] at larger scale: closed-loop control makes poisoning harder, so poisoning robustness should be tested on dynamically controlled plants, not static data.

---

## 3. Robustness studies / benchmarks of learned time-series detectors

**[10] "Efficient Cyber Attacks Detection in Industrial Control Systems Using Lightweight Neural Networks and PCA." M. Kravchik, A. Shabtai. IEEE TDSC 19(4):2179-2197, 2022 (arXiv:1907.01216).**
URL: https://arxiv.org/abs/1907.01216 — DOI 10.1109/TDSC.2021.3050101. Status: full text read (robustness section).
(a) Worst-case white-box attacker who knows the detector's weights, bounded to valid sensor ranges. (b) 1D-CNN and autoencoder detectors; SWaT spoofed-sensor attacks (data-only). (c) Key finding is a constraint result: a single-feature detector could be evaded, but adding a second correlated feature or constraining the allowed deviation forced the attacker to abandon the intended physical effect. (d) The headline takeaway for defenders — "to evade detection the attacker must give up the physical impact" — is exactly the stealth-vs-impact trade-off a benchmark should quantify.

**[11] "Towards an Awareness of Time Series Anomaly Detection Models' Adversarial Vulnerability." S. Tariq, B.M. Le, S.S. Woo. ACM CIKM 2022, pp. 3534-3544 (arXiv:2208.11264).**
URL: https://arxiv.org/abs/2208.11264 — DOI 10.1145/3511808.3557073. Status: full text read.
(a) White-box and black-box (transfer) settings. (b) DNN/GNN detectors MSCRED, CLMPPCA (deployed at KARI), and MTAD-GAT (a GAT model); datasets MSL, SMAP, SMD, a private satellite-telemetry set, and synthetic power-plant data (no SWaT/WADI). (c) Reports large F1 drops (e.g. MTAD-GAT SMD 0.999→0.665) and argues raw scores/prediction errors reveal the effect better than thresholded F1; no physical consequence modeled. (d) Strong benchmark F1 can give a false sense of robustness; report score distributions, cover both white- and black-box, and do not infer deployability from clean metrics.

**[12] "Adversarial Attacks and Defenses in Fault Detection and Diagnosis: A Comprehensive Benchmark on the Tennessee Eastman Process." V. Pozdnyakov, A. Kovalenko, I. Makarov, M. Drobyshevskiy, K. Lukyanov. IEEE Open J. Industrial Electronics Society 5:428-440, 2024 (arXiv:2403.13502).**
URL: https://arxiv.org/abs/2403.13502 — DOI 10.1109/OJIES.2024.3401396. Status: abstract only.
(a) Benchmark spanning several attacker settings. (b) Three NN architectures, six adversarial attack families, five defenses; Tennessee-Eastman process. (c) Reports high vulnerability and wide variation in defense effectiveness, and proposes a combined defense. (d) A ready reference for a reproducible attack×defense matrix on a standard process plant — the kind of grid an executable benchmark should emit.

**[13] "A False Sense of Security? Revisiting the State of Machine Learning-Based Industrial Intrusion Detection." D. Kus, E. Wagner, J. Pennekamp, K. Wolsing, I.B. Fink, M. Dahlmanns, K. Wehrle, M. Henze. ACM CPSS 2022 (arXiv:2205.09199).**
URL: https://arxiv.org/abs/2205.09199 — DOI 10.1145/3494107.3522773. Status: abstract only.
(a) No adversary model; it is an evaluation-protocol critique (train on some attacks, test on unseen attacks). (b) Multiple published ML industrial-IDS approaches. (c) Detection of truly unseen attack types fell to 3.2%-14.7% for some attack classes. (d) Testing only on attack types seen in training inflates reported detection — unknown-attack evaluation is mandatory for fair comparison.

**[14] "A Methodology for Evaluating the Robustness of Anomaly Detectors to Adversarial Attacks in Industrial Scenarios." A.L. Perales Gómez, L. Fernández Maimó, F.J. García Clemente, J.A. Maroto Morales, A. Huertas Celdrán, G. Bovet. IEEE Access 10:124582-124594, 2022.**
URL: https://digitum.um.es/digitum/handle/10201/142730 — DOI 10.1109/ACCESS.2022.3224930. Status: abstract only (full abstract via OpenAlex).
(a) Evaluation methodology, not a new attack; uses auxiliary "support models" to check whether an adversarial sample is still anomalous. (b) LSTM vs. 1D-CNN detectors on the Tennessee-Eastman process. (c) Expresses robustness as the perturbation fraction needed to evade: ~0.6 for the LSTM vs. 1.11 for the 1D-CNN (CNN markedly more robust). (d) A robustness score must verify the adversarial sample still represents a real (damaging) attack — a large perturbation that turns the sample "normal" is not a successful evasion; this is a concrete validity check for an attacker-vs-detector harness.

**[15] "Fortifying Time Series: DTW-Certified Robust Anomaly Detection." S. Liu, T. Alpcan, C. Leckie, S. Erfani. NeurIPS 2025 (arXiv:2605.07690).**
URL: https://arxiv.org/abs/2605.07690 — DOI 10.48550/arXiv.2605.07690. Status: abstract only.
(a) Certified-defense setting against bounded adversarial perturbations. (b) Model-agnostic wrapper over pre-trained time-series detectors; datasets not named in the abstract (general time-series, industrial monitoring cited as motivation). (c) Reports up to 18.7% F1 improvement under distortion-aware (DTW) attacks vs. norm-based certified baselines; testing-time sampling overhead noted. (d) Argues ℓp-norm certificates miss temporal distortion — a benchmark that bounds attacker capability should consider time-warping distance, not only per-point norms.

---

## 4. Attacks on GNN / graph-based multivariate detectors

**[16] "Budgeted Indirect Adversarial Attack on Graph-Based Anomaly Detection in Sensor Networks." S. Xaviar, O. Ardakanian. arXiv:2509.17987, 2025 (v2 2026).**
URL: https://arxiv.org/abs/2509.17987 — DOI 10.48550/arXiv.2509.17987. Status: full text read.
(a) Grey-box: attacker knows the sensor graph but not the detector's weights/gradients; the target sensor is protected, so only a bounded number of other ("influencer") sensors can be touched. (b) GDN (Graph Deviation Network, AAAI 2021) and its extension TopoGDN; datasets SJVAir (41 nodes), SWaT (51), WADI (127). (c) Detection measured by F1, AUC-PR and a target-accuracy metric; reported average F1 drop ~50% for GDN and ~36% for TopoGDN (abstract and body give slightly different ranges, flagged below), WADI most robust; stealth rests only on an ℓ∞ bound and no physical consequence is measured. (d) The most directly relevant adversarial study of GDN: shows a protected-target, limited-sensor threat model is enough to degrade GDN, and that a topology-aware variant is harder to fool — both worth supporting as detector plug-ins and as a declared capability axis. *Caveat: the paper's own headline F1-drop figures are internally inconsistent (abstract vs. conclusion); treat the magnitude as approximate.*

---

## 5. Stealthy false-data injection vs. bad-data and ML detectors (power grids)

**[17] "False data injection attacks against state estimation in electric power grids." Y. Liu, P. Ning, M.K. Reiter. ACM CCS 2009, pp. 21-32 (journal: ACM TISSEC, 2011).**
URL: https://doi.org/10.1145/1653662.1653666 ; journal DOI 10.1145/1952982.1952995. Status: abstract only.
(a) Attacker who knows the grid configuration and can tamper with a set of meters (also constrained variants). (b) Residual-based bad-data detection in power-system state estimation; IEEE test systems (simulation). (c) Shows crafted injections can introduce arbitrary state errors without raising the residual detector — the seminal "undetectable FDI" result. (d) The origin of the stealthy-FDI threat model; any grid-detector benchmark must assume the classic residual check can be bypassed and evaluate against it.

**[18] "ConAML: Constrained Adversarial Machine Learning for Cyber-Physical Systems." J. Li, Y. Yang, J.S. Sun, K. Tomsovic, H. Qi. ACM AsiaCCS 2021 (arXiv:2003.05631).**
URL: https://arxiv.org/abs/2003.05631 — DOI 10.1145/3433210.3453085. Status: full text read.
(a) Primary setting is black-box (surrogate trained on similar data, no defender-model access); the attacker controls a subset of measurements and knows the linear physical constraints among them. (b) ML-based FDI detectors backed by residual bad-data detection in a power grid (IEEE 39-bus, MATPOWER) and an ML detector on SWaT flow sensors. (c) Detection accuracy driven very low (e.g. SWaT 1-2%) while staying within physical constraints, generated within a sampling period; more compromised sensors did not always help because they add constraints. (d) Establishes physically-constrained adversarial examples for CPS and a knowledge-constrained black-box baseline — the reference point for ConAML-style capabilities a benchmark should express.

**[19] "Joint Adversarial Example and False Data Injection Attacks for State Estimation in Power Systems." J. Tian, B. Wang, Z. Wang, K. Cao, J. Li, M. Ozay. IEEE Trans. Cybernetics 52(12):13699-13713, 2021.**
URL: https://doi.org/10.1109/TCYB.2021.3125345. Status: abstract only.
(a) Variants targeting conventional bad-data detectors, learning-based detectors, or both. (b) Residual bad-data detection plus deep-learning FDI detectors for state estimation. (c) Reports one variant evades both detector types and another evades only the DL detector, outperforming prior methods on evasion. (d) A detector benchmark should treat "evades the classical detector", "evades the ML detector", and "evades both" as distinct, separately reported outcomes.

**[20] "LESSON: Multi-Label Adversarial False Data Injection Attack for Deep Learning Locational Detection." J. Tian, C. Shen, B. Wang, X. Xia, M. Zhang, C. Lin, Q. Li. IEEE TDSC, 2024 (arXiv:2401.16001).**
URL: https://arxiv.org/abs/2401.16001 — DOI 10.1109/TDSC.2024.3353302. Status: full text read.
(a) White-box (knows grid and detector parameters; authors call it a worst-case bound); controls the attacked meters plus some extra meters; black-box left to future work. (b) Multi-label CNN locational detectors (identify *which* buses are attacked) on IEEE 14/30/118-bus DC state estimation. (c) Attack success rate plus perturbation-size metrics; near-100% success at small FDI scale (falls as scale grows), and robustness collapses only when the perturbation bound is made very tight. (d) Introduces the multi-label (localization) evaluation axis and shows success depends on the declared perturbation bound — benchmarks should report success as a function of that bound, not a single point.

**[21] "DeeBBAA: A benchmark Deep Black Box Adversarial Attack against Cyber-Physical Power Systems." A. Bhattacharjee, T.K. Saha, A. Verma, S. Mishra. arXiv:2303.09024, 2023.**
URL: https://arxiv.org/abs/2303.09024 — DOI 10.48550/arXiv.2303.09024. Status: abstract only.
(a) Black-box: targets AC state estimation of an unknown system using only historical data, injecting into a small subset of components. (b) Conventional and state-of-the-art attack detectors; IEEE 39- and 118-bus systems. (c) Reports evasion of many detectors with high probability while inducing large state-estimate errors. (d) A black-box, historical-data-only baseline for grids — useful as the low-knowledge end of a capability spectrum.

**[22] "Adversarial Attacks on Machine Learning-Based State Estimation in Power Distribution Systems." A. Afrin, O. Ardakanian. ACM e-Energy 2023, pp. 446-458.**
URL: https://doi.org/10.1145/3575813.3597352. Status: abstract only (full abstract via OpenAlex).
(a) Black-box evasion of ML-based distribution-system state estimation by perturbing real-time measurements. (b) ML DSSE models on a standard test distribution system (simulation). (c) Reports the attack stays largely unidentified and that the induced error propagates into a downstream voltage-control scheme — i.e. a consequence beyond the detector. (d) Shows why consequence must be traced into the downstream control action, not stopped at detector output; motivates a damage oracle.

**[23] "Adversarial Attacks on Machine Learning Cybersecurity Defences in Industrial Control Systems." E. Anthi, L. Williams, M. Rhode, P. Burnap, A. Wedgbury. J. Information Security and Applications 58:102717, 2021 (arXiv:2004.05005).**
URL: https://arxiv.org/abs/2004.05005 — DOI 10.1016/j.jisa.2020.102717. Status: abstract only.
(a) Attacker crafts adversarial samples against supervised classifiers (power-system IDS). (b) Random Forest and J48 classifiers on an authentic power-system dataset. (c) Accuracy fell 16 and 20 percentage points respectively; adversarial training restored accuracy. (d) Even classical (non-deep) ICS classifiers are evadable and recover under adversarial training — a baseline comparison point and a defense to include.

**[24] "Towards Adversarial-Resilient Deep Neural Networks for False Data Injection Attack Detection in Power Grids." J. Li, Y. Yang, J.S. Sun, K. Tomsovic, H. Qi. IEEE ICCCN 2023 (arXiv:2102.09057).**
URL: https://arxiv.org/abs/2102.09057 — DOI 10.48550/arXiv.2102.09057. Status: abstract only.
(a) Defense paper assuming adversarial measurements against FDI detectors. (b) DNN FDI detectors on an IEEE standard power system. (c) Reports the defense substantially reduces adversarial-attack effectiveness with little loss of clean detection performance. (d) A concrete robust-detector baseline whose threat model (adversarial measurements on top of FDI) a benchmark should be able to reproduce.

---

## 6. Attacks that couple evasion with real physical impact / consequence modeling

**[25] "SAGE: Stealthy Attack Generation in cyber-physical systems." M. Biehler, Z. Zhong, J. Shi. IISE Transactions 56(1):54-68, 2024 (arXiv:2106.09905).**
URL: https://doi.org/10.1080/24725854.2023.2184004 — arXiv https://arxiv.org/abs/2106.09905. Status: abstract only (full-text PDF was access-restricted; abstract and journal metadata verified).
(a) Insider attacker with full knowledge of the system configuration, injecting through inputs and/or outputs. (b) Evaluated against several anomaly-detection algorithms across three case studies; respects physical constraints. (c) The stated objective explicitly balances four goals — maximize damage, avoid detection, minimize cost, obey physics — and reports severe damage while changing control signals only minimally. (d) The closest published analogue to the team's attacker objective; its four-goal objective and its intended use as a cyber-risk-assessment tool are a direct design reference (note: single-plant, simulated).

**[26] "Baiting AI: Deceptive Adversary Against AI-Protected Industrial Infrastructures." A. Pasikhani, P. Gope, Y. Yang, S. Mehnaz, B. Sikdar. arXiv:2601.08481, 2026 (also cited as to appear, IEEE TDSC).**
URL: https://arxiv.org/abs/2601.08481 — DOI 10.48550/arXiv.2601.08481. Status: full text read (partial, long paper). *(overlaps topic B)*
(a) Black-box primary setting (grey-box and white-box also reported); attacker sits on the field network and observes process I/O, no detector-logit access in the grey-box case. (b) DNN detectors (DenseNet, CNN, ResNet, LSTM, Transformer) on a custom three-tank rig and Factory I/O scenes (not SWaT). (c) Reports a "Stealth Score" (1 minus weighted detector recall) *and* separate physical-impact metrics — throughput, defect/quality rate, cycles/min as a wear surrogate, setpoint inaccuracy (~3% stealthy vs. ~9% aggressive); recall reductions ~17-28% black-box up to ~99% white-box. (d) Best current example of reporting stealth and physical consequence as separate axes, comparing a learned adversary against simple non-learning baselines, and sweeping across knowledge settings — exactly the reporting discipline to copy. Flags that stealth figures are only as good as the detector set used to measure them.

**[27] "Adversarial Regression for Detecting Attacks in Cyber-Physical Systems." A. Ghafouri, Y. Vorobeychik, X. Koutsoukos. IJCAI 2018, pp. 3769-3775 (arXiv:1804.11022).**
URL: https://doi.org/10.24963/ijcai.2018/524 — arXiv https://arxiv.org/abs/1804.11022. Status: full text read.
(a) Worst-case omniscient attacker (knows the system and all detectors) compromising a bounded number of sensors; every detector residual must stay under threshold. (b) Per-sensor regression detectors (linear, neural, ensemble); Tennessee-Eastman process, 5 critical sensors. (c) Damage measured as accumulated deviation of a critical variable; false alarms counted separately; stealthy attacks drove reactor pressure past its 3000 kPa safety limit, and NN/ensemble detectors were often *more* vulnerable than linear regression. (d) Frames detector threshold design as a defender-attacker (Stackelberg) game and reports resilient thresholds that cut impact with no extra false alarms — a template for the consequence-vs-false-alarm trade-off and for measuring impact as deviation of a physical variable.

**[28] "Out of Control: Stealthy Attacks Against Robotic Vehicles Protected by Control-based Techniques." P. Dash, M. Karimibiuki, K. Pattabiraman. ACSAC 2019 (extended in ACM DTRAP 2020).**
URL: https://www.usenix.org/... / https://acsac.org/2019/program/final/s271.html — DOI 10.1145/3359789.3359847. Status: abstract only (program + abstract verified; PDF access-restricted).
(a) Attacker who injects on sensor/actuator channels and stays under the detector's thresholds. (b) Control-invariant / EKF-based detectors on ArduPilot simulation and a real drone and rover. (c) Impact measured as mission deviation (crash / off-course); the control-based detectors could not catch the stealthy attacks. (d) Physical-invariant/EKF detectors are evadable by small accumulating deviations — a benchmark for such detectors must include slow-drift stealthy attacks and measure mission-level consequence.

**[29] "Vulnerabilities of cyber-physical systems to stale data: Determining the optimal time to launch attacks." M. Krotofil, A. Cárdenas, J. Larsen, D. Gollmann. Int. J. Critical Infrastructure Protection 7(4):213-232, 2014.**
URL: https://doi.org/10.1016/j.ijcip.2014.10.003. Status: metadata only (keywords confirmed; no abstract index).
(a) Attacker who can observe a signal and cause denial of service (force the controller to act on stale data). (b) Tennessee-Eastman process. (c) Key finding is that *timing* governs impact: the same DoS does little at the wrong moment and drives the process unsafe at the right moment. (d) Consequence depends on *when* an attack lands, so a damage oracle should be evaluated over attack timing, not just attack type.

---

## 7. Control-theoretic threat models & impact bounds (for declaring capabilities)

**[30] "A Secure Control Framework for Resource-Limited Adversaries." A. Teixeira, I. Shames, H. Sandberg, K.H. Johansson. Automatica 51:135-148, 2015 (arXiv:1212.0226).**
URL: https://arxiv.org/abs/1212.0226 — DOI 10.1016/j.automatica.2014.10.067. Status: abstract only.
(a) Defines an attack space along three adversary resources — model knowledge, disclosure (what can be read), and disruption (what can be altered). (b) Networked control architecture; quadruple-tank process over a wireless network. (c) Places DoS, replay, zero-dynamics and bias-injection attacks in one framework and characterizes impact via safe sets. (d) The canonical capability taxonomy to adopt when declaring and varying attacker capabilities one at a time.

**[31] "Reachable Sets of Hidden CPS Sensor Attacks: Analysis and Synthesis Tools." C. Murguia, N. van de Wouw, J. Ruths. IFAC-PapersOnLine 50(1):2088-2094, 2017 (related arXiv:1710.06967).**
URL: https://doi.org/10.1016/j.ifacol.2017.08.528 — arXiv https://arxiv.org/abs/1710.06967. Status: abstract only.
(a) Attacker constrained to keep a model-based detector's alarm rate at its attack-free false-alarm rate ("hidden"). (b) LTI stochastic systems with model-based (CUSUM/chi-squared-style) detectors. (c) Provides formal outer bounds on the state deviation a hidden attacker can induce, and shows the bound can be shrunk by detector/observer redesign. (d) Gives a principled "maximum consequence while undetected" quantity — the analytic counterpart of an empirical impact-before-alarm metric.

**[32] "Secure control against replay attacks." Y. Mo, B. Sinopoli. Allerton 2009, pp. 911-918.**
URL: https://doi.org/10.1109/ALLERTON.2009.5394956. Status: abstract only (OpenAlex).
(a) Attacker who records and replays sensor readings; need not know the dynamics. (b) LTI-Gaussian system under LQG control with a chi-squared failure detector. (c) Gives feasibility conditions for replay and a watermarking countermeasure that guarantees a target detection probability at a fixed false-alarm rate, trading control performance. (d) The seminal replay/watermarking threat model and the explicit detection-vs-control-cost trade-off a benchmark may need to represent.

**[33] "Attacks against process control systems: risk assessment, detection, and response." A. Cárdenas, S. Amin, Z.-S. Lin, Y.-L. Huang, C.-Y. Huang, S. Sastry. ACM AsiaCCS 2011, pp. 355-366.**
URL: https://doi.org/10.1145/1966913.1966959. Status: abstract only.
(a) Models stealthy sensor attacks against a physics-aware detector. (b) Tennessee-Eastman-based process control. (c) Uses knowledge of the physical process to catch behavior-changing attacks, analyzes stealthy attacks, and checks that automatic response does not itself drive the plant unsafe. (d) Foundational physics-based-detection paper; its "verify the response is safe" point is relevant to any closed-loop benchmark.

**[34] "A Survey of Physics-Based Attack Detection in Cyber-Physical Systems." J. Giraldo, D. Urbina, A. Cárdenas, J. Valente, M. Faisal, J. Ruths, N.O. Tippenhauer, H. Sandberg, R. Candell. ACM Computing Surveys 51(4):76, 2018.**
URL: https://doi.org/10.1145/3203245. Status: abstract only.
(a) Survey; proposes a unified taxonomy of physics-based detectors and (in the companion NIST report) an adversary model and an evaluation metric based on the false-alarm-vs-undetected-impact trade-off. (b) Reviews water-treatment, power-grid and operational datasets. (c) Not an attack; organizes detectors and their evaluation. (d) The reference taxonomy and the false-alarm-vs-impact metric to align the benchmark's reporting with.

---

## 8. Cross-domain methodology (why fair evaluation is hard)

**[35] "Mimicry attacks on host-based intrusion detection systems." D. Wagner, P. Soto. ACM CCS 2002, pp. 255-264.**
URL: https://doi.org/10.1145/586110.586145. Status: abstract only.
(a) Sophisticated attacker who cloaks an intrusion to look normal to the IDS. (b) Host-based anomaly IDS (e.g. system-call models). (c) Introduces mimicry and a framework for evaluating an IDS against it; breaks a published IDS. (d) The origin of "mimicry/evasion" evaluation — a detector's security must be judged against an adversary who deliberately imitates normal behavior, not only against raw attacks.

**[36] "Intriguing Properties of Adversarial ML Attacks in the Problem Space." F. Pierazzi, F. Pendlebury, J. Cortellazzi, L. Cavallaro. IEEE S&P 2020, pp. 1332-1349.**
URL: https://doi.org/10.1109/SP40000.2020.00073. Status: abstract only.
(a) Formalizes problem-space (real-object) evasion. (b) Android-malware classifiers (cross-domain, not ICS). (c) States constraints an evasive real object must satisfy — allowed transformations, preserved semantics, no artifacts, plausibility. (d) The constraint vocabulary that makes a CPS attack "physically plausible" maps directly onto these problem-space constraints; a useful checklist for validity.

**[37] "On Adaptive Attacks to Adversarial Example Defenses." F. Tramèr, N. Carlini, W. Brendel, A. Madry. NeurIPS 2020.**
URL: https://papers.nips.cc/paper/2020/hash/11f38f8ecd71867b42433548d1078e38-Abstract.html. Status: abstract only.
(a) Methodology paper on evaluating defenses with adaptive attacks. (b) 13 published defenses (image domain). (c) All 13 were circumvented despite the authors' own adaptive evaluations; argues adaptive attacks must be tuned per defense and cannot be fully automated. (d) A defense that survives one fixed attack is not robust — a detector benchmark must apply attacks adapted to each detector, or its robustness claims are unsound.

**[38] "'Real Attackers Don't Compute Gradients': Bridging the Gap Between Adversarial ML Research and Practice." G. Apruzzese, H.S. Anderson, S. Dambra, D. Freeman, F. Pierazzi, K.A. Roundy. IEEE SaTML 2023, pp. 339-364 (arXiv:2212.14315).**
URL: https://arxiv.org/abs/2212.14315 — DOI 10.48550/arXiv.2212.14315. Status: abstract only.
(a) Position paper on threat-model realism across security ML. (b) Three real-world case studies + a review of adversarial-ML papers at top venues. (c) Argues real attackers favor simple tactics, so idealized white-box gradient attacks can mis-rank risk; calls for precise, cost-driven threat modeling. (d) Motivates declaring realistic, cost-bounded capabilities and reporting black-box / low-effort attackers alongside worst-case ones.

---

## 9. Implications for evaluating detectors fairly (and for the benchmark)

**Metrics.**
- Report recall/TPR under heavy class imbalance, not accuracy, and report false-positive-rate shifts, because concealment can change the classification of later time steps ([3], [4]). CIKM'22 [11] adds: also report raw score / prediction-error distributions, since thresholded F1 hides the effect.
- Separate the detector's score from the decision/alarm rule, and calibrate alarms independently — strong score ranking does not guarantee a normal-calibrated threshold keeps its nominal FPR (residual-diagnostic line of work; see unverified lead on 2608.02821).
- Report **consequence and alarm as separate axes**: impact-before-alarm, i.e. a stealth metric *and* physical-impact metrics (throughput/quality/wear or deviation of a critical variable) measured together ([26], [27], [10]). The analytic counterpart is the hidden-attack reachable set / maximum deviation while undetected ([31]).
- Trace consequence into the downstream control action, not only detector output ([22]); and evaluate over attack *timing*, since impact is timing-dependent ([29]).

**Threat-model declaration.**
- Declare knowledge and access explicitly and vary them one at a time along the Teixeira axes — model knowledge, disclosure, disruption ([30]). Report results for white-box, grey-box and black-box, since even minimal knowledge changes outcomes ([26], [11], [18]).
- Report attacker *access budget* (how many / which sensors, bounded or not) as part of the result, not a footnote ([2], [4], [16], [20]); for grids, report success as a function of the declared perturbation bound ([20]).
- Prefer realistic, cost-bounded capabilities alongside worst-case ones; worst-case omniscient numbers can mis-rank real risk ([38]).

**Physical plausibility / validity checks.**
- Constrain attacks to a subset of signals that preserves learned correlations; naive replay over few signals is trivially caught and is not a fair strong baseline ([2], [3]). Map plausibility onto problem-space constraints: allowed transformations, preserved semantics, no artifacts ([36]).
- Validate that an "evasion" is still a *damaging* attack: a perturbation large enough to look normal is not a success. Use auxiliary/support models or the damage oracle to confirm the sample remains anomalous and impactful ([14], [10]).

**Transfer and robustness checks.**
- Test cross-architecture transfer of black-box attacks (autoencoder/LSTM/CNN/GNN) ([2], [11]) and transfer to retrained detectors ([4]).
- Test on attack types held out of training, not only on attacks seen in training ([13]).
- Apply adaptive, per-detector attacks; a detector surviving one fixed attack proves little ([37]). Include adversarial-training and physics-aware detectors as defender baselines ([5], [23], [24]), and consider distortion-aware (DTW) rather than only ℓp bounds for time series ([15]).

**Pitfalls the literature reports.**
- Over-claiming ("drops to 0%") vs. the actual tables; and internally inconsistent headline numbers — verify against the body ([11], [16]).
- Public ICS datasets contain few/no concealment attacks, so detectors can look strong yet be fragile ([3], [13]).
- Strong clean-data scores do not prove the detector learned the physics ([3]).
- Re-implementations are unreliable and thresholds are sometimes estimated from figures — reproducibility is a first-class concern ([3], [38]).
- Simulation / data-only results overstate attacker capability relative to a real realization ([6], and the simulated-only caveats in [1], [8], [25]).
- Online retraining and closed-loop control cut both ways: control feedback makes some attacks (poisoning) harder, which should be evaluated on dynamically controlled plants, not static traces ([8], [9]).

---

## 10. Unverified leads (not opened / not fully confirmed — do not cite without checking)

- **Tariq & Woo, "Evaluating the Robustness of Time Series Anomaly and Intrusion Detection Methods against Adversarial Attacks."** Seen only via PapersWithCode/sotaverified listings; venue and details not confirmed. Likely closely related to [11].
- **"Can't Boil This Frog: Robustness of Online-Trained Autoencoder-Based Anomaly Detectors to Adversarial Poisoning Attacks."** M. Kravchik et al., arXiv:2002.02741. Abstract seen only in search snippets; not opened directly. Reportedly argues ICS autoencoder detectors are comparatively robust to poisoning (consistent with [8]/[9]).
- **Yaakoub (University of M'sila) thesis** evaluating GDN and MTAD-GAT adversarial robustness on an IoT/smart-home dataset under black/grey/white-box settings. Repository item only; a thesis, not peer-reviewed; smart-home not ICS.
- **Sayghe, Zhao, Konstantinou, "Evasion attacks with adversarial deep learning against power system state estimation."** Referenced inside a dissertation TOC; no standalone landing page located. Venue/year unconfirmed.
- **Tian et al., "ADMM-Based Adversarial False Data Injection Attacks Against Multi-Label Locational Detection."** Follow-up to [20]; record seen, not opened.
- **"What the Detector Can See / Where Does Detection Fail?" (arXiv:2608.02821, Shi, Xiang, Zhang, Fu, 2026).** Verified as a residual-diagnostic evaluation workflow over SWaT/WADI/HAI (useful for the score-vs-alarm separation point in §9), but it does **not** cover adversarial/concealment attacks, so it is listed here rather than in the main bibliography.
- **US Patent 12,073,318** — DRL to generate signals that fool an RNN detector (anomaly score as reward). Patent, not a scholarly paper; relevant to topic B.
- **AttackLLM (arXiv:2504.04187, C.M. Ahmed, 2025)** — LLM-based attack-pattern generation for ICS; abstract verified but it is attack *generation* for test suites, closer to topic B than to detector evasion.
- **Afrin & Ardakanian e-Energy'24 "On Brittleness of Data-Driven DSSE to Targeted Attacks"** and their feature-attribution detection paper — follow-ups to [22]; abstracts seen in search, not opened.
