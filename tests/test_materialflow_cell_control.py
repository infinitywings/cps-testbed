import copy
import json
from pathlib import Path
import unittest
from sim.materialflow.cell_control import CellControl,CyclePathSweepControl,fixture_is_parked
from sim.materialflow.q502 import ProofImage
from sim.materialflow.handling import HandlingControl,HandlingImage,ReadyBody
from sim.materialflow.receiving import EntryReading

ROOT=Path(__file__).resolve().parents[1]
LOAD=json.loads((ROOT/'configs/design/robot_transfer_v1.json').read_text())
UNLOAD=json.loads((ROOT/'configs/design/robot_unloading_v1.json').read_text())


class LoadingFixture(HandlingControl):
    def step(self,tick,image):
        if self.state=='WAIT_PROOF':
            self.last_tick=tick
            return {'state':self.state,'motion':None,'motion_token':self.token(),'grip_mode':'OPEN','fault':None,'lane':self.lane,'item_id':self.item}
        return super().step(tick,image)


class CellTests(unittest.TestCase):
    def cell(self):
        plan=copy.deepcopy(LOAD);load=LoadingFixture(plan)
        return CellControl(load,UNLOAD),plan

    def test_available_lane_selection_does_not_mutate_frozen_robot_plan(self):
        cell,physical=self.cell();cell.loading.state='IDLE'
        image=HandlingImage(ready_bodies=(ReadyBody('B000','B',1.1),))
        cell.step(30,image,inspection={'state':'IDLE'},fixture_clear=True,entries={})
        self.assertEqual(cell.loading.item,'B000');self.assertEqual(physical['target_body_id'],'A000')

    def test_wrong_inspection_tag_cannot_start_unloading(self):
        cell,_=self.cell();cell.loading.state='WAIT_PROOF';cell.loading.item='A000';cell.loading.lane='A';cell.loading.mass=1.1
        cell.step(30,HandlingImage(),inspection={'state':'READY_UNLOAD','item_id':'B000','verdict':'PASS'},fixture_clear=True,entries={})
        self.assertEqual(cell.state,'FAULT');self.assertIsNone(cell.unloading)

    def test_held_reject_cannot_be_released_by_verdict_alone(self):
        cell,_=self.cell();cell.loading.state='WAIT_PROOF';cell.loading.item='A000';cell.loading.lane='A';cell.loading.mass=1.1
        cell.step(30,HandlingImage(),inspection={'state':'FAULT_HELD','item_id':'A000','verdict':'REJECT'},fixture_clear=False,entries={})
        self.assertEqual(cell.mode,'LOAD');self.assertIsNone(cell.unloading)

    def test_next_job_waits_for_explicit_empty_fixture_reset(self):
        cell,_=self.cell();cell.loading.state='IDLE';cell.inspection_reset_needed=True
        cell.step(30,HandlingImage(ready_bodies=(ReadyBody('B000','B',1.1),)),inspection={'state':'READY_UNLOAD'},fixture_clear=True,entries={})
        self.assertIsNone(cell.loading.item);self.assertTrue(cell.inspection_reset_needed)

    def test_after_a_receipt_the_other_ready_lane_is_preferred(self):
        cell,_=self.cell();cell.loading.state='IDLE';cell.completed=['A000'];cell.next_lane='B'
        image=HandlingImage(ready_bodies=(ReadyBody('A001','A',1.1),ReadyBody('B000','B',1.1)))
        cell.step(30,image,inspection={'state':'IDLE'},fixture_clear=True,entries={})
        self.assertEqual(cell.loading.item,'B000')

    def test_combined_unloaded_sweep_has_unique_tokens_for_both_lanes_and_routes(self):
        plan=copy.deepcopy(LOAD);unload=json.loads((ROOT/'configs/design/robot_unloading_v2.json').read_text())
        plan['motion_durations_s'].update(unload['motion_durations_s']);plan['motion_durations_s']['Q_SAFE']=6.
        control=CyclePathSweepControl(plan,unload);tokens=[];visited=[]
        for index in range(len(control.schedule)):
            tokens.append(control.token());visited.append((control.state,control.lane,control.route))
            control.step((index+1)*30,HandlingImage(motion_done=True,motion_token=control.token()))
        self.assertEqual(control.state,'SWEEP_DONE');self.assertEqual(len(set(tokens)),len(tokens))
        self.assertEqual({v[1] for v in visited if v[0]=='PICK_HOVER'},{'A','B'})
        self.assertEqual({v[2] for v in visited if v[0]=='U_OUT_LOW'},{'GOOD','REJECT'})

    def test_empty_q_tag_does_not_replace_measured_fixture_home(self):
        plan=json.loads((ROOT/'configs/design/q502_retention_v7.json').read_text())
        self.assertTrue(fixture_is_parked(ProofImage(),plan))
        self.assertFalse(fixture_is_parked(ProofImage(coarse_z_m=-.01),plan))

    def test_new_admission_sweeps_the_actual_A_good_then_B_good_cycle_order(self):
        plan=json.loads((ROOT/'configs/design/robot_transfer_v2.json').read_text());unload=json.loads((ROOT/'configs/design/robot_unloading_v2.json').read_text())
        plan['motion_durations_s'].update(unload['motion_durations_s']);plan['motion_durations_s']['Q_SAFE']=6.
        control=CyclePathSweepControl(plan,unload)
        seen=[row for row in control.schedule if row[0] in ('PICK_HOVER','U_OUT_LOW')]
        self.assertEqual(seen,[('PICK_HOVER','A','GOOD'),('U_OUT_LOW','A','GOOD'),('PICK_HOVER','B','GOOD'),('U_OUT_LOW','B','GOOD'),('U_OUT_LOW','B','REJECT')])
        self.assertEqual(len(control.schedule),47)


if __name__=='__main__':unittest.main()
