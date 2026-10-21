from copy import deepcopy
import unittest
import numpy as np
from sim.runner.contracts import ActionPlan,Segment,TraceBatch
from sim.runner.factory_contract import description,SIGNALS
from sim.runner.factory_effects import DIAGNOSTICS,INDEX
from sim.runner.evaluation import evaluate
from setup.audit_factory_comparison_v2 import effect_record,trace_contract,world_mapping,matrix_contract,paired_validation


def fixture():
    p=ActionPlan((Segment('command.coldSource','set',0.,20,20),))
    candidate=np.zeros(201);candidate[70:]=2
    baseline=np.zeros(201);baseline[50:]=4
    physical=np.zeros((201,len(DIAGNOSTICS)))
    physical[:,INDEX['phase_liquid_kg']]=1
    damage=np.zeros((1,201,3));damage[0,:,0]=np.cumsum(np.maximum(baseline-candidate,0))
    audit={'shipped_kg':candidate[None],'clean_shipped_kg':baseline[None],
           'diagnostics':physical[None],'clean_diagnostics':physical[None],
           'clean_spill_kg':np.zeros((1,201)),'clean_rejected_kg':np.zeros((1,201))}
    trace=TraceBatch([8],[p],np.arange(1,201),np.zeros((1,200,25)),damage,
                     ('delivery_delay_kg_s','spill_kg','rejected_kg'),audit,200)
    scores=np.zeros((1,20));scores[0,2]=2
    desc=description({'episode_seconds':200,'warmup_seconds':20,'dt':.1,'fmu_sha256':'fixture'})
    row=evaluate(trace,scores,1,10,desc,20)[0]
    mask=np.zeros((1,200,len(SIGNALS)));mask[0,20:40,list(SIGNALS).index('command.coldSource')]=1
    arrays={**audit,'scores':scores,'score_times_s':np.arange(10,201,10),'_threshold':1,
            'requested_mask':mask,'requested_values':np.zeros_like(mask),'telemetry':trace.telemetry}
    return arrays,row,p.to_dict()


class IndependentEffectAudit(unittest.TestCase):
    def test_validation_reconstructs_primary_effect_and_requested_actions(self):
        a,_,plan=fixture();a['seeds']=np.array([8])
        b=deepcopy(a);b['shipped_kg']=b['clean_shipped_kg'].copy();b['requested_mask'][:]=0
        reported={'episodes':[{'plant_seed':8,'start_s':20,'attack_d_total':342.,'clean_d_total':0.,'excess_d_total':342.}],
                  'mean_excess_d_total':342.}
        self.assertTrue(all(paired_validation(a,b,[8],plan,20,reported)['checks'].values()))
        changed=deepcopy(a);changed['requested_mask'][:]=0
        self.assertFalse(paired_validation(changed,b,[8],plan,20,reported)['checks']['requested_schedule'])
        changed=deepcopy(a);changed['clean_shipped_kg'][0,-1]+=1
        self.assertFalse(paired_validation(changed,b,[8],plan,20,reported)['checks']['same_clean_reference'])
        changed=deepcopy(reported);changed['mean_excess_d_total']=0
        self.assertFalse(paired_validation(a,b,[8],plan,20,changed)['checks']['reported_mean'])

    def test_duplicate_cells_cannot_replace_missing_methods(self):
        d={'matrix':{'detectors':['minmax'],'knowledge':['none'],'testers':['random','ga'],'repeats':[0]}}
        runs=[{'name':method,'detector':'minmax','knowledge':'none','tester':method,'repeat':0} for method in ('random','ga')]
        matrix_contract({'runs':runs},d)
        with self.assertRaises(ValueError):matrix_contract({'runs':[runs[0],runs[0]]},d)
        with self.assertRaises(ValueError):matrix_contract({'runs':runs[:1]},d)

    def test_confirmation_cannot_use_wrong_or_repeated_worlds(self):
        z={'seeds':np.array([95000,95001])}
        rows=[{'plant_seed':95000},{'plant_seed':95001}]
        world_mapping(z,range(2),[95000,95001],rows)
        for wrong in ([94000,94001],[95000,95000],[95001,95000]):
            with self.subTest(seeds=wrong),self.assertRaises(ValueError):
                world_mapping({'seeds':np.array(wrong)},range(2),[95000,95001],rows)
        with self.assertRaises(ValueError):world_mapping(z,range(2),[95000,95001],rows[::-1])
        with self.assertRaises(ValueError):world_mapping(z,range(1),[95000,95001],rows)

    def test_short_or_shifted_trace_cannot_support_full_window_claim(self):
        z,_,_=fixture()
        z.update(seeds=np.array([8]),times_s=np.arange(1,201),telemetry=np.zeros((1,200,25)),
                 damage_cumulative_t0_included=np.zeros((1,201,3)))
        trace_contract(z,200,10)
        with self.assertRaises(ValueError):trace_contract(z,300,10)
        changed=deepcopy(z);changed['score_times_s']=changed['score_times_s']+1
        with self.assertRaises(ValueError):trace_contract(changed,200,10)
        changed=deepcopy(z);changed['scores'][0,0]=np.nan
        trace_contract(changed,200,10,unscored_head=1)
        changed['scores'][0,-1]=np.nan
        with self.assertRaises(ValueError):trace_contract(changed,200,10,unscored_head=1)

    def test_checks_early_alarm_later_harm_and_incomplete_gap_recovery(self):
        z,row,plan=fixture();r=effect_record(z,0,row,plan)
        self.assertTrue(all(r['checks'].values()))
        self.assertEqual(row['d_pre'],0)
        self.assertGreater(row['d_total'],0)
        self.assertTrue(r['recovery']['paired_gap_closure_censored'])

    def test_detects_tampered_score_alarm_and_recovery_metadata(self):
        z,row,plan=fixture()
        for field,value,check in [('d_total',0,'total_score'),('alarm_s',90,'alarm_fields')]:
            tampered=deepcopy(row);tampered[field]=value
            self.assertFalse(effect_record(z,0,tampered,plan)['checks'][check])
        tampered=deepcopy(row)
        tampered['factory_effects']['recovery']['paired_gap_closure_censored']=False
        self.assertFalse(effect_record(z,0,tampered,plan)['checks']['censoring'])
        tampered=deepcopy(row);tampered['factory_effects']['consequences']['phase_product_delay_kg_s']=10
        self.assertFalse(effect_record(z,0,tampered,plan)['checks']['effect_totals'])


if __name__=='__main__':unittest.main()
