import tempfile
import unittest
from pathlib import Path
from sim.processnet.native_io import NativeIORegistry


class InputRegistryTests(unittest.TestCase):
    def registry(self,*,value_causality='input',value_type='Real',value_index='inputIndex="0"',receipt_causality='output',receipt_index='',payload_node='command',bounds=(0.,1.)):
        source=f'''<fmiModelDescription><ModelVariables>
          <ScalarVariable name="command" causality="{value_causality}" {value_index}><{value_type}/></ScalarVariable>
          <ScalarVariable name="epoch" causality="input" inputIndex="1"><Real/></ScalarVariable>
          <ScalarVariable name="commit" causality="input" inputIndex="2"><Boolean/></ScalarVariable>
          <ScalarVariable name="consumed" causality="{receipt_causality}" {receipt_index}><Real/></ScalarVariable>
        </ModelVariables></fmiModelDescription>'''
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'model.xml';path.write_text(source)
            return NativeIORegistry(path,{'pump':{'node':payload_node,'minimum':bounds[0],'maximum':bounds[1]}},'epoch','commit',{'epoch':'consumed'})

    def test_protocol_tags_cannot_alias_actuator_tags(self):
        with self.assertRaisesRegex(ValueError,'distinct'):self.registry(payload_node='epoch')

    def test_invalid_configured_bounds_fail_before_any_write(self):
        for bounds in [(1.,0.),(float('nan'),1.),(0.,float('inf')),(False,1.)]:
            with self.subTest(bounds=bounds),self.assertRaisesRegex(ValueError,'bounds'):self.registry(bounds=bounds)

    def test_state_parameter_wrong_type_or_missing_input_index_is_not_writable(self):
        for arguments in [{'value_causality':'local'},{'value_causality':'parameter'},
                          {'value_type':'Boolean'},{'value_index':''}]:
            with self.subTest(arguments=arguments),self.assertRaises(ValueError):self.registry(**arguments)

    def test_input_echo_cannot_be_a_model_consumption_receipt(self):
        for arguments in [{'receipt_causality':'input'},{'receipt_index':'inputIndex="3"'}]:
            with self.subTest(arguments=arguments),self.assertRaises(ValueError):self.registry(**arguments)

    def test_complete_finite_typed_payload_and_independent_permission(self):
        registry=self.registry()
        self.assertEqual(registry.validate({'pump':.5},{'pump'}),{'pump':.5})
        with self.assertRaises(PermissionError):registry.validate({'pump':.5},set())
        for values in [{},{'pump':.5,'state':1},{'pump':True},{'pump':'0.5'},
                       {'pump':float('nan')},{'pump':float('inf')},{'pump':-.01},{'pump':1.01}]:
            with self.subTest(values=values),self.assertRaises(ValueError):registry.validate(values,{'pump'})


if __name__=='__main__':unittest.main()
