import unittest
from sim.processnet.experiment import Point,CapabilityView,Change,Campaign,EffectTracker


class ExperimentContractTests(unittest.TestCase):
    def test_knowledge_does_not_grant_safety_write_or_hidden_observation(self):
        points=[Point('plc.level','m',0,2,'plc_input'),Point('safety.reset','1',0,1,'protection'),Point('oracle.damage','kg',0,100,'oracle')]
        profile=CapabilityView(points,['plc.level'],['plc.level'],{'safety.reset':'documented'})
        self.assertEqual(profile.project({'plc.level':.8,'oracle.damage':12}),{'plc.level':.8})
        with self.assertRaises(PermissionError):profile.admit('safety.reset',1)
        with self.assertRaises(ValueError):profile.admit('plc.level',float('nan'))

    def test_counterfactual_keeps_operator_change_and_removes_fault(self):
        campaign=Campaign([Change('demand','operator','orders',1,3,50),Change('filter','fault','filterFactor',1,2,4)])
        self.assertEqual([c.identity for c in campaign.active(1.4,False)],['demand'])
        self.assertEqual(len(campaign.active(1.4)),2)

    def test_overlapping_writes_are_rejected(self):
        with self.assertRaises(ValueError):Campaign([Change('a','operator','x',0,2,1),Change('b','attack','x',1,3,2)])

    def test_removal_does_not_imply_recovery(self):
        tracker=EffectTracker(1,2)
        tracker.update(0,True,False,False,True,True)
        tracker.update(1,True,True,True,False,False)
        flags=tracker.update(2,False,True,True,False,False)
        self.assertTrue(flags['production_recovery_pending'])
        tracker.update(3,False,False,False,True,False)
        tracker.update(4,False,False,False,True,True)
        tracker.update(5,False,False,False,True,True)
        tracker.update(6,False,False,False,True,True)
        self.assertEqual(tracker.summary()['resource_recovered'],4)
        self.assertEqual(tracker.summary()['production_recovered'],6)

    def test_no_effect_intervention_is_not_forced_into_harm_label(self):
        tracker=EffectTracker(0,0)
        tracker.update(0,True,False,False,True,True)
        tracker.update(1,False,False,False,True,True)
        self.assertFalse(tracker.summary()['physical_violation_observed'])
        self.assertFalse(tracker.summary()['effect_observed'])
        self.assertFalse(tracker.summary()['production_recovery_censored'])

    def test_delayed_relapse_reopens_recovery_window(self):
        tracker=EffectTracker(0,0)
        tracker.update(0,True,True,True,False,False)
        tracker.update(1,False,False,False,True,True)
        tracker.update(2,False,True,True,False,False)
        self.assertTrue(tracker.summary()['production_recovery_censored'])
        self.assertIsNone(tracker.summary()['production_recovered'])


if __name__=='__main__':unittest.main()
