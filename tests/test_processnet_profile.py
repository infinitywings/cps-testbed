import unittest
from types import SimpleNamespace
from sim.processnet.run import points,point_values
from sim.processnet.experiment import CapabilityView


class ProfileTests(unittest.TestCase):
    def test_readonly_measurements_are_not_silent_noop_actions(self):
        with self.assertRaises(ValueError):CapabilityView(points(),[],['waterLevel'])

    def test_view_can_read_spoofed_pv_without_leaking_true_level(self):
        registry=[p for p in points() if p.name in ('waterLevel','pv.level','sp.level','command.waterInlet')]
        plant=SimpleNamespace(physical={'waterLevel':1.2},control_log={'level':{'pv':.1,'sp':1.}},last_command={'waterInlet':.7},actions={'pv.level':.1})
        profile=CapabilityView(registry,['pv.level','command.waterInlet'],['pv.level'])
        self.assertEqual(profile.project(point_values(plant,registry)),{'pv.level':.1,'command.waterInlet':.7})

    def test_backend_does_not_advertise_absent_phase_controls(self):
        self.assertNotIn('command.phaseSteam',{p.name for p in points()})
        self.assertIn('command.phaseSteam',{p.name for p in points(phase=True)})

    def test_branch_and_protection_access_remain_independent(self):
        view=CapabilityView(points(),['waterP'],['command.waterValves[1]'])
        self.assertEqual(view.admit('command.waterValves[1]',.4)['value'],.4)
        with self.assertRaises(PermissionError):view.admit('reset.supply_high',1)
        with self.assertRaises(PermissionError):view.admit('command.waterValves[2]',.4)

    def test_reset_boolean_cannot_be_a_fractional_continuous_action(self):
        view=CapabilityView(points(),[],['reset.supply_high'])
        with self.assertRaises(ValueError):view.admit('reset.supply_high',.5)
        self.assertEqual(view.admit('reset.supply_high',1)['value'],1.)


if __name__=='__main__':unittest.main()
