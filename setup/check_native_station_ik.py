"""Probe second-infeed IK against actual captured USD/URDF calibration."""
import argparse
import json
from pathlib import Path
import numpy as np
from sim.robotcell.kinematics import URDFKinematics

def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--server', type=Path, required=True)
    args = parser.parse_args(); root = Path(__file__).resolve().parents[1]
    spec = json.loads((root / 'configs/robot/ur10_cell.json').read_text())
    contract = json.loads((args.server / 'gripper_contract.json').read_text())
    plan = json.loads((args.server / 'planned_goals.json').read_text())
    kin = URDFKinematics((args.server / 'robot.urdf').read_text(), spec['joints'], contract['body'].split('/')[-1], contract['fk_tip_transform'])
    results = []
    for y in (-.75, -.65, -.6):
        q = np.array(plan['input_hover']['positions']); phases = {}
        for phase in ('hover', 'pick', 'place'):
            target = kin.forward(plan['input_'+phase]['positions']); target[1, 3] = y
            try:
                q, errors = kin.solve(target, q); phases[phase] = {'passed': True, **errors, 'joints': q.tolist()}
            except Exception as exc:
                phases[phase] = {'passed': False, 'error': repr(exc)}; break
        results.append({'y_m': y, 'phases': phases})
    (args.server / 'second_infeed_ik_probe.json').write_text(json.dumps(results, indent=2))
    print(json.dumps(results, indent=2))

if __name__ == '__main__':
    main()
