"""Expose a bounded CVODE work limit without changing equations or accuracy."""
from sim.materialflow.finite_feed import FiniteFeedDosing


def validate_step_budget(value):
    # CVODE treats zero as its default and negative as unlimited. Neither is
    # admissible for a declared, externally bounded benchmark configuration.
    if type(value) is not int or not 10000 <= value <= 1000000:
        raise ValueError("Explicit CVODE work limit between 10000 and 1000000 required")
    return value


class StepBudgetFiniteFeed(FiniteFeedDosing):
    def __init__(self, *args, max_internal_steps, backend="me", **kwargs):
        if backend != "me":
            raise ValueError("This adapter applies only to the existing Model Exchange solver")
        self.requested_step_budget = validate_step_budget(max_internal_steps)
        self.applied_step_budget = None
        self.step_budget_return_code = None
        super().__init__(*args, backend=backend, **kwargs)
        try:
            from fmpy.sundials import CVodeSetMaxNumSteps
            code = CVodeSetMaxNumSteps(self.model.solver.cvode_mem, self.requested_step_budget)
            if code != 0:
                raise RuntimeError(f"CVodeSetMaxNumSteps failed with code {code}")
            self.step_budget_return_code = code
            self.applied_step_budget = self.requested_step_budget
            self.initial = self.read()
        except BaseException:
            self.close()
            raise

    def read(self):
        result = super().read()
        result["cvode_work_budget"] = {
            "requested_max_internal_steps": self.requested_step_budget,
            "applied_max_internal_steps": self.applied_step_budget,
            "setter_return_code": self.step_budget_return_code,
            "confirmation": "CVodeSetMaxNumSteps returned CV_SUCCESS" if self.applied_step_budget is not None else "not yet applied",
            "scope": "Internal work per CVode output request, not step size or accuracy tolerance",
        }
        return result
