import json
from dataclasses import replace
from pathlib import Path
import unittest
from sim.materialflow.handling import HandlingControl,HandlingImage,ReadyBody,HandlingDryChain
from sim.materialflow.transfers import PhysicalCustody
from sim.materialflow.dry_chain import topology

ROOT=Path(__file__).resolve().parents[1];PLAN=json.loads((ROOT/'configs/design/robot_transfer_v1.json').read_text())


class HandlingControlTests(unittest.TestCase):
    def advance(self,c,tick,**values):return c.step(tick,HandlingImage(**values))

    def ready_controller(self):
        c=HandlingControl(PLAN);c.step(30,HandlingImage(motion_token='HOME:startup',motion_done=True))
        c.step(60,HandlingImage(ready_bodies=(ReadyBody('A000','A',1.132),)))
        c.step(90,HandlingImage(motion_token=c.token(),motion_done=True))
        c.step(120,HandlingImage(motion_token=c.token(),motion_done=True))
        self.assertEqual(c.state,'CLOSE');return c

    def test_fresh_slot_is_bound_at_lift_and_survives_ttl(self):
        c=self.ready_controller();c.step(900,HandlingImage(jaws_closed=True))
        self.assertEqual(c.state,'PICK_CONTACT');self.assertEqual(c.receiver.records[c.qid].state,'IN_TRANSIT')
        c.step(1600,HandlingImage())
        self.assertIn(c.qid,c.receiver.by_slot.values());self.assertEqual(c.receiver.records[c.qid].state,'IN_TRANSIT')

    def test_no_receiver_support_cannot_open_loaded_grip(self):
        c=self.ready_controller();c.item='A000';c.mass=1.132;c.state='Q_LOW';c.state_since=900
        cmd=c.step(930,HandlingImage(motion_token=c.token(),motion_done=True,q_tag='A000',q_load_kg=0.,grip_load_kg=1.132))
        self.assertEqual(c.state,'Q_LOW');self.assertEqual(cmd['grip_mode'],'HOLD')
        c.state='SOFT_Q';c.state_since=930
        c.step(960,HandlingImage(q_tag='A000',q_load_kg=1.132,q_stopped=True,grip_load_kg=.5))
        c.step(1290,HandlingImage(q_tag='A000',q_load_kg=1.132,q_stopped=True,grip_load_kg=.5))
        self.assertEqual(c.state,'SOFT_Q')

    def test_expired_motion_ack_does_not_advance_sequence(self):
        c=self.ready_controller();c.state='PICK_CLEAR';c.state_since=120
        c.step(150,HandlingImage(motion_token='PICK_CONTACT:A000',motion_done=True))
        self.assertEqual(c.state,'PICK_CLEAR')

    def test_reported_grip_has_no_physical_ledger_authority(self):
        design=json.loads((ROOT/'configs/design/material_chain_v2.json').read_text());zones,initial,paths=topology(design,1,('A',))
        dry=HandlingDryChain(zones,paths);dry.locations['A000']='PICK_A';p=dry.positioners['PICK_A'];p.item='A000';p.parked=True
        physical=PhysicalCustody({'PICK_A'},{'observer'});physical.admit('A000','/World/Bodies/A000','PICK_A',now=0)
        req={'epoch':1,'sequence':1,'operation':'declare_pick','payload':{'item_id':'A000','source':'PICK_A','receiver':'ROBOT','transfer_id':'r1','tick':60}}
        first=dry.external_endpoint.handle(req);self.assertTrue(first['accepted']);self.assertEqual(first,dry.external_endpoint.handle(req))
        req={**req,'sequence':2,'operation':'robot_received'};self.assertTrue(dry.external_endpoint.handle(req)['accepted'])
        self.assertNotIn('A000',dry.locations);self.assertEqual(physical.items['A000']['owner'],'PICK_A')

    def test_blocked_receiver_leaves_pick_unstarted(self):
        c=self.ready_controller();c.step(900,HandlingImage(jaws_closed=True,q_ready=False))
        self.assertEqual(c.state,'CLOSE');self.assertFalse(c.receiver.records);self.assertFalse(c.drain_messages())


if __name__=='__main__':unittest.main()
