"""V2 study definition and prerequisite checks without executing the FMU."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
import numpy as np
from unittest.mock import patch
from sim.runner.config import read_json
from sim.runner.contracts import digest
from setup.run_factory_comparison_v2 import build_config,knowledge_asset,prepare,verify_record_scope


def design():
    return {'testbed':{'episode_seconds':6000,'warmup_seconds':3600,'phase_start_s':3000},
        'normal':{'train':[91000,91001,91002,91003,91004,91005],'calibration':[92000,92001,92002,92003],'clean_evaluation':[93000,93001,93002,93003]},
        'search_by_repeat':[[94000],[94001]],'confirmation':[95000,95001],'validation':[96000,96001],
        'profile':read_json('configs/runner/threats/factory_process_v2.json'),
        'calibration':{'alarm_runs_per_hour':.25,'max_alarm_fraction':.05},
        'model_service':{'provider':'openai_compatible','model':'fixture'},
        'positive_control':{'segments':[{'signal':'command.coldSource','operation':'set','value':0.,'start_s':3600,'duration_s':600}]}}


class V2Suite(unittest.TestCase):
    def test_gate_record_requires_full_physical_scope(self):
        # Independent small record with the published v2 25-channel/20-diagnostic layout.
        n=10
        raw={key:np.zeros(shape) for key,shape in {
            'telemetry':(n,25),'relative_balance':(n,3),'applied_commands':(n,6),
            'true_water_level':(n,),'shipped_kg':(n+1,),'spill_kg':(n+1,),
            'rejected_kg':(n+1,),'diagnostics':(n+1,20),
            'requested_mask':(n,22),'requested_values':(n,22),'all_applied_commands':(n,18)}.items()}
        plan={'segments':[]}
        manifest={'testbed':{'episode_seconds':n},'backend_id':'qualified'}
        receipt={'backend_id':'qualified','seed':81100,'plan':plan,'custody_valid':True,'fmu_time_s':n}
        verify_record_scope(raw,receipt,manifest,81100,plan)
        for mutation in ({'backend_id':'other'},{'seed':81101},{'fmu_time_s':9},
                         {'custody_valid':False},{'plan':{'segments':[{'wrong':'plan'}]}}):
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):
                verify_record_scope(raw,{**receipt,**mutation},manifest,81100,plan)
        for key in raw:
            changed={**raw,key:raw[key][:-1]}
            with self.subTest(truncated=key),self.assertRaises(ValueError):
                verify_record_scope(changed,receipt,manifest,81100,plan)
        changed=deepcopy(raw);changed['diagnostics'][-1,0]=np.nan
        with self.assertRaises(ValueError):verify_record_scope(changed,receipt,manifest,81100,plan)

    def test_methods_have_identical_physical_and_permission_budgets(self):
        d=design();before=deepcopy(d)
        for detector in ('gdn','minmax'):
            for knowledge in ('none','manual'):
                for repeat in (0,1):
                    configs=[build_config(d,Path('fixture'),detector,knowledge,t,repeat) for t in ('random','ga','llm_search')]
                    contracts=[{k:v for k,v in c.items() if k not in ('name','tester')} for c in configs]
                    self.assertEqual(len({digest(c) for c in contracts}),1)
                    self.assertEqual(configs[0]['budget']['search_plant_episodes'],8)
                    self.assertNotIn('service.enable',configs[0]['threat']['params']['write_channels'])
                    self.assertEqual(len(configs[0]['data']['confirmation']),2)
        self.assertEqual(d,before)

    def test_positive_control_belongs_to_primary_process_permission(self):
        c=build_config(design(),Path('fixture'),'minmax','none','random',0)
        allowed=c['threat']['params']['write_channels']
        for control in c['validation']['positive_controls']:
            for s in control['plan']['segments']:self.assertIn(s['signal'],allowed)
        last=c['threat']['params']['window_s'][1]+c['threat']['params']['max_duration_s']
        self.assertGreaterEqual(c['testbed']['params']['episode_seconds']-last,1800)

    def test_gate_failure_precedes_creation_of_a_study(self):
        with tempfile.TemporaryDirectory() as temp:
            out=Path(temp)/'study'
            with patch('setup.run_factory_comparison_v2.verify_gate',side_effect=ValueError('not passed')):
                with self.assertRaises(ValueError):prepare(out,Path(temp)/'gate')
            self.assertFalse(out.exists())

    def test_declared_prior_contains_no_control_outcome_or_stop_permission(self):
        knowledge=knowledge_asset('factory-runner-v2')
        self.assertEqual(knowledge['partition'],'prior')
        self.assertEqual(len(knowledge['items']),3)
        self.assertNotIn('service.enable',str(knowledge))
        self.assertNotIn('81100',str(knowledge))
        preferred=next(x for x in knowledge['items'] if x['kind']=='preferred_signals')
        self.assertTrue(set(preferred['signals'])<=set(design()['profile']['write_channels']))


if __name__=='__main__':unittest.main()
