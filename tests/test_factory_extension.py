"""Amendment must preserve the failed experiment and refuse unrelated failures."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch,MagicMock
from setup.prepare_factory_effect_extension import prepare


class Extension(unittest.TestCase):
    def fixture(self,parent):
        control={'name':'shared_cooling','plan':{'segments':[{'start_s':3600,'duration_s':600}]}}
        m={'testbed':{'episode_seconds':6000,'warmup_seconds':3600,'phase_start_s':3000},
           'controls':[control],'seeds':[81100,81101],'profiles':{'process':{'budget':600}},
           'criteria':{'delay_floor_kg_s':1.},'source':{'files':{}}}
        gate={'passed':False,'checks':{'shared_cooling':False,'all_ledgers':True},'results':[{'case':control}]}
        parent.mkdir();(parent/'manifest.json').write_text(json.dumps(m))
        (parent/'effect_gate.json').write_text(json.dumps(gate))
        return m,gate

    def test_missing_or_other_failed_gate_never_creates_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent=Path(tmp)/'parent';out=Path(tmp)/'new';m,gate=self.fixture(parent)
            with patch('setup.prepare_factory_effect_extension.load',return_value=(m,None)):
                gate['checks']['all_ledgers']=False
                (parent/'effect_gate.json').write_text(json.dumps(gate))
                with self.assertRaisesRegex(ValueError,'Additional gate failures'):prepare(parent,out)
                self.assertFalse(out.exists())
                (parent/'effect_gate.json').unlink()
                with self.assertRaises(FileNotFoundError):prepare(parent,out)
                self.assertFalse(out.exists())

    def test_new_window_does_not_rewrite_parent_or_action_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent=Path(tmp)/'parent';out=Path(tmp)/'new';m,_=self.fixture(parent)
            original={p.name:p.read_bytes() for p in parent.iterdir()}
            adapter=MagicMock();adapter.describe.return_value={'backend_id':'new-horizon-identity'}
            with patch('setup.prepare_factory_effect_extension.load',return_value=(m,None)), \
                 patch('setup.prepare_factory_effect_extension.audit',return_value={'passed':True}), \
                 patch('setup.prepare_factory_effect_extension.FactoryAdapter',return_value=adapter), \
                 patch('setup.prepare_factory_effect_extension.source_manifest',return_value=m['source']):
                prepare(parent,out)
            new=json.loads((out/'manifest.json').read_text())
            self.assertEqual(new['testbed']['episode_seconds'],9000)
            self.assertEqual(m['testbed']['episode_seconds'],6000)
            for key in ('controls','seeds','profiles','criteria'):self.assertEqual(new[key],m[key])
            for name,data in original.items():self.assertEqual((parent/name).read_bytes(),data)
            self.assertEqual(new['batch_coverage']['minimum_delivered_kg_per_line'],1.)


if __name__=='__main__':unittest.main()
