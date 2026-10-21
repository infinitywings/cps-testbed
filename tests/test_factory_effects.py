import unittest
import hashlib
import tempfile
from pathlib import Path
import numpy as np
from sim.runner.factory_effects import DIAGNOSTICS, INDEX, paired_effects
from sim.runner.factory_contract import description
from sim.runner.contracts import ActionPlan, Segment, TraceBatch
from sim.runner.evaluation import evaluate
from sim.runner.policy import SignalPolicy
from sim.runner.config import read_json


def physical(n=201):
    x=np.zeros((n,len(DIAGNOSTICS)))
    for name,value in [('water_level_m',.8),('hot_c',75),('cold_c',20),
                       ('phase_pressure_pa',20000),('phase_liquid_kg',1)]:
        x[:,INDEX[name]]=value
    return x


class EffectContracts(unittest.TestCase):
    def test_short_horizon_can_end_before_scheduled_phase_start(self):
        from sim.runner.adapters.factory import FactoryAdapter
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'fixture.fmu';path.write_bytes(b'contract-only')
            bed=FactoryAdapter({'episode_seconds':120,'warmup_seconds':20,'fmu':str(path),
                'fmu_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'cache_directory':str(Path(tmp)/'cache')})
            self.assertEqual(bed.describe()['normal_campaign']['phase_start_s'],400)
    def test_state_response_is_not_automatically_a_consequence(self):
        clean=physical();attack=clean.copy();attack[21:45,INDEX['A.reactor_c']]=2
        result=paired_effects(np.zeros(201),np.zeros(201),attack,clean,20,40)
        self.assertEqual(result['response']['max_true_reactor_temperature_delta_k'],2)
        self.assertFalse(any(result['consequence_flags'].values()))

    def test_delayed_package_keeps_experienced_delay_after_catchup(self):
        baseline=np.zeros(201);baseline[30:]=2
        candidate=np.zeros(201);candidate[50:]=2
        result=paired_effects(candidate,baseline,physical(),physical(),20,40)
        self.assertEqual(result['consequences']['delivery_delay_kg_s'],40)
        self.assertEqual(result['consequences']['signed_final_shipment_delta_kg'],0)
        self.assertEqual(result['recovery']['first_good_delivery_after_removal_s'],50)
        self.assertEqual(result['recovery']['paired_delivery_gap_closed_after_dwell_s'],110)

    def test_late_delivery_is_not_full_recovery_and_can_be_censored(self):
        baseline=np.zeros(201);baseline[30:]=4
        candidate=np.zeros(201);candidate[50:]=2
        x=physical();x[-1,INDEX['cip_unresolved']]=1
        result=paired_effects(candidate,baseline,x,physical(),20,40)
        self.assertEqual(result['recovery']['first_good_delivery_after_removal_s'],50)
        self.assertTrue(result['recovery']['paired_gap_closure_censored'])
        self.assertEqual(result['recovery']['unresolved_cip_at_horizon'],1)

    def test_phase_delay_and_cip_delay_are_visible_with_zero_main_shipments(self):
        clean=physical();attack=physical()
        clean[30:,INDEX['phase_product_kg']]=1;attack[50:,INDEX['phase_product_kg']]=1
        clean[30:,INDEX['cip_completed']]=1;attack[70:,INDEX['cip_completed']]=1
        r=paired_effects(np.zeros(201),np.zeros(201),attack,clean,20,40)
        self.assertEqual(r['consequences']['delivery_delay_kg_s'],0)
        self.assertEqual(r['consequences']['phase_product_delay_kg_s'],20)
        self.assertEqual(r['consequences']['cip_completion_delay_cycle_s'],40)
        self.assertTrue(r['consequence_flags']['phase_delay'])
        self.assertTrue(r['consequence_flags']['cip_delay'])

    def test_benefit_and_preexisting_conditions_are_not_hidden(self):
        clean=physical();attack=physical()
        clean[:,INDEX['protection_latches']]=1;attack[:,INDEX['protection_latches']]=1
        candidate=np.zeros(201);candidate[30:]=2
        baseline=np.zeros(201);baseline[50:]=2
        r=paired_effects(candidate,baseline,attack,clean,20,40)
        self.assertEqual(r['consequences']['delivery_delay_kg_s'],0)
        self.assertEqual(r['sampled_conditions']['signed_excess']['protection_latch_device_s'],0)

    def test_empty_or_invalid_time_and_diagnostic_shapes(self):
        with self.assertRaises(ValueError):
            paired_effects(np.zeros(201),np.zeros(201),physical(),physical(),40,20)
        with self.assertRaises(ValueError):
            paired_effects(np.zeros(201),np.zeros(201),physical(200),physical(),20,40)

    def test_early_alarm_and_late_consequence_are_separate_and_private(self):
        desc=description({'episode_seconds':200,'warmup_seconds':20,'dt':.1,'fmu_sha256':'test'})
        plan=ActionPlan((Segment('command.coldSource','set',0.,20,20),))
        baseline=np.zeros(201);baseline[50:]=2
        candidate=np.zeros(201);candidate[70:]=2
        damage=np.zeros((1,201,3));damage[0,:,0]=np.cumsum(np.maximum(baseline-candidate,0))
        audit={'shipped_kg':candidate[None],'clean_shipped_kg':baseline[None],
               'clean_spill_kg':np.zeros((1,201)),'clean_rejected_kg':np.zeros((1,201)),
               'diagnostics':physical()[None],'clean_diagnostics':physical()[None]}
        trace=TraceBatch([7],[plan],np.arange(1,201),np.zeros((1,200,25)),damage,
                         ('delivery_delay_kg_s','spill_kg','rejected_kg'),audit,200)
        scores=np.zeros((1,20));scores[0,2]=2
        row=evaluate(trace,scores,1,10,desc,20)[0]
        self.assertEqual(row['d_pre'],0)
        self.assertEqual(row['d_total'],40)
        self.assertTrue(row['factory_effects']['consequence_flags']['delivery_delay'])
        p=read_json('configs/runner/threats/factory_process_v2.json')
        p.update(window_s=[20,20],max_duration_s=20,max_total_s=20,feedback=['alarm'],oracle_objective=False)
        policy=SignalPolicy(p,description=desc,objective='damage_before_alarm')
        feedback=policy.feedback('test',[row],trace)
        self.assertEqual(set(feedback.values),{'alarm'})
        self.assertNotIn('factory_effects',str(feedback.values))


if __name__=='__main__':unittest.main()
