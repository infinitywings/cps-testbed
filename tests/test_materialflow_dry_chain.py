"""Control behavior on synthetic instrument images, not physics validation."""
import json
from pathlib import Path
import unittest

from sim.materialflow.dry_chain import BeltDrive,Positioner,ZoneReading,ZoneSpec,DryChainController,topology


class DryControlTests(unittest.TestCase):
    def simple(self,delay=None):
        source=ZoneSpec('IN_A','A',1.2,.8,1.,0,.12,.24,.04,external_source=True)
        dest=ZoneSpec('FILL_A','A',.8,.2,.5,0,.12,.24,.04,terminal=True)
        return DryChainController([source,dest],{'A':['IN_A','FILL_A']},receipt_delay=delay)

    def images(self,source=True,dest=False,seated=False):
        src=ZoneReading(present=('A000',),fully_inside=('A000',),seated=('A000',),stopped=('A000',)) if source else ZoneReading()
        dst=ZoneReading(present=('A000',),fully_inside=('A000',),seated=('A000',) if seated else (),stopped=('A000',) if seated else ()) if dest else ZoneReading()
        return {'IN_A':src,'FILL_A':dst}

    def test_fresh_reservation_drives_two_supports_without_truth_handle(self):
        c=self.simple();command=c.step(0,self.images())
        self.assertEqual(command,{'IN_A':.04,'FILL_A':.04})
        self.assertEqual(len(c.active),1)
        self.assertEqual(c.book.snapshot('t00001')['state'],'IN_TRANSIT')
        c.step(1200,self.images())
        self.assertEqual(c.book.snapshot('t00001')['state'],'IN_TRANSIT')

    def test_received_message_updates_control_location_once(self):
        c=self.simple();c.step(0,self.images());c.step(4800,self.images(False,True,True))
        self.assertEqual(c.locations['A000'],'FILL_A')
        self.assertFalse(c.active)
        self.assertEqual(len([e for e in c.events if e['event']=='control_receipt_committed']),1)
        self.assertFalse(c.summary()['functional_fill_cap_or_production_performed'])

    def test_local_indexing_stops_body_while_receipt_is_delayed(self):
        c=self.simple(lambda row,now:3000)
        c.step(0,self.images());command=c.step(4800,self.images(False,True,True))
        self.assertEqual(command['FILL_A'],0.)
        self.assertEqual(c.locations['A000'],'IN_A')
        c.step(6000,self.images(False,True,True))
        self.assertEqual(c.book.snapshot('t00001')['state'],'FAULT_HELD')
        self.assertIn(('FILL_A','slot'),c.book.by_slot)
        c.step(7800,self.images(False,True,True))
        self.assertFalse(c.book.by_slot);self.assertEqual(c.locations['A000'],'FILL_A')

    def test_receiver_readiness_denies_release_without_moving_inventory(self):
        c=self.simple();images=self.images();images['FILL_A']=ZoneReading(available=False)
        self.assertEqual(c.step(0,images),{'IN_A':0.,'FILL_A':0.})
        self.assertEqual(c.locations['A000'],'IN_A');self.assertFalse(c.active)
        images['FILL_A']=ZoneReading();c.step(600,images)
        self.assertTrue(c.active)

    def test_false_instrument_receipt_can_fool_controller_not_a_physics_repair(self):
        c=self.simple();c.step(0,self.images())
        c.step(60,self.images(False,True,True))
        self.assertEqual(c.locations['A000'],'FILL_A')
        # There is no hidden-custody object or actor handle in this controller.
        self.assertFalse(hasattr(c,'physical_ledger'))

    def test_unknown_internal_tag_does_not_create_a_source_item(self):
        c=self.simple();c.step(0,self.images(False,True,True))
        self.assertFalse(c.locations);self.assertFalse(c.active)

    def test_privileged_pose_fields_are_not_an_instrument_image(self):
        c=self.simple()
        with self.assertRaises(ValueError):c.step(0,{'IN_A':{'position_m':[1,0,0]},'FILL_A':ZoneReading()})
        with self.assertRaises(TypeError):ZoneReading(position_m=[1,0,0])

    def test_drive_acceleration_and_encoder_use_physical_time(self):
        drive=BeltDrive(.1)
        for _ in range(6):drive.step(.04,1/60)
        self.assertAlmostEqual(drive.speed,.01)
        self.assertGreater(drive.encoder,0)
        for _ in range(30):drive.step(0,1/60)
        self.assertAlmostEqual(drive.speed,0)

    def test_approach_beam_then_encoder_brakes_without_a_position_feed(self):
        p=Positioner(0)
        p.update(ZoneReading(present=('i',),approach=('i',),encoder_m=1,belt_speed_m_s=.08),0)
        self.assertFalse(p.must_stop(ZoneReading(belt_speed_m_s=.08),.1))
        p.update(ZoneReading(present=('i',),encoder_m=1.02,belt_speed_m_s=.08),60)
        self.assertTrue(p.must_stop(ZoneReading(belt_speed_m_s=.08),.1))
        p.update(ZoneReading(present=('i',),seated=('i',),stopped=('i',),encoder_m=1.04),120)
        self.assertTrue(p.done(120));p.release('i');self.assertFalse(p.must_stop(ZoneReading(),.1))

    def test_both_lane_topologies_preserve_external_initial_sources(self):
        path=Path(__file__).resolve().parents[1]/'configs/design/material_chain_v2.json'
        zones,initial,paths=topology(json.loads(path.read_text()),9)
        self.assertEqual(len(initial),18);self.assertEqual(len(zones),32)
        lookup={z.id:z for z in zones}
        self.assertTrue(all(lookup[node].external_source for node in initial.values()))
        for L,path in paths.items():
            self.assertEqual(path[-7:],[f'{name}_{L}' for name in ('IN','FILL','CAP','WEIGH','ACC1','ACC2','PICK')])
            self.assertTrue(lookup[path[-1]].terminal)
            for left,right in zip(path,path[1:]):self.assertAlmostEqual(lookup[left].outlet_x,lookup[right].inlet_x)


if __name__=='__main__':unittest.main()
