import json
import unittest
from dataclasses import replace
from pathlib import Path
from sim.materialflow.q502 import ProofControl, ProofImage
from sim.materialflow.contact_filters import shared_filter_paths

ROOT = Path(__file__).resolve().parents[1]
PLAN = json.loads((ROOT/'configs/design/q502_retention_v1.json').read_text())


class ProofTests(unittest.TestCase):
    def initial(self):
        c = ProofControl(PLAN)
        i = ProofImage(body_tag='A000', lid_tag='LA000', robot_clear=True,
                       body_position_m=(.65,.25,.84), deck_load_kg=1.126,
                       lid_relative_z_m=.0391)
        return c, i

    def loaded(self):
        c, i = self.initial()
        c.step(0,i,request_body='A000',reported_gross_kg=1.126)
        i = replace(i,clamp_contact_N=(1.,1.),clamp_strokes_m=(.031,.031))
        c.step(30,i);c.step(210,i)
        self.assertEqual(c.state,'DOCK')
        i=replace(i,gantry_y_m=-.35)
        self.assertTrue(c.step(240,i)['coarse_lower'])
        i=replace(i,coarse_z_m=-.28)
        self.assertTrue(c.step(270,i)['hooks_close'])
        i=replace(i,hook_strokes_m=(.014,.014),fine_z_m=.0027)
        c.step(300,i)
        c.step(330,replace(i,lid_pull_N=.08))
        self.assertEqual(c.state,'PROOF')
        return c,i

    def test_only_measured_continuous_contact_can_pass(self):
        c,i=self.loaded();i=replace(i,lid_pull_N=2.)
        for tick in range(360,961,30):c.step(tick,i)
        self.assertEqual(c.verdict,'PASS');self.assertEqual(c.hold_samples,21)
        self.assertEqual(c.state,'FINE_HOME')
        c.step(990,replace(i,fine_z_m=0.))
        c.step(1020,replace(i,fine_z_m=0.,hook_strokes_m=(0.,0.)))
        c.step(1050,replace(i,coarse_z_m=0.))
        c.step(1080,replace(i,gantry_y_m=0.))
        c.step(1110,replace(i,clamp_strokes_m=(0.,0.)))
        self.assertEqual(c.state,'READY_UNLOAD');self.assertFalse(c.scrap_reserved)

    def test_commanded_force_and_elapsed_time_do_not_pass(self):
        c,i=self.loaded()
        for tick in range(360,8000,30):c.step(tick,replace(i,lid_pull_N=0.))
        self.assertEqual(c.verdict,'INDETERMINATE')
        self.assertEqual(c.reason,'phase_timeout:PROOF')

    def test_force_gap_restarts_continuous_window(self):
        c,i=self.loaded()
        for tick in range(360,811,30):c.step(tick,replace(i,lid_pull_N=2.))
        c.step(840,replace(i,lid_pull_N=1.7))
        for tick in range(870,1441,30):c.step(tick,replace(i,lid_pull_N=2.))
        self.assertIsNone(c.verdict)
        c.step(1470,replace(i,lid_pull_N=2.));self.assertEqual(c.verdict,'PASS')

    def test_lid_separation_rejects_even_at_correct_force(self):
        c,i=self.loaded();c.step(360,replace(i,lid_pull_N=2.,lid_relative_z_m=.0400))
        self.assertEqual(c.verdict,'REJECT');self.assertEqual(c.state,'FAULT_HELD')
        self.assertTrue(c.scrap_reserved);self.assertTrue(c.last_command['hold_all'])

    def test_whole_body_lift_is_not_a_good_lid(self):
        c,i=self.loaded();c.step(360,replace(i,lid_pull_N=2.,body_position_m=(.65,.25,.842)))
        self.assertEqual(c.verdict,'INDETERMINATE')

    def test_lid_tilt_is_not_hidden_by_center_height(self):
        c,i=self.loaded();c.step(360,replace(i,lid_pull_N=2.,lid_gap_m=.0008))
        self.assertEqual(c.verdict,'REJECT')

    def test_support_loss_is_not_a_good_lid(self):
        c,i=self.loaded();c.step(360,replace(i,lid_pull_N=2.,deck_load_kg=.1))
        self.assertEqual(c.reason,'body_moved_or_support_lost')

    def test_robot_intrusion_holds_actuators(self):
        c,i=self.loaded();command=c.step(360,replace(i,robot_clear=False))
        self.assertEqual(c.verdict,'INDETERMINATE');self.assertTrue(command['hold_all'])

    def test_hardstop_cannot_substitute_for_a_test(self):
        c,i=self.loaded();c.step(360,replace(i,lid_pull_N=2.,fine_z_m=.0059))
        self.assertEqual(c.reason,'fine_axis_hardstop')

    def test_minimum_mass_is_checked_before_loading(self):
        for mass in (None,float('nan'),.3):
            c,i=self.initial();c.step(0,i,request_body='A000',reported_gross_kg=mass)
            self.assertEqual(c.verdict,'INDETERMINATE')

    def test_full_scrap_bin_blocks_admission(self):
        c,i=self.initial();c.step(0,replace(i,scrap_count=3),request_body='A000',reported_gross_kg=1.126)
        self.assertEqual(c.state,'IDLE');self.assertFalse(c.scrap_reserved)

    def test_bad_feedback_is_not_an_implicit_clear(self):
        with self.assertRaises(ValueError):ProofImage(robot_clear=1)
        with self.assertRaises(ValueError):ProofImage(lid_pull_N=float('nan'))

    def test_actual_hook_drawings_clear_body_and_overlap_lid(self):
        package=json.loads((ROOT/'configs/design/reference_package_v3.json').read_text());p=PLAN
        inner_stem=p['hook_closed_y_m']-p['hook_stem_size_m'][1]/2
        foot_tip=inner_stem-p['hook_foot_size_m'][1]
        self.assertGreater(foot_tip,package['body_size_m'][1]/2+2*p['contact_offset_m'])
        self.assertLess(foot_tip,package['lid_size_m'][1]/2-2*p['contact_offset_m'])
        self.assertAlmostEqual(p['hook_stem_center_z_m']-p['hook_stem_size_m'][2]/2,
                               p['hook_foot_center_z_m']+p['hook_foot_size_m'][2]/2)

    def test_raised_revision_keeps_reference_proof_criteria(self):
        p=json.loads((ROOT/'configs/design/q502_retention_v2.json').read_text())
        for key in ('proof_force_N','proof_force_tolerance_N','proof_hold_s','maximum_relative_displacement_m','maximum_body_displacement_m'):
            self.assertEqual(p[key],PLAN[key])
        self.assertGreater(p['gantry_reference_z_m']-.03-.0125,1.7)
        self.assertGreater(.25+p['frame_post_y_offset_m'],1.)
        center=p['robot_work_volume_center_m'];size=p['robot_work_volume_size_m']
        self.assertLessEqual(center[0]-size[0]/2,.65-.32)
        self.assertGreaterEqual(center[0]+size[0]/2,.65+.32)
        self.assertGreater(center[2]+size[2]/2,p['gantry_reference_z_m']+.01)

    def test_tag_alignment_is_frozen_after_clamp_and_bounded(self):
        p=json.loads((ROOT/'configs/design/q502_retention_v4.json').read_text());c=ProofControl(p)
        _,i=self.initial();i=replace(i,body_position_m=(.65,.25094,.84),clamp_contact_N=(1.,1.))
        c.step(0,i,request_body='A000',reported_gross_kg=1.126);c.step(30,i);command=c.step(210,i)
        self.assertAlmostEqual(command['gantry_y_target_m'],-.34906)
        c.step(240,replace(i,body_position_m=(.65,.25194,.84)))
        self.assertAlmostEqual(c.last_command['gantry_y_target_m'],-.34906)

    def test_out_of_travel_tag_cannot_start_probe(self):
        p=json.loads((ROOT/'configs/design/q502_retention_v4.json').read_text());c=ProofControl(p)
        _,i=self.initial();i=replace(i,body_position_m=(.65,.27,.84),clamp_contact_N=(1.,1.))
        c.step(0,i,request_body='A000',reported_gross_kg=1.126);c.step(30,i);c.step(210,i)
        self.assertEqual(c.verdict,'INDETERMINATE');self.assertEqual(c.state,'FAULT_HELD')

    def test_two_hooks_two_counterparties_are_common_not_paired(self):
        paths=shared_filter_paths(['HookMinus','HookPlus'],['Lid','Body'])
        self.assertEqual(paths[:2],['Lid','Body']);self.assertNotEqual(len(paths),2)
        self.assertEqual(paths[2],'/World/Floor')

    def test_full_factory_filter_labels_preserved(self):
        requested=['Lid'+str(i) for i in range(6)]+['Body'+str(i) for i in range(18)]
        self.assertEqual(shared_filter_paths(['Minus','Plus'],requested),requested)

    def test_lid_offset_alignment_uses_the_public_lid_not_body_center(self):
        p=json.loads((ROOT/'configs/design/q502_retention_v7.json').read_text());c=ProofControl(p)
        _,i=self.initial();i=replace(i,body_position_m=(.65,.25094,.84),lid_position_m=(.65062,.2520773,.8791),clamp_contact_N=(1.,1.))
        c.step(0,i,request_body='A000',reported_gross_kg=1.126);c.step(30,i);command=c.step(210,i)
        self.assertEqual(c.state,'DOCK');self.assertAlmostEqual(command['gantry_y_target_m'],.2520773-.60)
        c.step(240,replace(i,lid_position_m=(.65062,.2510773,.8791)))
        self.assertAlmostEqual(c.last_command['gantry_y_target_m'],.2520773-.60)

    def test_missing_or_excessive_lid_offset_cannot_start_lid_aligned_test(self):
        p=json.loads((ROOT/'configs/design/q502_retention_v7.json').read_text())
        for position in (None,(.65,.253,.8791)):
            c=ProofControl(p);_,i=self.initial();i=replace(i,lid_position_m=position,clamp_contact_N=(1.,1.))
            c.step(0,i,request_body='A000',reported_gross_kg=1.126);c.step(30,i);c.step(210,i)
            self.assertEqual(c.state,'FAULT_HELD');self.assertEqual(c.verdict,'INDETERMINATE')


