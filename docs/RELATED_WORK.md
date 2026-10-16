# Related work (searched 2026-10-14)

The closest prior work to an executable CPS anomaly-detection benchmark with an adaptive attacker. Entries marked
*(abstract only)* were checked from the abstract page, not the full paper. Re-check 2026 preprints before citing.

**2026-10-16 full-text audit:** [Configurable threat models and artifacts](THREAT_MODEL_RESEARCH_2026-10-16.md)
and its [source ledger](lit/D_threat_models_fulltext_audit.md) supersede earlier novelty judgments. In particular,
ACSAC 2020 includes real-time WADI tests, and RICSS 2024 includes physical manipulation as well as concealment.
Do not infer missing capabilities from an abstract or from an unlocated artifact.

## Closest work

| Work | What it does | Gap relative to this benchmark |
|---|---|---|
| **PLCBench** (Zhou et al., arXiv 2608.26882, Aug 2026) | LLM agents on a real-PLC HIL framework, deterministic outcome verification and richer-observation experiments | Audited evaluation reports agent capability and sustained-impact flags; defensive strategies are discussed separately. Appendix N.2 describes a planned artifact release; see source ledger P13 |
| **Baiting AI** (Pasikhani et al., arXiv 2601.08481, Jan 2026) | Multi-agent DRL against detectors, explicit grey-box information/action limits, and Factory I/O extensions | Substantial overlap with knowledge and timing capability experiments. Public runnable artifact not independently located; that is an availability question, not evidence of absent methodology. See P09 |
| **Smart fuzzing** (Chen, Poskitt, Sun, Adepu, Zhang, ASE 2019); **Active fuzzing** (ISSTA 2020) | ML-guided search drives SWaT/WADI into 27 unsafe states; 2 attacks evade the invariant-based defence | Goal is unsafe-state coverage, not damage under an alarm constraint. Tied to the physical testbeds |
| **Erba et al., "On Practical Realization of Evasion Attacks for ICS"** (RICSS @ CCS 2024) | Extends DHALSIM with configurable process manipulation and SCADA concealment, network-location constraints, and real protocol execution; code and dataset available | Close framework overlap. Its experiments compare implementations/strategies for specified physical anomalies; our proposed matched capability and search-budget study needs a narrower distinction. See original §§4.1–4.5 and source ledger P07 |
| **FEVA-ICS** (Ghosh et al., ACM CPSS 2026) | Label-query and surrogate attacks, protected features and temporal consistency; notebook artifact | Original §§3.3, 6 and 8 establish dataset-based experiments and data-approximated physical relationships. Compare that scope with active plant execution; do not infer a framework limitation from the abstract. See P11 |
| **Urbina et al., CCS 2016** | Adaptive attacker computes the max-impact undetected attack per threshold. ROC curves are meaningless against it, so they plot stealthy impact vs time between false alarms | Analytic attacker, no executable benchmark. Still the methodological anchor |
| **Erba et al., ACSAC 2020**; **Jia et al., IJCIP 2021** | Constrained concealment and adversarial attacks on process detectors | Do not group both as offline-only: Erba §5.7 includes real-time WADI tests. Distinguish dataset experiments, online concealment, and active consequence optimization per paper |
| **Cook et al., TOPS 2026**; **AttackLLM** (2025); GridStratLLM, CritBench (2026); LLM-GridEval (PI, 2026) | Related LLM attack synthesis and OT evaluation systems | Avoid a shared exclusion claim: Cook and CritBench have original-text/artifact entries P12/P15; GridStratLLM and the PI's manuscripts require further original-source access. CritBench's current artifact also adds GRFICS tasks |
| **Zhou et al., "Towards Building AI-CPS with NVIDIA Isaac Sim"** (arXiv 2308.00055; ICSE-SEIP 2024 per DOI) | Isaac Sim benchmark of 8 Franka tasks with PPO/TRPO controllers; STL success and danger specs (RTAMT); falsification over initial configurations (random, Nelder-Mead, dual annealing; dual annealing best). Only on-policy RL trained with massive parallel envs | Reliability testing, not security. Its model + STL monitor + optimizer loop maps directly onto attacker + damage oracle + search |

