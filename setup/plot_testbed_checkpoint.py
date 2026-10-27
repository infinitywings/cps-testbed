"""Render English design diagrams; these are schematics, never native footage."""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

plt.rcParams["svg.hashsalt"] = "cps-design-checkpoint-20261027"

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/scenarios/figures"
INK = "#172b42"
BLUE = "#e9f2fb"
AMBER = "#fff0d5"
GREY = "#f0f2f5"
PURPLE = "#f0eafb"


def canvas(title, subtitle):
    fig, ax = plt.subplots(figsize=(16, 10.4))
    fig.subplots_adjust(0, 0, 1, 1)
    fig.patch.set_facecolor("#fafbfd")
    ax.set(xlim=(0, 16), ylim=(10.4, 0))
    ax.axis("off")
    ax.text(.4, .46, title, fontsize=22, weight="bold", color=INK)
    ax.text(.4, .84, subtitle, fontsize=11, color="#475b70")
    return fig, ax


def box(ax, x, y, w, h, title, body="", color=BLUE, planned=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.025,rounding_size=0.08",
                               facecolor=color, edgecolor="#7b8b9b", linewidth=1.2,
                               linestyle="--" if planned else "-"))
    ax.text(x + w / 2, y + (.28 if body else h / 2), title, ha="center", va="center",
            fontsize=11, weight="bold", color=INK)
    if body:
        ax.text(x + w / 2, y + h / 2 + .13, body, ha="center", va="center",
                fontsize=10, linespacing=1.45, color=INK)


def arrow(ax, points, color="#476a89", dashed=False):
    for a, b in zip(points[:-2], points[1:-1]):
        ax.plot([a[0], b[0]], [a[1], b[1]], color=color, lw=1.5,
                linestyle="--" if dashed else "-")
    ax.add_patch(FancyArrowPatch(points[-2], points[-1], arrowstyle="-|>", mutation_scale=13,
                                 linewidth=1.5, color=color,
                                 linestyle="--" if dashed else "-"))


def save(fig, name):
    OUT.mkdir(parents=True, exist_ok=True)
    svg = OUT / f"{name}.svg"
    fig.savefig(svg, metadata={"Date": "2026-10-27"})
    svg.write_text("\n".join(line.rstrip() for line in svg.read_text(encoding="utf-8").splitlines()) + "\n", encoding="utf-8")
    fig.savefig(OUT / f"{name}.png", dpi=120)
    plt.close(fig)


def material_chain():
    fig, ax = canvas("Whole-factory material chain | design checkpoint",
                     "27 October 2026  •  Functional connections, not a scaled P&ID or a qualified whole-factory run")
    ax.text(.4, 1.2, "BLUE: native segment implemented   |   AMBER: GOOD commissioning passed; capacity / recovery pending   |   DASHED: integration required",
            fontsize=11, color="#475b70")
    box(ax, .4, 1.62, 15.2, .73, "Shared supply / hot / cold utility circuits",
        "Finite inventories, metered branches and returns; utility contention must affect both lines and stock recovery", GREY, True)
    box(ax, .4, 2.8, 1.8, 2.4, "Finite raw stocks", "W101 water\nS102 accepted\n2 ppm B stock", GREY, True)
    for y, lane, recipe in ((2.8, "A", "R1"), (4.2, "B", "R2")):
        box(ax, 2.6, y, 1.6, 1.0, f"Mix {lane}", f"metered {recipe}", GREY, True)
        box(ax, 4.6, y, 1.6, 1.0, f"Treat {lane}", "heat / hold", GREY, True)
        box(ax, 6.6, y, 1.6, 1.0, f"Buffer {lane}", "cool / release", GREY, True)
        arrow(ax, [(2.2, y + .5), (2.6, y + .5)], dashed=True)
        arrow(ax, [(4.2, y + .5), (4.6, y + .5)], dashed=True)
        arrow(ax, [(6.2, y + .5), (6.6, y + .5)], dashed=True)
        arrow(ax, [(8.2, y + .5), (8.8, y + .5)], dashed=True)
    box(ax, 8.8, 2.8, 6.8, 2.4, "Current executed A/B packaging segment",
        "Prepared liquid: finite 10 kg / lane → Modelica dosing\n"
        "Original empty bodies + finite lids → fill → cap → weigh → PICK\n"
        "Conveyors, support contacts, persistent body/lid identities", BLUE)
    arrow(ax, [(10, 5.2), (10, 5.86)])
    box(ax, 8.8, 5.86, 2.4, 1.12, "UR10 handling", "body grip / lift\noriginal-body re-pick", AMBER)
    box(ax, 11.7, 5.86, 3.9, 1.12, "Q502 retention proof", "contact force / lid displacement\npark fixture before unload", BLUE)
    arrow(ax, [(11.2, 6.18), (11.7, 6.18)])
    arrow(ax, [(11.7, 6.65), (11.2, 6.65)])
    arrow(ax, [(10, 6.98), (10, 7.65)])
    box(ax, 8.8, 7.65, 6.8, 1.2, "Supported GOOD / REJECT receiving → external export",
        "Reserve slot → place / release → actual receipt → full trailing-edge exit\n"
        "Two original GOOD exports qualified; sustained production / reject recovery pending", AMBER)
    box(ax, .4, 5.86, 7.75, 1.12, "CIP601 → isolated wet equipment → finite WASTE602",
        "Supply / isolation / cleaning / rinse / waste / restart must join the production loop", GREY, True)
    box(ax, .4, 7.65, 7.75, 1.2, "Rework-stock recovery (no separate R3 package route)",
        "RW103 → E300 evaporation → cooled B302 → accepted S102\n"
        "Vapour → C301 condenser → finite COND304 → non-product water receiver", GREY, True)
    arrow(ax, [(.75, 7.65), (.75, 7.25), (.15, 7.25), (.15, 4.0), (.4, 4.0)], dashed=True)
    ax.text(.4, 9.35, "Checkpoint: both original A/B assemblies independently pass through supported GOOD export at 502.8 s.",
            fontsize=12, weight="bold", color=INK)
    ax.text(.4, 9.72, "Encoder-profile admission passed at 273.1 s; original 347.5 s failure retained. All whole-testbed G0–G7 remain incomplete.",
            fontsize=11, color="#475b70")
    save(fig, "whole_factory_material_chain_checkpoint_20261027")


