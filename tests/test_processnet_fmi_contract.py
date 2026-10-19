import unittest
from types import SimpleNamespace
from sim.processnet.fmi import CoSimulation


class FMIAdmissionTests(unittest.TestCase):
    def test_invalid_batch_does_not_partially_commit_input_cache(self):
        model=CoSimulation.__new__(CoSimulation)
        model.variables={'valve':SimpleNamespace(causality='input',type='Real',valueReference=1)}
        model.input_values={'valve':0.0};model._initialized=True
        calls=[];model.fmu=SimpleNamespace(setReal=lambda *args:calls.append(args))
        with self.assertRaises(KeyError):model.set({'valve':1.0,'not_a_point':2})
        self.assertEqual(calls,[]);self.assertEqual(model.input_values,{'valve':0.0})
        model.set({'valve':1.0})
        self.assertEqual(len(calls),1);self.assertEqual(model.input_values['valve'],1)


if __name__=='__main__':unittest.main()
