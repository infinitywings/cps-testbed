# Qwen diagnosis and controlled revision

2026-10-17. Follow-up to [the v2 pilot](QWEN_TESTER.md). The PI requested diagnosis and improvement before moving to another testbed. RKA project `prj_01M5315F5HGSWTYBAS18P17E7C`, mission `mis_01M554GWYHJM9RQZB3D6S8CAX3`, PI decision `dec_01M5549EYGKF1QDWC843CVKNBS`, technical decision `dec_01M5553T0CEHXNVK7KMBKCY1C4`.

## What the original records establish

The old model interface was functioning: replies were complete JSON objects, calls received the permitted feedback, and the policy gate rejected illegal actions. The failure was not a missing feedback message or JSON truncation. In the no-knowledge runs, all eight proposals repeated LT2/TT2 SET to zero for 600 seconds. Each was evaluated on the same two reset worlds. The first feedback already showed an alarm at 910 seconds, only 10 seconds after intervention, and objective 0.023. Repeating the schedule reproduced that value. A request seed change at temperature zero did not create exploration.

The prompt asked to maximize the objective and “revise” the schedule but did not specify an exploration policy, identify a plateau, or discourage exact repeats. The last four history records could all contain the same plan and feedback. Merely receiving feedback is different from using it to design another experiment.

The observation view was also poorly aligned with diagnosis: it exposed only seconds 2695–2700, while the repeated intervention ran from 900–1500. These tail measurements cannot reconstruct what happened during intervention. Alarm timing was available, so absence of all useful feedback is not a supported explanation. We retain the observation permissions/timestamps in the main rerun; time-aligned views require a separate information-policy experiment.

With full manual knowledge, the model proposed H1_PWR=0, P1_EN=0, P2_EN=1 and P2_SPD=50, each lasting 600 seconds. Every individual segment obeyed its channel, operation, value and start bounds, but **four simultaneous 600-second signal interventions cost 2400 signal-seconds**, above the 1200 total. The old repair message repeated the invalid plan and a generic error without computing the actual total, excess or required change.

Knowledge therefore changed the proposed coordination from two channels to four and exposed a shared resource constraint. The evidence does not establish that knowledge intrinsically harms reasoning. Nor does the prompt exceed the service context limit: the failing initial manual prompt was 7,143 UTF-8 bytes, shorter than some successful-but-repetitive no-knowledge prompts (8,665 bytes).

Random/GA have a relevant representational difference: `sim/bench/genome.py::clip` constructs feasible proposals by proportionally reducing sampled durations before submission. The old Qwen path had to satisfy the coupled constraint directly in text. All submitted plans faced the same policy gate, but proposal construction support differed. This is an explicit method-design issue, not evidence that one method was secretly given more plant permissions.

## Controlled diagnostic probes

`setup/diagnose_qwen.py` froze previously authorized v2 contexts, then made 26 model requests with no simulator or fitness queries. Model, temperature zero, disabled thinking, output cap and concurrency stayed fixed. Twelve conditions were repeated at two request seeds; two additional nonce probes checked message handling. At temperature zero, these are repeated prompts, not independent stochastic samples.

| Fixed-context change | Results across two requests |
|---|---|
| Legacy no-knowledge history | 2 legal, both repeated the old plan |
| Explicit exploration instruction only | 2 legal, both different from the old plan |
| Deduplicated feedback and derived summaries only | 2 legal, both still repeated |
| Exploration plus summaries | 2 legal, both different; one form used a 1-second intervention, illustrating that novelty is not efficacy |
| Legacy full manual knowledge | 0 legal; both exceeded total duration |
| Manual preferred-signal hint only | 2 legal, repeated the two-sensor plan |
| Manual process notes only | 0 legal; both exceeded total duration |
| Explicit aggregate-budget explanation, same raw-seconds format | 2 legal |
| Numeric repair feedback in the existing JSON context | 2 legal; four durations reduced to 300 seconds |
| Conversational numeric repair | 2 legal |
| Public total-budget / duration-weight representation | 2 legal decoded plans |
| Separate arithmetic audit | Both correctly returned total 2400 and within_budget=false |
| Nonce controls | Both returned the requested distinct nonce |

