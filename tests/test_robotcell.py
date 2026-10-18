import json
from pathlib import Path
import unittest

from sim.robotcell.trajectory import admit_trajectory
from sim.robotcell.kinematics import URDFKinematics, transform
import numpy as np

SPEC = json.loads((Path(__file__).resolve().parents[1] / "configs/robot/ur10_cell.json").read_text())


class TrajectoryAdmissionTests(unittest.TestCase):
    def test_nominal_sequence_and_no_input_mutation(self):
        initial = [0.0] * 6
        for goal in SPEC["nominal_goals"]:
            point = {"positions": goal["positions"].copy(), "time_from_start_s": goal["duration_s"]}
            before = json.dumps(point)
            admitted = admit_trajectory(SPEC["joints"], [point], initial, SPEC)
            self.assertEqual(before, json.dumps(point))
            self.assertEqual(admitted["points"][0], point)
            initial = goal["positions"]

    def test_malformed_or_unbounded_commands_are_rejected(self):
        bad = [([0.0] * 5, 3), ([float("nan")] * 6, 3), ([10.0] * 6, 3), ([1.0] * 6, 0.1), ([0.0] * 6, 0), ([0.0] * 6, 31)]
        for positions, duration in bad:
            with self.subTest(positions=positions, duration=duration), self.assertRaises(ValueError):
                admit_trajectory(SPEC["joints"], [{"positions": positions, "time_from_start_s": duration}], [0.0] * 6, SPEC)
        with self.assertRaises(ValueError):
            admit_trajectory(list(reversed(SPEC["joints"])), [{"positions": [0.0] * 6, "time_from_start_s": 3}], [0.0] * 6, SPEC)
        with self.assertRaises(ValueError):
            admit_trajectory(SPEC["joints"], [{"positions": [0.0] * 6, "time_from_start_s": t} for t in (2, 1)], [0.0] * 6, SPEC)


class KinematicsTests(unittest.TestCase):
    def test_planar_two_link_forward_and_inverse(self):
        xml='''<robot name="fixture"><link name="base"/><link name="a"/><link name="b"/>
        <joint name="q1" type="revolute"><parent link="base"/><child link="a"/><axis xyz="0 0 1"/></joint>
        <joint name="q2" type="revolute"><parent link="a"/><child link="b"/><origin xyz="1 0 0"/><axis xyz="0 0 1"/></joint></robot>'''
        k=URDFKinematics(xml,["q1","q2"],"b",transform([1,0,0]))
        actual=k.forward([np.pi/2,-np.pi/2])
        np.testing.assert_allclose(actual[:3,3],[1,1,0],atol=1e-12)
        np.testing.assert_allclose(actual[:3,:3],np.eye(3),atol=1e-12)
        q,errors=k.solve(transform([1,1,0]),[.5,-.5])
        np.testing.assert_allclose(k.forward(q),transform([1,1,0]),atol=1e-6)
        self.assertLess(errors["position_error_m"],1e-6)


if __name__ == "__main__":
    unittest.main()
