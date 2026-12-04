"""Goal 2 M1 W2 (D4): boundary supply actors - decision logic, custody hand-over and the thin activation helpers.

No Isaac import: the activation helpers run against stub views."""
from dataclasses import asdict
import json
from pathlib import Path
import re
from types import SimpleNamespace
import unittest

from sim.materialflow import boundary_supply as bs
from sim.materialflow.dry_chain import topology
from sim.materialflow.transfers import PhysicalCustody

ROOT=Path(__file__).resolve().parents[1]
PROFILE=bs.load_profile(ROOT/'configs/design/boundary_supply_v1.json')
DESIGN=json.loads((ROOT/'configs/design/material_chain_v2.json').read_text())
CAP=json.loads((ROOT/'configs/design/capping_commissioning_v3.json').read_text())
PLAN=json.loads((ROOT/'configs/design/robot_packaging_commissioning_v3.json').read_text())
PKG=json.loads((ROOT/'configs/design/reference_package_v3.json').read_text())
ZONES,INITIAL,PATHS=topology(DESIGN,9,('A','B'))
BY_NAME={z.id:asdict(z) for z in ZONES}


def row(cell_center,size=(.16,.12,.08)):
    return {'aabb_min_cell_m':[c-s/2 for c,s in zip(cell_center,size)],'aabb_max_cell_m':[c+s/2 for c,s in zip(cell_center,size)]}


class StubView:
    def __init__(self):self.calls=[]
    def set_enabled_rigid_bodies(self,values,indices):self.calls.append(('enable',list(values),list(indices)))
    def set_world_poses(self,positions,orientations,indices):self.calls.append(('pose',positions.tolist(),orientations.tolist(),list(indices)))
    def set_velocities(self,linear,angular,indices):self.calls.append(('velocity',linear.tolist(),angular.tolist(),list(indices)))


class ProfileAndIdentityTests(unittest.TestCase):
    def test_profile_is_valid_and_rejects_bad_values(self):
        self.assertEqual(PROFILE['supplier'],'EXTERNAL_SUPPLY')
        for path,value in [(('container_ingress','minimum_interval_s'),0),(('lid_refill','low_count'),-1),
                           (('container_ingress','require_belt_stopped'),1),(('supplier',),'SUPPLIER')]:
            bad=json.loads(json.dumps(PROFILE));target=bad
            for key in path[:-1]:target=target[key]
            target[path[-1]]=value
            with self.assertRaises(ValueError):bs.load_profile(bad)

    def test_infeed_zone_is_the_most_upstream_external_staging_zone(self):
        for L in 'AB':
            zone=BY_NAME[bs.infeed_zone_id(9,L)]
            staged=[z for z in BY_NAME.values() if z['lane']==L and z['external_source']]
            self.assertTrue(zone['external_source'])
            self.assertEqual(zone['inlet_x'],max(z['inlet_x'] for z in staged))
            self.assertEqual(PATHS[L][0],zone['id'])
        self.assertEqual(bs.infeed_zone_id(1,'A'),'EXT_A')

    def test_new_identities_continue_each_lane_sequence(self):
        self.assertEqual(bs.body_pool_ids('A',9,3),['A009','A010','A011'])
        self.assertEqual(bs.body_pool_ids('B',9,0),[])
        self.assertFalse(set(bs.body_pool_ids('A',9,15))&set(INITIAL))
        self.assertEqual(bs.body_pool_ids('A',9,990)[-1],'A998')
        with self.assertRaises(ValueError):bs.body_pool_ids('A',9,991)
        self.assertEqual(bs.lid_pool_ids('B',CAP['lids_per_lane'],2),['LB006','LB007'])

    def test_racks_lie_beyond_the_floor(self):
        (cx,cy,_),(sx,sy,_)=PLAN['factory_floor_center_m'],PLAN['factory_floor_size_m']
        rack=PROFILE['container_ingress']['pool_rack']
        self.assertGreater(rack['first_x_cell_m']-rack['spacing_m']/2,cx+sx/2)
        self.assertGreater(rack['first_x_cell_m']-.08,max(z['inlet_x'] for z in BY_NAME.values()))
        for L,y in [('A',-.35),('B',-.75)]:
            sign=1 if L=='A' else -1
            edge=y+sign*(bs.lid_parking_s(PROFILE,CAP,0)-PROFILE['lid_refill']['pool_rack']['pitch_m']/2)
            self.assertTrue(edge>cy+sy/2 if sign>0 else edge<cy-sy/2)
        self.assertGreater(bs.lid_parking_s(PROFILE,CAP,0),CAP['source_outer_s_m'])


