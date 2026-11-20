"""Explicit factories; externally registered plugins are trusted Python code."""
from __future__ import annotations
import importlib


class Registry:
    def __init__(self):
        self.factories = {}

    def register(self, category: str, name: str, factory):
        key = (category, name)
        if key in self.factories:
            raise ValueError(f"duplicate plugin: {category}/{name}")
        self.factories[key] = factory

    def create(self, category: str, spec: dict, **context):
        key = (category, spec["plugin"])
        if key not in self.factories:
            raise ValueError(f"unsupported {category} plugin {spec['plugin']!r}")
        return self.factories[key](spec["params"], **context)


def default_registry(extra_modules=()):
    from .policy import SignalPolicy
    from .knowledge import EmptyKnowledge, JsonKnowledge
    from .testers import RandomTester, GeneticTester
    from .llm_tester import LLMTester
    from .llm_search import SearchLLMTester
    from .adapters.twotank import TwoTankAdapter
    from .adapters.factory import FactoryAdapter
    from .adapters.plant_native import PlantNativeAdapter
    from .adapters.plant_fault import PlantFaultAdapter
    from .adapters.detectors import MinMaxDetector, GDNDetector, NullDetector
    registry = Registry()
    for category, name, factory in [
        ("testbed", "twotank_numpy", TwoTankAdapter), ("detector", "minmax", MinMaxDetector),
        ("testbed", "factory_fmu", FactoryAdapter), ("testbed", "plant_native_plc", PlantNativeAdapter), ("testbed", "plant_fault_plc", PlantFaultAdapter),
        ("detector", "gdn", GDNDetector), ("detector", "none", NullDetector), ("threat", "bounded_signals", SignalPolicy),
        ("knowledge", "none", EmptyKnowledge), ("knowledge", "json", JsonKnowledge),
        ("tester", "random", RandomTester), ("tester", "ga", GeneticTester),
        ("tester", "llm", LLMTester),
        ("tester", "llm_search", SearchLLMTester),
    ]:
        registry.register(category, name, factory)
    for module in extra_modules:
        importlib.import_module(module).register(registry)
    return registry
