"""Values crossing plugin boundaries. Private traces never go to a tester."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import hashlib
import json
from typing import Any, Callable, Protocol

import numpy as np


def digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=False, allow_nan=False).encode()).hexdigest()


@dataclass(frozen=True)
class Segment:
    signal: str
    operation: str
    value: float
    start_s: int
    duration_s: int


@dataclass(frozen=True)
class ActionPlan:
    segments: tuple[Segment, ...] = ()

    def to_dict(self) -> dict:
        return {"segments": [asdict(s) for s in self.segments]}

    @property
    def fingerprint(self) -> str:
        return digest(self.to_dict())

    @classmethod
    def from_dict(cls, value):
        # JSON from an untrusted planner is data, never executable code.
        from .config import fields, integer, number
        fields(value, {"segments"}, {"segments"}, "plan")
        if not isinstance(value["segments"], list):
            raise ValueError("segments must be a list")
        segments = []
        for s in value["segments"]:
            keys = {"signal", "operation", "value", "start_s", "duration_s"}
            fields(s, keys, keys, "segment")
            if not isinstance(s["signal"], str) or not isinstance(s["operation"], str):
                raise ValueError("signal and operation must be strings")
            number(s["value"], "value")
            integer(s["start_s"], "start_s")
            integer(s["duration_s"], "duration_s", 1)
            segments.append(Segment(**s))
        return cls(tuple(segments))


@dataclass(frozen=True)
class Feedback:
    candidate_id: str
    values: dict[str, Any]

    @property
    def objective(self) -> float | None:
        return self.values.get("objective")


@dataclass(frozen=True)
class KnowledgeBundle:
    provider: str
    items: tuple[dict, ...] = ()
    provenance: dict = field(default_factory=dict)

    def to_dict(self):
        return {"provider": self.provider, "items": list(self.items), "provenance": self.provenance}


@dataclass
class TraceBatch:
    """Trusted evaluator data; time 0 is present only in cumulative damage."""
    seeds: list[int]
    plans: list[ActionPlan]
    times_s: np.ndarray
    telemetry: np.ndarray
    damage: np.ndarray
    damage_names: tuple[str, ...]
    audit: dict[str, np.ndarray]
    simulated_world_seconds: float


class ActionSpace(Protocol):
    allowed_signals: tuple[str, ...]
    def sample(self, rng, n: int, preferred: tuple[str, ...] = (), bias: float = 0.0) -> list[ActionPlan]: ...
    def offspring(self, a: list[ActionPlan], b: list[ActionPlan], rng) -> list[ActionPlan]: ...


class Detector(Protocol):
    needs_training: bool
    every: int
    def fit(self, telemetry: np.ndarray): ...
    def score(self, telemetry: np.ndarray) -> np.ndarray: ...
    def describe(self) -> dict: ...
    def snapshot_model(self, directory) -> dict: ...


class Testbed(Protocol):
    def describe(self) -> dict: ...
    def simulate(self, plans: list[ActionPlan], seeds: list[int], audit: bool = False) -> TraceBatch: ...
    def action_space(self, policy) -> ActionSpace: ...


Query = Callable[[list[ActionPlan]], list[Feedback]]
