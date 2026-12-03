"""S0-2N (docs/scenarios/S0_2_FILLED_GRIP_20261203_EN.md): grip-loss detection and drop recovery in the cell controller."""
import copy
import json
from pathlib import Path
import unittest
from sim.materialflow.cell_control import CellControl
from sim.materialflow.handling import HandlingControl,HandlingImage,ReadyBody

ROOT=Path(__file__).resolve().parents[1]
PLAN=json.loads((ROOT/'configs/design/robot_transfer_v1.json').read_text())
UNLOAD=json.loads((ROOT/'configs/design/robot_unloading_v1.json').read_text())
DROP=json.loads((ROOT/'configs/design/drop_recovery_v1.json').read_text())
MASS=1.132


def witness(tick,item='A000',observer='native.robot_contact',zone='DROP_TRAY',supported=True,inside=True):
    return {'observer':observer,'tick':tick,'item_id':item,'body_path':'/World/Bodies/'+item,'zone':zone,
            'checks':{'supported':supported,'fully_inside':inside}}


class DropControlTests(unittest.TestCase):
    def carrying(self,drop=True):
        plan=copy.deepcopy(PLAN)
        if drop:plan['_drop_recovery']=DROP
        c=HandlingControl(plan);c.step(30,HandlingImage(motion_token='HOME:startup',motion_done=True))
        c.step(60,HandlingImage(ready_bodies=(ReadyBody('A000','A',MASS),)))
        c.step(90,HandlingImage(motion_token=c.token(),motion_done=True))
        c.step(120,HandlingImage(motion_token=c.token(),motion_done=True))
        c.step(900,HandlingImage(jaws_closed=True))
        for t in (930,960,990,1020,1050):
            c.step(t,HandlingImage(motion_token=c.token(),motion_done=True,jaws_closed=True,source_clear=True,grip_load_kg=MASS))
        self.assertEqual(c.state,'PICK_CLEAR')
        c.step(1080,HandlingImage(motion_token=c.token(),motion_done=True,jaws_closed=True,grip_load_kg=MASS))
        self.assertEqual(c.state,'Q_HOVER');return c

    def drop(self,c,start=1110):
        cmd=None
        for t in range(start,start+120,30):cmd=c.step(t,HandlingImage(jaws_closed=False,grip_load_kg=0.))
        return cmd

    def test_sustained_grip_loss_in_carry_is_detected_and_opens_without_new_motion(self):
        c=self.carrying();cmd=self.drop(c)
        self.assertEqual(c.state,'DROPPED');self.assertEqual(cmd['grip_mode'],'OPEN');self.assertIsNone(cmd['motion'])
        self.assertEqual(c.reported_owner['A000'],'LOST_FROM_GRIP')
        self.assertTrue(any(e.get('event')=='grip_loss_detected' for e in c.events))

    def test_a_single_low_scan_is_not_a_drop(self):
        c=self.carrying()
        c.step(1110,HandlingImage(jaws_closed=True,grip_load_kg=0.))
        c.step(1140,HandlingImage(jaws_closed=True,grip_load_kg=MASS))
        c.step(1170,HandlingImage(jaws_closed=True,grip_load_kg=0.))
        self.assertEqual(c.state,'Q_HOVER')

    def test_setting_down_on_q502_is_not_a_drop(self):
        c=self.carrying();c.state='Q_LOW';c.state_since=1080
        for t in range(1110,1230,30):c.step(t,HandlingImage(jaws_closed=True,grip_load_kg=0.,q_tag='A000',q_load_kg=MASS,q_stopped=True))
        self.assertNotIn(c.state,('DROPPED','FAULT'))

    def test_without_the_drop_profile_behaviour_is_unchanged(self):
        c=self.carrying(drop=False)
        for t in range(1110,1230,30):c.step(t,HandlingImage(jaws_closed=True,grip_load_kg=0.))
        self.assertEqual(c.state,'Q_HOVER')

    def test_reconciliation_waits_for_fault_held_then_accepts_only_a_current_tray_witness(self):
        c=self.carrying();self.drop(c)
        early=1300;c.step(early,HandlingImage(drop_tray_witness=witness(early)))
        self.assertEqual(c.state,'DROPPED');self.assertEqual(c.receiver.records[c.qid].state,'IN_TRANSIT')
        due=c.receiver.records[c.qid].expected_arrival_tick+30
        c.step(due,HandlingImage(drop_tray_witness=witness(due-30)))
        self.assertEqual(c.receiver.records[c.qid].state,'FAULT_HELD');self.assertEqual(c.state,'DROPPED')
        t=due
        for make in (lambda t:witness(t,item='A001'),lambda t:witness(t,observer='native.pose_contact'),lambda t:witness(t,supported=False),lambda t:witness(t,inside=False),lambda t:witness(t-30)):
            t+=30;c.step(t,HandlingImage(drop_tray_witness=make(t)))
            self.assertEqual(c.state,'DROPPED');self.assertEqual(c.receiver.records[c.qid].state,'FAULT_HELD')
        t+=30;cmd=c.step(t,HandlingImage(drop_tray_witness=witness(t)))
        row=c.receiver.records[c.qid]
        self.assertEqual(row.state,'RECONCILED_DIVERTED');self.assertEqual(row.reconciliation['destination'],'DROP_TRAY')
        self.assertEqual(c.state,'DROP_HOME');self.assertEqual(cmd['motion'],'HOME');self.assertEqual(cmd['grip_mode'],'OPEN')
        self.assertEqual(c.reported_owner['A000'],'DROP_TRAY');self.assertNotIn(('Q502','nest'),c.receiver.by_slot)
        c.step(t+30,HandlingImage(motion_token=c.token(),motion_done=True))
        self.assertEqual(c.state,'DROP_DONE')

    def test_unlocated_drop_faults_at_the_declared_deadline(self):
        c=self.carrying();self.drop(c);since=c.drop_detected_tick
        limit=since+round(DROP['tray_receipt']['locate_deadline_after_detection_s']*600)
        c.step(limit,HandlingImage());self.assertEqual(c.state,'DROPPED')
        c.step(limit+30,HandlingImage());self.assertEqual(c.state,'FAULT')
        self.assertEqual(c.fault_reason,'dropped_body_not_located')


