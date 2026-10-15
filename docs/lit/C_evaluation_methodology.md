# Topic C: Evaluating CPS/ICS anomaly detectors and attack results rigorously

Literature survey, compiled 2026-10-15, for the executable CPS anomaly-detection benchmark (simulated plants
with a damage oracle, plug-in detectors such as GDN, and an AI attacker that maximises damage before the first
alarm). Urbina et al., CCS 2016, is taken as known and is used only as an anchor in the checklist.

**How entries were verified.** For every entry I opened a primary page: the arXiv abstract page, the publisher or
proceedings page (AAAI OJS, PVLDB, NeurIPS proceedings, USENIX, ACSAC program), the authors' or institution's
copy of the PDF, or, where ACM DL, IEEE Xplore, Springer and ASCE blocked automated access (403 or login
redirect), the OpenAlex record for the DOI plus a check that the DOI resolves. DBLP was behind bot protection.
- **full text read**: I extracted the PDF text and read the relevant sections. This does not mean every page.
- **abstract only**: only the abstract and metadata were read.
- **metadata only**: no abstract was available.

Bracketed numbers [n] in section 2 refer to entries in section 1.

---

## 1. Annotated bibliography (30 entries)

### A. Time-series anomaly-detection (TSAD) benchmark flaws and metrics

**[1] R. Wu, E. J. Keogh. "Current Time Series Anomaly Detection Benchmarks are Flawed and are Creating the
Illusion of Progress." IEEE TKDE 35(3):2421-2429, 2023 (early access 2021). DOI 10.1109/TKDE.2021.3112126.
Extended abstract at ICDE 2022.**
URL: https://arxiv.org/abs/2009.13807. Verified: arXiv page, and the DOI resolves to IEEE Xplore doc 9537291
(the OpenAlex record matches). Volume and pages come from a DBLP listing seen through search. **Full text read.**
- Finds that most series in Yahoo, Numenta, NASA (SMAP/MSL) and OMNI/SMD have at least one of four flaws:
  - *triviality*: the series can be solved by a one-line MATLAB rule. 316 of 367 Yahoo series (86.1%) are.
  - *unrealistic anomaly density*
  - *mislabeled ground truth*
  - *run-to-failure bias*: anomalies sit at the end of the series, so "flag the last point" scores well.
- Recommends abandoning these archives, ideally having exactly one anomaly per test series, plotting the data,
  and stating the conditions (invariances) under which a method should work.
- *Implication:* our one-attack-per-episode design follows their advice. We must also randomise attack onset
  time, so that "late in the episode" is not a cue. We should publish one-liner and threshold baselines and show
  that the attacks the AI finds are not trivially detectable. If MinMax catches everything, the scenario adds
  nothing.

**[2] S. Kim, K. Choi, H.-S. Choi, B. Lee, S. Yoon. "Towards a Rigorous Evaluation of Time-Series Anomaly
Detection." AAAI 2022, 36(7):7194-7201. DOI 10.1609/aaai.v36i7.20680.**
URL: https://ojs.aaai.org/index.php/AAAI/article/view/20680 (arXiv 2109.05257). Verified: AAAI OJS page.
**Full text read.**
- With point adjustment (PA), a uniformly random anomaly score overturns most state-of-the-art methods on SWaT,
  WADI, MSL and SMAP. SMD is the exception: its anomaly segments are short and its anomaly ratio low, which
  limits how much PA can inflate F1. PA-F1 is essentially uncorrelated with plain F1: on SWaT, Pearson r = -0.59 and
  Kendall tau = 0.07.
- Even without PA, an untrained LSTM encoder-decoder, or simply using the raw input as the score, matches most
  published methods. GDN was the only method that beat these baselines on every dataset.
- They propose PA%K: credit a whole segment only if at least K% of it is detected, and report the area under
  F1 over K = 0..100. They note that all reported thresholds, theirs included, were the best-F1 thresholds
  picked on the test set.
- *Implication:* never use PA-F1 as a headline number. Add a random-score baseline and an
  untrained-model/raw-input baseline. Treat best-on-test thresholds as an oracle upper bound, not a deployable
  result. The result supports GDN as a reasonable first detector, but its advantage has to be shown with CIs
  across seeds.

**[3] N. Tatbul, T. J. Lee, S. Zdonik, M. Alam, J. Gottschlich. "Precision and Recall for Time Series."
NeurIPS 2018 (Advances in NeurIPS 31).**
URL: https://proceedings.neurips.cc/paper/2018/hash/8f468c873a32bb0619eaeb2050ba45d1-Abstract.html
(arXiv 1803.03639). Verified: NeurIPS proceedings page and arXiv page. **Abstract only.** The details of the
reward terms are also summarised in TimeSeAD [7].
- Range-based precision and recall built from an existence reward (was the range hit at all), an overlap reward
  with a cardinality term (one prediction or many fragments) and a positional bias function (front-end,
  back-end, flat). The framework is tunable to the domain.
- TimeSeAD [7] shows that the recommended default parameters make the recall non-monotone in the threshold.
- *Implication:* a front-end bias encodes "early detection matters", which matches our damage-before-first-alarm
  objective. Fix and publish the parameters before running experiments, and prefer a recall-consistent variant
  [7].

**[4] W. Hwang, J.-H. Yun, J. Kim, H. C. Kim. "Time-Series Aware Precision and Recall for Anomaly Detection"
(TaPR). CIKM 2019, pp. 2241-2244. DOI 10.1145/3357384.3358118. With: W. Hwang, J.-H. Yun, J. Kim, B. G. Min.
"Do you know existing accuracy metrics overrate time-series anomaly detections?" (eTaPR). ACM SAC 2022,
pp. 403-412. DOI 10.1145/3477314.3507024.**
URLs: https://api.openalex.org/works/doi:10.1145/3477314.3507024 and https://github.com/saurf4ng/TaPR.
Verified: OpenAlex records for both DOIs and the TaPR repository README (ACM DL blocked).
**Abstract only.**
- TaPR scores how many anomalies were detected and how precisely each was localised. It gives reduced credit to
  ambiguously labelled "normal" points next to an anomaly; the README exposes a delta parameter for this
  "subsequent" scoring.
- eTaPR further penalises long incorrect predictions and predictions unrelated to any anomaly. It was the
  official metric of the HAICon competitions, whose organisers fixed its parameters in advance [24].
