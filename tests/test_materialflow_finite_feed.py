"""Counterexamples to physical transfer and control-admission claims."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from sim.materialflow.finite_feed import commands
from setup.audit_finite_feed import audit_run, residuals


class FiniteFeedTests(unittest.TestCase):
    def test_command_rejects_nonphysical_values(self):
        for bad in (True, float("nan"), float("inf"), -.01, 1.01, "1"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                commands({"A": bad, "B": 0.}, {"A": 0., "B": 0.})

    def test_both_independent_command_sets_are_required(self):
        for source, dosing in (({}, {"A": 0., "B": 0.}), ({"A": 0., "B": 0.}, {}), (None, None)):
            with self.assertRaises(ValueError):
                commands(source, dosing)

    @staticmethod
    def states():
        def stock(mass, energy):
            return {"storedMass": mass, "storedTracer": mass * 1e-6, "storedEnergy": energy,
                    "outletMass": 0., "outletTracer": 0., "outletEnergy": 0., "mechanicalExchange": 0.}
        initial = {"A": {"source": stock(20., 2e6), "dosing": stock(10., 1e6)}}
        initial["A"]["dosing"].update(inletMass=0., inletTracer=0., inletEnergy=0.)
        final = copy.deepcopy(initial)
        final["A"]["source"].update(storedMass=19., storedTracer=19e-6, storedEnergy=1.9e6,
                                      outletMass=1., outletTracer=1e-6, outletEnergy=1e5)
        final["A"]["dosing"].update(storedMass=11., storedTracer=11e-6, storedEnergy=1.1e6,
                                      inletMass=1., inletTracer=1e-6, inletEnergy=1e5)
        return initial, final

    def test_transfer_requires_actual_source_debit(self):
        initial, final = self.states()
        final["A"]["source"]["storedMass"] = 20.
        source, interface, combined = residuals(initial, final, "A")
        self.assertAlmostEqual(source[0], 1.)
        self.assertAlmostEqual(interface[0], 0.)
        self.assertAlmostEqual(combined[0], 1.)

    def test_temperature_only_credit_cannot_hide_energy_discrepancy(self):
        initial, final = self.states()
        final["A"]["dosing"]["inletEnergy"] += 250.
        final["A"]["dosing"]["storedEnergy"] += 250.
        source, interface, combined = residuals(initial, final, "A")
        self.assertAlmostEqual(source[2], 0.)
        self.assertAlmostEqual(interface[2], -250.)
        self.assertAlmostEqual(combined[2], 250.)

    def test_tracer_species_credit_must_match_source(self):
        initial, final = self.states()
        final["A"]["dosing"]["inletTracer"] = .3
        self.assertGreater(abs(residuals(initial, final, "A")[1][1]), .29)

    def test_initialization_failure_is_explicitly_unqualified(self):
        root = Path(__file__).resolve().parents[1] / "outputs" / "test-fixtures"
        root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=root) as path:
            base = Path(path)
            (base / "failed").mkdir()
            (base / "failed/result.json").write_text(json.dumps({"completed": False, "error": "initialization failure"}))
            report = audit_run(base, {"directory": "failed", "case": "normal", "dt": .1}, {})
            self.assertFalse(report["passed"])
            self.assertIsNone(report["source_delivered_kg"]["A"])

    def test_requested_tolerance_does_not_override_observed_cs_setting(self):
        root = Path(__file__).resolve().parents[1] / "outputs" / "test-fixtures"
        root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=root) as path:
            base = Path(path)
            (base / "failed").mkdir()
            (base / "failed/result.json").write_text(json.dumps({"completed": False, "error": "integration failed"}))
            (base / "failed/native.log").write_text("CVODE Using relative error tolerance 1.000000e-09\n")
            report = audit_run(base, {"directory": "failed", "case": "normal", "dt": .1}, {"fmi_backend": "cs", "solver_tolerance": 1e-10})
            self.assertFalse(report["checks"]["observed_solver_tolerance_matches_plan"])
            self.assertEqual(report["observed_native_solver_tolerances"], [1e-9])

    def test_missing_cs_tolerance_observation_is_not_assumed_correct(self):
        root = Path(__file__).resolve().parents[1] / "outputs" / "test-fixtures"
        root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=root) as path:
            base = Path(path)
            (base / "failed").mkdir()
            (base / "failed/result.json").write_text(json.dumps({"completed": False}))
            report = audit_run(base, {"directory": "failed", "case": "normal", "dt": .1}, {"fmi_backend": "cs", "solver_tolerance": 1e-10})
            self.assertFalse(report["checks"]["observed_solver_tolerance_matches_plan"])


if __name__ == "__main__":
    unittest.main()
