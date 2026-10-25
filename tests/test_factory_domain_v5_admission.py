"""V5 admission cannot bypass regression, mutate scope, or leak its adapter."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from setup import run_factory_domain_v5 as v5
from setup import run_factory_storage_v4 as storage
from setup.factory_calibration_policy import CONTRACT
from tests.test_factory_storage_v4 import design

ROOT=Path(__file__).resolve().parents[1]

class DomainStudyAdmission(unittest.TestCase):
    def test_failed_full_regression_blocks_study_creation(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'outputs') as temp:
            gate=Path(temp)/'gate';gate.mkdir()
            (gate/'manifest.json').write_text(json.dumps({'version':5,'domain_repair':{'regression_directory':str(Path(temp)/'regression')}}))
            with patch.object(v5,'audit_regression',return_value={'passed':False}),patch.object(v5.base,'prepare') as launch:
                with self.assertRaises(ValueError):v5.prepare(Path(temp)/'study',gate)
                launch.assert_not_called()
                self.assertFalse((Path(temp)/'study').exists())

    def test_v4_assets_cannot_be_admitted_as_v5(self):
        d=design();d['version']=4
        d['storage_policy']={'id':'trial-domain-backend-v5','calibration':CONTRACT,'training_reuse':False,
            'lock_before_holdout':True,'source_hashes':dict.fromkeys(v5.POLICY_FILES,'fixture')}
        with patch.object(v5.base,'check_design',return_value=d):
            with self.assertRaises(ValueError):v5.check(Path('fixture'))

    def test_v5_does_not_drop_original_failing_calibration_worlds(self):
        d=design();storage.validate_design(d)
        self.assertIn(192015,d['normal']['calibration']);self.assertIn(192017,d['normal']['calibration'])
        for seed in (192015,192017):
            changed=deepcopy(d);changed['normal']['calibration'].remove(seed)
            with self.assertRaises(ValueError):storage.validate_design(changed)

    def test_adapter_is_process_local_and_restored_on_failure(self):
        original=storage.check
        with self.assertRaisesRegex(RuntimeError,'fixture'):
            with v5.admitted_stages():
                self.assertIs(storage.check,v5.check)
                raise RuntimeError('fixture')
        self.assertIs(storage.check,original)

if __name__=='__main__':unittest.main()
