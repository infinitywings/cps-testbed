---
name: career-proposal
description: User is PI of an NSF CAREER draft on capability-conditioned evaluation of CPS defenses; the CPS testbed work serves it
metadata:
  node_type: memory
  type: project
  originSessionId: 759d9da3-4018-4e6a-b0ed-a7f07ca021a7
  modified: 2026-10-14T22:30:13.821Z
---

As of 2026-10-14 the user (PI, UNC Charlotte; first author of LLM-GridEval, co-author of INVARLLM) is
drafting an NSF CAREER proposal: "Capability-Conditioned Evaluation of Cyber-Physical Defenses Against
Adaptive, Process-Grounded Adversaries". Core claim: whether an anomaly detector "works" depends on the
attacker's declared capabilities, so they build bounded automated attackers ("evaluators") and run
matched comparisons varying one capability at a time — A (revise after the midpoint observation),
S (validated process relationships, via INVARLLM), M (validated predictive-model ranking) — reporting
physical consequence and detector alarm separately and confirming on fresh episodes.
Thrust 1 Measure / 2 Explain run on a HELICS + GridLAB-D IEEE-123 grid with an EV-aggregator attacker;
Thrust 3 Test reproduces selected effects on a PLC process (text: real Siemens S7-1200 + Factory I/O over
Modbus; Figure 2 of the draft says "two-vessel software mirror"). Education: "CPS Defense Claims Studio"
with CPU/replay modes. Detectors: NSIBF, GDN, TranAD.

**Why:** the user's stated goal (2026-10-14): build a **CPS anomaly-detection benchmark** = a versatile
CPS simulator (the PLC-Lab/Blender/MQTT toolchain in this workspace) that can reason about the potential
physical damage, plus an automatic, interactive, intelligent AI attacker that stress-tests a given
anomaly detector.
Closest prior work found 2026-10-14 (cite/differentiate): PLCBench (arXiv 2608.26882, LLM agents on real-PLC
HIL, measures sustained physical impact, no detector evaluated); Baiting AI (arXiv 2601.08481, multi-agent DRL
stealthy wear-out vs AI detectors, single testbed); Chen & Poskitt smart fuzzing (ASE 2019) / active fuzzing
(ISSTA 2020) on SWaT/WADI; Erba et al. RICSS 2024 (real-time evasion in DHALSIM, concealment only);
FEVA-ICS (CPSS 2026, black-box IDS robustness); Urbina CCS 2016 (impact vs time-between-false-alarms metric).
**How to apply:** judge testbed work against the proposal's PLC requirements — per-scan signal override
adapter, verified seeded reset, consequence grading (misrouting/collision/stall/unsafe actuator), alarm
kept separate, ~120 logged episodes/week. Related: [[plclab3d-setup]].