## How existing testbeds simulate the process

| Process model | Example | PLC | Attack injection | Damage measure |
|---|---|---|---|---|
| Low-dimensional ODE chemical model | GRFICS (Ricker's simplified Tennessee Eastman in C++, Unity view, Modbus); DVCP (Simulink TE/VAM) | soft PLC; DVCP also with a real S7-1200 | scripts, Simulink attack blocks | binary explosion at 3200 kPa (GRFICS); lost production in $ (DVCP) |
| Hydraulic network solver | DHALSIM (WNTR/EPANET + MiniCPS/Mininet) | Python soft PLC, EtherNet/IP | config files; autoencoder concealment | none built in |
| Hand-written Python plant | ICSSIM (Docker, 50 ms updates) | Python soft PLC, Modbus/TCP | fixed Kali scripts | cyber/timing metrics only |
| Real lab process + HIL | HAI (boiler, turbine, water + dSPACE); SWaT/WADI | real DCS/PLCs | OPC automation tool, predefined open-loop | none; only CSV traces are public |
| Real PLC + reduced-order closed-loop simulation | PLCBench | 4 commercial PLCs | LLM agent | rule-based sustained-impact verdict |

Common characteristics of these examples, rather than universal limits of CPS testbeds:

- Attacks are scripted or configured.
- Damage metrics are absent, binary, or economic.
- Emulation is bound to real time. MiniCPS explicitly cannot speed up.
- A uniform search-oriented `reset/step` interface is not established by this table. Other prior work does use
  Gym-style interfaces (e.g., Sensor Deprivation Attacks, source ledger P20).
- Almost all model continuous processes. Discrete manufacturing with a physics engine (collisions, jams,
  misrouting) is rare, which is where this project's PLC-Lab/Isaac work differs.

## Sources

- PLCBench: https://arxiv.org/abs/2608.26882
- Baiting AI: https://arxiv.org/abs/2601.08481 ; wear-out on digital twins: https://arxiv.org/abs/2607.10830
- Smart fuzzing: https://arxiv.org/pdf/1909.05410 ; Active fuzzing: https://arxiv.org/pdf/2005.14124
- Erba RICSS 2024: https://cispa.de/en/research/publications/84340-on-practical-realization-of-evasion-attacks-for-industrial-control-systems ; code: https://github.com/Critical-Infrastructure-Systems-Lab/Practical-Evasion-Attacks
- FEVA-ICS: https://cispa.de/en/research/publications/213022-feva-ics-benchmarking-adversarial-robustness-of-machine-learning-based-intrusion-detection-systems-in-industrial-control-systems
- Urbina CCS 2016: https://users.soe.ucsc.edu/~alacarde/papers/ccs16.pdf
- Erba ACSAC 2020: https://arxiv.org/abs/1907.07487 ; Jia IJCIP 2021: https://arxiv.org/pdf/2105.10707
- Cook TOPS 2026: https://eprints.gla.ac.uk/384885/ ; AttackLLM: https://arxiv.org/html/2504.04187v1
- Isaac Sim AI-CPS benchmark: https://arxiv.org/abs/2308.00055
- GRFICS: https://www.usenix.org/system/files/conference/ase18/ase18-paper_formby.pdf ; ICSSIM: https://arxiv.org/pdf/2210.13325 ;
  HAI: https://www.usenix.org/conference/cset20/presentation/shin ; DHALSIM: https://github.com/Critical-Infrastructure-Systems-Lab/DHALSIM ;
  DVCP: https://www.blackhat.com/docs/us-15/materials/us-15-Krotofil-Rocking-The-Pocket-Book-Hacking-Chemical-Plant-For-Competition-And-Extortion-wp.pdf ;
  MiniCPS: https://arxiv.org/pdf/1507.04860
- Isaac Sim requirements: https://docs.isaacsim.omniverse.nvidia.com/6.1.0/installation/requirements.html ;
  Isaac Lab 3.0 install: https://isaac-sim.github.io/IsaacLab/release/3.0.0/source/setup/installation/index.html