class FreeJudgementTests(unittest.TestCase):
    def setUp(self):self.zone=BY_NAME['STAGE08_A'];self.clear=PROFILE['container_ingress']['free_clearance_m']

    def test_empty_zone_is_free_and_parked_pool_does_not_block(self):
        z=self.zone;far=row([10.5,z['y'],.16])
        self.assertEqual(bs.zone_footprint_free(z,{'A009':far},self.clear),(True,[]))

    def test_body_on_or_overhanging_the_zone_blocks(self):
        z=self.zone
        self.assertEqual(bs.zone_footprint_free(z,{'A008':row([z['stop_x'],z['y'],.16])},self.clear),(False,['A008']))
        # leaving through the outlet, still within clearance
        self.assertFalse(bs.zone_footprint_free(z,{'A008':row([z['outlet_x']-.08+.01,z['y'],.16])},self.clear)[0])
        # fully downstream on the next staging zone, beyond the clearance
        self.assertTrue(bs.zone_footprint_free(z,{'A008':row([z['outlet_x']-.08-.03,z['y'],.16])},self.clear)[0])
        # the other lane never blocks
        self.assertTrue(bs.zone_footprint_free(z,{'B008':row([z['stop_x'],-.75,.16])},self.clear)[0])

    def test_placement_inside(self):
        z=self.zone
        self.assertTrue(bs.placement_inside(z,row([z['stop_x'],z['y'],.16])))
        self.assertFalse(bs.placement_inside(z,row([z['stop_x'],z['y'],.18])))
        self.assertFalse(bs.placement_inside(z,row([z['inlet_x'],z['y'],.16])))


class BodySupplierTests(unittest.TestCase):
    def supplier(self,stock=3,interval=30.):
        return bs.BodySupplier('A','STAGE08_A',bs.body_pool_ids('A',9,stock),interval)

    def test_places_only_when_free_and_belt_stopped(self):
        s=self.supplier()
        self.assertIsNone(s.step(60,free=False,belt_speed_m_s=0.,blocking=['A008']))
        self.assertIsNone(s.step(120,free=True,belt_speed_m_s=.05))
        self.assertEqual(s.step(180,free=True,belt_speed_m_s=0.),'A009')
        e=s.events[-1]
        self.assertEqual((e['event'],e['tick'],e['item_id'],e['sender'],e['zone'],e['supplied_count'],e['stock_remaining']),
                         ('body_supplied',180,'A009','EXTERNAL_SUPPLY','STAGE08_A',1,2))
        moving=bs.BodySupplier('A','STAGE08_A',['A009'],30.,require_belt_stopped=False)
        self.assertEqual(moving.step(60,free=True,belt_speed_m_s=.05),'A009')

    def test_minimum_interval(self):
        s=self.supplier()
        self.assertEqual(s.step(600,free=True,belt_speed_m_s=0.),'A009')
        self.assertIsNone(s.step(600+30*600-60,free=True,belt_speed_m_s=0.))
        self.assertEqual(s.step(600+30*600,free=True,belt_speed_m_s=0.),'A010')
        with self.assertRaises(ValueError):s.step(60,free=True,belt_speed_m_s=0.)

    def test_stock_exhaustion_is_logged_once_and_identities_are_in_order(self):
        s=self.supplier(stock=2,interval=.1)
        got=[s.step(t,free=True,belt_speed_m_s=0.) for t in (60,120,180,240)]
        self.assertEqual(got,['A009','A010',None,None])
        self.assertEqual([e['event'] for e in s.events],['body_supplied','body_supplied','body_stock_exhausted'])
        self.assertEqual(s.summary()['supplied'],['A009','A010'])
        self.assertIsNone(bs.BodySupplier('B','STAGE08_B',[],30.).step(60,free=True,belt_speed_m_s=0.))


