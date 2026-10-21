from copy import deepcopy
import unittest
import numpy as np
from sim.runner.contracts import ActionPlan,Segment,TraceBatch
from sim.runner.factory_contract import description
from sim.runner.factory_effects import DIAGNOSTICS,INDEX
from sim.runner.evaluation import evaluate
from setup.audit_factory_comparison_v2 import effect_record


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
    arrays={**audit,'scores':scores,'score_times_s':np.arange(10,201,10),'_threshold':1}
    return arrays,row,p.to_dict()


class IndependentEffectAudit(unittest.TestCase):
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