- *Implication:* this is direct precedent for treating the post-attack recovery tail as an ambiguous or
  don't-care zone rather than as false positives. Fix metric parameters before seeing results, as HAICon did.

**[5] A. Huet, J. M. Navarro, D. Rossi. "Local Evaluation of Time Series Anomaly Detection Algorithms."
KDD 2022, pp. 635-645. DOI 10.1145/3534678.3539339.**
URL: https://arxiv.org/abs/2206.13167. Verified: arXiv page (journal-ref is KDD 2022) and OpenAlex.
**Abstract only.**
- Shows that an adversarial predictor can reach high precision and recall under existing event-based metrics on
  almost any dataset.
- Proposes parameter-free "affiliation" precision and recall, based on the temporal distance between each
  ground-truth event and the predictions. Scores are normalised against a random predictor and computed locally
  per event, so they can be inspected.
- *Implication:* event metrics can be gamed. Report every score against a random-alarm baseline with the same
  alarm rate, and never let the AI attacker or detector tuning optimise a metric that is known to be gameable.

**[6] J. Paparrizos, P. Boniol, T. Palpanas, R. S. Tsay, A. Elmore, M. J. Franklin. "Volume Under the Surface:
A New Accuracy Evaluation Measure for Time-Series Anomaly Detection." PVLDB 15(11):2774-2787, 2022.
DOI 10.14778/3551793.3551830.**
URL: https://www.vldb.org/pvldb/vol15/p2774-paparrizos.pdf. Verified: PVLDB PDF. **Full text read.**
- Stress-tests nine measures against lag, noise and the ratio of normal to anomalous points. Threshold-based
  P/R/F are the least robust; AUC-ROC and AUC-PR are more robust but treat points as independent.
- Proposes Range-AUC, which adds a buffer region at anomaly borders, and VUS (Volume Under the Surface), which
  integrates Range-AUC over buffer widths and so needs no parameters.
- *Implication:* report VUS-PR, or at least Range-AUC-PR, as a threshold-free measure of detector quality,
  separately from the operational metrics. The buffer naturally tolerates the physical lag between an attack
  starting and its effects appearing in sensors.

**[7] D. Wagner, T. Michels, F. C. F. Schulz, A. Nair, M. Rudolph, M. Kloft. "TimeSeAD: Benchmarking Deep
Multivariate Time-Series Anomaly Detection." TMLR, 04/2023 (OpenReview id iMmsCI0JsS).**
URL: https://ml.cs.rptu.de/publications/2023/TimeSeAD.pdf. Verified: authors' PDF with the TMLR header.
**Full text read.**
- Finds that SWaT and WADI are highly unreliable: the distribution shifts drastically in the second half of the
  test set, attacks have delayed and long-term effects, some anomalies are extremely long (one SWaT anomaly is
  about 36,000 steps), some features are constant (backup actuators), and anomaly density is high (above 10% for
  every dataset studied except WADI).
- Finds that SMAP has positional bias. Recommends SMD and Exathlon over SWaT, WADI, SMAP and MSL.
- Proposes a recall-consistent time-series recall, i.e. recall that is monotone in the threshold.
- Protocol: split the labelled data into validation and test, use 5-fold cross-validation and drop the folds
  next to the validation fold, and use a grid-search budget that is equal in compute (about 48 h) per method.
- A per-feature "distance from the training mean" baseline rivals deep methods on several SWaT features.
- *Implication:* the GDN finding that post-attack recovery counts as false alarms is a documented flaw of
  SWaT/WADI. Our episodic resets with oracle labels fix it, and we can cite this paper as the justification.
  Use the adjacent-fold exclusion and an equal compute budget wherever detector hyperparameters are tuned.

**[8] S. Sørbø, M. Ruocco. "Navigating the metric maze: a taxonomy of evaluation metrics for anomaly detection
in time series." Data Mining and Knowledge Discovery 38, 2023/2024. DOI 10.1007/s10618-023-00988-8.**
URL: https://arxiv.org/abs/2303.01272. Verified: arXiv page and SINTEF publication record. **Abstract only.**
- A taxonomy of 20 TSAD metrics by how they are calculated, with stated properties, case studies and
  experiments. The authors conclude that the metric must follow the requirements of the task.
- *Implication:* in the paper, justify each reported metric by the property it captures (event counting, early
  detection, false-alarm rate) rather than by convention. A reviewer-facing table "metric -> property ->
  why it is needed" is cheap insurance.

### B. ICS-specific critiques and evaluation frameworks

**[9] D. Kus, E. Wagner, J. Pennekamp, K. Wolsing, I. B. Fink, M. Dahlmanns, K. Wehrle, M. Henze.
"A False Sense of Security? Revisiting the State of Machine Learning-Based Industrial Intrusion Detection."
ACM CPSS 2022. DOI 10.1145/3494107.3522773.**
URL: https://arxiv.org/abs/2205.09199. Verified: arXiv page. **Full text read.**
- ML-based industrial IDS trained on benign plus attack data and tested on the same attack types report
  detection rates of 99% or more.
- When attacks or whole attack categories are left out of training one at a time (gas-pipeline dataset), the
  detection rate for some unseen attack types falls to 3.2-14.7%. What does get detected mostly overlaps with
  trained attacks. Randomly sampled test sets therefore hide the failure to generalise.
- *Implication:* an AI attacker is out-of-distribution for the detector by construction, which is the point of
  the benchmark. Any detector, threshold or ensemble that is tuned with attack data must be tuned on held-out
  attack families, and results should be reported per attack family or per capability.

**[10] K. Wolsing, L. Thiemt, C. van Sloun, E. Wagner, K. Wehrle, M. Henze. "Can Industrial Intrusion Detection
Be SIMPLE?" ESORICS 2022, LNCS 13556, pp. 574-594. DOI 10.1007/978-3-031-17143-7_28.**
URL: https://www.spice.rwth-aachen.de/assets/pdf/wolsing2022simple.pdf. Verified: authors' PDF and OpenAlex.
**Full text read.**
- Surveys 70 industrial IDS papers; 63 of them evaluate on SWaT. Many dataset attacks are not stealthy.
- Four simple detectors, all built on IPAL [13]: MinMax (range check), Gradient (rate of change), Steadytime
  (flat lines) and Histogram (fluctuation patterns). Combined, they detect 75% (27 of 36) of SWaT attacks, on par
  with complex methods. They were also tested on WADI, WDT and HAI.