class LooseLidV9Tests(unittest.TestCase):
    """Q502 v9: a lid beyond the 1.35 mm seated domain but within the skirt clearance can only be rejected."""
    V8 = json.loads((ROOT/'configs/design/q502_retention_v8.json').read_text())
    V9 = json.loads((ROOT/'configs/design/q502_retention_v9.json').read_text())

    def clamped(self, plan, lid_y):
        c = ProofControl(plan)
        i = ProofImage(body_tag='A002', lid_tag='LA002', robot_clear=True, body_position_m=(.6519, .25094, .84),
                       deck_load_kg=1.126, lid_relative_z_m=.0391, lid_position_m=(.6504, lid_y, .8791),
                       clamp_contact_N=(1., 1.))
        c.step(0, i, request_body='A002', reported_gross_kg=1.126)
        c.step(30, i)
        c.step(210, i)
        return c, i

    def proof(self, c, i):
        """Drive DOCK..SEEK into PROOF with the v8/v9 axis targets."""
        p = c.plan
        i = replace(i, gantry_y_m=c.dock_target)
        c.step(240, i)
        i = replace(i, coarse_z_m=p['probe_lower_z_m']-p['probe_home_z_m'])
        c.step(270, i)
        i = replace(i, hook_strokes_m=(p['hook_open_y_m']-p['hook_closed_y_m'],)*2)
        c.step(300, i)
        c.step(330, replace(i, lid_pull_N=.14))
        return i

    def test_v9_profile_is_v8_plus_the_rule(self):
        for k, v in self.V8.items():
            if k not in ('id', 'status', 'previous_profile', 'basis'):
                self.assertEqual(self.V9[k], v, k)
        self.assertEqual(self.V9['maximum_recoverable_lid_offset_y_m'], .0016)

    def test_a002_offset_was_indeterminate_under_v8(self):
        c, _ = self.clamped(self.V8, .25244)  # 1.50 mm: the acceptance v1b A002 image
        self.assertEqual((c.state, c.reason), ('FAULT_HELD', 'lid_tag_missing_or_outside_fixture_domain'))

    def test_v9_aligns_on_the_lid_and_rejects_a_loose_lid(self):
        c, i = self.clamped(self.V9, .25244)
        self.assertEqual(c.state, 'DOCK')
        self.assertTrue(c.outside_seated)
        self.assertAlmostEqual(c.dock_target, .25244-self.V9['gantry_home_world_y_m'])
        i = self.proof(c, i)
        self.assertEqual(c.state, 'PROOF')
        c.step(360, replace(i, lid_pull_N=.14, lid_relative_z_m=.0391+.002))  # the loose lid lifts with the hooks
        self.assertEqual((c.verdict, c.reason, c.state), ('REJECT', 'lid_relative_separation', 'SCRAP_LIFT'))

    def test_v9_retained_offset_lid_never_passes(self):
        c, i = self.clamped(self.V9, .25244)
        i = self.proof(c, i)
        p = self.V9
        held = replace(i, lid_pull_N=p['proof_force_N'], fine_velocity_m_s=0.)
        tick = 360
        while c.state == 'PROOF' and tick < 360+round((p['proof_hold_s']+2)*600):
            c.step(tick, held)
            tick += 30
        self.assertEqual((c.verdict, c.reason), ('INDETERMINATE', 'retained_lid_outside_seated_domain'))

    def test_v9_keeps_seated_and_out_of_clearance_rules(self):
        c, _ = self.clamped(self.V9, .25094+.0013)  # inside the seated domain: normal job, not flagged
        self.assertEqual(c.state, 'DOCK')
        self.assertFalse(c.outside_seated)
        c, _ = self.clamped(self.V9, .25094+.0017)  # beyond the skirt clearance
        self.assertEqual(c.reason, 'lid_tag_missing_or_outside_fixture_domain')
        c = ProofControl(self.V9)
        _, i = ProofTests().initial()
        i = replace(i, lid_position_m=None, clamp_contact_N=(1., 1.))
        c.step(0, i, request_body='A000', reported_gross_kg=1.126)
        c.step(30, i)
        c.step(210, i)
        self.assertEqual(c.reason, 'lid_tag_missing_or_outside_fixture_domain')


if __name__=='__main__':unittest.main()
