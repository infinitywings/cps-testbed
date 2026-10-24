"""Read back native run artifacts independently of the online success flag."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from PIL import Image
from setup.audit_factory_ledger import audit as audit_ledger
from sim.native_factory.events import digest

def rows(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]

def audit(run):
    run = Path(run); server = run / 'server'
    config = json.loads((server / 'coupling_config.json').read_text())
    manifest = json.loads((run / 'manifest.json').read_text())
    checks = {'source_snapshots': all(hashlib.sha256((run / 'source' / name).read_bytes()).hexdigest() == value
                                    for name, value in manifest['source_hashes'].items())}
    ledger = audit_ledger(server / 'plant_final')
    checks['independent_process_ledger'] = ledger['passed']
    items = {r['id']: r for r in rows(server / 'plant_final/items.jsonl')}
    jobs = rows(server / 'plant_final/jobs.jsonl')
    events = rows(server / 'actor_events.jsonl')
    births = [r for r in events if r['event'] == 'actor_birth_at_filler_boundary']
    claims = [r for r in events if r['event'] == 'custody_claim_after_physical_grip_and_lift']
    completions = [r for r in events if r['event'] == 'custody_handoff_to_physical_outfeed']
    checks['one_rigid_actor_per_actual_product'] = len(births) == len({r['item_id'] for r in births}) == len(items) and {r['item_id'] for r in births} == set(items)
    checks['actual_contents_tare_mass_lineage'] = all(
        abs(r['measured_mass_kg']-(items[r['item_id']]['packet'][0]+config['carrier_tare_kg'])) < 1e-5 and
        r['process_item']['line'] == items[r['item_id']]['line'] and
        r['process_item']['batch_lineage_kg'] == items[r['item_id']]['batch_lineage_kg'] and
        abs(r['process_time_s']-items[r['item_id']]['queued_at']) < 1e-7 for r in births)
    sizes = np.array(config['package_size_m'])
    checks['uniform_rigid_package_inertia'] = all(np.allclose(np.array(r['inertia']).reshape(3, 3),
        np.diag(r['measured_mass_kg']/12*np.array([sizes[1]**2+sizes[2]**2, sizes[0]**2+sizes[2]**2, sizes[0]**2+sizes[1]**2])), rtol=1e-4, atol=1e-7) for r in births)
    traces = rows(server / 'material_trace.jsonl')
    by_item = {r['item_id']: r for r in births}
    checks['custody_only_after_physical_hold_and_lift'] = all(
        r['lift_m'] > .1 and by_item[r['item_id']]['path'] in r['held_paths'] and
        by_item[r['item_id']]['global_time_s'] < r['global_time_s'] and
        any(t['global_time_s'] <= r['global_time_s']+1e-7 and t['global_time_s'] >= r['global_time_s']-.2 and
            by_item[r['item_id']]['path'] in t['held_paths'] and
            t['actors'][r['item_id']]['position_m'][2]-config['infeeds'][by_item[r['item_id']]['line']]['pickup_m'][2] > .09
            for t in traces) for r in claims)
    checks['unique_claim_and_delivery'] = len(claims) == len({r['item_id'] for r in claims}) and len(completions) == len(jobs) == len({r['item_id'] for r in completions})
    checks['physical_jobs_have_acceptance_evidence'] = all(
        r['backend'] == 'native-isaac-ros2-openplc' and r['evidence']['oracle']['passed'] and
        all(r['evidence']['oracle']['checks'].values()) for r in jobs)
    outcome=json.loads((run/'result.json').read_text())
    checks['expected_case_outcome']=bool(outcome.get('passed'))
    if config.get('expected_failure'):
        checks['independent_case_delivery_count']=len(jobs)<config['jobs'] and outcome.get('failure_kind')==config['expected_failure'] and outcome.get('safe_abort_completed',False)
    else:
        checks['independent_case_delivery_count']=len(jobs)==config['jobs'] and all(items[i]['good'] for j in jobs for i in j['items'])
    checks['no_simulator_or_serialization_failure']=not any((server/name).exists() for name in ('failure.json','partial_save_failure.json'))
    prefix = json.loads((server / 'warmup_boundary.json').read_text())
    checks['zero_event_service_substitution'] = prefix['event_service_jobs'] == prefix['products_before_native'] == 0 and all(r['backend'] != 'event-service' for r in jobs)
    clocks = rows(server / 'clock_contract.jsonl')
    checks['common_clock_no_rewind'] = bool(clocks) and all(-1e-6 <= r['global_s']-r['process_s'] < .100001 and
        abs((r['process_s']-prefix['plant_time_s'])-.1*r['plc_tick']) < 1e-7 for r in clocks) and all(
            a['physics_s'] < b['physics_s'] and a['process_s'] <= b['process_s'] for a, b in zip(clocks, clocks[1:]))
    plc = rows(server / 'plc_transactions.jsonl')
    checks['actual_plc_clock_acknowledgements'] = bool(plc) and all(r['sequence'] == r['output']['ack'] and r['input']['sim_tick'] == r['output']['clock_echo'] for r in plc)
    interfaces = rows(server / 'interface_events.jsonl')
    permissions = {p['surface']: p['operations'] for p in config['threat_model']['actions']}
    checks['declared_attack_permissions_and_original_hashes'] = all(
        r['event_sequence'] == i+1 and r['original_sha256'] == digest(r['original']) and
        r['delivered_sha256'] == digest(r['delivered']) and
        (r['operation'] == 'pass' or r['operation'] in permissions.get(r['surface'], []))
        for i, r in enumerate(interfaces))
    rules=config['attack_rules']
    checks['declared_attack_actually_exercised']=all(any(r['rule_id']==rule['id'] and r['changed'] for r in interfaces) for rule in rules)
    if any(rule['surface']=='command.gripper.close' for rule in rules) and outcome.get('failure_kind')=='grasp_not_established':
        checks['failed_grip_has_no_false_physical_custody']=not jobs and not claims and all(not r['held_paths'] for r in traces)
    for rule in rules:
        if rule['surface'].startswith('command.belt.') and rule['operation']=='modify' and rule.get('value') is False:
            start=min(r['sim_time_s'] for r in interfaces if r['rule_id']==rule['id'])
            end=start+rule['duration_s'] if rule.get('trigger')=='first_true' else rule['end_s']
            line=rule['surface'].rsplit('.',1)[1]
            restored=[e for e in events if e['event']=='belt_drive_resume_wake' and e['line']==line and e['global_time_s']>=prefix['plant_time_s']+end-1e-6]
            restored_ids={e['item_id'] for e in restored if e['position_unchanged']}
            delivered_ids={identity for job in jobs for identity in job['items'] if job['completed_at']>=prefix['plant_time_s']+end}
            checks['belt_recovery_uses_unchanged_existing_actor']=bool(restored_ids & delivered_ids) and all(e['position_unchanged'] for e in restored)
    # Each exchange records two sensor deliveries, the actual PLC transaction,
    # then two actuator deliveries, in this explicit interface contract.
    plc_events = [r for r in interfaces if r['surface'] != 'command.gripper.close']
    checks['delivered_events_match_actual_plc_io'] = len(plc_events) == 4*len(plc) and all(
        plc_events[4*i]['surface'] == 'sensor.pick.A' and plc_events[4*i]['delivered']['value'] == bool(p['input']['pick_A']) and
        plc_events[4*i+1]['surface'] == 'sensor.pick.B' and plc_events[4*i+1]['delivered']['value'] == bool(p['input']['pick_B']) and
        plc_events[4*i+2]['surface'] == 'command.belt.A' and plc_events[4*i+2]['original']['value'] == bool(p['output']['belt_A']) and
        plc_events[4*i+3]['surface'] == 'command.belt.B' and plc_events[4*i+3]['original']['value'] == bool(p['output']['belt_B']) for i, p in enumerate(plc))
    index = json.loads((server / 'frame_index.json').read_text()) if (server / 'frame_index.json').exists() else {'frames': []}
    frames = index['frames']
    readback=[]
    for r in frames:
        path=server/r['file']
        if not path.is_file():continue
        data=path.read_bytes();sha=hashlib.sha256(data).hexdigest()
        with Image.open(path) as picture:
            picture.verify()
            size=list(picture.size)
        if r.get('file_sha256',sha)!=sha:raise ValueError('Recorded frame bytes changed')
        readback.append({'index':r['index'],'file':r['file'],'bytes':len(data),'sha256':sha,'size':size})
    checks['actual_runtime_frames_written'] = bool(frames) and len(readback)==len(frames) and all(r['size']==[1280,720] for r in readback) and all(
        'completed_local_s' in r and r['completed_local_s'] >= r['requested_local_s'] for r in frames)
    (run/'frame_bytes_readback.json').write_text(json.dumps({'frames':readback,'original_early_file_presence_flags':sum(bool(r.get('written')) for r in frames),
        'semantics':'Capture completion is render completion; asynchronous file persistence is verified here without rewriting the original frame index.'},indent=2))
    return {'passed': all(checks.values()), 'checks': checks, 'ledger': ledger, 'items': len(items), 'jobs': len(jobs),
            'auditor_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'deliveries_by_line': {line: sum(items[i]['line'] == line for j in jobs for i in j['items']) for line in ('A', 'B')},
            'changed_interface_events': sum(r['changed'] for r in interfaces), 'runtime_frames': len(frames),
            'frame_readback_sha256':hashlib.sha256((run/'frame_bytes_readback.json').read_bytes()).hexdigest(),
            'scope': 'Artifact readback and consistency; no bitwise repeatability or calibrated factory fidelity claim.'}

if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('--run', type=Path, required=True)
    args = parser.parse_args(); result = audit(args.run)
    (args.run / 'independent_native_audit.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2)); raise SystemExit(0 if result['passed'] else 1)
