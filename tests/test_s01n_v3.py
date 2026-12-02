"""S0-1N v3 revision: rest-off surface decks and the Q502 v9 flagged-lid reader rule."""
import json
from pathlib import Path
import unittest
from setup.audit_robot_cycle import lid_on_body,flagged_loose_lids
from setup.audit_capping import seated
from sim.materialflow.surface_rest import surface_enabled


ROOT=Path(__file__).resolve().parents[1]


class SurfaceRestOff(unittest.TestCase):
    def test_exact_zero_is_off_any_component_is_on(self):
        self.assertFalse(surface_enabled((0.,0.,0.)))
        self.assertFalse(surface_enabled((-0.,0.,0.),(0.,0.,0.)))
        self.assertTrue(surface_enabled((-1e-9,0.,0.)))
        self.assertTrue(surface_enabled((0.,.08,0.)))
        self.assertTrue(surface_enabled((0.,0.,0.),(0.,0.,.1)))

    def test_cycle_wires_the_flag_opt_in(self):
        source=(ROOT/'sim/materialflow/native_robot_cycle.py').read_text(encoding='utf-8')
        self.assertIn("'--surface-rest-off',action='store_true'",source)
        self.assertIn('if rest_surfaces:rest_surfaces.apply()\n            SimulationManager.step()',source)
        self.assertIn("if boundary_sink:write('boundary_removals.json',boundary_removals)",source)


class FlaggedLooseLid(unittest.TestCase):
    def setUp(self):
        self.p=json.loads((ROOT/'configs/design/reference_package_v3.json').read_text())
        self.s=json.loads((ROOT/'configs/design/capping_commissioning_v2.json').read_text())
        self.body={'p':[.65,-.35,.84],'q':[1.,0.,0.,0.]}

    def lid(self,dy,dz=0.,q=(1.,0.,0.,0.)):
        # Seated height: the body's top edge (z = sz/2) sits at the lid underside (lid frame z = lz/2 - membrane),
        # so the lid centre is at sz/2 - (lz/2 - membrane) above the body centre.
        sz=self.p['body_size_m'][2];lz=self.p['lid_size_m'][2];underside=lz/2-self.p['lid_membrane_m']
        return {'p':[.65,-.35+dy,.84+sz/2-underside+dz],'q':list(q)}

    def test_centred_lid_is_seated_and_on_body(self):
        self.assertTrue(seated(self.body,self.lid(0.),self.p,self.s))
        self.assertTrue(lid_on_body(self.body,self.lid(0.),self.p,self.s,.0016))

    def test_A002_offset_is_on_body_but_not_seated(self):
        lid=self.lid(.0015)
        self.assertFalse(seated(self.body,lid,self.p,self.s))
        self.assertTrue(lid_on_body(self.body,lid,self.p,self.s,.0016))

    def test_beyond_recoverable_offset_lifted_or_tilted_lid_fails(self):
        self.assertFalse(lid_on_body(self.body,self.lid(.0017),self.p,self.s,.0016))
        self.assertFalse(lid_on_body(self.body,self.lid(.001,dz=.002),self.p,self.s,.0016))
        self.assertFalse(lid_on_body(self.body,self.lid(.001,q=(.9998,.02,0.,0.)),self.p,self.s,.0016))

    def test_flag_set_needs_the_v9_key_and_the_event(self):
        events={'A002':{'events':[{'event':'lid_outside_seated_domain','offset_y_m':.0015}]},'A000':{'events':[{'event':'clamp'}]}}
        v9={'q502_proof_plan':{'maximum_recoverable_lid_offset_y_m':.0016}}
        self.assertEqual(flagged_loose_lids(v9,{'inspection_history':events}),{'A002'})
        self.assertEqual(flagged_loose_lids({'q502_proof_plan':{}},{'inspection_history':events}),set())
        self.assertEqual(flagged_loose_lids(v9,{}),set())

    def test_reader_key_is_the_key_the_cycle_writes(self):
        # A first draft read 'Q502_proof_plan' and silently flagged nothing; the cycle writes q502_proof_plan.
        source=(ROOT/'sim/materialflow/native_robot_cycle.py').read_text(encoding='utf-8')
        self.assertIn('manifest.update(q502_proof_plan=proof_plan',source)
        v9=json.loads((ROOT/'configs/design/q502_retention_v9.json').read_text())
        self.assertEqual(flagged_loose_lids({'q502_proof_plan':v9},{'inspection_history':{'A002':{'events':[{'event':'lid_outside_seated_domain'}]}}}),{'A002'})


if __name__=='__main__':
    unittest.main()
