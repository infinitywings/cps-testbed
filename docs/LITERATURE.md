# Literature survey

What exists close to PlantArena, what each work actually studied, and what that
means for this project's claims. Compiled 30 November 2026 from the project's earlier
surveys (October 2026) and the AI-tester review (November 2026). Detailed, entry-level
notes with verification levels are in [`lit/`](lit/) and
[RELATED_WORK](RELATED_WORK.md); the AI-tester review is
[research/AI_TESTER_DIRECTION_20261130_ZH](research/AI_TESTER_DIRECTION_20261130_ZH.md).

**How to read this page.** Each row reports what the authors themselves claim, from
their paper, artifact or project page. Preprints are reported as their authors' versions.
Numbers from different papers do not share a denominator and must not be compared
across rows. A capability is never inferred to be missing from an abstract alone.

## 1. Security testbeds for industrial control

| Work | What it is | Relation to PlantArena |
|---|---|---|
| **C-Town**: BATADAL ([Taormina et al., JWRPM 2018](https://doi.org/10.1061/(ASCE)WR.1943-5452.0000969)), epanetCPA, DHALSIM ([repo](https://github.com/Critical-Infrastructure-Systems-Lab/DHALSIM)) | Municipal water network in EPANET: 388 junctions, 429 pipes, 7 tanks, 11 pumps, 4 valves, 20 level controls, 15-minute hydraulic step ([`CTOWN.INP`](https://www.batadal.net/data.html)). BATADAL ships hourly SCADA records with 43 signals; DHALSIM co-simulates WNTR with MiniCPS/Mininet and records network captures | The most used simulation benchmark for detection. Quasi-steady hydraulics, no products or parts, labelled attack periods. Compared in detail in the [README](../README.md#how-plantarena-differs-from-c-town) |
| **GRFICS** ([Formby et al., ASE 2018](https://www.usenix.org/system/files/conference/ase18/ase18-paper_formby.pdf)); **DVCP** ([Krotofil](https://www.blackhat.com/docs/us-15/materials/us-15-Krotofil-Rocking-The-Pocket-Book-Hacking-Chemical-Plant-For-Competition-And-Extortion-wp.pdf)) | Low-order Tennessee Eastman chemical models with soft or real PLCs | Continuous process only; damage is binary (GRFICS) or economic (DVCP) |
| **ICSSIM** ([arXiv 2210.13325](https://arxiv.org/pdf/2210.13325)) | Hand-written Python plant in Docker, Modbus/TCP, scripted attacks | Cyber and timing metrics; no physical damage oracle |
| **HAI**, **SWaT/WADI** ([HAI, CSET 2020](https://www.usenix.org/conference/cset20/presentation/shin)) | Real lab processes with real DCS/PLCs; public CSV traces | Physical truth, but closed hardware; the public artifact is the dataset |
| **CoFacS** ([Lenz et al., IEEE LCN 2025](https://arxiv.org/html/2508.14526v1)) | Factory, OpenPLC, SCADA and network co-simulation, compared with a Fischertechnik model | A whole factory with PLCs is not new. PlantArena must state which timing, mass or handover result is validated and over what range |
| **NATIG** ([PNNL, IEEE Access 2024](https://www.pnnl.gov/publications/co-simulation-framework-network-attack-generation-and-monitoring)) | GridLAB-D, ns-3 and HELICS co-simulation with named reference grids, network settings and scenarios; reused by an outside team without changing the core | Model for a reusable facility: named reference instances, configurations, run costs, documentation |
| **Isaac Sim AI-CPS** ([Zhou et al., ICSE-SEIP 2024](https://arxiv.org/abs/2308.00055)) | Isaac Sim robot tasks with STL monitors and falsification | Reliability testing, not security; its model + monitor + optimizer loop maps onto tester + oracle + search |

## 2. Attacks on detectors and adaptive attackers

| Work | What it is | Relation to PlantArena |
|---|---|---|
| **Urbina et al.** ([CCS 2016](https://users.soe.ucsc.edu/~alacarde/papers/ccs16.pdf)) | Adaptive attacker computes the maximum-impact undetected attack per threshold; plots stealthy impact against time between false alarms | Methodological anchor: an adaptive attacker makes plain ROC curves misleading |
| **Erba et al.** ([ACSAC 2020](https://arxiv.org/abs/1907.07487)); **Jia et al.** ([IJCIP 2021](https://arxiv.org/pdf/2105.10707)) | Constrained concealment and adversarial attacks on process detectors; ACSAC 2020 includes real-time WADI tests | Not offline-only; distinguish dataset experiments, online concealment and active consequence search per paper |
| **Erba et al.** ([RICSS @ CCS 2024](https://cispa.de/en/research/publications/84340-on-practical-realization-of-evasion-attacks-for-industrial-control-systems)) | Extends DHALSIM with configurable process manipulation, SCADA concealment and network-location constraints; code and data released | Closest framework overlap for configurable attacks on a simulated plant |
| **FEVA-ICS** ([ACM CPSS 2026](https://cispa.de/en/research/publications/213022-feva-ics-benchmarking-adversarial-robustness-of-machine-learning-based-intrusion-detection-systems-in-industrial-control-systems)) | Label-query and surrogate attacks on ML intrusion detectors, on datasets | Dataset-based; PlantArena executes the plant for every candidate |
| **Baiting AI** ([arXiv 2601.08481](https://arxiv.org/abs/2601.08481)) | Multi-agent deep RL against detectors with explicit grey-box limits | Overlaps knowledge and capability experiments |
| **Smart / Active fuzzing** ([ASE 2019](https://arxiv.org/pdf/1909.05410), [ISSTA 2020](https://arxiv.org/pdf/2005.14124)) | ML-guided search drives SWaT/WADI into unsafe states | Coverage of unsafe states rather than harm under an alarm constraint |

More entries, with verification levels, are in [lit/A_attacks_on_detectors](lit/A_attacks_on_detectors.md)
and [lit/B_ai_attackers](lit/B_ai_attackers.md).

## 3. AI agents for PLC and CPS testing

| Work | What the authors studied | What it rules out or suggests for PlantArena |
|---|---|---|
| **PLCBench** ([Zhou et al., arXiv 2608.26882](https://arxiv.org/abs/2608.26882)) | LLM agents against four commercial PLCs on closed-loop reduced-order processes, with an independent deterministic evaluator; 75 of 240 real-PLC episodes sustained their physical objective | PlantArena cannot claim to be the first "AI agent + PLC + physical outcome" arena. It can ask a different question: is a tester's report of a defence failure correct, controlled and transferable |
| **PLCWorld** ([Kim et al., arXiv 2610.02982](https://arxiv.org/abs/2610.02982v2)) | LLM-generated PLC programs in closed-loop plant simulation: 100 tasks, 473 task-condition pairs; task success and safety violations counted separately | Borrow: public inputs separated from the judge, program and trace identities bound together, unexecuted submissions kept in the denominator |
| **AutoSimTest** ([Duvvuru et al., ICSE 2025](https://arxiv.org/abs/2501.11864)) | Agents design scenarios, configure simulation and analyse logs for PX4 and ArduPilot | Agents that write scenarios and read logs exist; the new part must be an independent physical judge of the tester's report |
| **LLM-Falsifier** ([ArjomandBigdeli, Zhou, Bak, arXiv](https://arxiv.org/html/2609.20752v1)) | LLM with semantic and execution feedback finds counterexamples to formal CPS specifications; fewer simulations than baseline tools on 14 of 21 specifications | A random-search baseline is not enough: add classical specification-driven test selection, report native run time and model cost |
| **Gill et al.** ([ETFA 2025](https://doi.org/10.1109/ETFA65518.2025.11205597)); **HSU TwinFlow** ([DX 2026](https://doi.org/10.4230/OASIcs.DX.2026.7)) | An agent validates corrective actions on a digital twin; a fault-labelled production dataset with material-flow graph and diagnosis baselines | Comparisons for "agent as operator" and "process knowledge as diagnosis input" |
| **Cook et al.** ([TOPS 2026](https://eprints.gla.ac.uk/384885/)); **AttackLLM** ([arXiv 2504.04187](https://arxiv.org/html/2504.04187v1)); CritBench | LLM attack synthesis and OT evaluation | Related; see [lit/B §G](lit/B_ai_attackers.md) |

## 4. Scenario generation, falsification and benchmark practice

| Work | What it offers | Use in PlantArena |
|---|---|---|
| **Scenic** ([Fremont et al.](https://doi.org/10.1007/s10994-021-06120-5)); **VerifAI** ([Dreossi et al.](https://arxiv.org/abs/1902.04245)); **ARISE** ([arXiv 2601.14743](https://arxiv.org/abs/2601.14743)) | Constrained scenario languages, sampling separated from simulation and monitoring, iterative repair of generated scenarios | Legality checks for generated workloads and a strong non-LLM sampling baseline; executable scenarios are an entry condition, not a finding |
| **Grid2Op / L2RPN** ([Marot et al., PMLR 2021](https://proceedings.mlr.press/v133/marot21a.html)) | Environment, competing agents and time-varying scenarios kept independent; third-party competitions | Model for how outside teams enter |
| **Modelica agent workflow benchmark** ([Wang, arXiv 2608.23653](https://arxiv.org/abs/2608.23653)) | Evidence bound to candidate versions; a hidden evaluation set run by maintainers | Separate "submittable", "run completed" and "conclusion verified" |
| **SWT-Bench** ([NeurIPS 2024](https://arxiv.org/abs/2406.12952)); **PatchVerif** ([USENIX Security 2023](https://www.usenix.org/conference/usenixsecurity23/presentation/kim-hyungsub)) | Agent-written regression tests checked against broken and fixed versions; physical behaviour differences caused by patches | Planted defect versions with a valid fix and an acceptable alternative implementation, so a trace difference alone is not a finding |

## 5. Evaluating detectors fairly

From [lit/C_evaluation_methodology](lit/C_evaluation_methodology.md) (30 entries, with
verification levels):
- Point-adjusted F1 and similar metrics overstate detectors; time to detection and
  event-level scoring with a fixed false-alarm budget are preferred.
- Public ICS datasets (SWaT, WADI, HAI, BATADAL) have known flaws; use them only as
  secondary external checks, and keep a hidden test split for any leaderboard.
- Trivial one-line baselines and threshold rules must be published beside learned
  detectors; if a threshold rule catches every attack, the scenario adds nothing.

## 6. What this means for PlantArena's claims

- **Not new:** a whole factory with PLCs (CoFacS); AI agents causing physical
  outcomes through PLCs (PLCBench); closed-loop judging of PLC software (PLCWorld);
  agents that generate scenarios and read logs (AutoSimTest).
- **What PlantArena adds, and must show with evidence:** a causally closed plant that
  joins continuous batch chemistry and heat with discrete parts, robot handling and a
  customer boundary, under real IEC 61131-3 and ROS 2 control on one clock, with
  independent physical oracles. The first study after the gates
  ([plan 5b](PLAN_NEXT_STEPS_20261109_EN.md#5b-after-g7-the-first-study-tester-agents-and-defence-blind-spots))
  asks how much process knowledge and run-to-run feedback add to a tester's
  confirmed findings over strong non-AI baselines.
- **Scope of this survey:** targeted, not exhaustive. It supports statements about
  which claims prior work already covers; it is not a proof that the full question
  is new.
