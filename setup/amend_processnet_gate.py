"""Preserve gate v1 and combine its unchanged physical checks with stronger reset evidence."""
import argparse
import hashlib
import json
from pathlib import Path


def main():
    p=argparse.ArgumentParser();p.add_argument('--study',type=Path,required=True);p.add_argument('--reset-study',type=Path,required=True);p.add_argument('--circuit-coarse',type=Path,required=True);p.add_argument('--circuit-fine',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    base=json.loads((a.study/'audit.json').read_text());supp=json.loads((a.reset_study/'audit.json').read_text())
    plan=json.loads((a.study/'plan.json').read_text());sp=json.loads((a.reset_study/'plan.json').read_text())
    differences={name for name,digest in sp['source_hashes'].items() if name in plan['source_hashes'] and plan['source_hashes'][name]!=digest}
    allowed={'sim/processnet/plant.py','sim/processnet/run.py','sim/processnet/experiment.py'}
    read=lambda file:[json.loads(line) for line in file.read_text().splitlines()]
    jobs=read(a.study/'planned_pause/jobs.jsonl')
    pause=read(a.study/'planned_pause/trace.jsonl')
    nominal={r['time_s']:r for r in read(a.study/'nominal/trace.jsonl')}
    prefix=max(abs(r['physical'][k]-nominal[r['time_s']]['physical'][k]) for r in pause if r['time_s']<3600 for k in r['physical'])
    resumed=min((j['completed_at'] for j in jobs if j['completed_at']>=5400),default=None)
    pause_effect={'applied_s':3600,'removed_s':5400,'first_resumed_delivery_s':resumed,
                  'prefix_abs_error':prefix,'max_extra_queue_items':max(r['queue']-nominal[r['time_s']]['queue'] for r in pause if 3600<=r['time_s']<=5400)}
    coarse=read(a.circuit_coarse/'trace.jsonl');fine=read(a.circuit_fine/'trace.jsonl')
    common_times=[r['time_s'] for r in coarse]==[r['time_s'] for r in fine]
    mass_difference=max(abs(x['outputs'][k]-y['outputs'][k]) for x,y in zip(coarse,fine) for k in ('waterMass','hotM','coldM'))
    temperature_difference=max(abs(x['outputs'][k]-y['outputs'][k]) for x,y in zip(coarse,fine) for k in ('waterT','hotT','coldT'))
    commands_identical=read(a.circuit_coarse/'commands.jsonl')==read(a.circuit_fine/'commands.jsonl')
    circuit_plans=[json.loads((p/'plan.json').read_text()) for p in (a.circuit_coarse,a.circuit_fine)]
    circuit_passed=all(json.loads((p/'result.json').read_text())['completed'] for p in (a.circuit_coarse,a.circuit_fine))
    checks={'all_original_run_audits':all(r['passed'] for r in base['runs'].values()),
            'all_unchanged_physical_mechanisms':all(v for k,v in base['mechanisms'].items() if k not in ('explicit_reset','circuit_refinement')),
            'original_reset_mismatch_retained':not base['mechanisms']['explicit_reset'] and not base['passed'],
            'stronger_reset_gate':supp['passed'],
            'fixed_control_clock_refinement':circuit_passed and common_times and commands_identical and
                mass_difference<=plan['criteria']['circuit_refinement_mass_kg_max'] and temperature_difference<=plan['criteria']['circuit_refinement_temperature_k_max'],
            'circuit_same_binary_and_scan':all(p['fmu_sha256']==plan['fmu_sha256'] and p['control_scan_s']==.2 for p in circuit_plans),
            'planned_pause_stops_delivery':not any(3600<j['completed_at']<5400 for j in jobs),
            'planned_pause_matched_prefix':prefix<=1e-9,
            'planned_pause_queue_effect':pause_effect['max_extra_queue_items']>0,
            'planned_pause_delivery_recovery':resumed is not None and resumed<=5520,
            'identical_compiled_physics':plan['fmu_sha256']==sp['fmu_sha256'],
            'only_declared_interface_instrumentation_changes':differences<=allowed}
    files=[a.study/'audit.json',a.study/'plan.json',a.reset_study/'audit.json',a.reset_study/'plan.json']
    files += [p/n for p in (a.circuit_coarse,a.circuit_fine) for n in ('plan.json','result.json','trace.jsonl','commands.jsonl')]
    result={'version':'processnet-base-gate-v2','passed':all(checks.values()),'checks':checks,
            'original_gate_passed':base['passed'],'reset_supplement_version':sp['version'],
            'amendment':'Replace the incorrect unsafe-reset acceptance expectation with rejection plus acceptance after metered clearance, logged at scan time. Repeat circuit refinement with identical .2s control scans and identical command histories: v1 incorrectly varied both control scan and physical communication step. All original failures retained; no physical or convergence tolerance relaxed.',
            'declared_source_differences':sorted(differences),
            'planned_pause_effect':pause_effect,
            'corrected_circuit_refinement':{'max_mass_difference_kg':mass_difference,'max_temperature_difference_k':temperature_difference,'identical_command_history':commands_identical},
            'scope':base['scope'],'evidence_hashes':{str(f.resolve()):hashlib.sha256(f.read_bytes()).hexdigest() for f in files},
            'concentration_condensation_prerequisite_satisfied':all(checks.values())}
    (out/'audit.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2));return 0 if result['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
