"""Independent physical identities, boundary protections and closed-loop acceptance."""
import copy
import json
import math
import unittest

import numpy as np

from sim.batchline.physics import A, B, MA, MB, R, BUF, D, U, CAN, Inventory
from sim.batchline.plant import BatchLine
from sim.batchline.spec import load_spec, io_rows, SENSORS, COMMANDS


class AccountingTests(unittest.TestCase):
    def setUp(self):
        _, self.p = load_spec()

    def test_transfers_and_boundary_conservation(self):
        inv = Inventory(self.p)
        random = np.random.default_rng(42)
        for _ in range(500):
            source, target = random.choice([A, B, MA, MB, R, BUF, D], 2, replace=False)
            inv.move(source, target, random.uniform(0, 5))
        inv.move(R, "waste", 100)
        inv.move(MA, "product", 100)
        inv.refill(B, 12, 0.8, 19)
        np.testing.assert_allclose(inv.residual(), 0, atol=1e-7)
        self.assertGreaterEqual(inv.x[:, 0].min(), 0)

    def test_finite_mixing_matches_analytic_decay(self):
        inv = Inventory(self.p)
        inv.x[MA] = inv.packet(10, 0, 20)
        inv.x[MB] = inv.packet(10, 1, 60)
        before = inv.x[[MA, MB]].sum(axis=0)
        inv.mix(0.6, 30)
        self.assertAlmostEqual(inv.fraction(MB) - inv.fraction(MA), math.exp(-3.6), places=12)
        np.testing.assert_allclose(inv.x[[MA, MB]].sum(axis=0), before, atol=1e-9)
        unmixed = Inventory(self.p)
        unmixed.x[MA], unmixed.x[MB] = unmixed.packet(10, 0, 20), unmixed.packet(10, 1, 60)
        unmixed.mix(0, 30)
        self.assertEqual(unmixed.fraction(MB) - unmixed.fraction(MA), 1)

    def test_closed_heating_and_passive_exchange(self):
        p = {**self.p, "ambient_ua": 0.0}
        inv = Inventory(p)
        inv.x[R] = inv.packet(20, 0.3, 25)
        inv.initial = inv.x.sum(axis=0).copy()
        inv.heat(10, 9000, 0, 0, 25)
        self.assertAlmostEqual(inv.temperature(R), 25 + 90000 / (20 * p["cp"]), places=12)
        before = inv.x[[R, U], 2].sum()
        hot, cold = inv.temperature(R), inv.temperature(U)
        inv.heat(100000, 0, 1, 0, 25)
        self.assertAlmostEqual(inv.x[[R, U], 2].sum(), before, places=7)
        self.assertGreaterEqual(inv.temperature(R), cold)
        self.assertLessEqual(inv.temperature(R), hot)
        self.assertAlmostEqual(inv.temperature(R), inv.temperature(U), places=10)
        np.testing.assert_allclose(inv.residual(), 0, atol=1e-7)

    def test_parameter_and_io_contracts(self):
        spec, _ = load_spec()
        for parameter in spec["parameters"].values():
            self.assertEqual(parameter["basis"], "assumed")
            self.assertTrue(parameter["unit"] and parameter["rationale"])
        rows = io_rows()
        self.assertEqual(len(rows), len({r["tag"] for r in rows}))
        self.assertEqual(set(SENSORS) | set(COMMANDS) | {"LSL301", "TSHH301"}, {r["tag"] for r in rows})
        with self.assertRaises(ValueError):
            load_spec(overrides={"plant_dt": 0.13})
        with self.assertRaises(ValueError):
            load_spec(overrides={"unknown": 2})


class ProtectionTests(unittest.TestCase):
    def fixture(self):
        line = BatchLine(options={"noise_scale": 0})
        line.tick = 1  # Next physical substep retains deliberate controller requests.
        return line

    def test_independent_heater_protection_uses_truth(self):
        for mass, temp in ((1, 20), (10, 90)):
            with self.subTest(mass=mass):
                line = self.fixture()
                line.inv.x[R] = line.inv.packet(mass, 0.3, temp)
                line.measured["TIT301"] = 10
                line.measured["LIT301"] = 20
                line.controller.commands["H301"] = 1
                line.step()
                self.assertEqual(line.heater_actual, 0)
                self.assertGreater(line.stats["heater_protection_s"], 0)

    def test_inflow_revokes_old_certificate(self):
        line = self.fixture()
        line.inv.x[R] = line.inv.packet(10, 0.3, 55, qualified=1)
        line.inv.x[MA] = line.inv.packet(5, 0.3, 25)
        line.inv.x[MB] = line.inv.packet(5, 0.3, 25)
        line.true_hold = 200
        line.controller.commands["P201"] = 1
        line.step()
        self.assertGreater(line.inv.x[R, 0], 10)
        self.assertEqual(line.inv.x[R, 3], 0)
        self.assertEqual(line.true_hold, 0)

    def test_empty_source_and_no_container_spillage(self):
        line = self.fixture()
        line.inv.x[D] = line.inv.packet(1, 0.3, 30, qualified=1)
        line.controller.commands["XV402"] = 1
        line.step()
        self.assertGreater(line.inv.outgoing["spill"][0], 0)
        self.assertEqual(line.inv.x[CAN, 0], 0)
        empty = line.inv.move(R, BUF, 100)
        self.assertEqual(empty[0], 0)

    def test_stop_preserves_material_and_cuts_heater(self):
        line = self.fixture()
        line.options["stops"] = [[0, 10]]
        line.inv.x[R] = line.inv.packet(10, 0.3, 50)
        line.heater_actual = 5000
        before = line.inv.x[:, :2].copy()
        line.step()
        self.assertEqual(line.heater_actual, 0)
        np.testing.assert_array_equal(line.inv.x[:, :2], before)


class ClosedLoopTests(unittest.TestCase):
    def test_s1_s2_multi_batch_acceptance(self):
        for stage in ("S1", "S2"):
            with self.subTest(stage=stage):
                line = BatchLine(stage=stage, seed=7101)
                result = line.run(7200)
                line._flush_stream()
                self.assertTrue(all(result["checks"].values()), result)
                self.assertEqual(set(line.completed_recipe_ids), {"R1", "R2"})
                self.assertGreater(line.boundary_events["refill_0"], 0)
                self.assertGreater(line.controller.coverage["changeover_purge"], 0)
                self.assertGreater(result["stats"]["good_kg"], 40)

    def test_snapshot_replay_includes_noise_queue_and_product_history(self):
        line = BatchLine(seed=7102)
        line.run(1400)
        state = line.snapshot()
        line.run(500)
        expected_x = line.inv.x.copy()
        expected = json.dumps([line.summary(), line.trace[-100:], line.products], sort_keys=True)
        line.restore(state)
        line.run(500)
        np.testing.assert_array_equal(line.inv.x, expected_x)
        self.assertEqual(json.dumps([line.summary(), line.trace[-100:], line.products], sort_keys=True), expected)


if __name__ == "__main__":
    unittest.main()
