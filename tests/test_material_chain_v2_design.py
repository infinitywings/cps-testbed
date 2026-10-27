"""Regress the concrete support, load-path, material and timing design mistakes."""
import copy
import json
from pathlib import Path
import unittest

from setup.check_material_chain_v2 import check


class DesignRegressionTests(unittest.TestCase):
    def setUp(self):
        self.d=json.loads((Path(__file__).resolve().parents[1]/'configs/design/material_chain_v2.json').read_text())

    def test_current_static_declarations_are_consistent_only(self):
        r=check(self.d)
        self.assertAlmostEqual(r['filler_cycle_s'],62.4)
        self.assertIn('no native',r['scope'])

    def test_exit_plane_without_receiving_support_is_not_a_handoff(self):
        self.d['outbound'][0]['external_dock']['out_port'][1]=2.55
        with self.assertRaisesRegex(ValueError,'supported'):check(self.d)

    def test_disconnected_external_inlet_is_rejected(self):
        self.d['outbound'][0]['external_dock']['in_port'][1]+=.01
        with self.assertRaisesRegex(ValueError,'interface'):check(self.d)

    def test_v1_five_second_allowance_cannot_return_as_complete_cycle(self):
        self.d['sizing']['fill_cycle']['expected_cycle_s']=45
        with self.assertRaisesRegex(ValueError,'cycle'):check(self.d)

    def test_phase_product_must_reach_raw_stock_and_both_fillers(self):
        self.d['wet_edges']=[e for e in self.d['wet_edges'] if e['from']!='B302']
        with self.assertRaisesRegex(ValueError,'recovered-stock'):check(self.d)

    def test_origin_label_cannot_be_added_to_chemical_mass_balance(self):
        self.d['material']['species'].append('ingredient_B')
        with self.assertRaisesRegex(ValueError,'double counted'):check(self.d)

    def test_old_robot_rate_is_not_new_tool_capacity(self):
        self.d['sizing']['robot_service_ideal_kg_h']=60
        with self.assertRaisesRegex(ValueError,'legacy robot'):check(self.d)


if __name__=='__main__':unittest.main()
