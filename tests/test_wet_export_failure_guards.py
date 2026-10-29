"""A successful export is not a physical run; a failed FMI run has null endpoints."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class WetExportFailureTests(unittest.TestCase):
    def audit(self, mode, passed):
        parent = ROOT/'outputs/test-fixtures'; parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=parent) as directory:
            root = Path(directory); build = root/'case'; build.mkdir()
            source = b'frozen physical equations'
            (build/'source.mo').write_bytes(source)
            (root/'case_bounded_receipt.json').write_text(json.dumps({
                'status':'terminal','source_sha256':{'source.mo':hashlib.sha256(source).hexdigest()}}))
            # Deliberately no CSV: export/failed runs must terminate before reading one.
            (build/'manifest.json').write_text(json.dumps({'passed':passed,
                'model':'CPSWetDiagnostics.SourceWaterBuildingsPTEquilibrated','export_mode':mode}))
            run = subprocess.run([sys.executable,str(ROOT/'setup/audit_wet_startup_cut.py'),str(build),
                '--plan',str(ROOT/'configs/design/wet_startup_cuts_v23.json'),
                '--output',str(root/'audit')],capture_output=True,text=True)
            self.assertEqual(run.returncode, 1, run.stderr)
            result = json.loads((root/'audit/readback.json').read_text())
            self.assertFalse(result['passed']); self.assertFalse(result['whole_testbed_qualified'])
            self.assertIsNone(result['max_residuals_kg_kg_J'])
            self.assertIsNone(result['final_simulation_s'])
            return result

    def test_successful_me_export_cannot_be_a_physical_pass(self):
        self.assertEqual(self.audit('FMI2-me', True)['outcome'],'not_a_physical_run_export_only')

    def test_successful_cs_export_cannot_be_a_physical_pass(self):
        self.assertEqual(self.audit('FMI2-cs', True)['outcome'],'not_a_physical_run_export_only')

    def test_failed_me_execution_preserves_unknown_full_endpoints(self):
        self.assertEqual(self.audit('FMI2-me-CVODE-source-control', False)['outcome'],
                         'inconclusive_incomplete_producer')

    def test_initial_rhs_probe_cannot_qualify_a_trajectory(self):
        self.assertEqual(self.audit('FMI2-me-initial-RHS-diagnostic-only', False)['outcome'],
                         'inconclusive_incomplete_producer')

    def test_completed_short_error_diagnostic_cannot_qualify_source(self):
        self.assertEqual(self.audit('FMI2-me-transient-error-diagnostic-only', False)['outcome'],
                         'inconclusive_incomplete_producer')


if __name__=='__main__': unittest.main()
