import json
import unittest
from pathlib import Path
from sim.materialflow.receiving import OutboundControl,EntryReading,topology
from sim.materialflow.dry_chain import ZoneReading

PLAN=json.loads((Path(__file__).resolve().parents[1]/'configs/design/outbound_receiving_v1.json').read_text())


class ReceivingTests(unittest.TestCase):
    def setup_control(self):
        c=OutboundControl(PLAN);self.sequence=0
        images={name:ZoneReading() for name in c.transport.zones}
        entries={route:EntryReading(robot_clear=True) for route in c.entries}
        c.step(0,images,entries);return c,images,entries

    def send(self,c,operation,tid='out_1',uid='A000',route='GOOD'):
        self.sequence+=1
        return c.endpoint.handle({'epoch':1,'sequence':self.sequence,'operation':operation,
            'payload':{'tick':c.now,'transfer_id':tid,'item_id':uid,'route':route,'gross_kg':1.126}})

    def test_y_flow_mapping_and_supported_export_are_contiguous(self):
        zones,paths=topology(PLAN);by={z.id:z for z in zones}
        for route,path in paths.items():
            for left,right in zip(path,path[1:]):self.assertAlmostEqual(by[left].outlet_x,by[right].inlet_x)
            self.assertAlmostEqual(-by[path[3]].inlet_x,PLAN['supported_export_plane_y_m'])
            self.assertLess(-by[path[3]].inlet_x+.08,-by[path[3]].stop_x)
            self.assertTrue(all(not by[n].external_source for n in path))

    def test_undeclared_body_cannot_become_a_new_product(self):
        c,images,entries=self.setup_control();name=c.entries['GOOD']
        images[name]=ZoneReading(('GHOST',),('GHOST',),(),('GHOST',),('GHOST',))
        commands=c.step(30,images,entries)
        self.assertEqual(c.transport.locations,{});self.assertEqual(commands[name],0.)

    def test_supported_released_clear_receipt_is_required(self):
        c,images,entries=self.setup_control();self.assertTrue(self.send(c,'reserve_original_body')['accepted']);self.assertTrue(self.send(c,'commit_robot_delivery')['accepted'])
        name=c.entries['GOOD'];images[name]=ZoneReading(('A000',),('A000',),(),('A000',),('A000',))
        entries['GOOD']=EntryReading('A000',1.126,True,False,True)
        c.step(1000,images,entries);self.assertNotIn('A000',c.transport.locations)
        self.assertEqual(c.robot_book.records['out_1'].state,'IN_TRANSIT')
        entries['GOOD']=EntryReading('A000',1.126,True,True,True)
        c.step(1030,images,entries);c.step(1210,images,entries)
        self.assertEqual(c.pending['out_1']['reported_received_tick'],1210)
        self.assertIn('A000',c.transport.locations)

    def test_started_destination_is_retained_after_timeout(self):
        c,images,entries=self.setup_control();self.send(c,'reserve_original_body');self.send(c,'commit_robot_delivery')
        c.step(30000,images,entries)
        self.assertEqual(c.robot_book.records['out_1'].state,'FAULT_HELD')
        self.assertIn((c.entries['GOOD'],'slot'),c.robot_book.by_slot)
        self.assertFalse(self.send(c,'reserve_original_body',tid='out_2',uid='B000')['accepted'])

    def test_no_scale_support_means_no_receipt(self):
        c,images,entries=self.setup_control();self.send(c,'reserve_original_body');self.send(c,'commit_robot_delivery')
        name=c.entries['GOOD'];images[name]=ZoneReading(('A000',),('A000',),(),('A000',),('A000',))
        entries['GOOD']=EntryReading('A000',.1,True,True,True)
        c.step(30,images,entries);c.step(1000,images,entries)
        self.assertIsNone(c.pending['out_1']['reported_received_tick'])

    def test_sender_still_crossing_entry_blocks_robot_reservation(self):
        c,images,entries=self.setup_control();name=c.entries['GOOD']
        c.transport.active['old']={'item_id':'B000','sender':name,'receiver':'GOOD_01'}
        self.assertFalse(self.send(c,'reserve_original_body')['accepted'])

    def test_one_original_body_cannot_be_readmitted_to_another_route(self):
        c,images,entries=self.setup_control();c.transport.locations['A000']='GOOD_07'
        self.assertFalse(self.send(c,'reserve_original_body',route='REJECT')['accepted'])

    def test_bounded_network_delay_does_not_require_same_scan(self):
        c,images,entries=self.setup_control()
        request={'epoch':1,'sequence':1,'operation':'reserve_original_body',
                 'payload':{'tick':0,'transfer_id':'delayed','item_id':'A000','route':'GOOD','gross_kg':1.126}}
        c.step(30,images,entries);self.assertTrue(c.endpoint.handle(request)['accepted'])

    def test_expired_request_cannot_renew_ready_permission(self):
        c,images,entries=self.setup_control()
        request={'epoch':1,'sequence':1,'operation':'reserve_original_body',
                 'payload':{'tick':0,'transfer_id':'stale','item_id':'A000','route':'GOOD','gross_kg':1.126}}
        c.step(900,images,entries);self.assertFalse(c.endpoint.handle(request)['accepted'])


if __name__=='__main__':unittest.main()