- Reports alarm-level metrics: percentage of attacks detected, true-positive alarms, false-positive alarms, and
  a penalty score for alarm overshoot. Notes that point metrics ignore the stabilisation time a process needs
  after an attack.
- *Implication:* use these four detectors as mandatory baselines. Report alarm-level counts. The claim that
  post-attack stabilisation should not count as false positives is directly citable.

**[11] C. Fung, S. Srinarasi, K. Lucas, H. B. Phee, L. Bauer. "Perspectives from a Comprehensive Evaluation of
Reconstruction-based Anomaly Detection in Industrial Control Systems." ESORICS 2022, LNCS, pp. 493-513.
DOI 10.1007/978-3-031-17143-7_24.**
URL: https://users.ece.cmu.edu/~lbauer/papers/2022/esorics2022-ics-anomaly-detection.pdf. Verified: authors'
PDF and OpenAlex. **Full text read.**
- On BATADAL, SWaT and WADI, the choice of model architecture and hyperparameters matters little, and published
  models are often larger than needed.
- Point-F1 is a poor fit: it weighs false positives and missed detections equally, favours long attacks,
  ignores when within an attack the detection occurs, and rewards detecting every timestep. Tuning with
  range-based F metrics changes which detectors look best.
- Protocol: the threshold is a percentile of the error on held-out benign validation data (e.g. the 99.5th),
  plus a w-consecutive-window rule. Detection hyperparameters are tuned on the first contiguous 30% of the
  attack data, which simulates unseen attacks. The full optimisation is repeated with 3 seeds for CNNs and LSTMs and 5
  for autoencoders. With early stopping and shuffled benign data, the CNN and LSTM point-F1 spread across seeds
  stays below 0.05.
- *Implication:* calibrate thresholds on benign validation episodes, never on test attacks. Tune with a metric
  that matches the objective. Report the spread across seeds. If our GDN seed spread is far above Fung's 0.05,
  look first at early stopping and data shuffling.

**[12] F. Turrin, A. Erba, N. O. Tippenhauer, M. Conti. "A Statistical Analysis Framework for ICS Process
Datasets." CPSIoTSec 2020 (CCS workshop). DOI 10.1145/3411498.3419961.**
URL: https://cispa.de/en/research/publications/53394-a-statistical-analysis-framework-for-ics-process-datasets.
Verified: CISPA publication page; the DOI resolves to the ACM DL. **Abstract only.**
- A framework that tests whether a dataset has the properties detectors assume, such as stable (possibly
  state-dependent) sensor distributions in normal operation, and hence whether a detector can be expected to
  work.
- Applied to three datasets, it finds large differences in actuator and sensor behaviour between training and
  test sets, which explains recall below 70% on some datasets.
- *Implication:* run these checks on our own generated data, comparing clean training episodes with clean test
  episodes. By construction they should match; any shift is a simulator or scenario bug, not something the
  detectors should be blamed for.

**[13] K. Wolsing, E. Wagner, A. Saillard, M. Henze. "IPAL: Breaking up Silos of Protocol-dependent and
Domain-specific Industrial Intrusion Detection Systems." RAID 2022, pp. 510-525. DOI 10.1145/3545948.3545968.**
URL: https://arxiv.org/abs/2111.03438. Verified: arXiv page (journal-ref is RAID 2022). **Abstract only.**
- Surveys 53 industrial IDSs and introduces an industrial protocol abstraction layer that decouples detection
  from protocols and domains. A reproducibility study and a transfer study show that approaches are not
  inherently tied to one domain.
- *Implication:* if our MQTT/process logs can be exported in IPAL format, published IPAL detectors (including
  the SIMPLE ones [10]) can be plugged in as baselines at low cost, and other groups can run our episodes.

**[14] J. Giraldo, D. Urbina, A. Cárdenas, J. Valente, M. Faisal, J. Ruths, N. O. Tippenhauer, H. Sandberg,
R. Candell. "A Survey of Physics-Based Attack Detection in Cyber-Physical Systems." ACM Computing Surveys
51(4), 2018. DOI 10.1145/3203245.**
URL: https://api.openalex.org/works/doi:10.1145/3203245. Verified: OpenAlex record (ACM DL blocked).
**Abstract only.**
- A unified taxonomy of physics-based (time-series model) attack detection in ICS that is used to expose
  limitations and open challenges. It comes from the same group as Urbina et al. (CCS 2016), whose metric is
  impact versus false-alarm budget.
- *Implication:* use its taxonomy to classify our plug-in detectors and attacker models, so reviewers from the
  CPS-security community can place the benchmark.

**[15] D. Arp, E. Quiring, F. Pendlebury, A. Warnecke, F. Pierazzi, C. Wressnegger, L. Cavallaro, K. Rieck.
"Dos and Don'ts of Machine Learning in Computer Security." USENIX Security 2022, pp. 3971-3988.**
URL: https://www.usenix.org/conference/usenixsecurity22/presentation/arp (arXiv 2010.09470). Verified:
USENIX page and arXiv page. **Full text read** (pitfall definitions and recommendations).
- Ten pitfalls, found to be common in 30 top-venue papers: P1 sampling bias, P2 label inaccuracy, P3 data
  snooping (including test and temporal snooping), P4 spurious correlations, P5 biased parameter selection
  (parameters that depend on the test set), P6 inappropriate baseline, P7 inappropriate performance measures,
  P8 base-rate fallacy, P9 lab-only evaluation, P10 inappropriate threat model.
- *Implication:* this is the reviewers' checklist. Our GDN findings correspond to P5 (seed-dependent threshold
  tuned on test data), P7 (row-level F1) and P2 (recovery tail labelled as normal). Fidelity tiers answer P9,
  and declared attacker capabilities answer P10.

**[16] A. Erba, R. Taormina, S. Galelli, M. Pogliani, M. Carminati, S. Zanero, N. O. Tippenhauer.
"Constrained Concealment Attacks against Reconstruction-based Anomaly Detectors in Industrial Control Systems."
ACSAC 2020. DOI 10.1145/3427228.3427660.**
URL: https://arxiv.org/abs/1907.07487. Verified: arXiv page (comment: ACSAC 2020). **Full text read**
(attacker model, setup, main results).
- Formalises attacker constraints: unconstrained, partially constrained, fully constrained (by PLC or
  substation), and the number of features that can be manipulated.
