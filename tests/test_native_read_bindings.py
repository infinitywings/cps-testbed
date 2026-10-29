from pathlib import Path
import tempfile
import unittest
from sim.processnet.native_io import NativeIORegistry


class NativeReadBindingTests(unittest.TestCase):
    def registry(self,extra):
        xml='''<fmiModelDescription><ModelVariables>
          <ScalarVariable name="command" causality="input" inputIndex="0"><Real/></ScalarVariable>
          <ScalarVariable name="epoch" causality="input" inputIndex="1"><Real/></ScalarVariable>
          <ScalarVariable name="commit" causality="input" inputIndex="2"><Boolean/></ScalarVariable>
          <ScalarVariable name="consumed" causality="output"><Real/></ScalarVariable>
        '''+extra+'''</ModelVariables></fmiModelDescription>'''
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'model.xml';path.write_text(xml)
            return NativeIORegistry(path,{'pump':{'node':'command','minimum':0.,'maximum':1.}},'epoch','commit',{'epoch':'consumed'})

    def test_missing_server_alias_resolves_by_declared_canonical_name(self):
        registry=self.registry('''<ScalarVariable name="mass" alias="alias" aliasVariable="tank.m"><Real/></ScalarVariable>
          <ScalarVariable name="tank.m" alias="noAlias" variability="continuous"><Real/></ScalarVariable>''')
        self.assertEqual(registry.read_binding('mass'),{'canonical':'tank.m','negated':False,'type':'Real'})
        self.assertEqual(registry.read_binding('time'),{'canonical':'time','negated':False,'type':'Real'})

    def test_chained_negations_preserve_real_and_boolean_semantics(self):
        registry=self.registry('''<ScalarVariable name="minus" alias="negatedAlias" aliasVariable="again"><Real/></ScalarVariable>
          <ScalarVariable name="again" alias="negatedAlias" aliasVariable="consumed"><Real/></ScalarVariable>
          <ScalarVariable name="inverse" alias="negatedAlias" aliasVariable="commit"><Boolean/></ScalarVariable>''')
        self.assertEqual(registry.read_binding('minus'),{'canonical':'consumed','negated':False,'type':'Real'})
        self.assertEqual(registry.read_binding('again'),{'canonical':'consumed','negated':True,'type':'Real'})
        self.assertEqual(registry.read_binding('inverse'),{'canonical':'commit','negated':True,'type':'Boolean'})

    def test_alias_cycles_missing_targets_and_type_changes_fail_closed(self):
        for extra in ['''<ScalarVariable name="x" alias="alias" aliasVariable="x"><Real/></ScalarVariable>''',
          '''<ScalarVariable name="x" alias="alias" aliasVariable="absent"><Real/></ScalarVariable>''',
          '''<ScalarVariable name="x" alias="alias" aliasVariable="commit"><Real/></ScalarVariable>''']:
            with self.subTest(extra=extra),self.assertRaises((ValueError,KeyError)):self.registry(extra).read_binding('x')

    def test_constant_parameters_are_not_fabricated_as_server_observations(self):
        registry=self.registry('''<ScalarVariable name="x" alias="alias" aliasVariable="gain"><Real/></ScalarVariable>
          <ScalarVariable name="gain" variability="parameter"><Real start="1"/></ScalarVariable>''')
        with self.assertRaisesRegex(ValueError,'parameter'):registry.read_binding('x')


if __name__=='__main__':unittest.main()
