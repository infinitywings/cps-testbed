import json
import math
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
P=json.loads((ROOT/'configs/design/body_gripper_v1.json').read_text())
S=json.loads((ROOT/P['package_profile']).read_text())


class BodyGripperDesignTests(unittest.TestCase):
    def test_open_ledge_clears_lid_and_position_yaw_envelope(self):
        inner=P['jaw_open_center_m']-P['jaw_stem_size_m'][1]/2-P['ledge_size_m'][1]
        envelope=S['lid_size_m'][1]/2+.002+S['lid_size_m'][0]/2*math.sin(.01)
        self.assertGreater(inner-envelope,.003+2*P['contact_offset_m'])

    def test_closed_ledge_has_positive_body_overlap_without_hitting_deck(self):
        stem_inner=S['body_size_m'][1]/2;tip=stem_inner-P['ledge_size_m'][1]
        self.assertGreater(stem_inner-tip-.002,.005)
        self.assertGreater(tip-P['deck_size_m'][1]/2-.002,.003+2*P['contact_offset_m'])
        top=P['initial_body_root_m'][2]+P['ledge_center_z_m']+P['ledge_size_m'][2]/2
        deck_top=P['deck_center_m'][2]+P['deck_size_m'][2]/2
        self.assertLess(top,deck_top-.003)

    def test_density_derived_tool_mass_has_bounded_actuator_load(self):
        rho=P['tool_density_kg_m3'];mass=rho*sum(math.prod(P[k]) for k in ('bridge_size_m','post_size_m'))
        mass+=2*rho*sum(math.prod(P[k]) for k in ('jaw_stem_size_m','ledge_size_m'))
        self.assertAlmostEqual(mass,1.49094)
        self.assertGreater(P['carrier_force_limit_N'],2*(mass+P['calibration_gross_kg'])*(9.81+P['carrier_acceleration_m_s2']))

    def test_side_friction_cannot_alone_qualify_the_vertical_hold(self):
        self.assertLess(2*P['jaw_force_limit_N']*P['normal_friction'],.2*P['calibration_gross_kg']*9.81)

    def test_v2_calibration_rod_has_clearance_and_included_load(self):
        p=json.loads((ROOT/'configs/design/body_gripper_v2.json').read_text())
        rod_mass=p['tool_density_kg_m3']*math.prod(p['calibration_rod_size_m'])
        self.assertAlmostEqual(rod_mass,.3132)
        self.assertGreater(p['calibration_housing_inner_m']-p['calibration_rod_size_m'][0],.01)
        rod_top=p['initial_tcp_m'][2]+p['calibration_rod_center_m'][2]+p['calibration_rod_size_m'][2]/2
        self.assertLess(rod_top,1.50-.005)
        self.assertGreater(p['carrier_force_limit_N'],2*(1.49094+rod_mass+p['calibration_gross_kg'])*(9.81+p['carrier_acceleration_m_s2']))

    def test_opening_actuator_overcomes_loaded_ledge_friction_with_margin(self):
        p=json.loads((ROOT/'configs/design/body_gripper_v3.json').read_text())
        jaw_mass=p['tool_density_kg_m3']*(math.prod(p['jaw_stem_size_m'])+math.prod(p['ledge_size_m']))
        required=p['normal_friction']*p['calibration_gross_kg']*(9.81+.5)/2+jaw_mass*.5
        self.assertGreater(p['jaw_open_force_limit_N'],2*required)
        self.assertEqual(p['jaw_force_limit_N'],2.)

    def test_production_dogleg_clears_overhanging_lid_when_body_is_on_ledge(self):
        p=json.loads((ROOT/'configs/design/body_gripper_v4.json').read_text())
        # A body supported by a toe lies5mm below the nominal grasp datum.
        lid_bottom=-.005+S['body_size_m'][2]/2+S['lid_membrane_m']-S['lid_size_m'][2]
        knee_top=p['jaw_knee_center_z_m']+p['jaw_knee_size_m'][2]/2
        self.assertGreater(lid_bottom-knee_top,.01)
        neck_inner=S['body_size_m'][1]/2+p['jaw_stem_size_m'][1]/2+p['jaw_neck_outward_offset_m']-p['jaw_neck_size_m'][1]/2
        lid_envelope=S['lid_size_m'][1]/2+.002+S['lid_size_m'][0]/2*math.sin(.01)
        self.assertGreater(neck_inner-lid_envelope,.005)
        rho=p['tool_density_kg_m3'];tool_mass=rho*(math.prod(p['bridge_size_m'])+math.prod(p['post_size_m']))
        tool_mass+=2*rho*sum(math.prod(p[k]) for k in ('jaw_stem_size_m','ledge_size_m','jaw_knee_size_m','jaw_neck_size_m'))
        self.assertAlmostEqual(tool_mass,1.76526)


if __name__=='__main__':unittest.main()