- Attacks: a white-box iterative attack that queries the detector as an oracle, and a black-box learned attack
  in which an autoencoder makes readings look normal. Replay attacks fail unless at least about 95% of features
  can be manipulated.
- Evaluated on simulated BATADAL data (regenerated with epanetCPA, because the original attack data had been
  manually concealed) and on real WADI data, explicitly to test transfer from simulated to real data. The
  attacks transfer across AE, LSTM and CNN detectors and were run in real time, within the sampling period, on
  a real testbed.
- *Implication:* this is a template for declaring and sweeping capabilities one at a time, reporting detector
  recall as a function of the number of manipulable sensors. It also adds two requirements: real-time
  feasibility and checking transfer from simulated to real data.

**[17] A. Erba, N. O. Tippenhauer. "Assessing Model-free Anomaly Detection in Industrial Control Systems Against
Generic Concealment Attacks." ACSAC 2022. DOI 10.1145/3564625.3564633.**
URL: https://acsac.org/2022/program/final/s99.html. Verified: ACSAC program page and CISPA page.
**Abstract only.**
- Six model-free process-based detectors are hypothesised to check temporal, spatial and statistical
  consistency.
- Generic concealment attacks each violate one consistency and need no knowledge of the process or detector.
  The detectors are generally vulnerable, and for every detector at least one generic attack beats prior
  attacks. NN-targeted attacks transfer surprisingly well across architectures. The paper won the Distinguished
  Paper with Artifact award, according to Erba's thesis listing.
- *Implication:* generic concealment attacks are cheap, knowledge-free attacker baselines and diagnostic
  probes. The AI attacker should match or beat the best generic attack on each episode before we claim it is
  strong.

### C. Adaptive-attack evaluation methodology (adversarial ML)

**[18] N. Carlini, A. Athalye, N. Papernot, W. Brendel, J. Rauber, D. Tsipras, I. Goodfellow, A. Madry,
A. Kurakin. "On Evaluating Adversarial Robustness." arXiv:1902.06705, 2019 (living document).**
URL: https://arxiv.org/abs/1902.06705. Verified: arXiv page. **Full text read** (sections 3-5).
- Severe flaws to avoid:
  - no precise threat model (goals, knowledge, capabilities), or a model where the attacker does not know the
    defence;
  - no adaptive end-to-end attack with a suitably changed loss;
  - not reporting clean performance, or for detectors not giving a ROC curve.
- Sanity tests:
  - iterative attacks beat single-step ones;
  - success rises strictly with budget, and reaches 100% or chance accuracy at large budget;
  - adaptive attacks beat every other attack, compared per example.
- Pitfalls to check: use diverse attacks, at least one gradient-free and one hard-label attack, transfer
  attacks, random-noise and brute-force search, convergence plots (success against iterations should plateau),
  ablations (attack an undefended model), and validation of new attacks on known-broken defences or deliberately
  broken models.
- Reporting: per-example worst case (mean over examples of the minimum over attacks), and all attacks with
  their hyperparameters.
- *Implication:* almost every item maps to our setting with "perturbation budget" replaced by "capability
  level" and "success" by "damage before first alarm" (see the checklist).

**[19] F. Tramèr, N. Carlini, W. Brendel, A. Madry. "On Adaptive Attacks to Adversarial Example Defenses."
NeurIPS 2020. With: A. Athalye, N. Carlini, D. Wagner. "Obfuscated Gradients Give a False Sense of Security:
Circumventing Defenses to Adversarial Examples." ICML 2018.**
URLs: https://arxiv.org/abs/2002.08347 and https://arxiv.org/abs/1802.00420. Verified: arXiv pages (comments:
NeurIPS 2020; ICML 2018). **Tramèr: full text read (themes). Athalye: abstract only.**
- Tramèr et al. break 13 published defenses whose authors had run adaptive evaluations. Their recurring themes:
  - T0: strive for simplicity;
  - T1: attack (a function close to) the full defense;
  - T2: target the important components;
  - T3: adapt the objective;
  - T4: make the loss consistent with actual attack success;
  - T5: try several optimisers and hyperparameters;
  - T6: use strong adaptive attacks in adversarial training.
- Athalye et al. show that 7 of 9 ICLR 2018 defenses relied on obfuscated gradients and break 6 fully and 1
  partially.
- *Implication:* the attacker's reward must equal the scoring criterion exactly (T4). That means the deployed
  alarm logic, including GDN's thresholding, any consecutive-window rule and the 10 s median downsampling,
  must be inside the attacker's loop (T1). Non-differentiable preprocessing such as median filters and
  thresholds can stall gradient attackers, so also run gradient-free or RL attackers.

### D. Statistical practice for stochastic/RL evaluation

**[20] R. Agarwal, M. Schwarzer, P. S. Castro, A. Courville, M. G. Bellemare. "Deep Reinforcement Learning at
the Edge of the Statistical Precipice." NeurIPS 2021 (Outstanding Paper).**
URL: https://proceedings.neurips.cc/paper_files/paper/2021/file/f514cec81cb148559cf475e7426eed5e-Paper.pdf
(arXiv 2108.13264). Verified: NeurIPS proceedings PDF and arXiv page. **Full text read** (sections 1, 3, 4).
- With the 3-10 runs that are typical, point estimates of aggregate scores mislead. On Atari 100k, narrow CIs on
  sample medians would need roughly 50-100 runs, not the 20-30 that folk wisdom suggests.
- Recommends stratified-bootstrap confidence intervals (resampling runs within each task), performance profiles
  (score distributions), interquartile mean (IQM) as a robust aggregate, and probability of improvement and
  optimality gap. Provides the `rliable` library.
- *Implication:* treat each (plant x scenario x capability) cell as a "task" and the attacker and detector seeds
  as "runs". Report IQM damage-before-alarm with stratified-bootstrap 95% CIs, and profiles giving the fraction
  of episodes with damage above d. `rliable` can be used directly.

