"""Recover exact state order, inherited scales and reject inadmissible XML scales."""
from pathlib import Path
import tempfile
import unittest
import zipfile

from sim.processnet.state_nominals import declared_state_nominals


class StateNominalTests(unittest.TestCase):
    def parse(self,nominal='100000',indices='4 3'):
        parent=Path(__file__).resolve().parents[1]/'outputs/test-fixtures'
        parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=parent) as folder:
            path=Path(folder)/'model.fmu'
            xml=f'''<fmiModelDescription><TypeDefinitions><SimpleType name="Pressure"><Real nominal="{nominal}" unit="Pa"/></SimpleType></TypeDefinitions>
            <ModelVariables><ScalarVariable name="p"><Real declaredType="Pressure"/></ScalarVariable>
            <ScalarVariable name="work"><Real/></ScalarVariable><ScalarVariable name="der_work"><Real derivative="2"/></ScalarVariable>
            <ScalarVariable name="der_p"><Real derivative="1"/></ScalarVariable></ModelVariables>
            <ModelStructure><Derivatives>{''.join('<Unknown index="'+i+'"/>' for i in indices.split())}</Derivatives></ModelStructure></fmiModelDescription>'''
            with zipfile.ZipFile(path,'w') as archive:archive.writestr('modelDescription.xml',xml)
            return declared_state_nominals(path)

    def test_nonvariable_order_inherited_scale_and_default(self):
        values=self.parse();self.assertEqual([v['name'] for v in values],['p','work'])
        self.assertEqual([v['nominal'] for v in values],[100000.,1.]);self.assertEqual(values[0]['unit'],'Pa')

    def test_zero_negative_and_nonfinite_nominals_rejected(self):
        for value in ['0','-1','NaN','inf']:
            with self.assertRaises(ValueError):self.parse(value)

    def test_duplicate_state_mapping_rejected(self):
        with self.assertRaises(ValueError):self.parse(indices='4 4')


if __name__=='__main__':unittest.main()
