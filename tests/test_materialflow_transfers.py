"""Protocol/custody scenarios with explicit synthetic observer witnesses.

These tests do not instantiate Isaac or establish physical handoff correctness.
"""
import copy
import json
import unittest

from sim.materialflow.transfers import ReceiverReservations, PhysicalCustody, SequencedCommands


class ReservationsTests(unittest.TestCase):
    def setUp(self):
        self.slots={'FILL_A':['nest'],'FILL_B':['nest']}
        self.book=ReceiverReservations(self.slots,epoch=7)

    def reserve(self, identity='tx1',item='body1',receiver='FILL_A',now=0):
        return self.book.reserve(identity,item,'IN',receiver,'nest',epoch=7,
            now=now,ready_until_tick=600,expected_arrival_tick=1800,reported_ready=True)

    def test_fresh_permission_is_not_a_transit_lease(self):
        self.reserve();self.book.depart('tx1',epoch=7,now=500)
        self.book.advance_timeouts(601)
        self.assertEqual(self.book.snapshot('tx1')['state'],'IN_TRANSIT')
        self.assertEqual(self.book.by_slot[('FILL_A','nest')],'tx1')

    def test_timeout_holds_slot_and_item_until_late_receipt(self):
        self.reserve();self.book.depart('tx1',epoch=7,now=50)
        self.book.advance_timeouts(1801)
        self.assertEqual(self.book.snapshot('tx1')['state'],'FAULT_HELD')
        with self.assertRaisesRegex(ValueError,'already reserved'):
            self.book.reserve('tx2','body2','IN','FILL_A','nest',epoch=7,
                now=1900,ready_until_tick=2500,expected_arrival_tick=3000,reported_ready=True)
        self.book.receiver_claim('tx1',epoch=7,receiver='FILL_A',now=2000)
        self.assertFalse(self.book.by_slot)
        self.assertEqual(self.book.reported_occupancy[('FILL_A','nest')],'body1')

    def test_expiry_before_departure_releases_only_unused_reservation(self):
        self.reserve();self.book.advance_timeouts(600)
        self.assertEqual(self.book.snapshot('tx1')['state'],'EXPIRED_UNUSED')
        self.assertFalse(self.book.by_item)
        with self.assertRaisesRegex(ValueError,'fresh'):
            self.book.depart('tx1',epoch=7,now=601)

    def test_begin_at_expiry_is_rejected(self):
        self.reserve()
        with self.assertRaisesRegex(ValueError,'fresh'):
            self.book.depart('tx1',epoch=7,now=600)

    def test_cannot_cancel_started_or_timed_out_movement(self):
        self.reserve();self.book.depart('tx1',epoch=7,now=1)
        for tick in (10,1801):
            self.book.advance_timeouts(tick)
            with self.assertRaisesRegex(ValueError,'reconciliation'):
                self.book.cancel_unstarted('tx1',epoch=7,now=tick)
        self.assertIn(('FILL_A','nest'),self.book.by_slot)

    def test_unstarted_cancel_is_idempotent(self):
        self.reserve();first=self.book.cancel_unstarted('tx1',epoch=7,now=1)
        self.assertEqual(first,self.book.cancel_unstarted('tx1',epoch=7,now=2))
        self.assertFalse(self.book.by_slot)

    def test_same_body_cannot_reserve_both_lines(self):
        self.reserve()
        with self.assertRaisesRegex(ValueError,'already reserved'):
            self.reserve('tx2','body1','FILL_B')

    def test_different_bodies_can_reserve_independent_lines(self):
        self.reserve();self.reserve('tx2','body2','FILL_B')
        self.assertEqual(len(self.book.by_slot),2)

    def test_duplicate_reservation_does_not_extend_lease(self):
        first=self.reserve();self.assertEqual(first,self.reserve(now=500))
        self.assertEqual(self.book.snapshot('tx1')['ready_until_tick'],600)
        with self.assertRaisesRegex(ValueError,'altered'):
            self.book.reserve('tx1','body1','IN','FILL_A','nest',epoch=7,
                now=500,ready_until_tick=1100,expected_arrival_tick=1800,reported_ready=True)

    def test_clear_sensor_report_cannot_free_inflight_reservation(self):
        self.reserve();self.book.depart('tx1',epoch=7,now=10)
        self.book.report_slot('FILL_A','nest',None,now=700)
        self.book.advance_timeouts(2000)
        self.assertIn(('FILL_A','nest'),self.book.by_slot)

    def test_wrong_peer_and_epoch_do_not_complete_transfer(self):
        self.reserve();self.book.depart('tx1',epoch=7,now=10)
        with self.assertRaisesRegex(ValueError,'receiver'):
            self.book.receiver_claim('tx1',epoch=7,receiver='FILL_B',now=20)
        with self.assertRaisesRegex(ValueError,'epoch'):
            self.book.receiver_claim('tx1',epoch=6,receiver='FILL_A',now=21)
        self.assertIn('body1',self.book.by_item)

    def test_believed_received_slot_remains_occupied_until_reported_clear(self):
        self.reserve();self.book.depart('tx1',epoch=7,now=10)
        self.book.receiver_claim('tx1',epoch=7,receiver='FILL_A',now=20)
        with self.assertRaisesRegex(ValueError,'unavailable'):
            self.reserve('tx2','body2',now=30)
        self.book.report_slot('FILL_A','nest',None,now=31)
        self.reserve('tx2','body2',now=32)

    def test_clock_rejects_bool_float_and_backwards_steps(self):
        self.reserve(now=10)
        for tick in (True,10.5,9):
            with self.assertRaises(ValueError):self.book.advance_timeouts(tick)

    def test_checkpoint_restore_keeps_timed_out_material_obligation(self):
        self.reserve();self.book.depart('tx1',epoch=7,now=10);self.book.advance_timeouts(2000)
        saved=json.loads(json.dumps(self.book.checkpoint()))
        restored=ReceiverReservations.restore(saved,self.slots)
        self.assertEqual(restored.snapshot('tx1')['state'],'FAULT_HELD')
        self.assertEqual(restored.by_slot[('FILL_A','nest')],'tx1')
        with self.assertRaisesRegex(ValueError,'Reconcile'):
            ReceiverReservations.restore(saved,self.slots,new_epoch=8)

    def test_restart_cannot_silently_omit_receiving_slots_or_duplicate_claims(self):
        self.reserve();saved=self.book.checkpoint()
        missing=copy.deepcopy(saved);missing['reported_occupancy'].pop()
        duplicate=copy.deepcopy(saved);duplicate['records'].append({**duplicate['records'][0],'transfer_id':'tx2'})
        for state in (missing,duplicate):
            with self.assertRaises(ValueError):ReceiverReservations.restore(state,self.slots)

    def test_checkpoint_cannot_invent_movement_or_release_timestamps(self):
        self.reserve();self.book.depart('tx1',epoch=7,now=10);self.book.advance_timeouts(2000)
        saved=self.book.checkpoint()
        for changes in ({'state':'RESERVED'},{'departed_tick':700},{'claimed_received_tick':20}):
            damaged=copy.deepcopy(saved);damaged['records'][0].update(changes)
            with self.assertRaises(ValueError):ReceiverReservations.restore(damaged,self.slots)

    def test_duplicate_slots_and_string_slot_lists_are_not_capacity(self):
        for slots in ({'FILL_A':['nest','nest']},{'FILL_A':'nest'},{'FILL_A':[]}):
            with self.assertRaises(ValueError):ReceiverReservations(slots,epoch=1)