**[21] P. Henderson, R. Islam, P. Bachman, J. Pineau, D. Precup, D. Meger. "Deep Reinforcement Learning That
Matters." AAAI 2018, 32(1). DOI 10.1609/aaai.v32i1.11694. With: C. Colas, O. Sigaud, P.-Y. Oudeyer. "How Many
Random Seeds? Statistical Power Analysis in Deep Reinforcement Learning Experiments." arXiv:1806.08295, 2018.**
URLs: https://ojs.aaai.org/index.php/AAAI/article/view/11694 and https://arxiv.org/abs/1806.08295. Verified:
AAAI OJS page and arXiv pages. **Abstract only (both).**
- Henderson et al.: environment non-determinism and intrinsic algorithm variance make reported RL gains
  unreliable without significance testing and standardised reporting.
- Colas et al.: a tutorial on choosing the number of seeds with power analysis (Welch t-test and bootstrap CI
  test), and on how violated assumptions distort error rates.
- *Implication:* choose the number of attacker-training seeds by power analysis for the smallest effect we
  want to claim, for example "capability X increases damage by Y%". Do not stop at a conventional 3 or 5.

**[22] X. Bouthillier, P. Delaunay, M. Bronzi, ..., G. Varoquaux, P. Vincent. "Accounting for Variance in
Machine Learning Benchmarks." MLSys 2021 (Proc. MLSys vol. 3).**
URL: https://proceedings.mlsys.org/paper_files/paper/2021/hash/0184b0cd3cfb185989f858a1d9f5c1eb-Abstract.html
(arXiv 2103.03098). Verified: MLSys proceedings page via search and arXiv page. **Full text read**
(sections 1, 4, 5).
- Variance from data sampling, initialisation and hyperparameter optimisation substantially changes benchmark
  conclusions.
- Recommendations: randomise as many sources of variation as possible, including the whole HPO run. Decide
  "A beats B" only if the probability of outperforming, P(A > B), is both significant and meaningful, with a
  percentile-bootstrap CI. Significant means the lower CI bound is above 0.5; meaningful means the upper bound
  is above gamma = 0.75, a value they found robust across case studies. Prefer out-of-bootstrap resampling to a single fixed
  test split.
- *Implication:* our seed-unstable GDN threshold is exactly a variance source that must be randomised and
  reported, not fixed at one lucky seed. Report P(detector A suffers less damage than B) with CIs over seeds
  and episodes.

### E. Datasets and testbeds

**[23] SWaT, WADI and EPIC (iTrust/SUTD testbeds).**
- J. Goh, S. Adepu, K. N. Junejo, A. P. Mathur. "A Dataset to Support Research in the Design of Secure Water
  Treatment Systems." CRITIS 2016, LNCS (Springer, 2017), pp. 88-99. DOI 10.1007/978-3-319-71368-7_8.
- C. M. Ahmed, V. R. Palleti, A. P. Mathur. "WADI: A Water Distribution Testbed for Research in the Design of
  Secure Cyber Physical Systems." CySWATER 2017, pp. 25-28. DOI 10.1145/3055366.3055375.
- S. Adepu, N. K. Kandasamy, A. P. Mathur. "EPIC: An Electric Power Testbed for Research and Training in Cyber
  Physical Systems Security." In *Computer Security* (Springer LNCS, 2019), pp. 37-52.
  DOI 10.1007/978-3-030-12786-2_3.

Verified: OpenAlex records, and the SWaT DOI resolves to Springer. **SWaT and EPIC: metadata only. WADI:
abstract only.** The dataset facts below come from [2], [7] and [10], which were read in full.
- SWaT: 51 sensors and actuators, 1 Hz, about 11 days, of which the first 6-7 are normal. The test part has 36
  attacks per [10] or 41 per [2], depending on version and counting.
- WADI: 123 channels, 16 days, 15 attacks in the last 2 days.
- Known issues: train/test distribution shift, long-tail attack effects counted as normal, constant channels,
  and many attacks that are not stealthy [7, 10, 12].
- *Implication:* use these only as external-validity checks with the caveats stated. Do not use them as primary
  evidence, and never report point-adjusted results on them.

**[24] HAI and HAIEnd (ETRI).**
- H.-K. Shin, W. Lee, J.-H. Yun, H. Kim. "HAI 1.0: HIL-based Augmented ICS Security Dataset." USENIX CSET 2020.
- H.-K. Shin, W. Lee, J.-H. Yun, B. G. Min. "Two ICS Security Datasets and Anomaly Detection Contest on the
  HIL-based Augmented ICS Testbed." CSET 2021, pp. 36-40.
- Repository: https://github.com/icsdataset/hai.

URLs: https://www.usenix.org/conference/cset20/presentation/shin and https://cset21.isi.edu/papers/cset21-1.pdf.
Verified: USENIX page, CSET'21 PDF and GitHub README. **CSET 2020: abstract only. CSET 2021: full text read.**
- The testbed is a GE turbine, an Emerson boiler and a FESTO water-treatment unit coupled through a dSPACE
  hardware-in-the-loop (HIL) simulator.
- HAICon 2020 rules: no external data, train on normal data, validate on a separate validation set, eTaPR with
  parameters fixed by the organisers, and a public leaderboard scored on 30% of the test data with the private
  score on all of it, to prevent overfitting to the test data.
- Per the README: HAI 22.04 has more sophisticated attacks, about 4 times harder to detect than 21.03. HAIEnd
  23.05 adds tags from the boiler DCS's internal control logic, recorded in the same runs as HAI 23.05. I found
  no peer-reviewed HAIEnd paper; the README cites it as a GitHub resource (2023).
- *Implication:* HAI is the closest public analogue to our HIL/PLC fidelity tier, and HAIEnd is a precedent for
  exposing controller-internal signals to detectors. Copy the public/private split for any leaderboard.

**[25] R. Taormina, S. Galelli, N. O. Tippenhauer, E. Salomons, A. Ostfeld, D. G. Eliades, et al. "Battle of
the Attack Detection Algorithms: Disclosing Cyber Attacks on Water Distribution Networks." J. Water Resources
Planning and Management 144(8), 2018. DOI 10.1061/(ASCE)WR.1943-5452.0000969.**
URL: https://api.openalex.org/works/doi:10.1061/(ASCE)WR.1943-5452.0000969. Verified: OpenAlex record (ASCE
blocked). **Abstract only.**
- BATADAL is a detection competition on the C-Town water network with simulated SCADA data. Seven teams
  competed, scored on time-to-detection and classification accuracy.
