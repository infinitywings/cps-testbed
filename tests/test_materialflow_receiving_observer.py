import json
from pathlib import Path
import unittest
from sim.materialflow.receiving_observer import ReceivingObserver
from sim.materialflow.transfers import PhysicalCustody

ROOT=Path(__file__).resolve().parents[1]
LOAD=json.loads((ROOT/'configs/design/robot_transfer_v1.json').read_text())
PACKAGE=json.loads((ROOT/'configs/design/reference_package_v3.json').read_text())
OUT=json.loads((ROOT/'configs/design/outbound_receiving_v2.json').read_text())
GRIP=json.loads((ROOT/'configs/design/body_gripper_v4.json').read_text())


class OutboundObserverTests(unittest.TestCase):
    def setup_observer(self,owner):
        ledger=PhysicalCustody({'EXT'},{'fixture.actual','native.outbound_contact'})
        ledger.admit('A000','/World/Bodies/A000','EXT',now=0)
        def witness(zone,kind,checks):return {'observer':'fixture.actual','body_path':'/World/Bodies/A000','tick':0,'zone':zone,'kind':kind,'checks':checks}
        ledger.observe_departure('setup','A000','EXT',owner,witness('EXT','departure',{'crossed_source_boundary':True}),now=0)
        ledger.observe_arrival('setup',witness(owner,'arrival',{'fully_inside':True,'supported':True,'released':True}),now=0)
        return ReceivingObserver(ledger,LOAD,PACKAGE,OUT,GRIP),ledger

    def row(self,x,y,zone,force=9.81):
        return {'body_path':'/World/Bodies/A000','position_world_m':[x,y,.84],
                'orientation_wxyz':[.7071067811865476,0.,0.,.7071067811865476],
                'aabb_min_world_m':[x-.06,y-.08,.8],'aabb_max_world_m':[x+.06,y+.08,.88],
                'velocity':[0.]*6,'support_forces_N':{},'handling_contact_forces_N':{'OUTBOUND:'+zone:[0.,0.,force]},'friction_forces_N':{}}

    def robot(self):return {'jaws_open':True,'tool':{'carrier':{'p':[.2,-.2,1.15],'q':[1.,0.,0.,0.]},'jaws':[]}}

    def test_supported_original_body_receipt_has_no_new_admission(self):
        observer,ledger=self.setup_observer('ROBOT');r=self.row(-.45,.75,'GOOD_00')
        observer.step({'A000':r},self.robot(),{'A000':1.},0,{})
        observer.step({'A000':r},self.robot(),{'A000':1.},300,{})
        self.assertEqual(ledger.items['A000']['owner'],'GOOD_00');self.assertEqual(len(ledger.items),1)
        self.assertEqual(sum(e['event']=='external_body_admission' for e in ledger.events),1)

    def test_control_receipt_cannot_move_physical_q_custody(self):
        observer,ledger=self.setup_observer('Q502');r=self.row(-.45,.75,'GOOD_00')
        self.assertFalse(ledger.control_claim('fake','A000','GOOD_00',now=0))
        observer.step({'A000':r},self.robot(),{'A000':1.},0,{})
        observer.step({'A000':r},self.robot(),{'A000':1.},300,{})
        self.assertEqual(ledger.items['A000']['owner'],'Q502')

    def test_supported_export_keeps_the_original_actor(self):
        observer,ledger=self.setup_observer('GOOD_02');r=self.row(-.45,2.85,'GOOD_03')
        tx={'t1':{'item_id':'A000','sender':'GOOD_02','receiver':'GOOD_03'}}
        observer.step({'A000':r},self.robot(),{'A000':1.},0,tx)
        self.assertEqual(ledger.items['A000']['owner'],'GOOD_03');self.assertIn('A000',observer.exported)
        self.assertFalse(observer.exported['A000']['actor_retired']);self.assertEqual(len(ledger.items),1)

    def test_crossing_only_the_front_edge_is_not_export(self):
        observer,ledger=self.setup_observer('GOOD_02');r=self.row(-.45,2.60,'GOOD_03')
        observer.step({'A000':r},self.robot(),{'A000':1.},0,{'t1':{'item_id':'A000','sender':'GOOD_02','receiver':'GOOD_03'}})
        self.assertEqual(observer.exported,{})
        self.assertEqual(ledger.items['A000']['owner'],'transit:physical_outbound_t1')


if __name__=='__main__':unittest.main()