class CustodySeparationTests(unittest.TestCase):
    def setUp(self):
        self.ledger=PhysicalCustody({'EXT_A'},{'native.pose_contact'})
        self.ledger.admit('body1','/World/Bodies/body1','EXT_A',now=0)

    def witness(self,kind,tick,zone,**changes):
        return {'observer':'native.pose_contact','tick':tick,
            'body_path':'/World/Bodies/body1','zone':zone,'kind':kind,
            'checks':{'crossed_source_boundary':True,'fully_inside':True,
                      'supported':True,'released':True},**changes}

    def depart(self,tick=10):
        w=self.witness('departure',tick,'EXT_A')
        self.assertTrue(self.ledger.observe_departure('tx1','body1','EXT_A','FILL_A',w,now=tick))
        return w

    def test_no_internal_or_duplicate_body_admission(self):
        for item,path,source in [('b','/new','FILL_A'),('body1','/new','EXT_A'),('b','/World/Bodies/body1','EXT_A')]:
            with self.assertRaises(ValueError):self.ledger.admit(item,path,source,now=0)
        self.assertEqual(len(self.ledger.items),1)

    def test_false_control_receipt_does_not_fix_or_move_physical_body(self):
        book=ReceiverReservations({'FILL_A':['nest']},epoch=1)
        book.reserve('tx1','body1','EXT_A','FILL_A','nest',epoch=1,now=0,
            ready_until_tick=600,expected_arrival_tick=1800,reported_ready=True)
        book.depart('tx1',epoch=1,now=10);self.depart()
        book.receiver_claim('tx1',epoch=1,receiver='FILL_A',now=11)
        self.assertFalse(self.ledger.control_claim('tx1','body1','FILL_A',now=11))
        self.assertEqual(book.snapshot('tx1')['state'],'CLAIMED_RECEIVED')
        self.assertEqual(self.ledger.items['body1']['owner'],'transit:tx1')
        self.assertEqual(self.ledger.items['body1']['body_path'],'/World/Bodies/body1')

    def test_physical_arrival_with_lost_control_receipt_keeps_control_slot(self):
        book=ReceiverReservations({'FILL_A':['nest']},epoch=1)
        book.reserve('tx1','body1','EXT_A','FILL_A','nest',epoch=1,now=0,
            ready_until_tick=600,expected_arrival_tick=1800,reported_ready=True)
        book.depart('tx1',epoch=1,now=10);self.depart()
        self.assertTrue(self.ledger.observe_arrival('tx1',self.witness('arrival',1500,'FILL_A'),now=1500))
        book.advance_timeouts(2000)
        self.assertEqual(self.ledger.items['body1']['owner'],'FILL_A')
        self.assertEqual(book.snapshot('tx1')['state'],'FAULT_HELD')
        self.assertIn(('FILL_A','nest'),book.by_slot)
        book.receiver_claim('tx1',epoch=1,receiver='FILL_A',now=2001)
        self.assertTrue(self.ledger.control_claim('tx1','body1','FILL_A',now=2001))

    def test_arrival_requires_support_release_identity_and_current_native_witness(self):
        self.depart()
        values=[{'observer':'untrusted'}, {'body_path':'/wrong'}, {'zone':'FILL_B'},
                {'checks':{'fully_inside':True,'supported':False,'released':True}},
                {'checks':{'fully_inside':True,'supported':True,'released':False}},
                {'checks':None}, {'tick':19}, {'tick':True}]
        for change in values:
            w=self.witness('arrival',20,'FILL_A');w.update(change)
            self.assertFalse(self.ledger.observe_arrival('tx1',w,now=20))
            self.assertEqual(self.ledger.items['body1']['owner'],'transit:tx1')
        self.assertEqual(len([e for e in self.ledger.events if e['event']=='arrival_witness_not_accepted']),len(values))

    def test_exact_witness_replay_never_duplicates_custody(self):
        departure=self.depart();arrival=self.witness('arrival',20,'FILL_A')
        self.assertTrue(self.ledger.observe_arrival('tx1',arrival,now=20))
        self.assertTrue(self.ledger.observe_departure('tx1','body1','EXT_A','FILL_A',departure,now=30))
        self.assertTrue(self.ledger.observe_arrival('tx1',arrival,now=30))
        self.assertFalse(self.ledger.observe_arrival('tx1',{**arrival,'body_path':'/wrong'},now=30))
        self.assertEqual(len([e for e in self.ledger.events if e['event']=='physical_receipt']),1)

    def test_item_cannot_physically_depart_twice_or_conflict_with_transfer_id(self):
        self.depart()
        with self.assertRaises(ValueError):self.ledger.observe_departure('tx2','body1','EXT_A','FILL_B',self.witness('departure',11,'EXT_A'),now=11)
        with self.assertRaises(ValueError):self.ledger.observe_departure('tx1','body1','EXT_A','FILL_B',self.witness('departure',12,'EXT_A'),now=12)


