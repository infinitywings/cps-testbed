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


if __name__=='__main__':unittest.main()
