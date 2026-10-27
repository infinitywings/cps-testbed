"""Plot the closed, instrumented diagnostic; no qualification claim."""
import argparse
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def main():
    p = argparse.ArgumentParser()
    p.add_argument("diagnostic", type=Path)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=False)
    if not (a.diagnostic / "external_stop.json").is_file():
        raise ValueError("This plot requires the closed, budget-censored diagnostic")
    rows = [json.loads(s) for s in (a.diagnostic / "callbacks.jsonl").read_text().splitlines()]
    last = rows[-1]
    wall = [r["wall_s"] for r in rows]
    fig, axes = plt.subplots(2, 1, figsize=(10, 6.5), sharex=True, layout="constrained")
    axes[0].plot(wall, [r["last_communication_time"] for r in rows], color="#24618e", label="Completed communication time")
    axes[0].axhline(600, color="#888888", linestyle="--", label="Frozen 600 s target (not reached)")
    axes[0].set_ylabel("Simulation time (s)")
    axes[0].set_ylim(0, 650)
    axes[0].legend(loc="upper left", fontsize=9)
    axes[0].set_title("Finite-feed v3: 300 s diagnostic budget exhausted", loc="left", weight="bold")
    axes[1].plot(wall, [r["rhs"] / 1e6 for r in rows], color="#a74c36", label="RHS evaluations")
    axes[1].plot(wall, [r["roots"] / 1e6 for r in rows], color="#547d58", label="Root-function evaluations")
    axes[1].set_ylabel("Evaluations (millions)")
    axes[1].set_xlabel("Observed wall time (s)")
    axes[1].legend(loc="upper left", fontsize=9)
    axes[1].text(.98, .18, f"Actual input/state/time events: {last['solver_events']}\nEvaluation calls are not event restarts",
                 transform=axes[1].transAxes, ha="right", va="bottom", fontsize=10,
                 bbox={"facecolor": "white", "alpha": .9, "edgecolor": "#cccccc"})
    for ax in axes:
        ax.grid(alpha=.2)
        ax.spines[["top", "right"]].set_visible(False)
    fig.savefig(a.output / "solver_work.png", dpi=160)
    plt.close(fig)
    files = []
    for name in ("callbacks.jsonl", "manifest.json", "external_stop.json", "initial.json", "executed_diagnostic.py"):
        source = a.diagnostic / name
        data = source.read_bytes()
        target_name = "diagnostic_manifest.json" if name == "manifest.json" else name
        (a.output / target_name).write_bytes(data)
        files.append({"file": target_name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})
    data = (a.output / "solver_work.png").read_bytes()
    files.append({"file": "solver_work.png", "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})
    summary = {"scope": "Closed same-physics callback-timing diagnostic; interrupted, not qualified", "whole_testbed_qualified": False,
               "last_observation": last,
               "evaluation_C_call_wall_fraction": (last["rhs_wall_s"] + last["roots_wall_s"]) / last["wall_s"],
               "interpretation": "Few actual events, many derivative/root evaluations. Remaining time includes integrator, Python and logging; not attributed solely to Python.",
               "plot_source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), "files": files}
    (a.output / "manifest.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({"last_observation": last, "output": str(a.output)}, indent=2))


if __name__ == "__main__":
    main()
