"""A comparable trajectory cannot pass with missing clocks or a nonfinite pressure."""
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]


class SourceReferenceGuardTests(unittest.TestCase):
    def compare(self,corruption=None):
        parent=ROOT/'outputs/test-fixtures';parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=parent) as directory:
            root=Path(directory);nodes=['source.'+n for n in ['raw','pump','header','bypass','suction']]+[
                'feed[1]','feed[2]','receiver[1]','receiver[2]']
            fields=['time']+[n+'.'+f for n in nodes for f in ['mass','tracerMass','energy']]
            fields+=[n+'.mechanicalExchange' for n in nodes if n!='source.pump']+['source.pump.work']
            fields += [f'feed[{i}].{f}' for i in [1,2] for f in ['transferredMass','transferredTracer','transferredEnthalpy','massFlow','command']]
            fields += ['source.pressure','source.pump.pressure','source.bypass.massFlow','source.pumpCommand']
            for role in ['reference','candidate']:
                folder=root/role;folder.mkdir();path=folder/'trace.csv'
                with path.open('w',newline='') as stream:
                    writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader()
                    for i in range(201):
                        if role=='candidate' and corruption=='clock' and i==75:continue
                        row=dict.fromkeys(fields,0);row['time']=i/10
                        row['source.pressure']=row['source.pump.pressure']=100000
                        if role=='candidate' and corruption=='nan' and i==75:row['source.pressure']='NaN'
                        writer.writerow(row)
                (folder/'manifest.json').write_text(json.dumps({'passed':True,
                    'model':'CPSWetDiagnostics.SourceWaterBuildings'+('PT' if role=='candidate' else '')+'Equilibrated',
                    'artifact':'trace.csv','artifact_sha256':hashlib.sha256(path.read_bytes()).hexdigest()}))
            run=subprocess.run([sys.executable,str(ROOT/'setup/compare_wet_source_coordinates.py'),
                '--reference',str(root/'reference'),'--candidate',str(root/'candidate'),'--output',str(root/'audit'),
                '--plan',str(ROOT/'configs/design/wet_startup_cuts_v18.json')],capture_output=True,text=True)
            self.assertEqual(run.returncode,0 if corruption is None else 1,run.stderr)
            return json.loads((root/'audit/readback.json').read_text())

    def test_complete_matching_contract_passes_comparison_only(self):
        r=self.compare();self.assertTrue(r['passed']);self.assertFalse(r['whole_testbed_qualified'])

    def test_nonfinite_pressure_cannot_hide_behind_other_finite_maxima(self):
        r=self.compare('nan');self.assertFalse(r['passed'])
        self.assertFalse(r['checks']['pressure_Pa_finite_values']);self.assertIsNone(r['maximum_absolute_differences']['pressure_Pa'])

    def test_missing_clock_cannot_pass_on_intersection(self):
        r=self.compare('clock');self.assertFalse(r['passed'])
        self.assertFalse(r['checks']['full_frozen_observation_grid']);self.assertEqual(r['common_times'],200)


if __name__=='__main__':unittest.main()
