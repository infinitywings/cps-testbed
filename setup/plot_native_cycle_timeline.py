"""Event-derived actual original-body stage times; no steady-capacity inference."""
import argparse
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def main():
    p = argparse.ArgumentParser()
    p.add_argument("readback", type=Path)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=False)
    r = json.loads(a.readback.read_text())
    if not r["passed"] or set(r["physically_exported_ids"]) != {"A000", "B000"}:
        raise ValueError("Complete independently reconstructed A/B paths required")
    phases = [("PICK_departure_s", "first_robot_receipt_s", "PICK → stable robot", "#7da0c4"),
              ("first_robot_receipt_s", "Q502_supported_receipt_s", "Robot → Q502", "#397a9f"),
              ("Q502_supported_receipt_s", "Q502_departure_s", "Q502 occupied", "#c78735"),
              ("Q502_departure_s", "second_robot_receipt_s", "Q502 → stable robot", "#829dc1"),
              ("second_robot_receipt_s", "outbound_entry_receipt_s", "Robot → receiving", "#548d80"),
              ("outbound_entry_receipt_s", "actual_supported_export_s", "Receiving → supported export", "#8bb6a1")]
    fig, ax = plt.subplots(figsize=(11, 4.4), layout="constrained")
    for i, uid in enumerate(("A000", "B000")):
        row = r["event_derived_stage_times"][uid]
        for start, end, label, color in phases:
            ax.barh(i, row[end] - row[start], left=row[start], height=.36, color=color, label=label if i == 0 else None)
        ax.plot([row["proof_hold_start_s"], row["proof_verdict_s"]], [i, i], color="#2f1e15", lw=6, solid_capstyle="butt")
        ax.text(row["actual_supported_export_s"] + 4, i, f"{row['actual_supported_export_s']:.3f} s", va="center", fontsize=10)
    ax.set_yticks([0, 1], ["A000 / LA000", "B000 / LB000"])
    ax.invert_yaxis()
    ax.set_xlim(180, 540)
    ax.set_xlabel("Actual simulation time (s)")
    ax.set_title("Original bodies: continuous physical handoffs through supported export", loc="left", fontsize=13, weight="bold", pad=30)
    ax.text(0, 1.02, "Two commissioning orders; these timings do not establish steady production capacity.", transform=ax.transAxes, fontsize=10)
    ax.grid(axis="x", alpha=.2)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(loc="upper center", bbox_to_anchor=(.5, -.18), ncol=3, fontsize=9, frameon=False)
    fig.savefig(a.output / "original_body_timeline.png", dpi=160)
    plt.close(fig)
    path = a.output / "original_body_timeline.png"
    (a.output / "plot_source.py").write_bytes(Path(__file__).read_bytes())
    (a.output / "manifest.json").write_text(json.dumps({"readback_sha256": hashlib.sha256(a.readback.read_bytes()).hexdigest(),
        "plot_source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "png_sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "scope": "Actual event timings from qualified two-order commissioning only"}, indent=2) + "\n")
    print(path)


if __name__ == "__main__":
    main()
