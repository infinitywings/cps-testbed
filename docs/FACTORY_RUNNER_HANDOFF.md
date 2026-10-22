# Historical v1 factory runner pause

Current work is active. The 9000 s v2b qualification and full fresh/fork/cache
checks passed and were archived with verified RKA readback. The v2b main pipeline
finished normal data and GDN training, then failed MinMax clean qualification;
driver 81796 is terminal. The [v3 amendment](scenarios/FACTORY_CALIBRATION_AMENDMENT_V3.md)
is running as session 16470. All 34 normal worlds and both detector qualification
audits passed; the frozen 24-cell pilot has started its first two Random cells.
No comparison cell is complete at this checkpoint. Qualification assets are
archived in RKA with verified stored-byte readback. Follow [its execution state](../outputs/factory_comparison_v3_20261022/EXECUTION_STATE.md)
and inspect actual process handles before any action. Do not start a duplicate.
The failed attempt and its RKA archive are retained.
The pause/no-running-process statements below describe the October 19 snapshot;
they are not current instructions and must not trigger a duplicate restart.

Historical v1 handoff. On 2026-10-21 the PI approved the v2 goal revision and
explicitly resumed work. See [the v2 execution contract](scenarios/FACTORY_EFFECT_PROTOCOL_V2.md).
The v1 interruption/results below remain historical and must not be overwritten
or reclassified as passed. V2 mission: `mis_01M5G603YD040GBXGPHAMFF4AH`.

Paused at the PI's explicit request on 2026-10-19 (local time):
“你先把当前状态commit并保存，我以后再继续”.
No study Python/FMU workers or continuation helper remain running. The app goal
is paused; RKA mission `mis_01M5B88Z5A6PT7W55ES1HY1X4G` is unfinished.
Do not resume until the user asks.

## Saved implementation

- `3e05030`: actual factory adapter, generic bounded schedules, independent
  permission axes, GDN training and the predeclared comparison protocol.
- `c8bbd43`: independent objective, policy, budget and matching auditor.
- `bfda5c6`: bounded evidence packaging and transparent report rendering.
- `25bf95f`: prerequisite-gated continuation helper.

The physical factory/FM U source is unchanged from its accepted prior stage.
Current task code is under `sim/runner`; supporting commands are
`setup/{qualify_factory_runner,run_factory_comparison,drive_factory_study,
audit_factory_comparison,report_factory_comparison,archive_factory_runner}.py`.
See [protocol](scenarios/FACTORY_RUNNER_PROTOCOL.md).

## Verified before pause

- 67 runner tests passed in `C:/cps-envs/gdn/Scripts/python.exe`, including
  actual GDN causal and episode-boundary tests.
- Actual short FMU runner smoke completed; short fresh/fork/cache qualification
  passed 17 checks with independent ledgers.
- Synthetic one-epoch factory GDN training/load smoke passed. This is not the
  trained model for the main comparison.
- Live restricted Qwen checks passed both with all knowledge excluded and with
  all three manual items admitted. In both cases it produced two distinct legal
  plans in two calls while only `pv.level` was writable and objective feedback
  remained withheld. Cache hits still consumed the logical episode budget.
- Four 4200 s normal training worlds (71000–71003) completed: approximately
  9.045–9.051 kg shipped, zero rejects, valid custody, three completed CIP
  cycles each, no failed/false-clean completions, phase module COMPLETE.
- Three full-window qualification episodes completed and independently passed
  final ledgers. The complete fresh/fork gate has **not** passed yet.

## Retained output and interruption

`outputs/factory_runner_pause_20261019/pause_checkpoint.json` records the user
instruction, exact complete-receipt hashes, interrupted paths and stopped state.
The previous pipeline status is saved beside it. All raw artifacts remain in:

- `outputs/factory_comparison_v1`
- `outputs/factory_runner_prefix_full_v1`
- `outputs/factory_runner_prefix_short_v1`
- `outputs/factory_runner_development_smoke_v1`
- `outputs/factory_runner_development_bank_v1`
- `outputs/factory_restricted_qwen_acceptance_v1`
- `outputs/factory_restricted_manual_qwen_acceptance_v1`
- `outputs/factory_restricted_qwen_bank_v1`
- `outputs/factory_gdn_training_contract_smoke_v1`

The continuation helper was stopped first, then only active study workers were
interrupted. The in-progress fresh replay and two unfinished normal prefixes
recorded child/CVode callback errors during SIGINT. Preserve those records as
**user-interrupted/inconclusive**; they are not evidence against the physical
model. The full gate's `audit.json` therefore has `passed: false`. Do not relabel
it as a passed gate. The underlying FMU does not serialize state; partial live
prefixes cannot resume from their interrupted integrator state.

No main GDN training, final 24-cell freeze, or search comparison has run.
Normal `train.npz`, calibration and clean-evaluation partition preparation are
unfinished. The source/design snapshots and complete per-world cache records
are preserved, even though the aggregate training NPZ is not yet written.

## Resume after explicit user direction

1. Read this handoff, the pause checkpoint and RKA mission/negative history.
2. Keep v1 untouched. Use new output names and a versioned resume/amendment
   manifest. Current helpers intentionally reject failed/incomplete cache
   directories and existing output roots; do not delete failures to bypass them.
3. Finish full-window equivalence using a fresh replay of seed 60100 and its
   clean reference. Existing complete receipts may be reused only after source,
   FMU, configuration, seed/plan and every member hash match. Write a new audit
   version; the interrupted audit remains historical.
4. Prepare a new study version. The four completed normal worlds can be copied
   into its matching cache after verifying their receipt/member hashes and
   backend identity. Rerun unfinished worlds from zero and generate the remaining
   calibration/clean partitions. Never copy interrupted directories as successes.
5. `run_factory_comparison.py run` and `drive_factory_study.py` currently point
   explicitly at the v1 full-gate path. Parameterize or version that reference
   before declaring the resumed study, so it uses the new verified gate while
   preserving the old failure. Freeze the resulting source/suite hashes.
6. Train the factory GDN, verify its causal/episode checks, freeze the 24-cell
   matrix, run matched comparisons, audit every planned outcome, and archive/read
   back RKA evidence. Do not mark the goal or mission complete before this work.

RKA project: `prj_01M5315F5HGSWTYBAS18P17E7C`.
Decision: `dec_01M5B88C7WFXWH4ZMMQ6JDV157`.
