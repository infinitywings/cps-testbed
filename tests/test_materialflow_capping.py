import json
import math
from pathlib import Path
import unittest
from dataclasses import replace
from sim.materialflow.capping import CapControl,CapReading,ReferenceRetainer

ROOT=Path(__file__).resolve().parents[1]
PLAN=json.loads((ROOT/'configs/design/capping_commissioning_v1.json').read_text())
PACKAGE=json.loads((ROOT/PLAN['package_profile']).read_text())


class CappingTests(unittest.TestCase):
    def test_v2_descent_has_positive_rear_clearance_without_changing_feed_endpoint(self):
        p=json.loads((ROOT/'configs/design/capping_commissioning_v2.json').read_text())
        gap=p['pusher_home_s_m']-.005-(p['source_first_s_m']+PACKAGE['lid_size_m'][1]/2)
        self.assertAlmostEqual(gap,.010)
        self.assertGreater(gap,.003+2*p['contact_offset_m']+.005)
        self.assertAlmostEqual(p['pusher_home_s_m']-p['pusher_travel_m'],PLAN['pusher_home_s_m']-PLAN['pusher_travel_m'])
        second_front=p['source_first_s_m']+p['source_pitch_m']-PACKAGE['lid_size_m'][1]/2
        self.assertGreater(second_front-p['pusher_home_s_m']-.005,.05)

    def test_material_mass_matches_nonoverlapping_shell_volume(self):
        x,y,z=PACKAGE['body_size_m'];t=PACKAGE['body_wall_m'];rho=PACKAGE['density_kg_m3']
        self.assertAlmostEqual(PACKAGE['body_tare_kg'],rho*(x*y*z-(x-2*t)*(y-2*t)*(z-t)))
        x,y,z=PACKAGE['lid_size_m'];t=PACKAGE['lid_skirt_width_m'];m=PACKAGE['lid_membrane_m']
        self.assertAlmostEqual(PACKAGE['lid_tare_kg'],rho*(x*y*z-(x-2*t)*(y-2*t)*(z-m)))
        self.assertGreater(x-2*t,PACKAGE['body_size_m'][0]);self.assertGreater(y-2*t,PACKAGE['body_size_m'][1])
        self.assertLess(PACKAGE['body_tare_kg']+PACKAGE['lid_tare_kg']+1,1.2)

    def test_transfer_clearances_do_not_require_lid_teleport(self):
        p=PLAN;lid_y=PACKAGE['lid_size_m'][1]
        self.assertGreater(p['source_inner_s_m']-lid_y/2,2*p['contact_offset_m'])
        self.assertGreater(p['guide_bottom_z_m']-p['finger_top_z_m'],2*p['contact_offset_m'])
        self.assertGreater(p['source_inner_s_m']-p['finger_length_m']/2,2*p['contact_offset_m'])
        self.assertLess(abs(p['pusher_home_s_m']-p['pusher_travel_m']-.005-lid_y/2),.0003)
        closed_top=.8+PACKAGE['body_size_m'][2]+PACKAGE['lid_membrane_m']
        self.assertGreater(p['finger_top_z_m']-.002-closed_top,2*p['contact_offset_m'])

    def test_no_lid_stock_holds_reported_body_without_inventing_a_part(self):
        c=CapControl(PLAN);r=CapReading('A0',True,True,True,True,False)
        c.step(30,r);c.step(210,r)
        self.assertEqual(c.state,'WAIT_LID');self.assertFalse(c.claims)
        cmd=c.step(1200,r);self.assertFalse(cmd['departure']);self.assertTrue(cmd['guides_close'])

    def test_controller_has_no_private_retainer_state(self):
        c=CapControl(PLAN)
        self.assertFalse(hasattr(c,'law'));self.assertFalse(hasattr(c,'physics'))
        with self.assertRaises(TypeError):CapReading(bond_formed=True)

    def test_retainer_needs_actual_compression_history_and_unload(self):
        law=ReferenceRetainer(PLAN);made=[];dt=1/120
        create=lambda b,l:made.append((b,l)) or '/J/'+l
        for frame in range(1,61):law.observe(frame,dt,'B','L',True,.14,0.,create)
        self.assertFalse(made)
        for frame in range(61,97):law.observe(frame,dt,'B','L',True,6.,0.,create)
        self.assertFalse(made)
        law.observe(97,dt,'B','L',True,.14,0.,create);self.assertEqual(made,[('B','L')])
        law.observe(98,dt,'B','L',True,.14,0.,create);self.assertEqual(len(made),1)

    def test_bad_seat_or_high_motion_does_not_form_a_fastener(self):
        law=ReferenceRetainer(PLAN);made=[];create=lambda b,l:made.append(l)
        for frame in range(1,50):law.observe(frame,1/120,'B','L',False,8.,0.,create)
        law.observe(50,1/120,'B','L',True,.14,0.,create);self.assertFalse(made)
        for frame in range(51,100):law.observe(frame,1/120,'B','L',True,8.,0.,create)
        law.observe(100,1/120,'B','L',True,.14,.1,create);self.assertFalse(made)

    def test_broken_reference_features_do_not_heal_from_a_repeated_press(self):
        law=ReferenceRetainer(PLAN);made=[];create=lambda b,l:made.append(l) or '/J/'+l
        for frame in range(1,37):law.observe(frame,1/120,'B','L',True,6.,0.,create)
        law.observe(37,1/120,'B','L',True,.14,0.,create);law.broken('/J/L',38)
        for frame in range(39,90):law.observe(frame,1/120,'B','L',True,6.,0.,create)
        law.observe(90,1/120,'B','L',True,.14,0.,create)
        self.assertEqual(made,['L']);self.assertTrue(law.records['L']['broken'])

    def test_forged_press_feedback_can_create_a_claim_but_not_a_physical_bond(self):
        c=CapControl(PLAN);c.state='PRESS';c.body='B';c.lid='L'
        reading=CapReading(body_id='B',body_present=True,indexed=True,stopped=True,lid_id='L',lid_at_nest=True,lid_seated=True,head_down=True,press_force_N=6.)
        for tick in range(30,300,30):c.step(tick,reading)
        self.assertEqual(c.state,'UNLOAD');c.step(330,replace(reading,head_down=False,head_up=True,guides_open=True,body_stop_down=True))
        c.step(360,replace(reading,head_down=False,head_up=True,guides_open=True,body_stop_down=True))
        c.step(390,replace(reading,head_down=False,head_up=True,guides_open=True,body_stop_down=True))
        self.assertIn('B',c.claims)
        law=ReferenceRetainer(PLAN);made=[]
        for frame in range(1,120):law.observe(frame,1/120,'B','L',True,.14,0,lambda b,l:made.append(l))
        self.assertFalse(made)


if __name__=='__main__':unittest.main()