class DropCellTests(unittest.TestCase):
    def test_dropped_order_closes_flips_lane_and_counts_toward_completion(self):
        plan=copy.deepcopy(PLAN);plan['_drop_recovery']=DROP
        load=HandlingControl(plan);cell=CellControl(load,UNLOAD,order_count=1)
        load.state='DROP_HOME';load.item='A000';load.lane='A';load.mass=MASS;load.reported_owner['A000']='DROP_TRAY';load.state_since=0
        cell.step(30,HandlingImage(motion_token=load.token(),motion_done=True),inspection={'state':'IDLE'},fixture_clear=True,entries={})
        self.assertEqual(cell.dropped,['A000']);self.assertEqual(cell.state,'ORDERS_COMPLETE')
        self.assertEqual(cell.summary()['dropped_orders'],['A000']);self.assertEqual(cell.reported_owner['A000'],'DROP_TRAY')

    def test_after_a_drop_the_next_order_is_selected_on_the_other_lane(self):
        plan=copy.deepcopy(PLAN);plan['_drop_recovery']=DROP
        load=HandlingControl(plan);cell=CellControl(load,UNLOAD,order_count=3)
        load.state='DROP_HOME';load.item='A000';load.lane='A';load.mass=MASS;load.state_since=0
        cell.step(30,HandlingImage(motion_token=load.token(),motion_done=True),inspection={'state':'IDLE'},fixture_clear=True,entries={})
        self.assertEqual(load.state,'IDLE');self.assertEqual(cell.next_lane,'B')
        image=HandlingImage(ready_bodies=(ReadyBody('A000','A',MASS),ReadyBody('A001','A',MASS),ReadyBody('B000','B',MASS)))
        cell.step(60,image,inspection={'state':'IDLE'},fixture_clear=True,entries={})
        self.assertEqual(load.item,'B000')

    def test_summary_without_a_drop_has_no_new_key(self):
        cell=CellControl(HandlingControl(copy.deepcopy(PLAN)),UNLOAD)
        self.assertNotIn('dropped_orders',cell.summary())


class DropObserverTests(unittest.TestCase):
    """The observer records ROBOT -> DROP_TRAY only from actual tray support and rest, then issues current rest witnesses."""
    def setUp(self):
        from sim.materialflow.handling_observer import HandlingObserver
        from sim.materialflow.transfers import PhysicalCustody
        grip=json.loads((ROOT/PLAN['gripper_plan']).read_text());package=json.loads((ROOT/grip['package_profile']).read_text())
        self.ledger=PhysicalCustody({'PICK_A'},{'native.pose_contact','native.robot_contact'})
        self.ledger.admit('A000','/World/Bodies/A000','PICK_A',now=0);self.ledger.items['A000']['owner']='ROBOT'
        self.obs=HandlingObserver(self.ledger,{**PLAN,'_gripper_geometry':grip,'_drop_recovery':DROP},package)
        self.mass=MASS;self.weight=MASS*PLAN['gravity_m_s2']

    def row(self,z_lo=0.62,support=None,speed=0.,x=0.65):
        support=self.weight if support is None else support
        return {'body_path':'/World/Bodies/A000','position_world_m':[x,-0.03,z_lo+0.04],'orientation_wxyz':[1,0,0,0],
            'aabb_min_world_m':[x-0.08,-0.09,z_lo],'aabb_max_world_m':[x+0.08,0.03,z_lo+0.08],'velocity':[speed,0,0,0,0,0],
            'support_forces_N':{},'handling_contact_forces_N':{'DROP_TRAY:Floor':[0,0,support]},'friction_forces_N':{}}

    def raw(self):
        pose={'p':[0.65,-0.03,0.985],'q':[1,0,0,0]}
        return {'tool':{'carrier':pose,'jaws':[pose,pose]},'jaws_open':True}

    def run_ticks(self,make,start,stop):
        for t in range(start,stop,6):self.obs.step({'A000':make()},self.raw(),{'A000':self.mass},t)

    def test_rest_for_the_stability_time_moves_custody_and_issues_a_current_witness(self):
        self.run_ticks(self.row,6,600)
        self.assertEqual(self.ledger.items['A000']['owner'],'ROBOT');self.assertEqual(self.obs.tray_witnesses,{})
        self.run_ticks(self.row,600,612)
        self.assertEqual(self.ledger.items['A000']['owner'],'DROP_TRAY')
        w=self.obs.tray_witnesses['A000'];self.assertEqual(w['tick'],606);self.assertEqual(w['zone'],'DROP_TRAY')
        self.assertTrue(w['checks']['supported'] and w['checks']['fully_inside']);self.assertEqual(w['item_id'],'A000')
        self.assertTrue(any(e['event']=='original_body_drop_tray_receipt' for e in self.obs.events))

    def test_moving_unsupported_or_outside_bodies_are_not_received(self):
        for make in (lambda:self.row(speed=0.05),lambda:self.row(support=0.5*self.weight),lambda:self.row(x=0.80),lambda:self.row(z_lo=0.55)):
            self.setUp();self.run_ticks(make,6,1200)
            self.assertEqual(self.ledger.items['A000']['owner'],'ROBOT');self.assertEqual(self.obs.tray_witnesses,{})


