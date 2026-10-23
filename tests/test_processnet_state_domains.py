import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from sim.processnet.state_domains import state_domains, evaluation_domains, first_violation


class StateDomainTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)/'fixture.fmu'
        # Continuous-state ordering follows ModelStructure, not variable order.
        xml = '''<fmiModelDescription>
          <TypeDefinitions><SimpleType name="Pressure"><Real min="611.657" max="1e8"/></SimpleType></TypeDefinitions>
          <ModelVariables>
            <ScalarVariable name="p"><Real declaredType="Pressure"/></ScalarVariable>
            <ScalarVariable name="mass"><Real min="0"/></ScalarVariable>
            <ScalarVariable name="der(p)"><Real derivative="1"/></ScalarVariable>
            <ScalarVariable name="der(mass)"><Real derivative="2"/></ScalarVariable>
          </ModelVariables>
          <ModelStructure><Derivatives><Unknown index="4"/><Unknown index="3"/></Derivatives></ModelStructure>
        </fmiModelDescription>'''
        with zipfile.ZipFile(self.path, 'w') as z:
            z.writestr('modelDescription.xml', xml)

    def test_order_and_inherited_domain(self):
        domains = state_domains(self.path)
        self.assertEqual([(d.name, d.index) for d in domains], [('mass', 0), ('p', 1)])
        self.assertEqual(domains[1].minimum, 611.657)

    def test_roundoff_accumulator_does_not_stall_initialization(self):
        domains = evaluation_domains(self.path)
        self.assertIsNone(first_violation(domains, [-1e-20, 7000.]))

    def test_illegal_pressure_is_rejected_without_projection(self):
        values = [0., -238.296]
        before = values.copy()
        rejected = first_violation(evaluation_domains(self.path), values)
        self.assertEqual(rejected['state'], 'p')
        self.assertEqual(values, before)
        self.assertIsNone(first_violation(evaluation_domains(self.path), [0., 7000.]))

    def test_nonfinite_diagnostic_is_serializable(self):
        rejected = first_violation(evaluation_domains(self.path), [0., float('nan')])
        json.dumps(rejected, allow_nan=False)


if __name__ == '__main__':
    unittest.main()