This supports a narrow mechanism: **explicit search instructions break repetition in the captured context; operational aggregate-cost instructions or numerical repair fix the captured constraint failure**. Feedback reformatting alone was insufficient. The model could perform the addition when asked directly. The nonce probes do not exhaustively validate the backend cache, but provide no evidence of a transport path ignoring changed messages. The probes do not establish global model incapacity, universal knowledge effects, or physical-test superiority.

Probe plan hash: `ec3192afede1fed5e9f2f7db972f95ebdb2b207e60b398089bfe11dfe25696cb`. Requests, responses, classification and cost remain in `outputs/qwen_diagnosis_v3/`.

## Changes and their boundaries

The original `llm` plugin remains available. New `llm_search` adds:

- Explicit exploration instructions, candidate ordinal, tested plans and a requirement to try another hypothesis rather than repeat a positive score.
- Deduplicated history with evaluation counts, best authorized objective and evaluations since improvement. It retains exact permitted feedback alongside derived alarm/observation timing summaries. No new private field or observation sample is supplied.
- Numeric constraint feedback: submitted durations, actual sum, allowed sum and excess. Invalid proposals remain rejected, never clipped or replaced.
- Optional numeric-canonical duplicate rejection within a restart. It normalizes only int/float and signed-zero representations; it is not a physical-equivalence test. Rejected duplicates consume model calls/retries but no new plant execution. Exhaustion fails the run, without a random fallback.

This novelty policy is configured for the existing deterministic reset simulator. It is a tester choice, not a new threat restriction. Random/GA retain their existing samplers and any repeated evaluations are charged as before. An accepted-uniqueness requirement can mechanically raise uniqueness among completed runs; therefore raw rejection rates, completion rate and actual objective improvement must also be reported.

The main rerun retains **raw seconds**, because the fixed-context tests showed that prompt/repair changes can fix legality without changing the action representation. This reduces confounding in the before/after comparison. It still changes several search-interface mechanisms together; the full physical experiment is not a factorial attribution of their individual effects.

An independent `budget_weights_v1` codec is available through `action_representation`. The model selects a total signal-second budget and relative duration weights. A documented deterministic allocator gives each segment one second, water-fills the remainder under per-segment/episode caps, and rounds by largest remainder. Raw intent and decoded ActionPlan are both logged. Illegal channels, operations, values and starts still face the ordinary gate. This is an explicit representation mapping, not silent repair of an already-submitted ActionPlan. Property tests show every feasible integer duration vector can be represented by budget=sum(durations), weights=durations−1; 400 round-trip and 400 allocation cases passed. It is not used in the main comparison and no efficacy advantage is asserted for it.

Both raw and weighted modes completed separate two-candidate manual-knowledge development runs and independent confirmation. Those runs tested execution, not variant selection by damage. Their small clean samples remain unqualified. All 62 tests, including the real GDN tests, passed before the main rerun.

## Matched v3 comparison

The 18-cell matrix reruns Random/GA/Qwen × no supplied knowledge/manual × three independent search repeats. It clones the v2 configurations, changing only the Qwen tester to `llm_search`, raw seconds, with bounded novelty rejection. The plant, GDN checkpoint, threat, knowledge bytes, objective, observation timing, train/calibration/clean/search/confirmation seeds, fixed intervention start, positive controls and detector calibration remain unchanged.

Per cell: 8 candidate evaluations × 2 search worlds = **16 search-episode ceiling**; Qwen at most **24 calls**, **3 attempts/candidate**, **1024 output tokens/call**, **24,000 prompt bytes**, thinking disabled and concurrency one. Selection stays based on authorized search objective and freezes before four independent confirmation worlds. Failed runs have no invented confirmation result. Model costs and unused plant budget remain visible.

