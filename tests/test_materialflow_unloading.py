import json
from pathlib import Path
from dataclasses import replace
import unittest
from sim.materialflow.handling import HandlingImage
from sim.materialflow.receiving import EntryReading,OutboundControl
from sim.materialflow.dry_chain import ZoneReading
from sim.materialflow.unloading import UnloadControl,UnloadImage,target_pose

ROOT=Path(__file__).resolve().parents[1]
PLAN=json.loads((ROOT/'configs/design/robot_unloading_v1.json').read_text())
OUT=json.loads((ROOT/PLAN['outbound_profile']).read_text())


class UnloadTests(unittest.TestCase):
    def setup_job(self):
        u=UnloadControl(PLAN);u.start('A000','A','GOOD',1.126,0,proof_verdict='PASS',fixture_clear=True)
        h=HandlingImage(q_tag='A000',q_load_kg=1.126,q_stopped=True)
        i=UnloadImage(h,EntryReading(robot_clear=True),True)
        return u,i

    def done(self,u,image,tick,**changes):
        h=replace(image.handling,motion_done=True,motion_token=u.token(),**changes)
        return u.step(tick,replace(image,handling=h))

    def binding(self):
        u,i=self.setup_job();self.done(u,i,0);self.done(u,i,30)
        u.step(750,replace(i,handling=replace(i.handling,jaws_closed=True)))
        self.assertEqual(u.state,'U_BIND');return u,i

    def after_contact(self):
        u,i=self.binding();u.drain_messages()
        u.step(780,i,({'epoch':1,'sequence':1,'accepted':True},));u.drain_messages()
        u.step(810,i,({'epoch':1,'sequence':2,'accepted':True},))
        self.assertEqual(u.state,'U_Q_CONTACT')
        return u,i

    def test_no_lift_before_receiver_reservation_and_commit(self):
        u,i=self.binding();first=u.drain_messages();self.assertEqual(first[0]['operation'],'reserve_original_body')
        command=u.step(780,i,({'epoch':1,'sequence':99,'accepted':True},))
        self.assertIsNone(command['motion']);self.assertEqual(u.state,'U_BIND')
        u.step(810,i,({'epoch':1,'sequence':1,'accepted':True},))
        second=u.drain_messages();self.assertEqual(second[0]['operation'],'commit_robot_delivery')
        self.assertEqual(u.state,'U_COMMIT')
        u.step(840,i,({'epoch':1,'sequence':2,'accepted':True},));self.assertEqual(u.state,'U_Q_CONTACT')

    def test_receiver_denial_holds_same_body_on_q(self):
        u,i=self.binding();command=u.step(780,i,({'epoch':1,'sequence':1,'accepted':False,'reason':'entry_occupied'},))
        self.assertEqual(u.state,'FAULT_HELD');self.assertIsNone(command['motion'])
        self.assertEqual(u.reported_owner['A000'],'Q502')

    def test_missing_actual_source_clear_cannot_claim_grip(self):
        u,i=self.after_contact()
        for tick in range(840,6600,30):self.done(u,i,tick,grip_load_kg=1.126)
        self.assertNotEqual(u.reported_owner['A000'],'ROBOT')
        self.assertEqual(u.state,'FAULT_HELD')

    def test_supported_release_and_receiver_ack_complete_the_job(self):
        u,i=self.after_contact();i=replace(i,handling=replace(i.handling,q_tag=None,q_load_kg=0.,grip_load_kg=1.126))
        self.done(u,i,3210);self.done(u,i,3330);self.assertEqual(u.state,'U_Q_CLEAR')
        for tick in [3360,3390,3420]:self.done(u,i,tick)
        self.assertEqual(u.state,'U_OUT_LOW')
        i=replace(i,entry=EntryReading('A000',1.126,False,False,True))
        self.done(u,i,3450);self.assertEqual(u.state,'U_SOFT')
        i=replace(i,handling=replace(i.handling,grip_load_kg=0.))
        u.step(3480,i);u.step(3780,i);self.assertEqual(u.state,'U_OPEN')
        u.step(3810,i);self.assertEqual(u.state,'U_OUT_RETRACT')
        self.done(u,i,3840);self.done(u,i,3870);self.assertEqual(u.state,'U_WAIT_RECEIPT')
        i=replace(i,entry=EntryReading('A000',1.126,True,True,True))
        u.step(3900,i);self.assertNotEqual(u.state,'DONE')
        u.step(3930,replace(i,receiver_claimed_item='A000'))
        self.assertEqual(u.state,'DONE');self.assertEqual(u.reported_owner['A000'],'GOOD_00')

    def test_no_floor_support_cannot_open_gripper(self):
        u,i=self.after_contact();u.state='U_OUT_LOW';u.state_since=810
        self.done(u,i,840);self.assertEqual(u.state,'U_OUT_LOW')

    def test_reject_requires_measured_fixture_cleanup(self):
        u=UnloadControl(PLAN)
        with self.assertRaises(ValueError):u.start('A000','A','REJECT',1.1,0,proof_verdict='REJECT',fixture_clear=False)

    def test_complete_reservation_survives_ready_expiry(self):
        u,i=self.binding();out=OutboundControl(OUT)
        images={name:ZoneReading() for name in out.transport.zones};entries={route:EntryReading(robot_clear=True) for route in out.entries}
        out.step(750,images,entries);reply=out.endpoint.handle(u.drain_messages()[0]);self.assertTrue(reply['accepted'])
        u.step(780,i,(reply,));out.step(780,images,entries);reply=out.endpoint.handle(u.drain_messages()[0]);self.assertTrue(reply['accepted'])
        u.step(810,i,(reply,));out.step(3000,images,entries)
        self.assertEqual(out.robot_book.records[u.tid].state,'IN_TRANSIT')
        self.assertIn(('GOOD_00','slot'),out.robot_book.by_slot)

    def test_new_job_continues_global_sequence(self):
        u=UnloadControl(PLAN,sequence_start=8);u.start('B000','B','GOOD',1.1,0,proof_verdict='PASS',fixture_clear=True)
        i=UnloadImage(HandlingImage(q_tag='B000',q_load_kg=1.1,jaws_closed=True),EntryReading(robot_clear=True),True)
        self.done(u,i,0);self.done(u,i,30);u.step(750,i)
        self.assertEqual(u.drain_messages()[0]['sequence'],9)

    def test_rotated_receiving_target_keeps_toes_clear_of_the_narrow_deck(self):
        transfer=json.loads((ROOT/'configs/design/robot_transfer_v1.json').read_text());transfer['robot_safe_tcp_m']=[.2,-.2,1.15]
        grip=json.loads((ROOT/'configs/design/body_gripper_v4.json').read_text());package=json.loads((ROOT/'configs/design/reference_package_v3.json').read_text())
        outbound=json.loads((ROOT/'configs/design/outbound_receiving_v3.json').read_text())
        pose=target_pose('U_OUT_LOW',transfer,package,outbound,'GOOD')
        inner=grip['jaw_open_center_m']-grip['jaw_stroke_m']-grip['jaw_stem_size_m'][1]/2-grip['ledge_size_m'][1]
        self.assertGreater(inner,outbound['entry_width_m']/2+2*grip['contact_offset_m'])
        self.assertLess(pose['position_m'][2]+grip['ledge_center_z_m']+grip['ledge_size_m'][2]/2,outbound['deck_z_m'])
        self.assertAlmostEqual(pose['yaw_rad'],1.5707963267948966)


if __name__=='__main__':unittest.main()
