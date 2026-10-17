"""Standalone scientific pilot figure; independent search repeats stay visible."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def plot(directory):
    result = json.loads((directory / "audit.json").read_text())
    if not result["all_planned_outcomes_verified"]:
        raise ValueError("audit every planned outcome, including failures, before plotting")
    methods, conditions = ["random", "ga", "llm"], ["none", "manual"]
    colors = {"random": "#287271", "ga": "#bb6b26", "llm": "#435bb5"}
    fig, axes = plt.subplots(1, 3, figsize=(13.8, 4.4), constrained_layout=True)
    metrics = [("d_pre", "Physical score before alarm", "Provisional weighted score"),
               ("excess_d_total", "Total physical score above paired clean", "Provisional weighted score"),
               ("wall_seconds", "Execution time including setup", "Seconds")]
    labels = []
    for method in methods:
        for condition in conditions:
            n = sum(r["tester"] == method and r["knowledge"] == condition for r in result["runs"])
            labels.append({"random": "Random", "ga": "GA", "llm": "Qwen"}[method] + "\n" + condition + f"\n{n}/3")
    for ax, (metric, title, ylabel) in zip(axes, metrics):
        for m, method in enumerate(methods):
            for k, condition in enumerate(conditions):
                rows = sorted((r for r in result["runs"] if r["tester"] == method and r["knowledge"] == condition), key=lambda r: r["repeat"])
                values = [r[metric] for r in rows]
                x = 2 * m + k
                if not values:
                    ax.text(x, .05, "FAILED", transform=ax.get_xaxis_transform(), ha="center", fontsize=8, color="#ad3636", rotation=90)
                    continue
                ax.scatter(x + np.linspace(-.12, .12, len(values)), values, color=colors[method], s=42, alpha=.85, zorder=3)
                ax.hlines(np.mean(values), x - .23, x + .23, color="#202938", linewidth=2, zorder=4)
        ax.set_title(title, fontsize=11, pad=12)
        ax.set_ylabel(ylabel, fontsize=10)
        ax.set_xticks(range(6), labels, fontsize=8)
        ax.set_xlim(-.5, 5.5)
        ax.grid(axis="y", color="#dce2e8", linewidth=.6)
        ax.set_axisbelow(True)
        ax.spines[["top", "right"]].set_visible(False)
    clean = result["common_protocol"]["clean_evaluation"]
    fig.suptitle(f"GDN pilot v{result.get('version',2)} | dots: completed repeats; lines: conditional means; x labels: completed / planned\n"
                 f"Clean qualification FAIL: {clean['events']}/{clean['hours']:g} h = {clean['events_per_hour']:.3f}/h versus 0.25/h. Descriptive results only.", fontsize=12)
    fig.savefig(directory / "comparison.png", dpi=180)
    fig.savefig(directory / "comparison.pdf")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    plot(parser.parse_args().directory.resolve())
