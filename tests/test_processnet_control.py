import unittest
from sim.processnet.control import PI,PIConfig,LatchedProtection,ProtectionRule


class ProcessControlTests(unittest.TestCase):
    def test_saturation_does_not_accumulate_windup(self):
        controller=PI(PIConfig(kp=.1,ki=.2,rate_per_s=10))
        controller.scan(0,0,.1)
        for _ in range(200):controller.scan(100,0,.1)
        self.assertLessEqual(abs(controller.integral),1)
        output,record=controller.scan(0,1,.1)
        self.assertEqual(output,0)

    def test_manual_to_auto_is_bumpless_with_zero_integral_gain(self):
        controller=PI(PIConfig(kp=.5,ki=0,rate_per_s=10))
        output,_=controller.scan(10,2,1,mode='manual',manual=.6)
        restored,_=controller.scan(10,2,.1)
        self.assertAlmostEqual(output,restored)

    def test_requested_and_rate_limited_commands_remain_distinct(self):
        controller=PI(PIConfig(kp=1,ki=0,rate_per_s=.2))
        output,record=controller.scan(0,0,.5,mode='manual',manual=2)
        self.assertAlmostEqual(output,.1)
        self.assertEqual(record['unlimited_output'],2)
        self.assertEqual(record['bounded_output'],1)

    def test_trip_requires_independent_clear_dwell_and_explicit_reset(self):
        protection=LatchedProtection([ProtectionRule('safety.pressure',high=3)],{'pump':0},reset_clear_s=.3)
        output,_=protection.scan({'safety.pressure':4},{'pump':1},.1,reset=True)
        self.assertEqual(output['pump'],0)
        for _ in range(5):output,_=protection.scan({'safety.pressure':2},{'pump':1},.1)
        self.assertEqual(output['pump'],0)
        output,record=protection.scan({'safety.pressure':2},{'pump':1},.1,reset=True)
        self.assertEqual(output['pump'],1);self.assertTrue(record['reset_accepted'])

    def test_invalid_safety_measurement_causes_trip(self):
        protection=LatchedProtection([ProtectionRule('safety.level',low=.1)],{'heater':0})
        output,_=protection.scan({'safety.level':float('nan')},{'heater':1},.1)
        self.assertEqual(output['heater'],0)


if __name__=='__main__':unittest.main()
