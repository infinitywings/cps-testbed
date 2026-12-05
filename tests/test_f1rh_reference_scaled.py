"""F1-RH v2 scaled-reference reader (setup/audit_f1_reference_scaled.py): the declared rule on synthetic data."""
import hashlib
import unittest
from pathlib import Path

from setup import audit_f1_reference_scaled as r

ROOT=Path(__file__).resolve().parents[1]


def frozen(**over):
    base={'reference_maxima':{'mass_kg':8e-6,'tracer_kg':1e-11,'energy_J':5.144,'pressure_Pa':.01,'flow_kg_s':1e-6,'temperature_K':4e-5,'applied_max_abs':0.},
          'transport':{'finite':True,'no_timestamp_relabel':True,'public_native_same_phase':True},
          'complete':True,'receipts_passed':True,'balances_passed':True,'protection_passed':True,'recipe_outcome_passed':True,
          'packages_passed':True,'inputs_unchanged':True,'purges_passed':True,'filling_gate_passed':False,'reference_passed':False}
    base.update(over);return base


class ScaledReference(unittest.TestCase):
    def test_limit_floor_and_scale(self):
        self.assertEqual(r.energy_limit(0.),5.)
        self.assertEqual(r.energy_limit(2.5e6),5.)
        self.assertAlmostEqual(r.energy_limit(1.38e7),13.8)

    def test_judge_energy_per_channel(self):
        ref={t:{'hot.storedEnergy':1.38e7,'line[1].fillA.transferredEnthalpy':2.5e6} for t in range(3)}
        live={t:{'hot.storedEnergy':1.38e7+(5.144 if t==1 else 0.),'line[1].fillA.transferredEnthalpy':2.5e6+(5.5 if t==2 else 0.)} for t in range(3)}
        e=r.judge_energy(live,ref,range(3),['hot.storedEnergy','line[1].fillA.transferredEnthalpy'])
        self.assertTrue(e['hot.storedEnergy']['passed'])                       # 5.144 J <= 13.8 J
        self.assertFalse(e['line[1].fillA.transferredEnthalpy']['passed'])     # 5.5 J > max(5, 2.5 J)

    def test_rejudge_passes_only_when_everything_else_passed(self):
        ok={'x':{'passed':True}}
        self.assertEqual(r.rejudge(frozen(),ok,True),(True,True,True))
        self.assertFalse(r.rejudge(frozen(),ok,False)[2])                                      # row count or hash
        self.assertFalse(r.rejudge(frozen(),{'x':{'passed':False}},True)[2])                   # an energy channel
        self.assertFalse(r.rejudge(frozen(packages_passed=False),ok,True)[2])                  # any frozen verdict
        self.assertFalse(r.rejudge(frozen(purges_passed=False),ok,True)[2])
        self.assertFalse(r.rejudge(frozen(transport={'finite':False}),ok,True)[2])
        m=frozen()['reference_maxima'];self.assertFalse(r.rejudge(frozen(reference_maxima={**m,'mass_kg':2e-5}),ok,True)[2])
        self.assertFalse(r.rejudge(frozen(reference_maxima={**m,'applied_max_abs':1.}),ok,True)[2])

    def test_frozen_limits_match_the_frozen_reader(self):
        src=(ROOT/'setup/audit_native_line_filling.py').read_text()
        self.assertIn("LIMITS={'mass_kg':1e-5,'tracer_kg':1e-10,'energy_J':5,'pressure_Pa':5,'flow_kg_s':1e-4,'temperature_K':.05}",src)
        self.assertIn("[x+'.energy' for x in hw['nodes']]+[f'{c}.{f}' for c in ['hot','cold'] for f in ['storedEnergy','sourceHeat','ambientHeat','pumpWork','mechanicalExchange']]",src)
        self.assertIn("+[h+'.transferredEnthalpy' for h in heads]",src)


if __name__=='__main__':unittest.main()
