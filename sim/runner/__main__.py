"""python -m sim.runner run CONFIG.json --output DIRECTORY [--set key=value]."""
import argparse
import json
import sys
from .config import load_config
from .engine import Experiment


def main():
    parser = argparse.ArgumentParser(description="Unified CPS integration runner")
    parser.add_argument("command", choices=["run", "validate", "llm-probe"])
    parser.add_argument("config")
    parser.add_argument("--output")
    parser.add_argument("--env-file", default=".env.local", help="local credential file for model service; never included in run artifacts")
    parser.add_argument("--set", dest="overrides", action="append", default=[], metavar="KEY=VALUE")
    args = parser.parse_args()
    try:
        if args.command == "llm-probe":
            from .model_service import probe
            print(json.dumps(probe(args.config, args.env_file), ensure_ascii=False, indent=2))
            return 0
        config, base, sources = load_config(args.config, args.overrides)
        if args.command == "run" and not args.output:
            parser.error("run requires --output (a new directory)")
        experiment = Experiment(config, args.output or "unused-validation-output", base=base, config_sources=sources, env_file=args.env_file)
        if args.command == "validate":
            print(json.dumps({"valid": True, "testbed": experiment.description["plugin"],
                              "detector": config["detector"]["plugin"], "tester": config["tester"]["plugin"],
                              "knowledge_items_delivered": len(experiment.knowledge.items),
                              "candidate_budget": experiment.candidate_budget}, indent=2))
        else:
            report = experiment.run()
            print(json.dumps({"status": report["status"], "output": str(experiment.output), "confirmation": report["confirmation"]}, indent=2))
    except (ValueError, RuntimeError, OSError) as exc:
        print(f"runner: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
