"""Source-backed scientific plots for the audited nominal process study."""
import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def main(directory):
    audit = json.loads((directory / "audit.json").read_text())
    if audit["failures"]:
        raise ValueError("Resolve artifact audit errors before plotting")
    with (directory / "runs/S2_nominal_8100/telemetry.csv").open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    def col(name):
        return np.array([float(r[name]) for r in rows])
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    fig, axes = plt.subplots(3, 1, figsize=(10, 8), sharex=True, constrained_layout=True)
    t = col("time_s") / 3600
    axes[0].plot(t, col("true_r_temperature"), label="Treatment liquid", lw=1.3, color="#c75b39")
    axes[0].plot(t, col("true_u_temperature"), label="Cooling utility", lw=1.2, color="#247d91")
    sp = np.array([55 if r["recipe_b"] == "R1" else 60 if r["recipe_b"] == "R2" else np.nan for r in rows])
    axes[0].plot(t, sp, label="Recipe heat target", ls="--", lw=0.8, color="#777777")
    axes[0].set(ylabel="Temperature (°C)", title="S2 nominal production · seed 8100 · 4 simulated hours")
    axes[0].set_ylim(18, 70)
    axes[0].legend(loc="upper right", ncol=3, frameon=False, fontsize=8)
    for name, label, color in (("LIT201", "Mixing", "#8050a0"), ("LIT301", "Treatment", "#c75b39"), ("LIT401", "Buffer", "#247d91"), ("LIT402", "Dosing head", "#959a3a")):
        axes[1].plot(t, col(name), label=label, lw=1, color=color)
    axes[1].set_ylabel("Measured inventory (L)")
    axes[1].set_ylim(-0.5, 31)
    axes[1].legend(loc="upper right", ncol=4, frameon=False, fontsize=8)
    axes[2].plot(t, col("good_kg"), color="#247d91", label="Cumulative good product")
    axes[2].set(xlabel="Simulated time (h)", ylabel="Good product (kg)")
    twin = axes[2].twinx()
    twin.plot(t, col("queue"), color="#ae783d", alpha=0.7, lw=0.8)
    twin.set_ylabel("Queued orders", color="#ae783d")
    axes[2].legend(loc="upper left", frameon=False)
    for ax in axes:
        ax.grid(axis="y", alpha=0.18)
    fig.savefig(directory / "nominal_process.png", dpi=180)
    plt.close(fig)

    groups = [[r for r in audit["runs"] if r["stage"] == stage and r["profile"] == "capacity" and r["kind"] == "qualification"] for stage in ("S1", "S2")]
    fig, ax = plt.subplots(figsize=(7, 4.4), constrained_layout=True)
    for x, group in enumerate(groups):
        values = [r["rate_after_2h_kg_h"] for r in group]
        ax.scatter(np.linspace(x - .08, x + .08, len(values)), values, color="#247d91", zorder=3, label="3 paired seeds" if x == 0 else None)
        ax.plot([x - .2, x + .2], [np.mean(values)] * 2, color="#163f49")
    ab = audit["utility_ablation"]
    if ab:
        ax.scatter([2], [ab["half_chiller_rate_kg_h"]], marker="D", color="#c75b39", label="1 paired diagnostic seed")
    ax.set(xticks=[0, 1, 2], xticklabels=["S1 · 3 kW chiller", "S2 · 3 kW chiller", "S2 · 1.5 kW chiller"], ylabel="Good product (kg/h)",
           title="Finite-horizon saturated capacity\nHours 2–8; unlimited receivers")
    ax.set_ylim(0, 60)
    ax.grid(axis="y", alpha=.2)
    ax.legend(frameon=False, fontsize=8)
    fig.savefig(directory / "capacity.png", dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    main(parser.parse_args().directory.resolve())
