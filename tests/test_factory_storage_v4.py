"""Guard scope, budget and stage order without launching a physical/model job."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from setup.run_factory_storage_v4 import partitions,validate_design,execute,verify_qualification
from setup.audit_factory_pump_regression import execution_driver
from setup.factory_curve_binding import verify_curve_binding


def design():
    return {**partitions(),'development_seeds':[181100,181101],
            'testbed':{'episode_seconds':9000,'warmup_seconds':3600,'phase_start_s':3000.,'dt':.1,'noise_scale':.25},
            'search':{'candidates':8,'restarts':1,'qwen_calls':24,'attempts_per_candidate':3,'max_tokens':1024,'prompt_bytes':24000},
            'matrix':{'detectors':['minmax','gdn'],'testers':['random','ga','llm_search'],'knowledge':['none','manual'],'repeats':[0,1]},
            'calibration':{'alarm_runs_per_hour':.25,'max_alarm_fraction':.05},
            'gdn':{'fit_episodes':4,'model_validation_episodes':2,'epochs':30,'seed':17,'sample_seconds':10},
            'model_service':{'base_url':'http://192.168.86.250:8000/v1','model':'Qwen3.8-Flash-Next-oQ4e-mtp',
                             'max_tokens':1024,'enable_thinking':False,'concurrency':1}}


class StorageStudyAdmission(unittest.TestCase):
    def test_scalar_curve_reference_cannot_omit_representation_proof(self):
        sources={n:n+'-hash' for n in ('CPSFactorySupplyStorage.mo','CPSFactoryCurveCache.mo','CPSFactoryAllCurveCache.mo','CPSFactoryScalarCurveCache.mo')}
        build={'model':'CPSFactoryScalarCurveCache.Factory','source_sha256':'base','extra_source_sha256':sources,'compiler_options':''}
        reference={**build,'model':'CPSFactoryScalarCurveCache.CurveEquivalence'}
        checked={'curves':{'utility':{},'product':{}},'representation_checks':{'utility_scalar_vector_exact':True,'product_scalar_vector_exact':True}}
        self.assertEqual(verify_curve_binding(build,reference,checked),'scalar-curves-v1')
        for mutation in ('missing_proof','inexact_product','missing_scalar_source'):
            b,r,c=deepcopy(build),deepcopy(reference),deepcopy(checked)
            if mutation=='missing_proof':del c['representation_checks']
            elif mutation=='inexact_product':c['representation_checks']['product_scalar_vector_exact']=False
            else:
                del b['extra_source_sha256']['CPSFactoryScalarCurveCache.mo']
                del r['extra_source_sha256']['CPSFactoryScalarCurveCache.mo']
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):verify_curve_binding(b,r,c)

    def test_all_curve_reference_requires_both_families_and_complete_sources(self):
        sources={n:n+'-hash' for n in ('CPSFactorySupplyStorage.mo','CPSFactoryCurveCache.mo','CPSFactoryAllCurveCache.mo')}
        build={'model':'CPSFactoryAllCurveCache.Factory','source_sha256':'base','extra_source_sha256':sources,'compiler_options':''}
        reference={**build,'model':'CPSFactoryAllCurveCache.CurveEquivalence'}
        checked={'curves':{'utility':{},'product':{}}}
        self.assertEqual(verify_curve_binding(build,reference,checked),'all-curves-v1')
        for mutation in ('missing_product','changed_source','changed_base','analytic_override'):
            b,r,c=deepcopy(build),deepcopy(reference),deepcopy(checked)
            if mutation=='missing_product':del c['curves']['product']
            elif mutation=='changed_source':r['extra_source_sha256']['CPSFactoryAllCurveCache.mo']='different'
            elif mutation=='changed_base':r['source_sha256']='different'
            else:b['compiler_options']='-d=forceNLSanalyticJacobian'
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):verify_curve_binding(b,r,c)

    def test_observed_driver_and_deadline_contract_are_explicit(self):
        self.assertEqual(execution_driver({}),'setup/replay_factory_pump_failure.py')
        m={'execution_driver':'setup/replay_factory_pump_observed.py','execution_mode':'observed_fresh_linux',
           'execution_contract':'observed-fresh-deadline-v1','episode_wall_limit_s':3600}
        self.assertEqual(execution_driver(m),m['execution_driver'])
        for key,value in [('execution_driver','unknown.py'),('execution_mode','rpc'),('execution_contract','unchecked'),('episode_wall_limit_s',7200)]:
            with self.subTest(key=key),self.assertRaises(ValueError):execution_driver({**m,key:value})

    def test_scope_mutations_are_rejected(self):
        baseline=design();validate_design(baseline)
        changes=[('search','candidates',7),('search','qwen_calls',25),
                 ('matrix','testers',['random','ga']),('matrix','knowledge',['none']),
                 ('testbed','episode_seconds',6000),('calibration','alarm_runs_per_hour',.8),
                 ('gdn','epochs',1),('model_service','model','qwen3.8-flash-next')]
        for section,key,value in changes:
            mutated=deepcopy(baseline);mutated[section][key]=value
            with self.subTest(section=section,key=key),self.assertRaises(ValueError):validate_design(mutated)

    def test_old_exposed_and_cross_partition_worlds_rejected(self):
        for key,value in [('search_by_repeat',[[94000],[94001]]),('confirmation',[194000,195001])]:
            d=design();d[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):validate_design(d)
        d=design();d['normal']['clean_evaluation'][0]=192000
        with self.assertRaises(ValueError):validate_design(d)

    def test_holdout_cannot_start_without_completed_lock_stage(self):
        with tempfile.TemporaryDirectory() as temp:
            out=Path(temp)
            with patch('setup.run_factory_storage_v4.check',return_value=design()),patch('setup.run_factory_storage_v4.holdout') as launch:
                with self.assertRaises(FileNotFoundError):execute('holdout',out)
                launch.assert_not_called()
                self.assertFalse((out/'holdout_started.json').exists())

    def test_started_attempt_is_not_retried(self):
        with tempfile.TemporaryDirectory() as temp:
            out=Path(temp);(out/'normal_started.json').write_text('{"retained":"interrupted"}')
            with patch('setup.run_factory_storage_v4.check',return_value=design()),patch('setup.run_factory_storage_v4.normal') as launch:
                with self.assertRaises(FileExistsError):execute('normal',out)
                launch.assert_not_called()
                self.assertEqual((out/'normal_started.json').read_text(),'{"retained":"interrupted"}')

    def test_qualification_cannot_change_threshold_or_model_after_lock(self):
        lock={'detectors':{'minmax':{'threshold':1.}},'model_hashes':{'minmax':'bound-model'}}
        good={'passed':True,'detectors':{'minmax':{'calibration':{'threshold':1.},'model_digest':'bound-model'}}}
        d={'matrix':{'detectors':['minmax']}}
        with patch('setup.run_factory_storage_v4.verify_holdout',return_value=lock):
            with patch('setup.run_factory_storage_v4.read_json',return_value=good):verify_qualification(Path('fixture'),d)
            for mutation in ('threshold','model','failed_gate','missing_detector'):
                bad=deepcopy(good)
                if mutation=='threshold':bad['detectors']['minmax']['calibration']['threshold']=2.
                elif mutation=='model':bad['detectors']['minmax']['model_digest']='different-model'
                elif mutation=='failed_gate':bad['passed']=False
                else:bad['detectors']={}
                with self.subTest(mutation=mutation),patch('setup.run_factory_storage_v4.read_json',return_value=bad),self.assertRaises(ValueError):
                    verify_qualification(Path('fixture'),d)


if __name__=='__main__':unittest.main()
