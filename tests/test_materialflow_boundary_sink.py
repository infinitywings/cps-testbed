"""S0-1 boundary sink and dock back-pressure (configs/design/outbound_receiving_v4.json)."""
import json
import unittest
from pathlib import Path
from sim.materialflow.receiving import OutboundControl,EntryReading
from sim.materialflow.dry_chain import ZoneReading

ROOT=Path(__file__).resolve().parents[1]
V4=json.loads((ROOT/'configs/design/outbound_receiving_v4.json').read_text())
V3=json.loads((ROOT/'configs/design/outbound_receiving_v3.json').read_text())
REST=round(V4['boundary_collection']['rest_s']*600)


def resting(uid):return ZoneReading((uid,),(uid,),(),(uid,),(uid,))


class BoundarySinkTests(unittest.TestCase):
    def setup_control(self,plan=V4):
        c=OutboundControl(plan);self.seq=0
        self.images={name:ZoneReading() for name in c.transport.zones}
        self.entries={route:EntryReading(robot_clear=True) for route in c.entries}
        c.step(0,self.images,self.entries);return c

    def park(self,c,uid,zone,tick):
        c.transport.locations[uid]=zone;self.images[zone]=resting(uid);c.step(tick,self.images,self.entries)

    def reserve(self,c,route,uid,tid):
        self.seq+=1
        return c.endpoint.handle({'epoch':1,'sequence':self.seq,'operation':'reserve_original_body',
            'payload':{'tick':c.now,'transfer_id':tid,'item_id':uid,'route':route,'gross_kg':1.126}})

    def test_layout_has_four_storage_zones_and_terminal_last(self):
        c=self.setup_control()
        self.assertEqual(c.terminal,{'GOOD':'GOOD_07','REJECT':'REJECT_07'})
        self.assertEqual(c.storage['GOOD'],['GOOD_04','GOOD_05','GOOD_06','GOOD_07'])

    def test_collection_requested_only_after_full_rest_on_last_zone(self):
        c=self.setup_control();self.park(c,'A000','GOOD_07',600)
        c.step(600+REST-1,self.images,self.entries);self.assertEqual(c.collection_requests(),[])
        c.step(600+REST,self.images,self.entries)
        [req]=c.collection_requests()
        self.assertEqual((req['item_id'],req['route'],req['zone'],req['rest_start_tick'],req['requested_tick']),('A000','GOOD','GOOD_07',600,600+REST))
        self.assertEqual(c.shipped,[]);self.assertEqual(c.transport.locations['A000'],'GOOD_07')

    def test_shipped_only_when_body_is_physically_absent(self):
        c=self.setup_control();self.park(c,'A000','GOOD_07',600);c.step(600+REST,self.images,self.entries)
        c.step(600+REST+600,self.images,self.entries);self.assertEqual(c.shipped,[])
        self.images['GOOD_07']=ZoneReading();c.step(600+REST+1200,self.images,self.entries)
        [row]=c.shipped
        self.assertEqual((row['item_id'],row['route'],row['shipped_tick']),('A000','GOOD',600+REST+1200))
        self.assertNotIn('A000',c.transport.locations);self.assertEqual(c.collection_requests(),[])
        self.assertEqual(c.summary()['boundary_collection']['shipped'][0]['item_id'],'A000')

    def test_no_removal_before_the_last_zone(self):
        c=self.setup_control();self.park(c,'A000','GOOD_06',600)
        c.step(600+3*REST,self.images,self.entries);self.assertEqual(c.collection_requests(),[])

    def test_rest_timer_restarts_when_another_body_arrives(self):
        c=self.setup_control();self.park(c,'A000','GOOD_07',600)
        self.images['GOOD_07']=ZoneReading();c.transport.locations.pop('A000');c.step(1200,self.images,self.entries)
        self.park(c,'B000','GOOD_07',1800);c.step(600+REST,self.images,self.entries)
        self.assertEqual(c.collection_requests(),[])
        c.step(1800+REST,self.images,self.entries);self.assertEqual(c.collection_requests()[0]['item_id'],'B000')

    def test_paused_collection_holds_the_body_then_resumes(self):
        c=self.setup_control();c.set_collection(False);self.park(c,'A000','GOOD_07',600)
        c.step(600+5*REST,self.images,self.entries);self.assertEqual(c.collection_requests(),[])
        c.set_collection(True);c.step(600+5*REST+30,self.images,self.entries)
        self.assertEqual(c.collection_requests()[0]['item_id'],'A000')
        self.assertIn('boundary_collection_paused',[e['operation'] for e in c.events])

    def test_full_dock_refuses_the_next_reservation_on_that_route_only(self):
        c=self.setup_control()
        for i,zone in enumerate(c.storage['GOOD']):c.transport.locations[f'S{i:03d}']=zone
        c.step(30,self.images,self.entries)
        self.assertTrue(c.dock_full('GOOD'));self.assertFalse(c.dock_full('REJECT'))
        r=self.reserve(c,'GOOD','A000','out_1');self.assertEqual((r['accepted'],r['reason']),(False,'dock_full'))
        self.assertTrue(self.reserve(c,'REJECT','B000','out_2')['accepted'])

    def test_three_occupied_storage_zones_still_admit(self):
        c=self.setup_control()
        for i,zone in enumerate(c.storage['GOOD'][1:]):c.transport.locations[f'S{i:03d}']=zone
        c.step(30,self.images,self.entries);self.assertTrue(self.reserve(c,'GOOD','A000','out_1')['accepted'])

    def test_earlier_plan_without_sink_is_unchanged(self):
        c=self.setup_control(V3)
        for i,zone in enumerate(c.storage['GOOD']):c.transport.locations[f'S{i:03d}']=zone
        self.park(c,'A000','GOOD_07',600);c.step(600+3*REST,self.images,self.entries)
        self.assertEqual(c.collection_requests(),[]);self.assertIsNone(c.summary()['boundary_collection'])
        self.assertTrue(self.reserve(c,'GOOD','B000','out_1')['accepted'])

    def test_invalid_rest_time_rejected(self):
        with self.assertRaises(ValueError):OutboundControl({**V4,'boundary_collection':{'rest_s':0}})


if __name__=='__main__':unittest.main()