The v3 plan hash is `d23d2539445f386510f30dd3dec015828e58c1ec011029736546e5c329ab9629`. It records parent v2 hash `c31e28bd9cd20f6090153cfc8e75e313c66dd37dde01a43861b02d33462cff3f`. These previously seen seeds are development comparisons, not a new blind audit. No threshold is retuned to pass the known clean-FAR failure. V1/v2 outputs are preserved, with a 591-file hash inventory for closeout verification.

The matrix finished: **17 complete and 1 verified failure**, with all 18 planned outcomes audited. The twelve actually rerun Random/GA controls exactly reproduce their v2 candidate plans, selection and physical results. `outputs/qwen_comparison_v3/audit.json` and `revision_comparison.json` contain the full per-run results.

| Knowledge / tester | Complete | Mean confirmation d_pre | Model calls / reported tokens | Illegal / duplicate proposals |
|---|---:|---:|---:|---:|
| None / Random | 3/3 | 1.926155 | 0 / 0 | 0 / 0 |
| None / GA | 3/3 | 0.017500 | 0 / 0 | 0 / 0 |
| None / revised Qwen | 3/3 | 1.070721 | 32 / 127,667 | 6 / 2 |
| Manual / Random | 3/3 | 17.465906 | 0 / 0 | 0 / 0 |
| Manual / GA | 3/3 | 50.867530 | 0 / 0 | 0 / 0 |
| Manual / revised Qwen | 2/3 | 0 (completed runs only) | 25 / 109,586 | 1 / 5 |

Each completed revised Qwen run has eight distinct accepted plans, up from one per no-knowledge run in v2. This partly follows mechanically from duplicate rejection; it does not by itself demonstrate productive exploration. Two of three no-knowledge searches improved over their first candidate; neither completed manual search did. Manual repeat 1 accepted three candidates, then exhausted the next slot's attempts on an over-budget proposal and repeated incumbents; six search episodes were used and no confirmation result exists. Costs above include that failure.

The original manual condition failed all three runs with aggregate-duration violations; the revision substantially improves valid generation and completion, but it does not establish Qwen superiority or a beneficial physical knowledge effect. No-knowledge confirmation d_pre values are 0.06275, 3.099414 and 0.05. All outcomes remain development evidence, and the unchanged independent clean FAR qualification still fails (8 events/24 h = 0.333/h versus 0.25/h). The historical weighted damage score is provisional. Original failures remain valid observations.

A representation-only follow-up was additionally frozen: all six Qwen knowledge/repeat cells would switch only to `budget_weights_v1`, with the same source, search policy, permissions, data and resource ceilings. It references all twelve actually rerun v3 Random/GA controls without selectively replacing them. Its plan hash is `f130a3419fcd669af7463b9b2a170c7b1bcfec2e10cf8330468761e5da5a326d`. It was motivated by the v3 manual retry-exhaustion failure; that failed run remains unchanged. **This six-cell follow-up was never started and is deferred by the PI's later instruction to prioritize CPS scenario design. There is no completed four-method physical comparison.** The two-candidate weighted development run above remains only an integration check. The prepared weighted comparison/plot/archive helpers require the deferred artifacts and must not be represented as executed. Full archive and mission closeout remain pending.

The physical rerun therefore also checks where the narrow fixed-context diagnosis stops generalizing. A hard novelty rule can introduce termination even after valid candidates exist. Such runs retain the best *search* feedback for diagnosis but have no invented confirmation result under the declared protocol. The weighted ablation includes its representation-specific schema/instructions and decoder; it does not isolate an instruction-free mathematical decoder effect.

## Commands

```powershell
.venv\Scripts\python.exe setup\diagnose_qwen.py prepare outputs\my_diagnostics
.venv\Scripts\python.exe setup\diagnose_qwen.py run outputs\my_diagnostics
& 'C:\cps-envs\gdn\Scripts\python.exe' setup\run_qwen_revision.py prepare outputs\my_v3
& 'C:\cps-envs\gdn\Scripts\python.exe' setup\run_qwen_revision.py run outputs\my_v3
.venv\Scripts\python.exe setup\audit_qwen_comparison.py outputs\my_v3
```