- *Implication:* this is precedent that a simulation-based ICS benchmark with time-to-detection scoring is
  accepted. Also note [16]: the original attack set was manually concealed, so its labels do not describe the
  raw physics.

**[26] K. Hundman, V. Constantinou, C. Laporte, I. Colwell, T. Soderstrom. "Detecting Spacecraft Anomalies Using
LSTMs and Nonparametric Dynamic Thresholding." KDD 2018. DOI 10.1145/3219819.3219845.**
URL: https://arxiv.org/abs/1802.04431. Verified: arXiv page (KDD 2018 camera-ready). **Abstract only.**
- Source of the SMAP and MSL telemetry datasets with expert labels, and of a nonparametric dynamic threshold.
- Caveats from other papers: [1] lists the NASA data among the flawed archives; [7] finds positional bias in
  SMAP and rejects SMAP and MSL; [2] notes unlabelled anomalies in the training data.
- *Implication:* MSL and SMAP are not ICS-attack data and carry known flaws. Use them, if at all, only for
  comparability with TSAD papers and with these caveats. The dynamic-threshold idea is a candidate
  threshold-calibration baseline.

### F. Testbed fidelity and sim-to-real confirmation of attacks

**[27] M. Conti, D. Donadel, F. Turrin. "A Survey on Industrial Control System Testbeds and Datasets for
Security Research." IEEE Communications Surveys & Tutorials, 2021. DOI 10.1109/COMST.2021.3094360.**
URL: https://arxiv.org/abs/2102.05631. Verified: arXiv page (related DOI is COMST). **Abstract only.**
- Catalogues and compares ICS security testbeds and datasets, gives design guidelines and practical advice for
  choosing testbeds, datasets and IDSs, and lists the top-performing IDS per dataset.
- *Implication:* use its categories to write the fidelity statement for each tier (fast simulation, exact
  simulation, PLC-Lab 3D/Factory I/O with a soft or real PLC), and say explicitly which physical or network
  phenomena each tier omits.

**[28] Y. Chen, C. M. Poskitt, J. Sun, S. Adepu, F. Zhang. "Learning-Guided Network Fuzzing for Testing
Cyber-Physical System Defences." ASE 2019, pp. 962-973. DOI 10.1109/ASE.2019.00093.**
URL: https://arxiv.org/abs/1909.05410 (HTML: https://ar5iv.labs.arxiv.org/html/1909.05410). Verified: arXiv
page (journal-ref is ASE 2019). **Full text read** (via ar5iv).
- LSTM or SVR models trained on normal historian logs predict what an actuator configuration will do. Random or
  genetic search picks the configuration predicted to drive the plant towards an unsafe state, which is then
  sent to the live SWaT or WADI plant over the network.
- 27 unsafe states were reached, 6 of them absent from the expert attack benchmark, and 2 attacks evaded an
  invariant-based defence.
- Model accuracy was 94-97% at a 5% tolerance. Each experiment started from a safe state, had a 20-minute
  budget, was repeated 10 times, and medians were reported. Some targets were approached but not crossed, which
  the authors attribute to gaps in the model.
- *Implication:* this is the closest precedent to our pipeline: search with a surrogate or fast model, then
  confirm on a higher-fidelity plant. Report surrogate accuracy, repeats, medians, and the cases where predicted
  success did not happen on the plant.

**[29] P. Dash, M. Karimibiuki, K. Pattabiraman. "Out of Control: Stealthy Attacks Against Robotic Vehicles
Protected by Control-based Techniques." ACSAC 2019, pp. 660-672. DOI 10.1145/3359789.3359847.**
URL: https://acsac.org/2019/program/final/s271.html. Verified: ACSAC program page and OpenAlex.
**Abstract only.**
- Three classes of stealthy attacks with automated algorithms that need little vehicle-specific knowledge,
  demonstrated against a control-model IDS in ArduPilot simulators and on two real vehicles, a drone and a
  rover. The attacks went undetected and caused crashes or large deviations.
- *Implication:* this is precedent for confirming stealthy-attack-versus-detector results found in simulation
  on real hardware, and for scoring physical consequence (deviation, crash) rather than detection alone.

**[30] J. Tobin, R. Fong, A. Ray, J. Schneider, W. Zaremba, P. Abbeel. "Domain Randomization for Transferring
Deep Neural Networks from Simulation to the Real World." IROS 2017, pp. 23-30. DOI 10.1109/IROS.2017.8202133.
With: S. Höfer et al. "Sim2Real in Robotics and Automation: Applications and Challenges." IEEE T-ASE 18(2):
398-400, 2021. DOI 10.1109/TASE.2021.3064065.**
URLs: https://arxiv.org/abs/1703.06907 and https://api.openalex.org/works/doi:10.1109/TASE.2021.3064065.
Verified: arXiv page and OpenAlex for both. **Abstract only.**
- Tobin et al.: randomising simulator parameters during training makes the real world look like one more
  variation, giving zero-shot sim-to-real transfer.
- Höfer et al. (a short editorial): simulators still model friction, impact and deformation poorly.
- *Implication:* train the attacker under randomised plant parameters, sensor noise, actuator latency and PLC
  scan time, so that its attacks do not exploit artefacts of the fast simulator. Measure transfer from the fast
  to the exact simulator before spending PLC-Lab time. Contacts and friction (conveyors, grippers) are where the
  fidelity tiers will differ most.

---

## 2. Checklist for a defensible attacker-vs-detector evaluation

Each item cites the bibliography entries [n] above. "U16" is Urbina et al., CCS 2016.

### 2.1 Threat model and attacker declaration
1. **Declare goals, knowledge and capabilities for every attacker configuration** [18, 15-P10, 16]:
   - which sensors and actuators can be read and written (count, which PLC or zone);
   - whether the attacker can query the detector's score or alarm, and how many times;
   - white-box or black-box;
   - real-time constraint: the action must be computed within the PLC scan or sampling period [16];
   - episode length and compute budget.
   Assume the attacker knows the detector exists and its type (Kerckhoffs) [18].
2. **Vary one capability at a time against a fixed reference configuration**, as in [16]. For each axis, publish
   a curve of damage before first alarm against capability level.
3. **Score consequence and alarm separately, and define both before running experiments:**
   - the oracle damage metric and its units;
   - "first alarm" under the detector's deployed alarm logic;
   - "successful attack" = damage at least d* before the first alarm.