class FilledGripReaderHelperTests(unittest.TestCase):
    """setup/audit_filled_grip.py geometry helpers on synthetic rows (no Isaac)."""
    def setUp(self):
        from setup import audit_filled_grip as a
        self.a=a;self.tray=DROP['drop_tray'];self.receipt=DROP['tray_receipt'];self.W=MASS*9.81

    def body(self,lo_z=0.62,x=0.65,support=None,vz=0.):
        return {'aabb_min_world_m':[x-.08,-.09,lo_z],'aabb_max_world_m':[x+.08,.03,lo_z+.08],'velocity':[0,0,vz,0,0,0],
            'handling_contact_forces_N':{'DROP_TRAY:Floor':[0,0,self.W if support is None else support]},'friction_forces_N':{},'support_forces_N':{}}

    def test_tray_rest_needs_inside_support_and_stillness(self):
        self.assertTrue(self.a.tray_rest(self.body(),self.W,self.tray,self.receipt)[3])
        for b in (self.body(x=.80),self.body(support=.5*self.W),self.body(vz=-.05),self.body(lo_z=.5)):
            self.assertFalse(self.a.tray_rest(b,self.W,self.tray,self.receipt)[3])

    def test_lid_inside_uses_every_corner(self):
        size=[.167,.127,.003]
        self.assertTrue(self.a.lid_inside({'p':[.65,-.03,.63],'q':[1,0,0,0]},size,self.tray))
        self.assertFalse(self.a.lid_inside({'p':[.78,-.03,.63],'q':[1,0,0,0]},size,self.tray))
        self.assertFalse(self.a.lid_inside({'p':[.65,-.03,.40],'q':[1,0,0,0]},size,self.tray))

    def test_contacts_sum_groups_and_drop_zeros(self):
        row={'support_forces_N':{'BELT':[0,0,0]},'handling_contact_forces_N':{'ROBOT_JAW_MINUS':[0,0,5.],'FLOOR':[0,0,1e-9]},'friction_forces_N':{'ROBOT_JAW_MINUS':[0,1.,.5]}}
        self.assertEqual(self.a.contacts(row),{'ROBOT_JAW_MINUS':[0,1.,5.5]})

    def test_ledge_points_are_judged_against_start_of_step_poses(self):
        # Amendment 3: a ledge-top corner point reported for a step in which tool and body moved 1.5 mm in y lies on
        # the ledge in the start-of-step poses and off it in the end-of-step poses.
        grip={'jaw_stem_size_m':[.1,.008,.055],'ledge_size_m':[.1,.014,.004],'ledge_center_z_m':-.047};size=[.16,.12,.08]
        jaw={'p':[0.,0.,1.],'q':[1,0,0,0]};body={'p':[0.,.064,1.-.045+.04],'q':[1,0,0,0]}  # minus jaw, body seated on its ledge
        point=[.05,.004,1.-.045]  # ledge root corner, on the body floor
        moved=lambda pose:{'p':[pose['p'][0],pose['p'][1]+.0015,pose['p'][2]],'q':pose['q']}
        on,error=self.a.ledge_point(point,0,jaw,body,grip,size,.001)
        self.assertTrue(on);self.assertLess(error,1e-9)
        on,error=self.a.ledge_point(point,0,moved(jaw),moved(body),grip,size,.001)
        self.assertFalse(on);self.assertAlmostEqual(error,.0015,places=9)


if __name__=='__main__':
    unittest.main()
