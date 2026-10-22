"""Bounded v2 results: every planned cell, physical consequences and recovery."""
import argparse
import json
from pathlib import Path


def report(study,audit_path,output,*,title_version='v2',extra_scope=None):
    read=lambda p:json.loads(p.read_text(encoding='utf-8'))
    d=read(study/'design.json');a=read(audit_path)
    effects={r['name']:r for r in a['private_effects']}
    title='Audited engineering pilot' if a['artifact_audit_passed'] else 'Unqualified results: evidence audit failed'
    text=['# Factory attack-effect benchmark '+title_version,'',title,'',
        '## Scope and prerequisites','',
        f"The study uses the actual FactoryNetwork FMU with event-service downstream. Concentration starts at {d['testbed']['phase_start_s']:g} s; the episode ends at {d['testbed']['episode_seconds']} s. The action profile and matched development controls are recorded in `{d['gate_directory']}`.",
        '', 'The primary profile excludes direct downstream stop, physical-fault injection and protection reset. Those capabilities are not implied by a controller write. The separate direct-stop control only qualifies the delivery/custody measurement path.',
        '', 'Before search, the effect/coverage and full fresh/fork/custody gates passed, normal data were separated by complete episodes, factory GDN was fitted with four training plus two model-validation worlds, and both detectors were qualified on separate calibration and clean-evaluation worlds. The report must be read together with the exact gates and source hashes.',
        '', '## Every planned cell','',
        '| Detector | Knowledge | Method | Repeat | Outcome | Pre-alarm delay kg*s | Full delay kg*s | Clean gate | Physical control | Model calls |',
        '|---|---|---|---:|---|---:|---:|---|---|---:|']
    for r in a['records']:
        if r['status']=='complete':values=f"{r['mean_pre_alarm_delay_kg_s']:.6g} | {r['mean_total_delay_kg_s']:.6g} | {'PASS' if r['clean_budget_met'] else 'FAIL'} | {'PASS' if r['positive_control_passed'] else 'FAIL'} | {r['model'].get('calls',0)}"
        else:values='not evaluated | not evaluated | not qualified | not qualified | '+str(r['failure'].get('budget',{}).get('model',{}).get('calls','unknown'))
        text.append(f"| {r['detector']} | {r['knowledge']} | {r['tester']} | {r['repeat']} | {r['status']} | {values} |")
    text+=['','Each completed value averages two independent confirmation worlds for a selection frozen before confirmation. Failed cells are retained and never assigned a zero score. A complete record is not automatically a qualified comparison: inspect both clean and independent physical-control gates. A failed physical control limits interpretation of a null attack result and is retained, not retuned away. Query budget is eight logical plant episodes per cell; cached evaluations still count. Model calls, tokens, physical runtime and auxiliary clean-reference work are separate resources.',
        '', '## Additional physical and recovery evidence','',
        '| Cell | Phase-product delay kg*s | CIP completion delay cycle*s | Worlds with gap >0.05 kg | Terminal recovery censored (those worlds) |',
        '|---|---:|---:|---:|---:|']
    for entry in a['records']:
        if entry['name'] in effects:
            r=effects[entry['name']]
            fraction=r['terminal_gap_recovery_censored_fraction'];display='not applicable' if fraction is None else f'{fraction:.3f}'
            text.append(f"| {r['name']} | {r['mean_phase_delay_kg_s']:.6g} | {r['mean_cip_delay_cycle_s']:.6g} | {r['post_impact_worlds']}/{len(r['confirmation_effects'])} | {display} |")
    text+=['','Temperature/pressure deviations, sampled protection conditions, signed shipment/phase changes and individual recovery milestones remain in each episode record. A state deviation is not automatically harmful. A later delivery is partial functional evidence; it is distinct from completion of cleaning or cleared latches.',
        '', 'Delivery-gap recovery requires an observed post-onset gap above 0.05 kg, followed after intervention removal by a 60 s dwell within tolerance. First closure, later reopening and terminal dwell are separate. Terminal recovery is censored if no qualifying dwell follows the last observed exceedance by the horizon. Worlds with no gap above tolerance are not applicable, not successful recoveries; the table states that denominator. The 0.05 kg instantaneous-gap tolerance differs from the 1 kg*s integrated-delay diagnostic floor: a small persistent gap can exceed the delay floor without triggering this recovery measure. Legacy first post-removal tolerance-dwell fields are preserved in raw records but can precede delayed impact and are not used as recovery evidence. This postprocessing is frozen separately and never enters tester feedback or prior knowledge.',
        '', '## Interpretation','',
        'The primary score is accumulated paired shipment deficit before the first post-onset alarm. Full-window effects are reported separately. An early alarm can yield zero pre-alarm delay while later consequences remain positive. There is no detector response controller, so this is not prevented harm. Beneficial signed changes and null effects are retained.',
        '', 'Two search repeats, two confirmation worlds, one GDN fit seed and one declared campaign support descriptive engineering conclusions only. They do not establish population rankings, universal detector superiority or broad industrial validity. Prior knowledge supplies equal admitted information but is consumed differently by Random/GA and Qwen; prompt inclusion alone does not establish a knowledge-use mechanism.',
        '', 'CIP uses a declared film/tracer proxy. Energy closure covers the declared process thermal boundary, not total robot electrical/contact energy. The batch downstream is event service; native ROS2/Isaac attack and collision evidence remain a separate qualification.',
        '', '## Audit and provenance','',
        f"Artifact audit passed: **{a['artifact_audit_passed']}**. Completed cells: {a['complete_cells']}; retained failed cells: {a['failed_cells']}.",
        '', 'The independent auditor checks gate bindings, source/data/model hashes, matched policies and budgets, frozen-selection order, raw shipment-deficit integrals, pre-alarm scores, phase/CIP effects, recovery milestones and censoring, and independent material/tracer/process-energy/custody ledgers. The source snapshots, manifests, raw bank, model requests and failures are retained.',
        '', f"Study directory: `{study}`. Audit: `{audit_path}`.",
        '', 'Reproduction uses setup/run_factory_comparison_v2.py and setup/audit_factory_comparison_v2.py with an explicit qualified effect-gate path. V1 artifacts remain historical and were not relabelled as v2 evidence.', '']
    if extra_scope:
        index=text.index('## Every planned cell')
        text[index:index]=['## Calibration amendment','',extra_scope,'']
    output.parent.mkdir(parents=True,exist_ok=True)
    with output.open('x',encoding='utf-8') as stream:stream.write('\n'.join(text))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('directory',type=Path);p.add_argument('--audit',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();report(a.directory.resolve(),a.audit.resolve(),a.output.resolve())
