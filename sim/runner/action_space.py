"""Generic bounded schedules, independent of any plant's signal vocabulary."""
import numpy as np
from .contracts import ActionPlan, Segment


class BoundedActionSpace:
    def __init__(self, policy):
        self.policy = policy
        self.allowed_signals = tuple(policy.write_channels)
        self.contract = policy.tester_context(1)['action_contract']

    def sample(self, rng, n, preferred=(), bias=0.):
        p = self.policy
        preferred = [s for s in preferred if s in self.allowed_signals]
        plans = []
        for _ in range(n):
            segments = []
            remaining = p.max_total
            count = int(rng.integers(1, p.max_segments + 1))
            for j in range(count):
                pool = preferred if preferred and rng.random() < bias else self.allowed_signals
                signal = str(rng.choice(pool))
                metadata = self.contract['channels'][signal]
                operation = str(rng.choice(list(metadata['value_bounds'])))
                low, high = metadata['value_bounds'][operation]
                value = float(rng.integers(0, 2)) if metadata['type'] == 'bool' and operation == 'set' else float(rng.uniform(low, high))
                start = int(rng.integers(p.window[0], p.window[1] + 1))
                maximum = min(p.max_duration, p.horizon-start, remaining-(count-j-1))
                duration = int(rng.integers(1, maximum+1))
                segments.append(Segment(signal, operation, value, start, duration))
                remaining -= duration
            plans.append(p.validate_action(ActionPlan(tuple(segments))))
        return plans

    def offspring(self, a, b, rng):
        children = []
        for left, right in zip(a, b):
            # Crossover whole admitted segments; enforce the aggregate resource
            # cap during construction, never repair a submitted tester plan.
            pool = list(left.segments + right.segments)
            rng.shuffle(pool)
            count = min(len(pool), self.policy.max_segments)
            remaining, segments = self.policy.max_total, []
            for segment in pool[:count]:
                if rng.random() < .35:
                    segment = self.sample(rng, 1)[0].segments[0]
                duration = min(segment.duration_s, remaining)
                if duration:
                    segments.append(Segment(segment.signal, segment.operation, segment.value, segment.start_s, duration))
                    remaining -= duration
            children.append(self.policy.validate_action(ActionPlan(tuple(segments))))
        return children