### 2.2 Detector configuration, thresholds and false-alarm budgets
4. **Never pick thresholds or hyperparameters on test attacks** [15-P3/P5, 2, 7]. Calibrate the threshold on
   held-out **clean** validation episodes to meet a declared false-alarm budget. Example: at most one false
   alarm per 24 h of simulated clean operation, or a 99.5th-percentile score [11].
5. **Report results at several false-alarm budgets, not one threshold**, as in U16: damage before alarm
   (worst case and IQM) plotted against expected time between false alarms. This also removes most of the
   dependence on GDN's own threshold heuristic.
6. **Recalibrate the threshold for each detector seed** and report the spread of the calibrated threshold and of
   the realised false-alarm rate across seeds [22, 11]. A detector whose false-alarm rate on fresh clean
   episodes misses its budget is mis-calibrated, and that is a result in itself.
7. **Include the full alarm pipeline in what is attacked and scored**: preprocessing (our 10 s median
   downsampling), the score, the threshold, and any consecutive-window or debounce rule [19-T1, 11].
8. If any detector component uses attack data (a supervised detector or an attack-validation set), use a
   **contiguous or leave-one-attack-family-out** split [9, 11], and report per family.

### 2.3 Metrics to report (and not report)
9. **Primary, operational metrics, computed per episode:**
   - attack detected or not, i.e. event recall [10];
   - detection delay;
   - damage at first alarm and damage avoided;
   - false alarms per hour, i.e. time between false alarms, measured on the clean episode set only [10, U16].
10. **Secondary, threshold-free metrics of detector quality**: VUS-PR or Range-AUC-PR [6]; a recall-consistent
    event metric (TimeSeAD) [7]; affiliation P/R normalised against a random baseline [5]. Give each a
    one-line justification [8].
11. **Do not report point-adjusted F1 or row-level F1 as headline numbers** [2, 11, 7]. If row-level F1 is
    needed for comparison with the literature, put it in an appendix next to the random-score baseline and,
    for PA, the area under F1 over PA%K [2].
12. **Treat the post-attack recovery tail as don't-care, not as normal.** Define the label window as the attack
    window plus a recovery window that ends when the oracle reports the plant back inside its normal envelope.
    Alarms in that window count neither as true nor as false positives [7, 10, 4]. Count false alarms only on
    attack-free episodes. Report how sensitive the results are to the recovery-window definition.
13. **Report base rates**: the fraction of attack time in each test set and the clean-to-attack episode ratio,
    and interpret precision with them [15-P8]. Keep anomaly density realistic and one attack per episode [1].

### 2.4 Is the attacker strong enough? (sanity checks before claiming "the detector is robust")
14. **Monotonicity**: damage before alarm must not decrease as a capability grows [18 sec. 5.2]. If it does, the
    attacker's optimisation failed.
15. **Saturation**: with unbounded capability (all channels writable, oracle access), the attacker must reach
    maximum damage, or the evaluation must explain what physically limits it [18 sec. 5.3].
16. **No-detector and weak-detector controls**: against no detector, the attacker must reach the plant's maximum
    achievable damage. Against a deliberately weak detector (MinMax only [10]) it must succeed easily [18 4.13,
    4.14].
17. **Beat simple attackers on every episode**: random search, replay, constant bias, ramp, and generic
    concealment attacks [17, 16]. Report the per-episode best-of-all-attacks result, i.e. the mean over episodes
    of the worst case over attackers [18 sec. 5.6].
18. **Convergence**: plot damage against attacker training steps or iterations until it plateaus. Report
    training budget, restarts and seeds [18 4.8, 19-T5].
19. **Reward and score consistency**: the attacker's reward must be the evaluation criterion itself (damage
    before the deployed first alarm). If a shaped or surrogate reward is used, also report results under the
    true criterion [19-T4].
20. **Several attacker families**: RL policy, gradient-free search, and a transfer or surrogate attack trained
    against another detector seed. If a weaker family beats the main attacker, fix the main attacker [18 4.4,
    4.5; 19].
21. **Detector seeds and transfer**: attacks found against detector seed s must also be tested against unseen
    seeds s'. Report white-box (same seed) and transfer (new seed) numbers separately; white-box should be at
    least as strong [18 sec. 5.4].
22. **Publish all attacker hyperparameters, compute budgets and query counts** [18 sec. 5.7].

### 2.5 Avoiding leakage and confounds
23. **Keep training, validation and test episodes disjoint by seed**, including plant initial state and noise
    seed. Keep a separate clean set for false-alarm rates. Never tune on the confirmation set [15-P3, 9].
24. **Confirm on fresh episodes**: re-run the attacks the attacker found (or the frozen policy) on new episode
    seeds with new noise and initial states. Report the drop from search episodes to fresh episodes.
25. **Check the data you generate** [12, 7, 1]:
    - clean training and clean test distributions should match;
    - no constant channels that leak the label;
    - attack onset uniformly randomised, so there is no positional or run-to-failure cue;
    - no spurious artefacts (e.g. a reset transient only in attack episodes) [15-P4].
26. **Equal tuning budget for every detector**, a compute-matched grid [7]. Report detector size; smaller models
    often suffice [11].

### 2.6 Baselines
27. **Detector baselines**: random-score detector [2]; untrained-model or raw-input score [2]; per-feature
    distance from the training mean [7]; the SIMPLE detectors MinMax, Gradient, Steadytime and Histogram [10].
    GDN and other learned detectors must be compared against these on the same metrics and false-alarm budgets.
28. **Attacker baselines**: see items 16-17. The AI attacker's added value is the gap between it and the best
    simple attacker for each episode.

### 2.7 Seeds, confidence intervals and statistical tests
29. **Use a paired design (common random numbers)**: every detector and attacker is evaluated on the same episode
    seeds. Analyse paired differences with a paired bootstrap or Wilcoxon signed-rank test [21, 22].
30. **Randomise every source of variance**: detector training seed, threshold calibration data, attacker seed
    and episode seed [22]. Do not fix the GDN seed that happens to look good.
31. **Choose the number of seeds by power analysis** [21]. Do not stop at 3-5 by convention, since 3-10 runs
    give wide intervals [20].
