"""Reject semantic unit substitutions before they reach a physical inlet."""
import unittest
from sim.materialflow.enthalpy_ports import LiquidInlet


class PhysicalPortUnitTests(unittest.TestCase):
    def test_physical_two_ppm_stock_is_admitted(self):
        inlet=LiquidInlet(.02,104650.,2e-6);self.assertEqual(inlet.passive_fraction,2e-6)

    def test_recipe_feed_share_cannot_replace_physical_species(self):
        with self.assertRaises(ValueError):LiquidInlet(.02,104650.,.3)

    def test_temperature_cannot_replace_J_per_kg(self):
        with self.assertRaises(ValueError):LiquidInlet(.02,298.15,2e-6)

    def test_nonfinite_rate_is_not_a_zero_flow_command(self):
        with self.assertRaises(ValueError):LiquidInlet(float('nan'),104650.,2e-6)


if __name__=='__main__':unittest.main()
