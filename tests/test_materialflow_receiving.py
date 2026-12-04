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



class HeldDeliveryReconciliationTests(unittest.TestCase):
    """S0-6P (docs/scenarios/S0_6_PLC_RECONCILIATION_20261203_EN.md): request, decide on a native witness, apply."""
    def setUp(self):
        from tests.test_materialflow_transfers import GC_V3_OUTBOUND_ARRIVAL,GC_V3_ACCUMULATOR_ARRIVAL
        self.on_entry=GC_V3_OUTBOUND_ARRIVAL;self.elsewhere=GC_V3_ACCUMULATOR_ARRIVAL
        self.c=OutboundControl(PLAN);self.sequence=0
        self.images={name:ZoneReading() for name in self.c.transport.zones}
        self.entries={route:EntryReading(robot_clear=True) for route in self.c.entries}
        self.c.step(0,self.images,self.entries)

    def send(self,operation,tid,uid,route='GOOD'):
        self.sequence+=1
        return self.c.endpoint.handle({'epoch':1,'sequence':self.sequence,'operation':operation,
            'payload':{'tick':self.c.now,'transfer_id':tid,'item_id':uid,'route':route,'gross_kg':1.126}})

    def held(self,uid):
        self.assertTrue(self.send('reserve_original_body','out_1',uid)['accepted']);self.assertTrue(self.send('commit_robot_delivery','out_1',uid)['accepted'])
        self.assertEqual(self.c.reconciliation_requests(),{})
        self.c.step(30000,self.images,self.entries)
        self.assertEqual(self.c.robot_book.records['out_1'].state,'FAULT_HELD')

    @staticmethod
    def at(witness,tick):
        return {**witness,'checks':dict(witness['checks']),'tick':tick}

    def test_request_is_raised_only_while_held_without_receipt(self):
        self.held('B000')
        self.assertEqual(self.c.reconciliation_requests(),{'GOOD':'B000'})

    def test_witness_on_the_entry_receives_into_transport_and_lifts_the_hold(self):
        self.held('B000')
        row=self.c.reconcile_held('B000',self.at(self.on_entry,30000),30000)
        self.assertEqual(row['state'],'RECONCILED_RECEIVED')
        self.assertEqual(self.c.transport.locations['B000'],'GOOD_00');self.assertEqual(self.c.pending['out_1']['reported_received_tick'],30000)
        self.assertEqual(self.c.reconciliation_requests(),{});self.assertNotIn(('GOOD_00','slot'),self.c.robot_book.by_slot)
        self.images['GOOD_00']=ZoneReading(('B000',),('B000',),(),('B000',),('B000',))
        commands=self.c.step(30030,self.images,self.entries)
        self.assertTrue(any(t['item_id']=='B000' and t['sender']=='GOOD_00' for t in self.c.transport.active.values()) or commands['GOOD_00']>0)
        self.assertTrue(any(e['operation']=='held_delivery_reconciled_received' and e['tick']==30000 for e in self.c.events))

    def test_witness_elsewhere_closes_the_delivery_and_frees_the_route(self):
        self.held('A000')
        row=self.c.reconcile_held('A000',self.at(self.elsewhere,30000),30000)
        self.assertEqual(row['state'],'RECONCILED_DIVERTED');self.assertEqual(row['reconciliation']['reject_cause'],'transfer_fault')
        self.assertNotIn('A000',self.c.transport.locations);self.assertEqual(self.c.pending['out_1']['reconciled_diverted_tick'],30000)
        self.assertIsNone(self.c.pending['out_1']['reported_received_tick'])
        self.assertEqual(self.c.reconciliation_requests(),{})
        self.c.step(30030,self.images,self.entries)
        self.assertTrue(self.send('reserve_original_body','out_2','C000')['accepted'])

    def test_refused_witness_changes_nothing(self):
        self.held('B000')
        for witness in (None,self.at(self.on_entry,29999),{**self.at(self.on_entry,30000),'observer':'controller.receipt'},
                        {**self.at(self.on_entry,30000),'body_path':'/World/Bodies/B001'},
                        {**self.at(self.on_entry,30000),'checks':{'fully_inside':True,'supported':False}},{**self.at(self.on_entry,30000),'zone':None}):
            with self.assertRaisesRegex(ValueError,'witness'):self.c.reconcile_held('B000',witness,30000)
        self.assertEqual(self.c.robot_book.records['out_1'].state,'FAULT_HELD');self.assertEqual(self.c.reconciliation_requests(),{'GOOD':'B000'})
        self.assertNotIn('B000',self.c.transport.locations)
        self.c.step(30030,self.images,self.entries)
        self.assertFalse(self.send('reserve_original_body','out_2','C000')['accepted'])

    def test_only_a_held_delivery_is_reconciled(self):
        self.assertTrue(self.send('reserve_original_body','out_1','B000')['accepted']);self.send('commit_robot_delivery','out_1','B000')
        with self.assertRaisesRegex(ValueError,'No held'):self.c.reconcile_held('B000',self.at(self.on_entry,0),0)

    def test_late_stable_receipt_still_claims_a_held_delivery(self):
        self.held('B000')
        self.images['GOOD_00']=ZoneReading(('B000',),('B000',),(),('B000',),('B000',))
        self.entries['GOOD']=EntryReading('B000',1.126,True,True,True)
        self.c.step(30030,self.images,self.entries);self.c.step(30210,self.images,self.entries)
        self.assertEqual(self.c.robot_book.records['out_1'].state,'CLAIMED_RECEIVED');self.assertEqual(self.c.reconciliation_requests(),{})

    def test_reconciliation_survives_the_checkpoint(self):
        import json as _json
        from sim.materialflow.transfers import ReceiverReservations
        self.held('A000');self.c.reconcile_held('A000',self.at(self.elsewhere,30000),30000)
        saved=_json.loads(_json.dumps(self.c.summary()['robot_receiving']))
        restored=ReceiverReservations.restore(saved,{'GOOD_00':['slot'],'REJECT_00':['slot']},new_epoch=2)
        self.assertEqual(restored.snapshot('out_1')['state'],'RECONCILED_DIVERTED')


if __name__=='__main__':unittest.main()