class LidRefillTests(unittest.TestCase):
    SLOTS=bs.lid_slots_s(CAP)

    def refill(self,pool=8,interval=60.):
        return bs.LidRefill('A',bs.lid_pool_ids('A',6,pool),CAP['lids_per_lane'],PROFILE['lid_refill']['low_count'],interval)

    def free(self,magazine_s):
        return bs.free_lid_slots(self.SLOTS,magazine_s,PKG['lid_size_m'][1],PROFILE['lid_refill']['slot_clearance_m'])

    def test_slots_are_the_initial_lid_placement(self):
        self.assertEqual(len(self.SLOTS),6);self.assertAlmostEqual(self.SLOTS[0],CAP['source_first_s_m'])
        self.assertLess(self.SLOTS[-1]+PKG['lid_size_m'][1]/2,CAP['source_outer_s_m'])
        # one lid queued against the source stop leaves the five upstream slots free
        self.assertEqual(self.free([CAP['source_first_s_m']]),[1,2,3,4,5])
        # three lids packed against the stop (pitch = lid length) block slots 0..1
        self.assertEqual(self.free([.55,.677,.804]),[3,4,5])

    def test_refill_only_when_low_and_capper_idle(self):
        r=self.refill()
        self.assertEqual(r.step(60,magazine_count=2,capper_idle=True,free_slots=self.free([.55,.677])),[])
        self.assertEqual(r.step(120,magazine_count=1,capper_idle=False,free_slots=self.free([.55])),[])
        placed=r.step(180,magazine_count=1,capper_idle=True,free_slots=self.free([.55]))
        self.assertEqual(placed,[('LA006',1),('LA007',2),('LA008',3),('LA009',4),('LA010',5)])
        e=r.events[-1];self.assertEqual((e['event'],e['magazine_count_after'],e['sender']),('lid_refill',6,'EXTERNAL_SUPPLY'))
        placed=bs.LidRefill('B',['LB006'],6,1,60.).step(60,magazine_count=0,capper_idle=True,free_slots=self.free([]))
        self.assertEqual(placed,[('LB006',0)])

    def test_interval_pool_exhaustion_and_capacity(self):
        r=self.refill(pool=7)
        self.assertEqual(len(r.step(60,magazine_count=0,capper_idle=True,free_slots=self.free([]))),6)
        self.assertEqual(r.step(60+60*600-60,magazine_count=0,capper_idle=True,free_slots=self.free([])),[])
        self.assertEqual(r.step(60+60*600,magazine_count=0,capper_idle=True,free_slots=self.free([])),[('LA012',0)])
        self.assertEqual(r.step(60+120*600,magazine_count=0,capper_idle=True,free_slots=self.free([])),[])
        self.assertEqual([e['event'] for e in r.events],['lid_refill','lid_refill','lid_pool_exhausted'])
        with self.assertRaises(ValueError):bs.LidRefill('A',[],6,6,60.)

    def test_capper_idle_reads_only_native_mechanism_state(self):
        idle=SimpleNamespace(pusher_home=True,pusher_up=True,head_up=True,fingers_in=True,source_stop_up=True)
        self.assertTrue(bs.capper_idle_native(idle,[]))
        self.assertFalse(bs.capper_idle_native(idle,['LA003']))
        for key in vars(idle):
            self.assertFalse(bs.capper_idle_native(SimpleNamespace(**{**vars(idle),key:False}),[]))


