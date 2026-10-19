import unittest
import numpy as np
from sim.plantwide.plant import WholePlant
from sim.plantwide.downstream import Downstream
from sim.batchline.physics import R


class CoupledAccountingTests(unittest.TestCase):
    def test_two_receiver_heat_ports_close_exactly(self):
        p = WholePlant()
        for line in p.lines:
            packet = p.packet(20, .3, 30)
            line.inv.x[R] += packet
            p.incoming += packet
        p.heat_requests = [(line, 9000, 0) for line in p.lines]
        before = p.inventory()[2]
        p._utilities()
        net = p.heater_j + p.chiller_electric_j - p.rejected_heat_j + p.utility_ambient_j
        self.assertAlmostEqual(p.inventory()[2] - before, net, places=7)
        np.testing.assert_allclose(p.balance()["residual"], 0, atol=1e-7)
        self.assertEqual(p.branch_powers["A_heat_w"], p.branch_powers["B_heat_w"])

    def test_shared_supply_is_finite_and_not_line_order_favored(self):
        p = WholePlant()
        before = p.water_mass
        p.supply_requests = [(line, 0, 1.0, 0.0, 25) for line in p.lines]
        masses = [line.inv.x[0, 0] for line in p.lines]
        p._supply()
        self.assertAlmostEqual(before - p.water_mass, .06)
        for line, mass in zip(p.lines, masses):
            self.assertAlmostEqual(line.inv.x[0, 0] - mass, .03)
        np.testing.assert_allclose(p.balance()["residual"], 0, atol=1e-7)

    def test_empty_initialization_and_steps_close_global_balance(self):
        p = WholePlant()
        p.run(30)
        np.testing.assert_allclose(p.balance()["residual"], 0, atol=1e-6)
        self.assertTrue(p.downstream.custody_valid())

    def test_default_order_schedule_matches_approved_50_kg_hour_design(self):
        p = WholePlant()
        self.assertAlmostEqual(sum(line.controller.recipes[0]["bottle_kg"] * 3600 / line.options["order_interval_s"] for line in p.lines), 50.0)


class CustodyTests(unittest.TestCase):
    def test_service_cannot_start_before_end_of_arrival_interval(self):
        events=[]
        p = Downstream({"queue_slots": 2, "items_per_job": 2, "carrier_tare_kg": .1, "service_cycle_s": .2}, lambda kind, now, **kw: events.append((kind,now)))
        for _ in range(2): p.accept(np.array([.5,.15,40000,.5]), {"good": True, "line": "A"}, .1)
        p.step_service(0, .1, False)
        self.assertEqual(p.active["started_at"], .1)
        self.assertFalse(p.completed)
        p.step_service(.1, .1, False)
        self.assertFalse(p.completed)
        p.step_service(.2, .1, False)
        self.assertAlmostEqual(p.completed[0]["completed_at"]-p.completed[0]["started_at"], .2)

    def test_overflow_duplicate_and_wrong_backend_are_rejected(self):
        p = Downstream({"queue_slots": 2, "items_per_job": 2, "carrier_tare_kg": .1, "service_cycle_s": 60}, lambda *a, **k: None)
        for i in range(2): p.accept(np.array([.5,.15,40000,.5]), {"good": True, "line": "A"}, 0)
        with self.assertRaises(RuntimeError): p.accept(np.ones(4), {"good": True, "line": "B"}, 0)
        job = p.claim(0, "isaac-ros2")
        self.assertAlmostEqual(job["payload_kg"], 1.1)
        with self.assertRaises(RuntimeError): p.step_service(0, .1, False)
        with self.assertRaises(ValueError): p.complete("wrong", 60, True, {"oracle": True})
        p.complete(job["id"], 60, True, {"oracle": True})
        with self.assertRaises(ValueError): p.complete(job["id"], 61, True, {"oracle": True})
        self.assertTrue(p.custody_valid())
        self.assertEqual(p.shipped[0], 1)


if __name__ == "__main__": unittest.main()
