# Related work (searched 2026-10-14)

The closest prior work to an executable CPS anomaly-detection benchmark with an adaptive attacker. Entries marked
*(abstract only)* were checked from the abstract page, not the full paper. Re-check 2026 preprints before citing.

## Closest work

| Work | What it does | Gap relative to this benchmark |
|---|---|---|
| **PLCBench** (Zhou et al., arXiv 2608.26882, Aug 2026) *(abstract only)* | LLM agents on a real-PLC HIL framework: 4 commercial PLCs × 4 closed-loop reduced-order process simulations, deterministic outcome verification. 75/240 episodes (31.3%) sustain physical impact. Richer process observation raises attainment after a process-linked write from 44.2% to 64.0% | Evaluates **no detector or defence** ("future defense evaluation") |
| **Baiting AI** (Pasikhani et al., arXiv 2601.08481, Jan 2026) *(abstract only)* | Multi-agent DRL, stealthy timed wear-out attacks on a water-treatment ICS against AI-based detectors | A single testbed study, not a reusable benchmark. Same group: stealthy wear-out on a UR10e digital twin, arXiv 2607.10830 |
| **Smart fuzzing** (Chen, Poskitt, Sun, Adepu, Zhang, ASE 2019); **Active fuzzing** (ISSTA 2020) | ML-guided search drives SWaT/WADI into 27 unsafe states; 2 attacks evade the invariant-based defence | Goal is unsafe-state coverage, not damage under an alarm constraint. Tied to the physical testbeds |
| **Erba et al., "On Practical Realization of Evasion Attacks for ICS"** (RICSS @ CCS 2024, best paper) | Extends DHALSIM to run evasion attacks in real time (MITM on EtherNet/IP); shows practical limits, e.g. packet replay triggers network errors. Code and dataset released | Evasion only hides anomalies and "does not impact the physical process"; no damage-maximising attacker |
| **FEVA-ICS** (Ghosh et al., ACM CPSS 2026) *(abstract only)* | Black-box robustness benchmark for ML-based ICS IDS; CorrShift query attack keeps physical plausibility | Detector evasion, apparently without closed-loop physical consequence |
| **Urbina et al., CCS 2016** | Adaptive attacker computes the max-impact undetected attack per threshold. ROC curves are meaningless against it, so they plot stealthy impact vs time between false alarms | Analytic attacker, no executable benchmark. Still the methodological anchor |
| **Erba et al., ACSAC 2020**; **Jia et al., IJCIP 2021** | Constrained concealment (white- and black-box) and GA-optimised adversarial attacks on SWaT/WADI/BATADAL detectors | Offline on recorded data |
| **Cook et al., TOPS 2026**; **AttackLLM** (2025); GridStratLLM, CritBench (2026); LLM-GridEval (PI, 2026) | LLM attack synthesis or attack-pattern generation for ICS and grid | No damage oracle with a detector harness, except LLM-GridEval in the grid |
| **Zhou et al., "Towards Building AI-CPS with NVIDIA Isaac Sim"** (arXiv 2308.00055; ICSE-SEIP 2024 per DOI) | Isaac Sim benchmark of 8 Franka tasks with PPO/TRPO controllers; STL success and danger specs (RTAMT); falsification over initial configurations (random, Nelder-Mead, dual annealing; dual annealing best). Only on-policy RL trained with massive parallel envs | Reliability testing, not security. Its model + STL monitor + optimizer loop maps directly onto attacker + damage oracle + search |

## How existing testbeds simulate the process

| Process model | Example | PLC | Attack injection | Damage measure |
|---|---|---|---|---|
| Low-dimensional ODE chemical model | GRFICS (Ricker's simplified Tennessee Eastman in C++, Unity view, Modbus); DVCP (Simulink TE/VAM) | soft PLC; DVCP also with a real S7-1200 | scripts, Simulink attack blocks | binary explosion at 3200 kPa (GRFICS); lost production in $ (DVCP) |
| Hydraulic network solver | DHALSIM (WNTR/EPANET + MiniCPS/Mininet) | Python soft PLC, EtherNet/IP | config files; autoencoder concealment | none built in |
| Hand-written Python plant | ICSSIM (Docker, 50 ms updates) | Python soft PLC, Modbus/TCP | fixed Kali scripts | cyber/timing metrics only |
| Real lab process + HIL | HAI (boiler, turbine, water + dSPACE); SWaT/WADI | real DCS/PLCs | OPC automation tool, predefined open-loop | none; only CSV traces are public |
| Real PLC + reduced-order closed-loop simulation | PLCBench | 4 commercial PLCs | LLM agent | rule-based sustained-impact verdict |

What they share:

- Attacks are scripted or configured.
- Damage metrics are absent, binary, or economic.
- Emulation is bound to real time. MiniCPS explicitly cannot speed up.
- None offers a gym-style `reset/step`.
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