def runtime():
    fig, ax = canvas("Simulation, control and evidence | authority boundaries",
                     "27 October 2026  •  Current native runtime plus required replaceable interfaces; current qualified clip contains no attack")
    box(ax, .4, 1.35, 15.2, .93, "Unified runner and experiment contract",
        "Replaceable testbed / detector / Random–GA–Qwen; separate attacker observation, action and knowledge configuration", GREY, True)
    ax.text(.4, 2.6, "Whole-factory runner connection and fair comparisons remain deferred until physical qualification.", fontsize=11, color="#475b70")
    box(ax, .4, 3.0, 4.45, 1.72, "OpenModelica / FMI worker",
        "Current: conservative prepared-liquid dosing\nRequired: finite upstream recipes / utilities / CIP\nSeparate enthalpy / finite-feed native references", BLUE)
    box(ax, 5.75, 3.0, 4.5, 1.72, "Causal coupling / scheduler",
        "Accepted wet transfers → contents ledger\nDeclared extensive quantities → actor mass\nPhysics tick / sample clock / handover tokens", BLUE)
    box(ax, 11.15, 3.0, 4.45, 1.72, "Isaac Sim / PhysX",
        "Actual conveyors / lids / contacts / supports\nUR10 joints, body gripper and Q502 probe\nSame original actor through all handoffs", BLUE)
    arrow(ax, [(4.85, 3.84), (5.75, 3.84)])
    arrow(ax, [(10.25, 3.84), (11.15, 3.84)])
    box(ax, .4, 5.28, 4.45, 1.52, "Current public controller",
        "Python sequencers / direct native motors\nRead measurements; request actuator actions\nROS2 extension loaded ≠ ROS2 control", BLUE)
    box(ax, 5.75, 5.28, 4.5, 1.52, "Required PLC / ROS2 / protection",
        "Replaceable soft PLC and ROS2 adapters\nIndependent protection + clock/restart\nNo oracle repair from private audit state", GREY, True)
    box(ax, 11.15, 5.28, 4.45, 1.52, "Planned attack surfaces",
        "Event modification / interception / delay\nFalse readiness / lost receipt / I/O changes\nPrivileges constrained by the threat model", GREY, True)
    arrow(ax, [(2.65, 5.28), (2.65, 4.72)])
    arrow(ax, [(8, 5.28), (8, 4.72)], dashed=True)
    arrow(ax, [(13.4, 5.28), (13.4, 4.72)], dashed=True)
    box(ax, .4, 7.38, 9.85, 1.5, "Independent readback — evidence, not actuator authority",
        "Frozen source snapshots + primary 120 Hz streams → custody, support, motion and ledger checks\n"
        "Native PNGs carry frame hash / tick / time; original failures and censored recovery stay visible", PURPLE)
    box(ax, 11.15, 7.38, 4.45, 1.5, "Durable checkpoint",
        "GitHub: code / diagrams / English clip\nRKA: journal / decisions / raw split archives\nVerified bytes; explicit evidence scope", PURPLE)
    arrow(ax, [(10.25, 8.13), (11.15, 8.13)])
    ax.text(.4, 9.37, "Published current video: actual A/B commissioning through supported GOOD export; earlier failed recording retained.",
            fontsize=12, weight="bold", color=INK)
    ax.text(.4, 9.75, "Not whole-factory qualification, attack-effect evidence, a full liquid free-surface model or a sustainable capacity result.",
            fontsize=11, color="#475b70")
    save(fig, "testbed_runtime_authority_checkpoint_20261027")


if __name__ == "__main__":
    material_chain()
    runtime()
    print(OUT)
