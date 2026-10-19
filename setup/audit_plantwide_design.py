"""Static design audit only: does not simulate or qualify the coupled plant."""
import argparse
from collections import Counter
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=ROOT / "configs/scenarios/plantwide_ics_v0.json")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    cfg = json.loads(args.config.read_text(encoding="utf-8"))
    nodes = [p["id"] for p in cfg["processes"]]
    assert len(nodes) == len(set(nodes)) == 6
    edges = cfg["edges"]
    assert len({e["id"] for e in edges}) == len(edges)
    adjacency = {n: set() for n in nodes}
    for edge in edges:
        assert edge["from"] in nodes and edge["to"] in nodes
        assert edge["kind"] in {"material", "energy", "items", "control"}
        assert edge["contract"]
        if edge["kind"] != "control":
            assert edge["capacity"] == "finite"
            adjacency[edge["from"]].add(edge["to"])
            adjacency[edge["to"]].add(edge["from"])
        if edge["kind"] == "energy":
            assert edge["product_mass_exchange"] is False
    reached = {nodes[0]}
    while True:
        expanded = reached | set().union(*(adjacency[n] for n in reached))
        if expanded == reached:
            break
        reached = expanded
    assert reached == set(nodes), "Disconnected physical-design component"
    assert {c["id"] for c in cfg["required_couplings"]} == {f"C{i}" for i in range(1, 8)}
    for coupling in cfg["required_couplings"]:
        assert all(n in nodes for n in coupling["path"]) and coupling["test"]
    for boundary in cfg["boundary_ports"]:
        owners = [boundary["node"]] if isinstance(boundary["node"], str) else boundary["node"]
        assert all(n in nodes for n in owners)
    size = cfg["candidate_sizing"]
    demand = size["aggregate_order_kg_h"]
    assert demand == size["production_lines"] * size["order_per_line_kg_h"]
    mass = size["contents_per_container_kg"]
    count = size["containers_per_carrier"]
    payload = mass * count + size["carrier_tare_kg"]
    assert abs(payload - size["required_new_robot_payload_kg"]) < 1e-12
    unit_capacity = 3600 / size["robot_cycle_assumption_s"]
    assert cfg["status"] == "design_only_not_executable_plant"
    assert size["new_payload_qualified"] is False and size["coupled_capacity_qualified"] is False
    assert cfg["security_contract"]["private_ledger_visible_to_attacker_by_default"] is False
    result = {
        "static_checks_passed": True,
        "dynamic_validation_performed": False,
        "process_count": len(nodes),
        "edge_types": dict(Counter(e["kind"] for e in edges)),
        "required_couplings": len(cfg["required_couplings"]),
        "physical_design_connected": True,
        "capacity_arithmetic_only": {
            "required_containers_per_h": demand / mass,
            "one_container_per_cycle_ideal_kg_h": unit_capacity * mass,
            "candidate_carriers_per_h": demand / (mass * count),
            "candidate_robot_ideal_kg_h": unit_capacity * mass * count,
            "candidate_payload_kg": payload,
            "payload_qualified": False
        },
        "not_established": ["plant conservation", "coupled stability", "sustained capacity", "causal propagation", "robot payload/path qualification", "detector or attack difficulty"]
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