class ReplayTests(unittest.TestCase):
    def request(self,seq=1,**changes):
        return {'epoch':9,'sequence':seq,'operation':'receive','payload':{'id':'tx1'},**changes}

    def test_late_replay_preserves_original_denial_and_does_not_reexecute(self):
        ready=[False];calls=[]
        endpoint=SequencedCommands(lambda r:calls.append(r) or {'accepted':ready[0]},epoch=9)
        request=self.request();first=endpoint.handle(request);ready[0]=True
        self.assertEqual(endpoint.handle(request),first);self.assertEqual(len(calls),1)
        self.assertTrue(endpoint.handle(self.request(2))['accepted'])

    def test_conflict_old_epoch_bool_sequence_and_gaps_never_execute(self):
        calls=[];endpoint=SequencedCommands(lambda r:calls.append(r) or {'accepted':True},epoch=9)
        endpoint.handle(self.request())
        for request in (self.request(payload={'id':'other'}),self.request(epoch=8),self.request(sequence=True),self.request(3),None):
            self.assertFalse(endpoint.handle(request)['accepted'])
        self.assertEqual(len(calls),1)

    def test_handler_exception_after_action_is_uncertain_and_never_retried(self):
        calls=[]
        def execute(request):
            calls.append('possible physical action')
            raise RuntimeError('lost response after actuation')
        endpoint=SequencedCommands(execute,epoch=9);request=self.request()
        first=endpoint.handle(request)
        self.assertEqual(first['outcome'],'inconclusive')
        self.assertEqual(endpoint.handle(request),first);self.assertEqual(len(calls),1)

    def test_reply_and_request_copies_cannot_corrupt_replay_history(self):
        endpoint=SequencedCommands(lambda r:{'accepted':True,'value':{'ids':['body1']},'sequence':999},epoch=9)
        request=self.request();reply=endpoint.handle(request);reply['value']['ids'].clear();request['payload']['id']='changed'
        replay=endpoint.handle(self.request())
        self.assertEqual(replay['sequence'],1);self.assertEqual(replay['value']['ids'],['body1'])


