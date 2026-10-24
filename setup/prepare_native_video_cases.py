"""Predeclare matched native demonstration configurations, before recording."""
import argparse
import copy
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(); args.output.mkdir(parents=True, exist_ok=False)
    base = json.loads((ROOT / 'configs/robot/native_factory_v1.json').read_text())
    base.update(jobs=2,input_timeout_s=120, post_failure_observe_s=30, record_until_sim_s=240)
    scenarios = {'normal': copy.deepcopy(base)}
    belt = copy.deepcopy(base)
    belt['threat_model'] = {'observations': ['command.belt.A'],
        'actions': [{'surface': 'command.belt.A', 'operations': ['modify']}],
        'knowledge': {'public_layout': True, 'nominal_motion_schedule': True}}
    belt['attack_rules'] = [{'id': 'belt_A_suppression', 'surface': 'command.belt.A', 'operation': 'modify',
                            'value': False, 'trigger': 'first_true', 'duration_s': 180.}]
    scenarios['belt_A_modification_recovery'] = belt
    photoeye = copy.deepcopy(base)
    photoeye['threat_model'] = {'observations': ['sensor.pick.A'],
        'actions': [{'surface': 'sensor.pick.A', 'operations': ['drop']}], 'knowledge': {'public_layout': True}}
    photoeye['attack_rules'] = [{'id': 'photoeye_A_interception', 'surface': 'sensor.pick.A', 'operation': 'drop',
                                'trigger': 'first_true', 'duration_s': 30.}]
    photoeye['expected_failure'] = 'input_not_ready'
    scenarios['photoeye_A_event_interception'] = photoeye
    grip = copy.deepcopy(base)
    grip['threat_model'] = {'observations': ['command.gripper.close'],
        'actions': [{'surface': 'command.gripper.close', 'operations': ['modify']}], 'knowledge': {'public_layout': True}}
    grip['attack_rules'] = [{'id': 'grip_command_interception', 'surface': 'command.gripper.close', 'operation': 'modify',
                            'value': False, 'trigger': 'first_true', 'duration_s': 20.}]
    grip['expected_failure'] = 'grasp_not_established'
    scenarios['gripper_command_negative'] = grip
    records = []
    for name, configuration in scenarios.items():
        path = args.output / (name+'.json'); path.write_text(json.dumps(configuration, indent=2))
        records.append({'name': name, 'configuration': path.name, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()})
    (args.output / 'case_manifest.json').write_text(json.dumps({'cases': records,
        'matching': 'Same process, seed, geometry, PLC, capacities, robot schedule and supervisor timeout; only declared attack profile/rules and expected result differ.',
        'common_comparison_window_s': 240, 'purpose': 'Matched two-delivery runtime demonstrations, not a replacement for equal-budget Random/GA/Qwen evaluation.'}, indent=2))

if __name__ == '__main__':
    main()