class CustodyHandOverTests(unittest.TestCase):
    def setUp(self):
        self.c=PhysicalCustody({'EXT_A','STAGE08_A','EXTERNAL_SUPPLY'},{'native.pose_contact'})
        self.c.admit('A008','/World/Bodies/A008','STAGE08_A',now=0)
        self.c.admit('A009','/World/Bodies/A009','EXTERNAL_SUPPLY',now=0)

    def witness(self,tick,**checks):
        base={'crossed_source_boundary':True,'infeed_zone':True,'position_free':True,'supplier_stock':True};base.update(checks)
        return {'observer':'native.pose_contact','tick':tick,'body_path':'/World/Bodies/A009','zone':'EXTERNAL_SUPPLY','kind':'departure','checks':base}

    def test_hand_over_is_a_transfer_from_the_supplier(self):
        self.assertTrue(self.c.observe_boundary_entry('supply_A009','A009','STAGE08_A',self.witness(600),now=600,entry_zones={'STAGE08_A'}))
        self.assertEqual(self.c.items['A009']['owner'],'transit:supply_A009')
        arrival={'observer':'native.pose_contact','tick':660,'body_path':'/World/Bodies/A009','zone':'STAGE08_A','kind':'arrival',
                 'checks':{'fully_inside':True,'supported':True,'released':True}}
        self.assertTrue(self.c.observe_arrival('supply_A009',arrival,now=660))
        tx=self.c.transfers['supply_A009']
        self.assertEqual((tx['sender'],tx['receiver'],tx['departed_tick'],tx['received_tick']),('EXTERNAL_SUPPLY','STAGE08_A',600,660))
        self.assertEqual(self.c.items['A009']['owner'],'STAGE08_A')
        self.assertIn('boundary_entry',[e['event'] for e in self.c.events])

    def test_refusals(self):
        self.assertFalse(self.c.observe_boundary_entry('supply_A009','A009','STAGE08_A',self.witness(600,position_free=False),now=600,entry_zones={'STAGE08_A'}))
        with self.assertRaises(ValueError):  # not a declared infeed zone
            self.c.observe_boundary_entry('supply_A009','A009','EXT_A',self.witness(600),now=600,entry_zones={'STAGE08_A'})
        with self.assertRaises(ValueError):  # a body inside the testbed is never handed in again
            self.c.observe_boundary_entry('supply_A008','A008','STAGE08_A',dict(self.witness(600),body_path='/World/Bodies/A008'),now=600,entry_zones={'STAGE08_A'})
        no_supplier=PhysicalCustody({'STAGE08_A'},{'native.pose_contact'});no_supplier.admit('A009','/World/Bodies/A009','STAGE08_A',now=0)
        with self.assertRaises(ValueError):
            no_supplier.observe_boundary_entry('supply_A009','A009','STAGE08_A',self.witness(600),now=600,entry_zones={'STAGE08_A'})


class ActivationHelperTests(unittest.TestCase):
    def test_deactivate_parks_without_moving(self):
        v=StubView();hidden=[]
        bs.deactivate(v,[3,4],hidden.append)
        self.assertEqual([c[0] for c in v.calls],['velocity','enable'])
        self.assertEqual(v.calls[1],('enable',[False,False],[3,4]));self.assertEqual(hidden,[3,4])
        v=StubView();bs.deactivate(v,[],hidden.append);self.assertEqual(v.calls,[])
        v=StubView();bs.deactivate(v,[1],lambda i:None,disable=False);self.assertEqual([c[0] for c in v.calls],['velocity'])

    def test_activate_enables_then_places_at_rest(self):
        v=StubView();shown=[]
        bs.activate(v,7,[7.7,-.35,.84],[1.,0.,0.,0.],shown.append)
        self.assertEqual([c[0] for c in v.calls],['enable','pose','velocity'])
        self.assertEqual(v.calls[0],('enable',[True],[7]))
        self.assertEqual(v.calls[1][1:],([[7.7,-.35,.84]],[[1.,0.,0.,0.]],[7]))
        self.assertEqual(v.calls[2][1:],([[0.,0.,0.]],[[0.,0.,0.]],[7]));self.assertEqual(shown,[7])


class AbsentProfileTests(unittest.TestCase):
    def test_readers_and_driver_are_unchanged_without_a_profile(self):
        from setup.audit_native_filling import supplied_body_ids
        manifest={'plan':{'lanes':['A','B']},'initial_locations':INITIAL}
        self.assertEqual(supplied_body_ids(manifest),[])
        manifest['boundary_supply']={'body_pool_ids':{'A':['A009'],'B':['B009','B010']}}
        self.assertEqual(supplied_body_ids(manifest),['A009','B009','B010'])
        driver=(ROOT/'sim/materialflow/native_robot_cycle.py').read_text(encoding='utf-8')
        self.assertIn("parser.add_argument('--boundary-supply',type=Path,",driver)
        self.assertNotIn('default=',re.search(r"--boundary-supply'[^\n]*",driver).group(0))
        # Every supply code path is gated on the parsed profile; without it no pool, rack, custody source or step exists.
        for gate in ("if supply:\n                supply_failure=supply_step(tick,items)","pool_cells={}\n        if supply:",
                     "if item in initial else bsup.SUPPLIER","if supply else {}))","if supply else set()"):
            self.assertIn(gate,driver.replace('\r\n','\n'))
        # S1 W4 lifted the container-ingress refusal under the dry-line PLC modes; a supplied body binds an identity slot.
        self.assertNotIn('if dry_mode and any(stock.values()):',driver)
        self.assertIn('if dry_loop is not None:dry_loop.bind_entry(L,uid)',driver)


if __name__=='__main__':unittest.main()