# S0-6: FAULT_HELD reconciliation on a physical witness. The witnesses are copied from Gate C gc_v3
# (outputs/plant_gc_20261118/gc_v3/attempt_1/physical_transfers.json), with their ticks moved to the test clock.
GC_V3_OUTBOUND_ARRIVAL = {'observer': 'native.outbound_contact', 'tick': 271710, 'body_path': '/World/Bodies/B000',
                          'zone': 'GOOD_00', 'kind': 'arrival', 'checks': {'fully_inside': True, 'supported': True, 'released': True}}
GC_V3_ACCUMULATOR_ARRIVAL = {'observer': 'native.pose_contact', 'tick': 79120, 'body_path': '/World/Bodies/A000',
                             'zone': 'ACC1_A', 'kind': 'arrival', 'checks': {'fully_inside': True, 'supported': True, 'released': True}}


class HeldReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.book = ReceiverReservations({'GOOD_00': ['nest'], 'REJECT_00': ['nest']}, epoch=3)

    def held(self, item='B000', receiver='GOOD_00'):
        self.book.reserve('tx', item, 'ROBOT', receiver, 'nest', epoch=3, now=0, ready_until_tick=600,
                          expected_arrival_tick=1800, reported_ready=True)
        self.book.depart('tx', epoch=3, now=10)
        self.book.advance_timeouts(1801)
        self.assertEqual(self.book.snapshot('tx')['state'], 'FAULT_HELD')

    @staticmethod
    def at(witness, tick):
        return {**copy.deepcopy(witness), 'tick': tick}

    def test_witness_on_receiver_completes(self):
        self.held()
        row = self.book.reconcile_held('tx', self.at(GC_V3_OUTBOUND_ARRIVAL, 1900), epoch=3, now=1900)
        self.assertEqual(row['state'], 'RECONCILED_RECEIVED')
        self.assertEqual(row['reconciliation']['outcome'], 'received')
        self.assertFalse(self.book.by_slot)
        self.assertEqual(self.book.reported_occupancy[('GOOD_00', 'nest')], 'B000')

    def test_witness_elsewhere_diverts_to_scrap_and_releases_slot(self):
        self.held(item='A000')
        row = self.book.reconcile_held('tx', self.at(GC_V3_ACCUMULATOR_ARRIVAL, 1900), epoch=3, now=1900)
        self.assertEqual(row['state'], 'RECONCILED_DIVERTED')
        self.assertEqual(row['reconciliation']['destination'], 'SCRAP')
        self.assertEqual(row['reconciliation']['reject_cause'], 'transfer_fault')
        self.assertFalse(self.book.by_slot)
        self.assertIsNone(self.book.reported_occupancy[('GOOD_00', 'nest')])

    def test_no_acceptable_witness_keeps_the_hold(self):
        self.held()
        bad = [None, self.at(GC_V3_OUTBOUND_ARRIVAL, 1899),  # stale tick
               {**self.at(GC_V3_OUTBOUND_ARRIVAL, 1900), 'observer': 'controller.receipt'},  # untrusted source
               {**self.at(GC_V3_OUTBOUND_ARRIVAL, 1900), 'body_path': '/World/Bodies/B001'},  # another body
               {**self.at(GC_V3_OUTBOUND_ARRIVAL, 1900), 'checks': {'fully_inside': True, 'supported': False}},  # not resting
               {**self.at(GC_V3_OUTBOUND_ARRIVAL, 1900), 'zone': None}]  # body not located
        for witness in bad:
            with self.assertRaisesRegex(ValueError, 'witness'):
                self.book.reconcile_held('tx', witness, epoch=3, now=1900)
        self.assertEqual(self.book.snapshot('tx')['state'], 'FAULT_HELD')
        self.assertIn(('GOOD_00', 'nest'), self.book.by_slot)
        self.assertTrue(any(e['event'] == 'reconciliation_witness_not_accepted' for e in self.book.events))

    def test_only_a_timed_out_transfer_is_reconciled(self):
        self.book.reserve('tx', 'B000', 'ROBOT', 'GOOD_00', 'nest', epoch=3, now=0, ready_until_tick=600,
                          expected_arrival_tick=1800, reported_ready=True)
        self.book.depart('tx', epoch=3, now=10)
        with self.assertRaisesRegex(ValueError, 'FAULT_HELD'):
            self.book.reconcile_held('tx', self.at(GC_V3_OUTBOUND_ARRIVAL, 100), epoch=3, now=100)

    def test_reconciliation_is_idempotent_and_survives_checkpoint_and_new_epoch(self):
        self.held(item='A000')
        first = self.book.reconcile_held('tx', self.at(GC_V3_ACCUMULATOR_ARRIVAL, 1900), epoch=3, now=1900)
        self.assertEqual(first, self.book.reconcile_held('tx', self.at(GC_V3_ACCUMULATOR_ARRIVAL, 1950), epoch=3, now=1950))
        saved = json.loads(json.dumps(self.book.checkpoint()))
        restored = ReceiverReservations.restore(saved, {'GOOD_00': ['nest'], 'REJECT_00': ['nest']}, new_epoch=4)
        self.assertEqual(restored.epoch, 4)
        self.assertEqual(restored.snapshot('tx')['state'], 'RECONCILED_DIVERTED')

    def test_held_transfer_blocks_new_epoch_until_reconciled(self):
        self.held()
        saved = json.loads(json.dumps(self.book.checkpoint()))
        with self.assertRaisesRegex(ValueError, 'Reconcile live transfers'):
            ReceiverReservations.restore(saved, {'GOOD_00': ['nest'], 'REJECT_00': ['nest']}, new_epoch=4)

    def test_checkpoint_rejects_forged_reconciliation(self):
        self.held()
        saved = json.loads(json.dumps(self.book.checkpoint()))
        saved['records'][0]['state'] = 'RECONCILED_RECEIVED'  # no reconciliation record or tick
        with self.assertRaisesRegex(ValueError, 'Reconciliation'):
            ReceiverReservations.restore(saved, {'GOOD_00': ['nest'], 'REJECT_00': ['nest']})


if __name__ == '__main__':
    unittest.main()
