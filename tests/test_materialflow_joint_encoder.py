"""Velocity semantic counterexamples from the preserved loaded-hold failure."""
import unittest
from sim.materialflow.joint_encoder import JointEncoderRate


class JointEncoderCounterexamples(unittest.TestCase):
    def test_first_sample_cannot_claim_a_measured_velocity(self):
        sensor=JointEncoderRate(1/120);self.assertIsNone(sensor.update(1,[0.]*6))

    def test_stationary_encoders_are_distinct_from_solver_bias(self):
        sensor=JointEncoderRate(1/120);sensor.update(1,[-3.8,-2.,-1.2,-1.4,1.57,-2.26])
        measured=sensor.update(2,[-3.8,-2.,-1.2,-1.4,1.57,-2.26])
        self.assertEqual(max(map(abs,measured)),0.)

    def test_actual_encoder_motion_cannot_be_hidden_by_zero_solver_velocity(self):
        sensor=JointEncoderRate(1/120);sensor.update(1,[0.]*6)
        measured=sensor.update(2,[.005,0.,0.,0.,0.,0.]);self.assertGreater(max(map(abs,measured)),.02)

    def test_missing_or_repeated_samples_fail_closed(self):
        for next_frame in (1,3):
            sensor=JointEncoderRate(1/120);sensor.update(1,[0.]*6)
            with self.assertRaises(ValueError):sensor.update(next_frame,[0.]*6)


if __name__=='__main__':unittest.main()
