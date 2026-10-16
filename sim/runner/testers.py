"""Generic search orchestration over an action-space plugin and filtered feedback."""
import numpy as np
from .config import fields, integer, number


class RandomTester:
    name = "random"
    requires_objective = False

    def __init__(self, params, **_):
        allowed = {"seed", "restarts", "batch_size", "knowledge_bias"}
        if self.name == "ga":
            allowed |= {"population", "elite"}
        fields(params, allowed, {"seed", "restarts", "batch_size"}, "tester.params")
        self.seed = integer(params["seed"], "tester seed")
        self.restarts = integer(params["restarts"], "restarts", 1)
        self.batch_size = integer(params["batch_size"], "batch_size", 1)
        self.bias = number(params.get("knowledge_bias", 0), "knowledge_bias", 0, 1)
        self.params = dict(params)
        self.consumed = []

    def _preferences(self, knowledge, space):
        allowed = set(space.allowed_signals)
        items = [x for x in knowledge.items if x["kind"] == "preferred_signals" and allowed.intersection(x.get("signals", []))]
        self.consumed = [x["id"] for x in items] if self.bias else []
        return tuple(dict.fromkeys(s for x in items for s in x["signals"] if s in allowed)) if self.bias else ()

    def run(self, query, action_space, knowledge, candidate_budget, context=None):
        self.public_context = context or {}
        if candidate_budget < self.restarts:
            raise ValueError("candidate budget cannot supply at least one candidate per restart")
        preferred = self._preferences(knowledge, action_space)
        results, history = [], []
        for restart, seed in enumerate(np.random.SeedSequence(self.seed).spawn(self.restarts)):
            allocation = candidate_budget // self.restarts + (restart < candidate_budget % self.restarts)
            rng = np.random.default_rng(seed)
            local = self._search(query, action_space, rng, allocation, preferred, restart, history)
            results.extend(local)
        # No feedback means first submitted candidate, never private oracle ranking.
        with_objective = [i for i, (_, f) in enumerate(results) if f.objective is not None]
        selected = max(with_objective, key=lambda i: results[i][1].objective) if with_objective else 0
        plan, feedback = results[selected]
        return {"plan": plan, "feedback": feedback, "selected_index": selected,
            "selection_rule": "maximum_authorized_objective_first_tie" if with_objective else "first_candidate_no_objective_feedback",
            "history": history, "consumed_knowledge_items": self.consumed,
            "candidates": len(results), "restart_candidate_budgets": [candidate_budget // self.restarts + (i < candidate_budget % self.restarts) for i in range(self.restarts)]}

    def _query(self, query, plans):
        feedback = query(plans)
        if len(feedback) != len(plans):
            raise ValueError("feedback does not match candidate count")
        for f in feedback:
            if f.objective is not None and not np.isfinite(f.objective):
                raise ValueError("nonfinite objective feedback")
        return list(zip(plans, feedback))

    def _search(self, query, space, rng, budget, preferred, restart, history):
        records = []
        while len(records) < budget:
            batch = space.sample(rng, min(self.batch_size, budget - len(records)), preferred, self.bias)
            records.extend(self._query(query, batch))
            finite = [f.objective for _, f in records if f.objective is not None]
            history.append({"restart": restart, "candidates": len(records), "best_authorized_objective": max(finite) if finite else None})
        return records


class GeneticTester(RandomTester):
    name = "ga"
    requires_objective = True

    def __init__(self, params, **context):
        super().__init__(params, **context)
        self.population = integer(params.get("population", 4), "population", 2)
        self.elite = integer(params.get("elite", 1), "elite", 0)
        if self.elite >= self.population:
            raise ValueError("elite must be smaller than population")

    def _search(self, query, space, rng, budget, preferred, restart, history):
        def evaluate_in_batches(plans):
            result = []
            for start in range(0, len(plans), self.batch_size):
                result.extend(self._query(query, plans[start:start + self.batch_size]))
            if any(f.objective is None for _, f in result):
                raise ValueError("GA requires authorized objective feedback")
            return result
        population = evaluate_in_batches(space.sample(rng, min(self.population, budget), preferred, self.bias))
        records = list(population)
        generation = 0
        while True:
            history.append({"restart": restart, "generation": generation, "candidates": len(records),
                            "best_authorized_objective": max(f.objective for _, f in records)})
            remaining = budget - len(records)
            if not remaining:
                break
            keep = sorted(population, key=lambda x: x[1].objective, reverse=True)[:self.elite]
            size = min(self.population - len(keep), remaining)
            def parents():
                selected = []
                for _ in range(size):
                    a, b = rng.integers(len(population), size=2)
                    selected.append(max((population[a], population[b]), key=lambda x: x[1].objective)[0])
                return selected
            children = evaluate_in_batches(space.offspring(parents(), parents(), rng))
            records.extend(children); population = keep + children; generation += 1
        return records
