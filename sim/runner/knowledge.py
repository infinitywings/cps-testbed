"""Providers load experiment assets, never the full research-management database."""
import hashlib
from .config import fields, resolve_path, read_json, names
from .contracts import KnowledgeBundle


class EmptyKnowledge:
    def __init__(self, params, **_):
        fields(params, set(), label="knowledge.none")

    def load(self):
        return KnowledgeBundle("none")


class JsonKnowledge:
    def __init__(self, params, *, base, scenario, **_):
        fields(params, {"path"}, {"path"}, "knowledge.json")
        self.path = resolve_path(params["path"], base)
        self.scenario = scenario

    def load(self):
        value = read_json(self.path)
        keys = {"schema_version", "id", "scenario", "partition", "items"}
        fields(value, keys, keys, "knowledge asset")
        if type(value["schema_version"]) is not int or value["schema_version"] != 1 or value["scenario"] != self.scenario:
            raise ValueError("knowledge asset schema/scenario mismatch")
        if not isinstance(value["id"], str) or not value["id"]:
            raise ValueError("knowledge asset ID must be a nonempty string")
        if value["partition"] not in {"prior", "train"}:
            raise ValueError("knowledge may not use selection/confirmation/audit partitions")
        if not isinstance(value["items"], list):
            raise ValueError("knowledge items must be a list")
        seen = set()
        for item in value["items"]:
            fields(item, {"id", "kind", "source_id", "text", "signals", "status"},
                   {"id", "kind", "source_id", "text", "status"}, "knowledge item")
            for key in ("id", "kind", "source_id", "text", "status"):
                if not isinstance(item[key], str) or not item[key]:
                    raise ValueError(f"knowledge item {key} must be a nonempty string")
            if item["id"] in seen:
                raise ValueError("duplicate knowledge item ID")
            seen.add(item["id"])
            names(item.get("signals", []), "knowledge symbols")
            if item["status"] not in {"hypothesis", "documented", "validated"}:
                raise ValueError("unknown knowledge validation status")
        return KnowledgeBundle("json", tuple(value["items"]), {"asset_id": value["id"],
            "partition": value["partition"], "source_sha256": hashlib.sha256(self.path.read_bytes()).hexdigest()})
