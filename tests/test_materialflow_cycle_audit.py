"""Counterexamples for physical handoff acceptance, independent of control flags."""
import copy
import json
from pathlib import Path
import unittest
from setup.audit_robot_cycle import handoff_condition,outbound_geometry,entry_measurement


ROOT=Path(__file__).resolve().parents[1]


class CycleAuditCounterexamples(unittest.TestCase):
    def setUp(self):
        self.p=json.loads((ROOT/'configs/design/robot_transfer_v1.json').read_text())
        self.op=json.loads((ROOT/'configs/design/outbound_receiving_v3.json').read_text())
        self.grip=json.loads((ROOT/self.p['gripper_plan']).read_text())
        self.m={'robot_transfer_plan':self.p,'body_size_m':[.16,.12,.08]}
        self.zones,self.paths=outbound_geometry(self.op)
        self.body={'body_path':'/World/Bodies/A000','position_world_m':[.65,.25,.852],
                   'orientation_wxyz':[1.,0.,0.,0.],'aabb_min_world_m':[.57,.19,.812],
                   'aabb_max_world_m':[.73,.31,.892],'support_forces_N':{},
                   'handling_contact_forces_N':{'ROBOT_JAW_MINUS':[0,0,4.5],'ROBOT_JAW_PLUS':[0,0,4.5]},
                   'friction_forces_N':{},'velocity':[0.,0.,0.,0.,0.,0.]}
        self.robot={'jaws_open':True,'grip_load_kg':0.}

    def valid(self,tx,kind='departure'):
        return handoff_condition(tx,kind,self.body,self.robot,1.,self.m,self.grip,self.zones)

    def test_Q_repick_needs_actual_ledge_load_and_source_unload(self):
        tx={'item_id':'A000','sender':'Q502','receiver':'ROBOT'}
        self.assertTrue(self.valid(tx))
        self.body['handling_contact_forces_N']['Q502']=[0,0,9.81]
        self.assertFalse(self.valid(tx),'A reported pick cannot override a still loaded Q deck')
        self.body['handling_contact_forces_N']={}
        self.assertFalse(self.valid(tx),'A freely falling body is not a robot receipt')

    def test_conveyor_departure_is_not_full_external_receipt(self):
        tx={'item_id':'A000','sender':'GOOD_02','receiver':'GOOD_03'}
        self.body['aabb_min_world_m']=[-.51,2.54,.8];self.body['aabb_max_world_m']=[-.39,2.70,.88]
        self.body['handling_contact_forces_N']={'OUTBOUND:GOOD_03':[0,0,10.]}
        self.assertTrue(self.valid(tx))
        self.assertFalse(self.valid(tx,'arrival'),'Trailing edge has not crossed the supported export plane')
        self.body['aabb_min_world_m'][1]=2.56
        self.assertTrue(self.valid(tx,'arrival'))
        self.body['handling_contact_forces_N']={}
        self.assertFalse(self.valid(tx,'arrival'),'Geometric placement without contact cannot qualify receipt')

    def test_supported_placement_requires_actual_gripper_release(self):
        tx={'item_id':'A000','sender':'ROBOT','receiver':'GOOD_00'}
        self.body['aabb_min_world_m']=[-.51,.67,.8];self.body['aabb_max_world_m']=[-.39,.83,.88]
        self.body['handling_contact_forces_N']={'OUTBOUND:GOOD_00':[0,0,10.]}
        self.assertTrue(self.valid(tx,'arrival'))
        self.robot['jaws_open']=False
        self.assertFalse(self.valid(tx,'arrival'))
        self.robot['jaws_open']=True;self.body['handling_contact_forces_N']['ROBOT_JAW_MINUS']=[0,0,2.]
        self.assertFalse(self.valid(tx,'arrival'),'Robot still carries excessive load despite a visible deck')

    def test_external_plane_must_adjoin_real_dock(self):
        invalid=copy.deepcopy(self.op);invalid['supported_export_plane_y_m']+=.1
        with self.assertRaises(ValueError):outbound_geometry(invalid)

    def test_entry_readback_uses_actual_robot_bounds_and_contact(self):
        self.body['aabb_min_world_m']=[-.51,.67,.8];self.body['aabb_max_world_m']=[-.39,.83,.88]
        self.body['handling_contact_forces_N']={'OUTBOUND:GOOD_00':[0,0,9.81]}
        zone={**self.zones['GOOD_00'],'name':'GOOD_00'}
        bounds={'wrist':{'min_m':[-.5,.7,.8],'max_m':[-.4,.8,1.2]}}
        image=entry_measurement({'A000':self.body},bounds,self.robot,zone,self.op)
        self.assertEqual(image['tag'],'A000');self.assertAlmostEqual(image['load_kg'],1.)
        self.assertFalse(image['robot_clear'],'A claimed clearance cannot override an actual wrist in the receiving volume')
        self.robot['grip_load_kg']=.5
        self.assertFalse(entry_measurement({'A000':self.body},bounds,self.robot,zone,self.op)['gripper_released'])


if __name__=='__main__':unittest.main()