32. **Report the IQM with stratified-bootstrap 95% CIs**, stratified over (plant x scenario x capability), plus
    performance profiles of damage before alarm [20].
33. **Comparative claims** ("detector A limits damage better than B", "capability X matters") use
    P(A > B) with a bootstrap CI. Call a claim significant if the lower CI bound exceeds 0.5, and meaningful if
    the upper bound also exceeds gamma = 0.75 [22, 20]. Correct for multiple comparisons when sweeping many
    capabilities.

### 2.8 External validity and sim-to-real confirmation
34. **Write a fidelity statement per tier** saying what each tier models and omits: dynamics, noise, actuator
    delays, PLC scan time, network jitter [27, 30, 15-P9].
35. **Train the attacker under domain randomisation** of plant parameters, noise and latency, so its attacks do
    not exploit artefacts of the fast simulator [30].
36. **Confirm in stages**: fast simulation, then exact simulation, then PLC-Lab 3D or Factory I/O with a soft or
    real PLC, on a pre-registered sample of attacks covering all capability levels, not only the best ones
    [28, 29, 16].
    - At each stage report the **transfer rate**: the fraction that keep at least x% of their damage and stay
      undetected.
    - Report surrogate or model accuracy, number of repeats, and medians with IQR [28].
    - Report attacks that failed to transfer, and why.
37. **Check real-time feasibility**: the attacker's decision latency must be below the control period on the PLC
    tier [16].
38. **Use public datasets only as secondary external checks** (SWaT, WADI, HAI, BATADAL), with their known flaws
    stated [7, 10, 12, 23-25]. Never use MSL or SMAP to support ICS-security claims [1, 7, 26].
39. For any leaderboard, keep a **hidden private test split** (the HAICon public 30% / private split) and freeze
    metric parameters in advance [24, 4].
40. **Release** the plant models, episode seeds, detector checkpoints, calibrated thresholds, attack traces and
    scoring code, with a one-command re-scoring script [18 sec. 2.6].

---

## 3. Unverified leads (not opened, or only partly verified; check before citing)

- Q. Liu, J. Paparrizos (author initials from memory). "The Elephant in the Room: Towards A Reliable Time-Series Anomaly Detection
  Benchmark" (TSB-AD). NeurIPS 2024 Datasets & Benchmarks. Not opened.
- A. Garg et al. "An Evaluation of Anomaly Detection and Diagnosis in Multivariate Time Series." IEEE TNNLS 2021
  (composite F-score). Not opened.
- S. Schmidl, P. Wenig, T. Papenbrock. "Anomaly Detection in Time Series: A Comprehensive Evaluation." PVLDB 2022.
  Seen only as a search-result title (HPI page).
- K. Doshi et al. "Reward Once, Penalize Once: Rectifying Time Series Anomaly Detection." IJCNN 2022. Not opened.
- R. Ghorbani, M. J. T. Reinders, D. M. J. Tax. "PATE: Proximity-Aware Time Series Anomaly Evaluation." KDD 2024,
  DOI 10.1145/3637528.3671971. Appeared in an OpenAlex result with an abstract, but the paper page was not
  opened.
- A. Lavin, S. Ahmad. "Evaluating Real-time Anomaly Detection Algorithms: the Numenta Anomaly Benchmark."
  ICMLA 2015 (scoring that rewards early detection). Not opened.
- J. Demšar. "Statistical Comparisons of Classifiers over Multiple Data Sets." JMLR 7, 2006 (Wilcoxon and
  Friedman/Nemenyi for many detectors over many plants). Not opened.
- A. A. Cárdenas et al. "Attacks Against Process Control Systems: Risk Assessment, Detection, and Response."
  ASIACCS 2011 (stealthy damage-maximising attacks on the Tennessee Eastman process). Not opened.
- D. Urbina et al. "Survey and New Directions for Physics-Based Attack Detection in Control Systems." NIST GCR
  16-010, 2016. Seen only in a search summary.
- R. Sommer, V. Paxson. "Outside the Closed World: On Using Machine Learning for Network Intrusion Detection."
  IEEE S&P 2010. Not opened.
- F. Pendlebury et al. "TESSERACT: Eliminating Experimental Bias in Malware Classification across Space and
  Time." USENIX Security 2019 (temporal leakage). Not opened.
- F. Croce, M. Hein. "Reliable Evaluation of Adversarial Robustness with an Ensemble of Diverse Parameter-free
  Attacks" (AutoAttack). ICML 2020. Not opened.
- A. Gleave et al. "Adversarial Policies: Attacking Deep Reinforcement Learning." ICLR 2020 (RL attacker vs a
  fixed victim policy). Not opened.
- Y. Chen et al. "Active Fuzzing for Testing and Securing Cyber-Physical Systems." ISSTA 2020 (arXiv 2005.14124).
  Seen in search results only.
- R. Bitton et al. "Deriving a Cost-Effective Digital Twin of an ICS to Facilitate Security Evaluation."
  ESORICS 2018, LNCS, pp. 533-554, DOI 10.1007/978-3-319-99073-6_26. Metadata verified via OpenAlex; the
  abstract came only from a search summary. It covers the network-level twin cost/fidelity trade-off.
- M. Eckhart, A. Ekelhart. Digital-twin security papers (e.g. "Towards Security-Aware Virtual Environments for
  Digital Twins," CPSS 2018). Not opened.
- W. Zhao, J. P. Queralta, T. Westerlund. "Sim-to-Real Transfer in Deep Reinforcement Learning for Robotics: a
  Survey." IEEE SSCI 2020. Not opened.
- **HAIEnd**: no standalone paper found. The README cites "HAI security datasets" (GitHub, 2023; Shin, Lee,
  Choi, Yun, Min). Cite the repository and version 23.05.

**Verified, but not annotated above** (available if more depth is needed):
- Y. Jia, J. Wang, C. M. Poskitt, S. Chattopadhyay, J. Sun, Y. Chen. "Adversarial Attacks and Mitigation for
  Anomaly Detectors of Cyber-Physical Systems." IJCIP 34:100452, 2021 (arXiv 2105.10707; abstract only). It
  evades NN detectors and rule or invariant checkers together, on SWaT and WADI.
- S. Höfer et al. "Perspectives on Sim2Real Transfer for Robotics: A Summary of the R:SS 2020 Workshop."
  arXiv 2012.03806 (abstract only).
