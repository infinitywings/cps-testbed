"""Scientific failure semantics: censored runs must not become zero-effect passes."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]


class WetFailureAuditTests(unittest.TestCase):
    def audit(self, ownership=None, tamper=False):
        parent=ROOT/'outputs/test-fixtures';parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=parent) as folder:
            root=Path(folder);build=root/'case';build.mkdir()
            plan=root/'plan.json';plan.write_text(json.dumps({'scope':'failure-guard fixture'}))
            if ownership is not None:
                data=b'preserved source';(build/'source.mo').write_bytes(data if not tamper else b'changed')
                ownership['source_sha256']={'source.mo':hashlib.sha256(data).hexdigest()}
                build.with_name('case_bounded_receipt.json').write_text(json.dumps(ownership))
            result=subprocess.run([sys.executable,str(ROOT/'setup/audit_wet_production_cold.py'),str(build),
                '--plan',str(plan),'--output',str(root/'audit')],capture_output=True,text=True)
            self.assertEqual(result.returncode,1,result.stderr)
            return json.loads((root/'audit/readback.json').read_text())

    def test_budget_exhaustion_has_unknown_physical_endpoints(self):
        r=self.audit({'status':'wall_budget_exhausted'})
        self.assertFalse(r['passed']);self.assertFalse(r['whole_testbed_qualified'])
        self.assertTrue(r['checks']['ownership_terminal']);self.assertTrue(r['checks']['frozen_sources_match_receipt'])
        self.assertIsNone(r['receiver_gains']);self.assertIsNone(r['max_residuals_kg_kg_J'])

    def test_unknown_interruption_and_tampered_snapshot_cannot_validate(self):
        unknown=self.audit()
        self.assertFalse(unknown['checks']['ownership_terminal'])
        self.assertFalse(unknown['checks']['frozen_sources_match_receipt'])
        r=self.audit({'status':'terminal'},tamper=True)
        self.assertFalse(r['checks']['frozen_sources_match_receipt']);self.assertIsNone(r['receiver_gains'])

    def test_failed_retained_executable_without_compiler_log_keeps_null_endpoints(self):
        parent=ROOT/'outputs/test-fixtures';parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=parent) as folder:
            root=Path(folder);build=root/'case';build.mkdir();source=b'frozen model'
            (build/'source.mo').write_bytes(source);(build/'CPSProcess.mo').write_bytes(source)
            digest=hashlib.sha256(source).hexdigest()
            (build/'manifest.json').write_text(json.dumps({'passed':False,'model':'Test.Cold',
                'extra_source_sha256':{'source.mo':digest},'source_sha256':digest,
                'export_mode':'retained_exact_executable_solver_control'}))
            (root/'case_bounded_receipt.json').write_text(json.dumps({'status':'wall_budget_exhausted'}))
            (root/'plan.json').write_text(json.dumps({'model':'Test.Cold','scope':'failed retained fixture'}))
            run=subprocess.run([sys.executable,str(ROOT/'setup/audit_wet_production_cold.py'),str(build),
                '--plan',str(root/'plan.json'),'--output',str(root/'audit')],capture_output=True,text=True)
            self.assertEqual(run.returncode,1,run.stderr)
            r=json.loads((root/'audit/readback.json').read_text())
            self.assertFalse(r['passed']);self.assertTrue(r['checks']['frozen_sources'])
            self.assertTrue(r['checks']['ownership_terminal'])
            self.assertEqual(r['outcome'],'inconclusive_incomplete_producer')
            self.assertIsNone(r['receiver_gains']);self.assertIsNone(r['max_residuals_kg_kg_J'])


if __name__=='__main__':unittest.main()
