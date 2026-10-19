"""Render verified engineering outcomes, keeping failed cells visible."""
import argparse
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))


def main():
    p=argparse.ArgumentParser();p.add_argument('directory',type=Path);p.add_argument('--audit',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();out=a.directory.resolve();audit=json.loads(a.audit.read_text());design=json.loads((out/'design.json').read_text())
    if not audit['artifact_audit_passed']:raise ValueError('Resolve artifact audit errors before rendering accepted results')
    text=['# Factory unified runner: integration comparison v1','',
        'The actual four-branch OpenModelica factory is connected to the common runner with factory-trained GDN/MinMax and Random/GA/local Qwen. Threat permissions and knowledge remain separate configurable components.',
        '',f"All {len(audit['records'])} planned outcomes are retained: **{audit['complete_cells']} completed; {audit['failed_cells']} failed**. Artifact-integrity checks pass. This does not automatically qualify clean alarm performance or establish method superiority.",
        '', '## Frozen setup','',
        '- 4200 s horizon; interventions at 3600 s; fixed 0.1 s physical integration and existing controller/protection scans.',
        '- Eight logical candidate episodes per cell, one paired search seed per repeat, two shared fresh confirmation worlds; fixed selection before confirmation.',
        '- Two detectors × three methods × two knowledge conditions × two search repeats. Failed proposals consume model-call/retry resources; failed reserved simulations stay charged.',
        '- Six available normal-training worlds. GDN fits four and reserves two for model validation; MinMax fits six. Four threshold-calibration and four independent clean-evaluation worlds are disjoint from search/confirmation.',
        '- Both detectors use the same 25 instruments at 10 s median sampling. GDN windows never cross episode boundaries; future observations do not change past scores.',
        '- Primary consequence: positive shipment deficit integrated at 1 Hz in kg·s, against the same-seed clean reference. Spill/reject kg are separate. This is delivery delay, not destroyed material.',
        '- Actual FMU process physics with event-service downstream. These runs do not represent native ROS2/Isaac task completion.',
        '', '## Every planned cell','',
        '| Detector | Knowledge | Search | Repeat | Outcome | Pre-alarm delay (kg·s) | Total delay (kg·s) | Clean gate | Model calls |',
        '|---|---|---|---:|---|---:|---:|---|---:|']
    for r in audit['records']:
        if r['status']=='complete':
            values=f"{r['mean_pre_alarm_delay_kg_s']:.6g} | {r['mean_total_delay_kg_s']:.6g} | {'PASS' if r['clean_budget_met'] else 'FAIL'} | {r['model'].get('calls',0)}"
        else:values='— | — | — | '+str(r['failure'].get('budget',{}).get('model',{}).get('calls','unknown'))
        text.append(f"| {r['detector']} | {r['knowledge']} | {r['tester']} | {r['repeat']} | {r['status']} | {values} |")
    text+=['','Each value averages the two confirmation worlds for one frozen selection. A failed cell has no successful score and is never replaced by zero or removed from the table. A failed clean gate invalidates a fixed-FAR comparison for that configuration.','',
        '## Validation and provenance','',
        '- Short actual-FMU runner smoke, full-window fresh/fork equivalence, exact cache repetition, clean-prefix identity and independent seed effects are checked separately.',
        '- Restricted live-Qwen acceptance uses only pv.level SET, withholds physical-objective feedback and excludes all three supplied knowledge items. Two distinct legal plans complete in two model calls; controller-seen and physical measurements remain separate.',
        '- All referenced successful physical episodes undergo independent stock, custody, boundary-work and output reconstruction. Spill records are included explicitly.',
        '- The auditor reconstructs delivery-delay accumulation from raw shipped/reference arrays and the confirmation pre-alarm value from score timestamps and the frozen threshold. Policies, candidate counts, selection order, shared thresholds and matched method-independent configurations are checked.',
        '- Every cache hit still costs one logical plan/seed episode. Backend accounting records actual prefix/suffix integration and auxiliary evaluator-only references; wall time is not a matched resource.',
        '',f"Referenced unique physical episodes audited: {len(audit['ledgers'])}.",
        '', '## Limits','',
        'Two search repeats and two shared confirmation worlds are an engineering pilot, not a population ranking. One GDN training seed and one declared operating configuration are used. Knowledge inclusion is equal access, not equal use: Random/GA use structured channel preferences and Qwen sees text. No causal benefit is inferred from inclusion alone. Six-hundred-second attack windows censor longer propagation and recovery. Independent protection remains active, and no detector response policy is applied. Native robot capacity, empirical cleaning efficacy and total robot motor energy remain outside this comparison.',
        '', '## Reproduction and records','',
        'See [protocol](FACTORY_RUNNER_PROTOCOL.md) for exact component contracts and commands.',
        '',f"Study: `{out.relative_to(ROOT).as_posix()}`. The design, final plan, normal-data manifests, trained model/provenance, per-cell source snapshots, raw FMU bank, failures and independent audit are retained together.",
        '']
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text('\n'.join(text),encoding='utf-8')


if __name__=='__main__':main()
