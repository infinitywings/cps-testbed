"""To-scale endpoint, support and clearance drawing of the dry packaging cell (G0 design freeze, issue #9).

Every dimension is read from a frozen design configuration at run time; the legend cites the key of
each value. Quantities that are not in any configuration (taken from the recorded stage, the recorded
robot URDF, code or a scenario document) are drawn dashed and listed as such. The recorded stage
outputs/s02n_20261203/acceptance_v1/packaging.usda is parsed only to cross-check the configured boxes
(results in the manifest); nothing is simulated.

World frame: x, y as in the cell; z up from the factory floor (cell z = world z - 0.68, robot base at
world z 0.68). Views: plan (top) of the robot cell 1:12.5, overall plan of the outbound routes 1:40,
section A-A at x = 0.65 m viewed from +X (so +Y is to the right) 1:12.5. Sheet A2 landscape.

Run:  C:/cps-envs/gdn/Scripts/python.exe setup/make_dry_cell_drawing.py
      (needs matplotlib; writes docs/drawings/CPS-DC-DWG_revA.svg, .png and .manifest.json)
"""
import argparse
import hashlib
import json
import math
import re
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Rectangle

ROOT = Path(__file__).resolve().parents[1]
CFG = ROOT / 'configs/design'
SRC = {'OR4': 'outbound_receiving_v4.json', 'DR2': 'drop_recovery_v2.json', 'RU3': 'robot_unloading_v3.json',
       'RH5': 'robot_handling_v5.json', 'RT2': 'robot_transfer_v2.json', 'BG4': 'body_gripper_v4.json',
       'Q9': 'q502_retention_v9.json', 'MC2': 'material_chain_v2.json', 'RP3': 'reference_package_v3.json'}
DOCS = {'S01': 'docs/scenarios/S0_1_BOUNDARY_SINK_20261201_EN.md', 'S02': 'docs/scenarios/S0_2_FILLED_GRIP_20261203_EN.md'}
RUN = ROOT / 'outputs/s02n_20261203/acceptance_v1'
TRAY_READBACK = ROOT / 'docs/evidence/s02n-20261203/acceptance/path_preflight_v1_tray_readback.json'
OUT = ROOT / 'docs/drawings'
ID, REV, DATE = 'CPS-DC-DWG', 'A', '2026-12-03'
A2 = (594., 420.)
INK, DIM, ALT, NOTCFG = '#1a1a1a', '#1f4e9a', '#b03a2e', '#7a7a7a'
LANE = {'A': '#2f6db5', 'B': '#2e8a57'}


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load():
    c = {k: json.loads((CFG / f).read_text(encoding='utf-8')) for k, f in SRC.items()}
    used = []                                   # (tag, key, value, meaning) in legend order

    def v(tag, key, meaning):
        o = c[tag]
        for part in re.findall(r'[^.\[\]]+', key):
            o = o[int(part)] if part.isdigit() else o[part]
        used.append((tag, key, o, meaning))
        return o
    return c, used, v


# ---- recorded-stage cross-check (read-only) --------------------------------------------------------------------------
def usda_boxes(path):
    """Cube prims of a USDA text stage with composed translate/scale (rotations ignored; static fixtures only)."""
    stack, pending, out = [], None, {}
    for line in path.read_text(encoding='utf-8').splitlines():
        m = re.match(r'\s*(?:def|over)\s+(\w*)\s*"([^"]+)"', line)
        if m:
            pending = {'type': m.group(1), 'name': m.group(2), 't': [0., 0., 0.], 's': [1., 1., 1.], 'size': None, 'rot': False}
            continue
        if line.strip() == '{':
            stack.append(pending)
            pending = None
            continue
        if line.strip() == '}':
            fr = stack.pop()
            if fr and fr['type'] == 'Cube':
                T, S, rot = [0., 0., 0.], [1., 1., 1.], False
                for f in [x for x in stack if x] + [fr]:
                    T = [T[k] + S[k] * f['t'][k] for k in range(3)]
                    S = [S[k] * f['s'][k] for k in range(3)]
                    rot = rot or f['rot']
                if not rot:
                    size = fr['size'] or 2.
                    out['/'.join(x['name'] for x in stack if x) + '/' + fr['name']] = (
                        [round(t, 5) for t in T], [round(S[k] * size, 5) for k in range(3)])
            continue
        if stack and stack[-1] is not None:
            fr = stack[-1]
            m = re.match(r'\s*(?:double3|float3) xformOp:translate = \(([^)]*)\)', line)
            if m:
                fr['t'] = [float(x) for x in m.group(1).split(',')]
            m = re.match(r'\s*(?:double3|float3) xformOp:scale = \(([^)]*)\)', line)
            if m:
                fr['s'] = [float(x) for x in m.group(1).split(',')]
            m = re.match(r'\s*double size = (\S+)', line)
            if m:
                fr['size'] = float(m.group(1))
            if re.match(r'\s*\S+ xformOp:(orient|rotate\w*) = ', line):
                fr['rot'] = True
    return out


# ---- drawing helpers -------------------------------------------------------------------------------------------------
class Sheet:
    def __init__(self):
        self.fig = plt.figure(figsize=(A2[0] / 25.4, A2[1] / 25.4), facecolor='white')
        self.ax = self.fig.add_axes([0, 0, 1, 1])
        self.ax.set_xlim(0, A2[0])
        self.ax.set_ylim(0, A2[1])
        self.ax.axis('off')

    def view(self, x0, y0, xr, yr, scale, title, stack=False):
        """Axes of exact scale 1:scale whose lower-left sheet corner is (x0, y0) mm."""
        w, h = (xr[1] - xr[0]) * 1000 / scale, (yr[1] - yr[0]) * 1000 / scale
        ax = self.fig.add_axes([x0 / A2[0], y0 / A2[1], w / A2[0], h / A2[1]])
        ax.set_xlim(*xr)
        ax.set_ylim(*yr)
        ax.set_aspect('equal')
        ax.set_xticks([])
        ax.set_yticks([])
        for s in ax.spines.values():
            s.set_color('#999999')
            s.set_linewidth(.5)
        self.ax.text(x0, y0 + h + (7.5 if stack else 2.2), title, fontsize=8.5, weight='bold', color=INK, va='bottom')
        self.ax.text(x0 if stack else x0 + w, y0 + h + 2.2, f'SCALE 1:{scale:g} (A2)', fontsize=6.5, color=INK, va='bottom',
                     ha='left' if stack else 'right')
        # Scale bar: 0.5 m.
        bar = .5 * 1000 / scale
        for k in range(5):
            self.ax.add_patch(Rectangle((x0 + k * bar / 5, y0 - 5), bar / 5, 1.2, fc=INK if k % 2 == 0 else 'white', ec=INK, lw=.4))
        self.ax.text(x0, y0 - 6, '0', fontsize=5, va='top', ha='center')
        self.ax.text(x0 + bar, y0 - 6, '0.5 m', fontsize=5, va='top', ha='center')
        return ax


def box(ax, x0, x1, y0, y1, ec=INK, fc='none', lw=.8, ls='-', z=2, hatch=None, alpha=1.):
    ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, ec=ec, fc=fc, lw=lw, ls=ls, zorder=z, hatch=hatch, alpha=alpha))


def cbox(ax, cx, cy, sx, sy, **k):
    box(ax, cx - sx / 2, cx + sx / 2, cy - sy / 2, cy + sy / 2, **k)


def label(ax, x, y, s, size=5.2, color=INK, ha='left', va='center', **k):
    ax.text(x, y, s, fontsize=size, color=color, ha=ha, va=va, zorder=6, **k)


def leader(ax, xy, xytext, s, size=5.2, color=INK, ha='left'):
    ax.annotate(s, xy=xy, xytext=xytext, fontsize=size, color=color, ha=ha, va='center', zorder=6,
                arrowprops=dict(arrowstyle='-', lw=.4, color=color, shrinkA=0, shrinkB=0))


def dim(ax, p, q, off, text, axis, size=5.0, color=DIM):
    """Linear dimension between p and q along 'x' or 'y' (plot axes), drawn at perpendicular offset 'off'."""
    if axis == 'x':
        y = off
        for x, y0 in ((p[0], p[1]), (q[0], q[1])):
            ax.plot([x, x], [y0, y], lw=.3, color=color, zorder=5)
        ax.annotate('', xy=(q[0], y), xytext=(p[0], y), arrowprops=dict(arrowstyle='<|-|>', lw=.4, color=color, mutation_scale=4), zorder=5)
        label(ax, (p[0] + q[0]) / 2, y, text, size=size, color=color, ha='center', va='bottom')
    else:
        x = off
        for x0, y in ((p[0], p[1]), (q[0], q[1])):
            ax.plot([x0, x], [y, y], lw=.3, color=color, zorder=5)
        ax.annotate('', xy=(x, q[1]), xytext=(x, p[1]), arrowprops=dict(arrowstyle='<|-|>', lw=.4, color=color, mutation_scale=4), zorder=5)
        ax.text(x, (p[1] + q[1]) / 2, text, fontsize=size, color=color, ha='center', va='bottom', rotation=90, zorder=6)


def mark(ax, x, y, s, color=ALT, dx=.03, dy=.0, size=5.0, ha='left'):
    ax.plot([x], [y], marker='x', ms=3.5, mew=.7, color=color, zorder=7)
    label(ax, x + dx, y + dy, s, size=size, color=color, ha=ha)


# ---- main ------------------------------------------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--output', type=Path, default=OUT)
    args = ap.parse_args()
    c, used, v = load()
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    notcfg = []                                 # (quantity, value, source) not in any configuration

    def nc(what, value, source):
        notcfg.append((what, value, source))
        return value

    # Values (every number drawn below comes from here).
    base = v('RH5', 'base_translation_m', 'robot base (world)')
    hover = v('RH5', 'hover_above_body_center_m', 'hover height above body centre')
    pick = {L: v('RT2', f'pickup_centers_m.{L}', f'pickup {L} body centre') for L in 'AB'}
    q502 = v('RT2', 'q502_body_center_m', 'Q502 body centre')
    qdeck = v('RT2', 'q502_deck_size_m', 'Q502 deck size')
    qacc = v('RT2', 'q502_acceptance_volume_m', 'Q502 acceptance volume (x, y, z)')
    pdw = v('RT2', 'pickup_deck_width_m', 'pickup deck (belt) width')
    clear_xy = v('RT2', 'robot_clear_xy_m', 'robot clear of a lane: TCP xy distance from pickup centre')
    clear_up = v('RT2', 'robot_clear_above_product_m', 'robot clear of a lane: jaw ledge above body top')
    deck_c = v('BG4', 'deck_center_m', 'pickup deck centre (z = deck mid-height)')
    deck_s = v('BG4', 'deck_size_m', 'pickup deck size (x, y, z) at the grasp')
    tcp0 = v('BG4', 'initial_tcp_m', 'gripper TCP at pickup hover')
    jaw_open = v('BG4', 'jaw_open_center_m', 'jaw centre offset when open')
    jaw_stroke = v('BG4', 'jaw_stroke_m', 'jaw stroke')
    pk = {L: c['MC2']['lanes'][i]['pickup'] for i, L in enumerate('AB')}
    for i, L in enumerate('AB'):
        v('MC2', f'lanes[{i}].pickup.index_stopper_x_m', f'pickup {L} index stopper face x')
        v('MC2', f'lanes[{i}].pickup.independent_retainer_x_m', f'pickup {L} independent retainer x')
        v('MC2', f'lanes[{i}].pickup.belt_end_x_m', f'pickup {L} belt end x')
    seg_pick = {L: v('MC2', f'lanes[{i}].segments[6].in_port', f'PICK_{L} segment in-port (cell frame)') for i, L in enumerate('AB')}
    seg_acc2 = v('MC2', 'lanes[0].segments[5].in_port', 'ACC2 segment in-port (cell frame)')
    seg_w = v('MC2', 'lanes[0].segments[5].width_m', 'ACC2 / upstream segment width')
    body = v('RP3', 'body_size_m', 'package body (x, y, z)')
    lid = v('RP3', 'lid_size_m', 'lid (x, y, z)')
    tray_lo = v('DR2', 'drop_tray.inner_min_xy_m', 'drop tray inner min (x, y)')
    tray_hi = v('DR2', 'drop_tray.inner_max_xy_m', 'drop tray inner max (x, y)')
    tray_floor = v('DR2', 'drop_tray.floor_top_z_m', 'drop tray floor top z')
    tray_ft = v('DR2', 'drop_tray.floor_thickness_m', 'drop tray floor thickness')
    tray_wh = v('DR2', 'drop_tray.wall_height_m', 'drop tray wall height (rim = floor top + wall height)')
    tray_wt = v('DR2', 'drop_tray.wall_thickness_m', 'drop tray wall thickness')
    tray_sup = v('DR2', 'drop_tray.support_size_xy_m', 'drop tray support (x, y)')
    deck_z = v('OR4', 'deck_z_m', 'outbound deck top z')
    ent_w = v('OR4', 'entry_width_m', 'robot entry zone (00) width')
    tr_w = v('OR4', 'transport_width_m', 'transport zone width (01 to 07)')
    y0 = v('OR4', 'entry_y0_m', 'start of zone 00 (y)')
    zl = v('OR4', 'zone_length_m', 'zone length (00 and storage)')
    internal = v('OR4', 'internal_zone_lengths_m', 'internal zone lengths 00, 01, 02')
    export_y = v('OR4', 'supported_export_plane_y_m', 'supported export plane y')
    slots = v('OR4', 'external_storage_slots_per_route', 'external storage (dock) zones per route')
    rx = {r: v('OR4', f'routes.{r}.world_x_m', f'{r} route centre x') for r in ('GOOD', 'REJECT')}
    dep = v('OR4', 'robot_departure_waypoint_m', 'robot departure waypoint after unload')
    ret = v('OR4', 'robot_return_clear_waypoint_m', 'robot return clear waypoint')
    margin = v('OR4', 'entry_robot_clear_margin_m', 'entry robot clear margin (declared)')
    rest = v('OR4', 'boundary_collection.rest_s', 'boundary rest before collection [s]')
    safe = v('Q9', 'robot_safe_tcp_m', 'robot safe TCP during Q502 proof')
    wv_c = v('Q9', 'robot_work_volume_center_m', 'Q502 robot work volume centre')
    wv_s = v('Q9', 'robot_work_volume_size_m', 'Q502 robot work volume size (keep-out during proof)')
    scrap_z = v('Q9', 'scrap_floor_z_m', 'scrap tray floor top z')
    scrap_s = v('Q9', 'scrap_outer_size_m', 'scrap tray outer size (x, y)')
    scrap_wh = v('Q9', 'scrap_wall_height_m', 'scrap tray wall height')
    gantry_y = v('Q9', 'gantry_home_world_y_m', 'Q502 gantry home y')
    gantry_z = v('Q9', 'gantry_reference_z_m', 'Q502 gantry reference z')
    probe_home = v('Q9', 'probe_home_z_m', 'Q502 probe home z')
    probe_low = v('Q9', 'probe_lower_z_m', 'Q502 probe lowered z')
    post_dy = v('Q9', 'frame_post_y_offset_m', 'Q502 frame post y offset from Q502 centre')
    rail_n = v('Q9', 'frame_rail_near_y_offset_m', 'Q502 frame rail near-end y offset')
    rail_f = v('Q9', 'frame_rail_far_y_offset_m', 'Q502 frame rail far-end y offset')
    mc_frame = v('MC2', 'frame.world_translation_m', 'cell frame origin in world')
    mc_deck = v('MC2', 'frame.deck_z_m', 'deck z in cell frame')

    # Derived (stated in the legend as derived).
    deck_top = deck_c[2] + deck_s[2] / 2                           # 0.80
    rim = tray_floor + tray_wh                                      # 0.72
    lengths = internal + [zl] * (1 + slots)
    zones, s = [], y0
    for i, L in enumerate(lengths):
        zones.append((i, s, s + L))
        s += L
    dock_end = zones[-1][2]
    storage = zones[-slots:]
    tray_c = ((tray_lo[0] + tray_hi[0]) / 2, (tray_lo[1] + tray_hi[1]) / 2)

    # Not in any configuration.
    reach = nc('UR10 wrist-centre reach (shoulder to wrist 3 centre, horizontal)', 1.184,
               'recorded outputs/s02n_20261203/acceptance_v1/robot.urdf: upper arm 0.612 + forearm 0.5723 m (UR10 datasheet reach 1.30 m is not in any file)')
    ped = nc('robot pedestal footprint', 0.35, 'recorded stage World/Handling/RobotPedestal 0.35 x 0.35 x 0.68 m')
    q_rail_x = nc('Q502 frame post/rail x offset', 0.30, 'recorded stage World/Q502Proof/Frame Post/Rail at x 0.35 and 0.95 m')
    q_sup = nc('Q502 support block', (0.35, 0.10), 'recorded stage World/Handling/Q502Support 0.35 x 0.10 x 0.75 m')
    scrap_sup = nc('scrap tray support', 0.12, 'recorded stage World/Q502Proof/Scrap/Support 0.12 x 0.12 m, to z 0.88 m')
    scrap_xy = nc('scrap tray centre (x, y)', (q502[0], gantry_y), 'recorded stage Scrap/Floor centre (0.65, 0.60); equals Q502 x and gantry home y, no own key')
    stand = nc('outbound zone stands', (0.04, 0.08), 'recorded stage World/Outbound/*_Stand 0.04 x 0.08 m, to z 0.75 m')
    ext_floor = nc('external floor under the dock', ((-0.8, 0.4), (3.5, 5.75)), 'recorded stage World/Outbound/ExternalFloor centre (-0.2, 4.625), 1.2 x 2.25 m')
    park_pitch = nc('parking slot pitch beyond the dock end', 1.0,
                    'code sim/materialflow/native_robot_cycle.py:562 (y = dock end + 1 m + global removal count); described in S0-1 doc')
    clr4 = nc('declared rim clearance under every tool pose at pickup and Q502', 0.04, f"{DOCS['S02']} (Where.), not a config key")
    corridor = nc('carry corridor empty below z 0.75 m', (-0.32, 0.20, 0.75), f"{DOCS['S02']}: pickup decks y <= -0.32, Q502 frame y >= 0.20")
    meas = json.loads(TRAY_READBACK.read_text(encoding='utf-8')) if TRAY_READBACK.exists() else None
    jaw_above = None
    if meas is not None:
        def find(o, key):
            if isinstance(o, dict):
                for k, x in o.items():
                    if k == key:
                        return x
                    r = find(x, key)
                    if r is not None:
                        return r
            elif isinstance(o, list):
                for x in o:
                    r = find(x, key)
                    if r is not None:
                        return r
            return None
        for key in ('lowest_jaw_centre_above_rim_over_tray_m',):
            jaw_above = find(meas, key)
            if jaw_above is not None:
                break

    S = Sheet()
    a = S.ax
    a.add_patch(Rectangle((8, 8), A2[0] - 16, A2[1] - 16, fill=False, lw=1.2, ec=INK))

    # ================= View 1: plan of the robot cell, 1:12.5 =================
    p = S.view(18, 212, (-0.80, 1.40), (-1.00, 1.30), 12.5, 'VIEW 1  PLAN OF THE ROBOT CELL (deck level, world x right, y up)')
    p.axhline(0, color='#cccccc', lw=.3, zorder=0)
    p.axvline(0, color='#cccccc', lw=.3, zorder=0)
    # reach and pedestal
    p.add_patch(Circle((base[0], base[1]), reach, fill=False, ls=(0, (6, 3)), lw=.6, ec=NOTCFG, zorder=1))
    label(p, -.78, .78, f'UR10 wrist-centre\nreach R {reach:.3f}\n(URDF, not config)', color=NOTCFG, size=4.8)
    cbox(p, base[0], base[1], ped, ped, ec=NOTCFG, ls='--', lw=.6)
    p.add_patch(Circle((base[0], base[1]), .03, fc=INK, zorder=4))
    label(p, -.78, -.28, f'robot base (0, 0), z {base[2]:.2f}\npedestal {ped:.2f} sq (recorded stage)', size=4.8)
    # Pickup lanes: belts (PICK segment x range, belt width) and upstream ACC2 (width 0.24) clipped by the view.
    for L in 'AB':
        y = pick[L][1]
        x_in = seg_pick[L][0]
        box(p, pk[L]['belt_end_x_m'], x_in, y - pdw / 2, y + pdw / 2, fc='#e8eef7', ec=LANE[L], lw=.8)
        box(p, x_in, seg_acc2[0], y - seg_w / 2, y + seg_w / 2, ec='#999999', ls=':', lw=.6)
        cbox(p, pick[L][0], y, body[0], body[1], ec=LANE[L], ls='--', lw=.6)
        p.plot([pk[L]['index_stopper_x_m']] * 2, [y - .1, y + .1], color=ALT, lw=1.1, zorder=4)
        p.plot([pk[L]['independent_retainer_x_m']] * 2, [y - .1, y + .1], color=ALT, lw=1.1, zorder=4)
        p.add_patch(Circle((pick[L][0], y), clear_xy, fill=False, ls=':', lw=.5, ec=LANE[L], zorder=1))
        mark(p, pick[L][0], y, '', color=LANE[L])
        label(p, 1.27, y + .045, f'PICK_{L}  body centre ({pick[L][0]:.2f}, {y:.2f}, {pick[L][2]:.2f})\nbelt x {pk[L]["belt_end_x_m"]:.2f}–{x_in:.2f}, width {pdw:.2f}', size=4.6, color=LANE[L], ha='right', va='bottom')
    leader(p, (pk['A']['index_stopper_x_m'], -.25), (.42, -.12), f"index stopper x {pk['A']['index_stopper_x_m']:.2f}", color=ALT, ha='right')
    leader(p, (pk['A']['independent_retainer_x_m'], -.45), (.30, -.52), f"retainer x {pk['A']['independent_retainer_x_m']:.2f}\nbelt end x {pk['A']['belt_end_x_m']:.2f}", color=ALT, ha='right')
    leader(p, (pick['B'][0] + clear_xy * .71, pick['B'][1] - clear_xy * .71), (1.0, -.98),
           f'robot clear of lane: TCP > {clear_xy:.2f} from pickup centre,\nor jaw ledge > {clear_up:.2f} above body top', color=LANE['B'], ha='left')
    # Drop tray (walls drawn to thickness), support, corridor.
    box(p, tray_lo[0], tray_hi[0], corridor[0], corridor[1], fc='#fdf2e9', ec='none', z=0)
    label(p, 1.27, -.12, f'carry corridor, empty below z {corridor[2]:.2f}\ny {corridor[0]:.2f} to {corridor[1]:.2f} (S0-2 doc)', size=4.6, color='#a0522d', ha='right', va='bottom')
    box(p, tray_lo[0] - tray_wt, tray_hi[0] + tray_wt, tray_lo[1] - tray_wt, tray_hi[1] + tray_wt, ec=INK, lw=.9)
    box(p, tray_lo[0], tray_hi[0], tray_lo[1], tray_hi[1], ec=INK, lw=.5)
    cbox(p, tray_c[0], tray_c[1], tray_sup[0], tray_sup[1], ec=INK, ls='--', lw=.5)
    label(p, tray_c[0], tray_c[1] - .10, f'DROP TRAY v2 inner\nx {tray_lo[0]:.2f}–{tray_hi[0]:.2f}, y {tray_lo[1]:.2f}–{tray_hi[1]:.2f}\nfloor {tray_floor:.2f}, rim {rim:.2f}', size=4.6, ha='center')
    # Q502: deck, acceptance volume, body, frame rails and posts, gantry, scrap tray, work volume.
    cbox(p, q502[0], q502[1], qdeck[0], qdeck[1], fc='#e8eef7', ec=INK, lw=.8)
    cbox(p, q502[0], q502[1], q_sup[0], q_sup[1], ec=NOTCFG, ls='--', lw=.4)
    cbox(p, q502[0], q502[1], qacc[0], qacc[1], ec=DIM, ls=(0, (3, 2)), lw=.5)
    cbox(p, q502[0], q502[1], body[0], body[1], ec=INK, ls='--', lw=.6)
    mark(p, q502[0], q502[1], '', color=INK)
    for sx in (-1, 1):
        x = q502[0] + sx * q_rail_x
        p.plot([x, x], [q502[1] + rail_n, q502[1] + rail_f], color=NOTCFG, lw=1.2, zorder=3)
        cbox(p, x, q502[1] + post_dy, .04, .04, fc=NOTCFG, ec=NOTCFG)
    p.plot([q502[0] - .32, q502[0] + .32], [gantry_y, gantry_y], color=INK, lw=1.4, zorder=3)
    cbox(p, scrap_xy[0], scrap_xy[1], scrap_s[0], scrap_s[1], ec=INK, lw=.7, fc='#f4f4f4')
    box(p, wv_c[0] - wv_s[0] / 2, wv_c[0] + wv_s[0] / 2, wv_c[1] - wv_s[1] / 2, wv_c[1] + wv_s[1] / 2, ec=ALT, ls='-.', lw=.6, z=1)
    label(p, 1.27, .93, f'Q502 robot work volume (keep-out during proof)\nx {wv_c[0] - wv_s[0] / 2:.2f}–{wv_c[0] + wv_s[0] / 2:.2f}, '
          f'y {wv_c[1] - wv_s[1] / 2:.3f}–{wv_c[1] + wv_s[1] / 2:.3f}, z {wv_c[2] - wv_s[2] / 2:.3f}–{wv_c[2] + wv_s[2] / 2:.3f}', size=4.6, color=ALT, ha='right')
    leader(p, (q502[0] + .2, q502[1] - .02), (1.02, .40), f'Q502 deck {qdeck[0]:.2f} x {qdeck[1]:.2f}, body centre\n({q502[0]:.2f}, {q502[1]:.2f}, {q502[2]:.2f}); acceptance\nvolume {qacc[0]:.2f} x {qacc[1]:.2f} x {qacc[2]:.2f} (dashed)')
    leader(p, (scrap_xy[0] + scrap_s[0] / 2, scrap_xy[1]), (1.02, .64), f'scrap tray {scrap_s[0]:.2f} x {scrap_s[1]:.2f}, floor z {scrap_z:.2f}\ngantry home y {gantry_y:.2f}, z {gantry_z:.2f}')
    leader(p, (q502[0] + q_rail_x, q502[1] + post_dy), (1.02, 1.13), f'frame posts y {q502[1] + post_dy:.2f}; rails y {q502[1] + rail_n:.2f}–{q502[1] + rail_f:.2f}\n(post/rail x ±{q_rail_x:.2f}: recorded stage)', color=NOTCFG)
    # Outbound entry: zones 00 and start of 01 per route.
    for r, x in rx.items():
        for i, a0, a1 in zones[:3]:
            w = ent_w if i == 0 else tr_w
            box(p, x - w / 2, x + w / 2, a0, min(a1, 1.30), fc='#eef5ee' if i else '#e0efe0', ec=INK, lw=.7)
        label(p, x, (zones[0][1] + zones[0][2]) / 2, f'{r}_00\nentry', size=4.6, ha='center', rotation=90)
        label(p, x, 1.20, f'{r}_01', size=4.6, ha='center')
    p.plot([rx['GOOD'] - .3, rx['REJECT'] + .3], [y0, y0], color=DIM, lw=.4, ls='--')
    label(p, -.78, y0 + .02, f'entry y0 {y0:.2f}', size=4.6, color=DIM, va='bottom')
    label(p, -.78, -.70, f'outbound routes: GOOD x {rx["GOOD"]:.2f}, REJECT x {rx["REJECT"]:.2f}\nentry width {ent_w:.2f}, transport {tr_w:.2f}', size=4.6)
    # Robot waypoints.
    mark(p, safe[0], safe[1], f'safe TCP ({safe[0]:.2f}, {safe[1]:.2f}, z {safe[2]:.2f})', dx=-.03, ha='right')
    mark(p, dep[0], dep[1], f'departure ({dep[0]:.2f}, {dep[1]:.2f}, z {dep[2]:.2f})', dx=.03)
    mark(p, ret[0], ret[1], f'return clear ({ret[0]:.2f}, {ret[1]:.2f}, z {ret[2]:.2f})', dx=.03, dy=-.035)
    # Dimension chains.
    dim(p, (pick['B'][0], 0), (pick['B'][0], pick['B'][1]), 1.34, f'{-pick["B"][1]:.2f}', 'y')
    dim(p, (pick['A'][0], 0), (pick['A'][0], pick['A'][1]), 1.30, f'{-pick["A"][1]:.2f}', 'y')
    dim(p, (q502[0], 0), (q502[0], q502[1]), 1.30, f'{q502[1]:.2f}', 'y')
    dim(p, (0, -.85), (pick['A'][0], -.85), -.92, f'{pick["A"][0]:.2f}', 'x')
    dim(p, (rx['GOOD'], 1.05), (0, 1.05), 1.24, f'{-rx["GOOD"]:.2f}', 'x')
    dim(p, (0, 1.05), (rx['REJECT'], 1.05), 1.24, f'{rx["REJECT"]:.2f}', 'x')
    label(p, -.78, -.96, 'Axes: world x right, y up, origin at robot base. All values in metres.', size=4.4, color='#555555', va='bottom')

    # ================= View 2: overall plan of the outbound routes, 1:40 =================
    o = S.view(218, 128, (-1.00, 1.40), (-1.00, 9.05), 40, 'VIEW 2  OUTBOUND PLAN', stack=True)
    box(o, ext_floor[0][0], ext_floor[0][1], ext_floor[1][0], ext_floor[1][1], fc='#f3f3f3', ec=NOTCFG, ls='--', lw=.4, z=0)
    for r, x in rx.items():
        for i, a0, a1 in zones:
            w = ent_w if i == 0 else tr_w
            st = (i, a0, a1) in storage
            box(o, x - w / 2, x + w / 2, a0, a1, fc='#fdebd0' if i == len(zones) - 1 else ('#fef5e7' if st else '#eef5ee'), ec=INK, lw=.5)
            label(o, x, (a0 + a1) / 2, f'{i:02d}', size=4.2, ha='center')
        for k in range(3):
            yy = dock_end + park_pitch * (1 + k) + (0 if r == 'GOOD' else 0)
            cbox(o, x, yy, body[1], body[0], ec=NOTCFG, ls='--', lw=.4)
        label(o, x, -.08, r, size=4.6, ha='center', va='top', weight='bold')
    o.plot([-.95, 1.35], [export_y, export_y], color=ALT, lw=.8)
    label(o, .20, export_y + .04, f'export plane y {export_y:.2f}', size=4.6, color=ALT, va='bottom')
    o.plot([-.95, 1.35], [dock_end, dock_end], color=INK, lw=.8)
    label(o, .20, dock_end + .04, f'dock end y {dock_end:.2f}', size=4.6, va='bottom')
    label(o, .20, dock_end + 1.35, f'parking slots beyond\nthe dock end, pitch\n{park_pitch:.0f} m (y = {dock_end:.2f} + 1 + k,\nk = removal count; code)', size=4.4, color=NOTCFG)
    label(o, .20, storage[-1][1] + .30, f'zone {len(zones) - 1:02d}: boundary\ncollection after\n{rest:.0f} s rest', size=4.4)
    dim(o, (rx['REJECT'] + tr_w / 2, storage[0][1]), (rx['REJECT'] + tr_w / 2, storage[-1][2]), 1.05, f'{slots} dock zones x {zl:.2f}', 'y', size=4.4)
    dim(o, (rx['REJECT'], y0), (rx['REJECT'], export_y), 1.05, ' + '.join(f'{L:.1f}' for L in internal), 'y', size=4.4)
    dim(o, (rx['REJECT'], 0), (rx['REJECT'], y0), 1.05, f'{y0:.2f}', 'y', size=4.4)
    o.add_patch(Circle((0, 0), .03, fc=INK))
    for L in 'AB':
        box(o, pk[L]['belt_end_x_m'], 1.40, pick[L][1] - pdw / 2, pick[L][1] + pdw / 2, fc='#e8eef7', ec=LANE[L], lw=.5)
    cbox(o, q502[0], q502[1], qdeck[0], qdeck[1], fc='#e8eef7', ec=INK, lw=.5)
    box(o, tray_lo[0], tray_hi[0], tray_lo[1], tray_hi[1], ec=INK, lw=.4)
    label(o, -.95, -.95, 'robot cell: see VIEW 1', size=4.2, color='#555555', va='bottom')

    # ================= View 3: section A-A at x = 0.65, viewed from +X (y to the right), 1:12.5 =================
    e = S.view(18, 22, (-1.00, 1.30), (0.0, 1.95), 12.5, 'VIEW 3  SECTION A-A AT x = 0.65 m, VIEWED FROM +X (world y right, z up)')
    e.axhline(0, color=INK, lw=.9)
    for z, txt in ((deck_top, f'deck top z {deck_top:.2f} (pickup, Q502 and outbound)'),):
        e.axhline(z, color='#cccccc', lw=.3, ls='--', zorder=0)
        label(e, 1.28, z + .01, txt, size=4.6, ha='right', va='bottom', color='#555555')
    # Pedestal and base (projected from x = 0).
    box(e, -ped / 2, ped / 2, 0, base[2], ec=NOTCFG, ls='--', lw=.5)
    e.add_patch(Circle((0, base[2]), .025, fc=INK, zorder=4))
    label(e, ped / 2 + .02, base[2] - .05, f'robot base z {base[2]:.2f}\n(x = 0, projected)', size=4.6)
    # Pickup decks and bodies.
    for L in 'AB':
        y = pick[L][1]
        box(e, y - pdw / 2, y + pdw / 2, deck_c[2] - deck_s[2] / 2, deck_top, fc='#e8eef7', ec=LANE[L], lw=.7)
        cbox(e, y, .375, stand[1], .75, ec=NOTCFG, ls='--', lw=.4)
        cbox(e, y, pick[L][2], body[1], body[2], ec=LANE[L], lw=.7)
        box(e, y - lid[1] / 2, y + lid[1] / 2, pick[L][2] + body[2] / 2, pick[L][2] + body[2] / 2 + lid[2], ec=LANE[L], fc=LANE[L], lw=.3)
        mark(e, y, pick[L][2] + hover, '', color=ALT)
        for sx in (-1, 1):
            e.plot([y + sx * jaw_open] * 2, [pick[L][2] - .03, pick[L][2] + .04], color=ALT, lw=.8, ls=':')
        label(e, y, pick[L][2] - .085, f'PICK_{L}', size=4.6, ha='center', va='top', color=LANE[L])
    label(e, pick['A'][1] + .07, pick['A'][2] + hover, f'hover TCP +{hover:.2f} = z {pick["A"][2] + hover:.2f}', size=4.6, color=ALT)
    leader(e, (pick['B'][1] + jaw_open, pick['B'][2] + .03), (-.95, 1.18), f'jaw centres open at ±{jaw_open:.2f}, stroke {jaw_stroke:.3f} (dotted)', color=ALT)
    mark(e, tcp0[1], tcp0[2], f'gripper TCP at hover z {tcp0[2]:.2f}', color=ALT, dx=.03, dy=.03)
    # Drop tray.
    box(e, tray_lo[1] - tray_wt, tray_hi[1] + tray_wt, tray_floor - tray_ft, tray_floor, fc='#dddddd', ec=INK, lw=.6)
    box(e, tray_lo[1] - tray_wt, tray_lo[1], tray_floor, rim, fc='#dddddd', ec=INK, lw=.6)
    box(e, tray_hi[1], tray_hi[1] + tray_wt, tray_floor, rim, fc='#dddddd', ec=INK, lw=.6)
    cbox(e, tray_c[1], (tray_floor - tray_ft) / 2, tray_sup[1], tray_floor - tray_ft, ec=INK, ls='--', lw=.5)
    e.plot([tray_lo[1] - .02, tray_hi[1] + .02], [rim + clr4] * 2, color=ALT, lw=.7, ls='--')
    leader(e, (tray_lo[1] - .02, rim + clr4), (-.98, .66), f'declared: every tool pose >= rim + {clr4:.2f}\n= z {rim + clr4:.2f} (S0-2 doc)', color=ALT)
    if jaw_above is not None:
        e.plot([tray_lo[1], tray_hi[1]], [rim + jaw_above] * 2, color=DIM, lw=.6, ls=':')
        leader(e, (tray_hi[1], rim + jaw_above), (.40, 1.02), f'measured: lowest jaw centre over the tray\n= rim + {jaw_above:.3f} = z {rim + jaw_above:.3f} (S0-2N preflight)', color=DIM)
    box(e, corridor[0], corridor[1], 0.02, corridor[2], fc='#fdf2e9', ec='none', z=0)
    dim(e, (tray_hi[1], 0), (tray_hi[1], tray_floor), .25, f'floor {tray_floor:.2f}', 'y', size=4.4)
    dim(e, (tray_hi[1], 0), (tray_hi[1], rim), .33, f'rim {rim:.2f}', 'y', size=4.4)
    dim(e, (tray_lo[1], .40), (tray_hi[1], .40), .40, f'{tray_hi[1] - tray_lo[1]:.2f} inner', 'x', size=4.4)
    label(e, tray_c[1], .22, 'DROP TRAY v2', size=4.8, ha='center', weight='bold')
    label(e, corridor[0] + .01, .06, f'corridor y {corridor[0]:.2f}–{corridor[1]:.2f}, empty below {corridor[2]:.2f}', size=4.4, color='#a0522d')
    # Q502 section.
    box(e, q502[1] - qdeck[1] / 2, q502[1] + qdeck[1] / 2, deck_c[2] - deck_s[2] / 2, deck_top, fc='#e8eef7', ec=INK, lw=.7)
    box(e, q502[1] - q_sup[1] / 2, q502[1] + q_sup[1] / 2, 0, .75, ec=NOTCFG, ls='--', lw=.4)
    cbox(e, q502[1], q502[2], body[1], body[2], ec=INK, lw=.7)
    box(e, scrap_xy[1] - scrap_s[1] / 2, scrap_xy[1] + scrap_s[1] / 2, scrap_z - .02, scrap_z, fc='#dddddd', ec=INK, lw=.6)
    for sy in (-1, 1):
        yy = scrap_xy[1] + sy * (scrap_s[1] / 2 - .005)
        box(e, yy - .005, yy + .005, scrap_z, scrap_z + scrap_wh, fc='#dddddd', ec=INK, lw=.5)
    box(e, scrap_xy[1] - scrap_sup / 2, scrap_xy[1] + scrap_sup / 2, 0, scrap_z - .02, ec=NOTCFG, ls='--', lw=.4)
    e.plot([q502[1] + post_dy] * 2, [0, gantry_z], color=NOTCFG, lw=1.4)
    e.plot([q502[1] + rail_n, q502[1] + rail_f], [1.77] * 2, color=NOTCFG, lw=1.2)
    cbox(e, gantry_y, gantry_z, .04, .02, fc=INK, ec=INK)
    for z, t in ((probe_home, f'probe home z {probe_home:.2f}'), (probe_low, f'probe lowered z {probe_low:.2f}')):
        e.plot([gantry_y - .06, gantry_y + .06], [z, z], color=DIM, lw=.6)
        label(e, gantry_y + .08, z, t, size=4.4, color=DIM)
    box(e, wv_c[1] - wv_s[1] / 2, wv_c[1] + wv_s[1] / 2, wv_c[2] - wv_s[2] / 2, wv_c[2] + wv_s[2] / 2, ec=ALT, ls='-.', lw=.6, z=1)
    label(e, wv_c[1] - wv_s[1] / 2 + .01, wv_c[2] + wv_s[2] / 2 - .03, 'Q502 robot work volume', size=4.4, color=ALT, va='top')
    label(e, gantry_y + .03, gantry_z + .04, f'gantry y {gantry_y:.2f}, z {gantry_z:.2f}', size=4.4, va='bottom')
    label(e, scrap_xy[1] + .12, scrap_z + .02, f'scrap tray floor z {scrap_z:.2f}, wall {scrap_wh:.2f}', size=4.4)
    label(e, q502[1], q502[2] - .085, 'Q502', size=4.6, ha='center', va='top')
    label(e, q502[1] + post_dy + .02, .30, 'frame post\n(recorded)', size=4.4, color=NOTCFG)
    mark(e, safe[1], safe[2], f'safe TCP z {safe[2]:.2f} (y {safe[1]:.2f})', dx=-.03, ha='right')
    mark(e, ret[1], ret[2], f'return clear z {ret[2]:.2f}', dx=.03, dy=.03)
    mark(e, dep[1], dep[2], f'departure z {dep[2]:.2f} (x {dep[0]:.2f})', dx=-.03, dy=-.03, ha='right')

    # ================= Notes =================
    nx, ny = 218, 112
    notes = ['NOTES',
             '1. Frame: world x, y = cell frame; z from the factory floor. Cell frame origin at world '
             f'{tuple(mc_frame)} (material_chain_v2); cell deck z {mc_deck:.2f} = world z {mc_deck + mc_frame[2]:.2f}.',
             '2. Solid lines: frozen configuration values. Dashed grey: not in any configuration '
             '(recorded stage, recorded URDF, code or scenario document); see the list at the right.',
             f'3. Derived: deck top z = deck centre z + half deck height = {deck_top:.3f}; rim z = floor top + wall '
             f'height = {rim:.2f}; dock end y = entry y0 + sum of zone lengths = {dock_end:.2f}.',
             '4. The drop tray covers only the pickup-to-Q502 corridor (S0-2 declared coverage); a drop over',
             '   a pickup deck, at Q502 or over the outbound entry is outside it.',
             '5. Body orientation drawn: 0.16 m along x at pickup and Q502; on the outbound dock the',
             '   recorded bodies rest yawed 90 deg (0.16 m along y).',
             '6. Not drawn: tool geometry other than the jaw centres; robot links; Q502 clamps and probe head.']
    for k, t in enumerate(notes):
        a.text(nx, ny - k * 4.2, t, fontsize=5.6 if k else 6.5, weight='bold' if k == 0 else 'normal', color=INK, va='top')

    # ================= Legend: every value with its source =================
    lx, ly = 342, 404
    a.text(lx, ly, 'VALUES USED AND THEIR SOURCES (configs/design/*.json unless stated)', fontsize=6.5, weight='bold', va='top')
    ly -= 5
    tag_title = {t: f'[{t}] {SRC[t]}  sha256 {sha(CFG / SRC[t])[:12]}' for t in SRC}
    by_tag = {}
    for t, k, val, m in used:
        by_tag.setdefault(t, []).append((k, val, m))
    lh = 2.55

    def fmtv(x):
        if isinstance(x, list):
            return '(' + ', '.join(fmtv(y) for y in x) + ')'
        if isinstance(x, float):
            return f'{x:.4g}'
        return str(x)
    seen = set()
    for t in SRC:
        if t not in by_tag:
            continue
        a.text(lx, ly, tag_title[t], fontsize=4.9, weight='bold', va='top', color=DIM)
        ly -= lh
        for k, val, m in by_tag[t]:
            if (t, k) in seen:
                continue
            seen.add((t, k))
            a.text(lx + 2, ly, f'{k} = {fmtv(val)}', fontsize=4.5, va='top', family='DejaVu Sans Mono')
            a.text(lx + 122, ly, m, fontsize=4.5, va='top', color='#444444')
            ly -= lh
        ly -= .8
    a.text(lx, ly, 'NOT IN ANY CONFIGURATION (drawn dashed grey or noted)', fontsize=5.4, weight='bold', va='top', color=NOTCFG)
    ly -= lh + .4
    for what, val, src in notcfg:
        a.text(lx + 2, ly, f'{what}: {fmtv(list(val)) if isinstance(val, tuple) else fmtv(val)}', fontsize=4.5, va='top')
        ly -= lh
        a.text(lx + 6, ly, src, fontsize=4.3, va='top', color='#555555')
        ly -= lh
    if jaw_above is not None:
        a.text(lx + 2, ly, f'measured lowest jaw centre above rim: {jaw_above:.3f} m', fontsize=4.5, va='top')
        ly -= lh
        a.text(lx + 6, ly, str(TRAY_READBACK.relative_to(ROOT)).replace('\\', '/') + ' (recorded, S0-2N acceptance)', fontsize=4.3, va='top', color='#555555')
        ly -= lh
    a.text(lx + 2, ly, f'declared but not referenced in any .py: entry_robot_clear_margin_m = {margin} (outbound_receiving_v4); not drawn.', fontsize=4.5, va='top', color=ALT)
    ly -= lh
    a.text(lx + 2, ly, 'Superseded, not drawn: robot_handling_v5 station_body_centers GOOD (0.35, 0.65) / REJECT (-0.35, 0.65) and', fontsize=4.5, va='top', color=ALT)
    ly -= lh
    a.text(lx + 6, ly, 'material_chain_v2 outbound x; runtime lanes follow outbound_receiving_v4 (recorded parking x -0.452 / 0.048).', fontsize=4.5, va='top', color=ALT)
    ly -= lh
    a.text(lx + 6, ly, f'material_chain_v2 PICK segment width 0.24 is the conveyor envelope; the belt is pickup_deck_width {pdw:.2f} (robot_transfer_v2).', fontsize=4.5, va='top', color=ALT)
    legend_bottom = ly - lh

    # ================= Title block =================
    x0, y0b, w, h = 434, 10, 150, 32
    a.add_patch(Rectangle((x0, y0b), w, h, fill=False, lw=1, ec=INK))
    for yy in (y0b + 11, y0b + 21):
        a.plot([x0, x0 + w], [yy, yy], lw=.5, c=INK)
    a.plot([x0 + 105, x0 + 105], [y0b, y0b + 21], lw=.5, c=INK)
    a.text(x0 + 2, y0b + 26.5, 'PlantArena dry packaging cell — G0 design freeze (issue #9)', fontsize=7.5, weight='bold', va='center')
    a.text(x0 + 2, y0b + 16, 'Endpoints, supports and clearances', fontsize=7, weight='bold', va='center')
    a.text(x0 + 2, y0b + 5.5, f'{ID}-01   rev {REV}   {DATE}', fontsize=6.5, va='center')
    a.text(x0 + 107, y0b + 16, 'SHEET 01 / 01   A2', fontsize=6.2, va='center')
    a.text(x0 + 107, y0b + 5.5, 'SCALES AS NOTED; m', fontsize=5.6, va='center')
    a.text(12, 11, 'Generated by setup/make_dry_cell_drawing.py from the frozen design configurations (hashes in the legend and '
           f'{ID}_rev{REV}.manifest.json). Engineering prototype drawing of the simulated cell; not vendor or as-built data.',
           fontsize=5, color='#666666')

    matplotlib.rcParams['svg.hashsalt'] = ID
    svg = out / f'{ID}_rev{REV}.svg'
    png = out / f'{ID}_rev{REV}.png'
    S.fig.savefig(svg, facecolor='white', metadata={'Date': None})
    S.fig.savefig(png, facecolor='white', dpi=150)
    plt.close(S.fig)
    svg.write_text('\n'.join(line.rstrip() for line in svg.read_text(encoding='utf-8').splitlines()) + '\n', encoding='utf-8')

    # ================= Cross-check against the recorded stage =================
    checks = []
    stage = RUN / 'packaging.usda'
    if stage.exists():
        boxes = usda_boxes(stage)

        def chk(path, centre, size, what):
            got = boxes.get(path)
            ok = got is not None and all(abs(g - e) < 1e-3 for g, e in zip(got[0] + got[1], list(centre) + list(size)))
            checks.append({'prim': path, 'what': what, 'expected_center_m': list(centre), 'expected_size_m': list(size),
                           'recorded_center_m': got[0] if got else None, 'recorded_size_m': got[1] if got else None, 'match': ok})
        for r, x in rx.items():
            for i, a0, a1 in zones:
                chk(f'World/Outbound/{r}_{i:02d}', (x, (a0 + a1) / 2, deck_z - .025), (ent_w if i == 0 else tr_w, a1 - a0, .05), f'{r} zone {i:02d}')
        chk('World/Handling/Q502Deck', (q502[0], q502[1], deck_c[2]), qdeck, 'Q502 deck')
        chk('World/DropTray/Floor', (tray_c[0], tray_c[1], tray_floor - tray_ft / 2),
            (tray_hi[0] - tray_lo[0] + 2 * tray_wt, tray_hi[1] - tray_lo[1] + 2 * tray_wt, tray_ft), 'drop tray floor (incl. walls)')
        chk('World/DropTray/WallYPlus', (tray_c[0], tray_hi[1] + tray_wt / 2, tray_floor + tray_wh / 2),
            (tray_hi[0] - tray_lo[0], tray_wt, tray_wh), 'drop tray wall +y (floor top to rim)')
        chk('World/Q502Proof/Scrap/Floor', (scrap_xy[0], scrap_xy[1], scrap_z - .01), (scrap_s[0], scrap_s[1], .02), 'scrap tray floor')
        chk('World/Q502Proof/Frame/PostPlus', (q502[0] + q_rail_x, q502[1] + post_dy, gantry_z / 2), (.04, .04, gantry_z), 'Q502 frame post +x')
        for L in 'AB':
            chk(f'World/Index_{L}', (pk[L]['index_stopper_x_m'] - .005, pick[L][1], .82), (.01, .2, .04), f'index stopper {L} (face = config x)')
            chk(f'World/Retainer_{L}', (pk[L]['independent_retainer_x_m'] - .005, pick[L][1], .82), (.01, .2, .04), f'retainer {L} (face = config x)')
        chk('World/Handling/RobotPedestal', (0, 0, base[2] / 2), (ped, ped, base[2]), 'robot pedestal (not a config value)')
    manifest = {'id': ID, 'rev': REV, 'date': DATE, 'generator': 'setup/make_dry_cell_drawing.py', 'generator_sha': sha(__file__),
                'svg': svg.name, 'png': png.name,
                'configs': {SRC[t]: sha(CFG / SRC[t]) for t in SRC},
                'documents': {k: {'path': d, 'sha256': sha(ROOT / d)} for k, d in DOCS.items()},
                'values_used': [{'config': SRC[t], 'key': k, 'value': val, 'meaning': m} for t, k, val, m in used],
                'derived': {'deck_top_z_m': round(deck_top, 6), 'tray_rim_z_m': round(rim, 6), 'dock_end_y_m': round(dock_end, 6),
                            'zones_y_m': [[i, round(a0, 6), round(a1, 6)] for i, a0, a1 in zones],
                            'storage_zones': [f'{i:02d}' for i, _, _ in storage]},
                'not_in_any_config': [{'quantity': q, 'value': list(val) if isinstance(val, tuple) else val, 'source': s} for q, val, s in notcfg],
                'measured': ({'lowest_jaw_center_above_rim_m': jaw_above, 'source': str(TRAY_READBACK.relative_to(ROOT)).replace('\\', '/')}
                             if jaw_above is not None else None),
                'declared_unused': {'outbound_receiving_v4.entry_robot_clear_margin_m': margin},
                'recorded_stage_cross_check': {'stage': str(stage.relative_to(ROOT)).replace('\\', '/') if stage.exists() else None,
                                               'stage_sha256': sha(stage) if stage.exists() else None,
                                               'all_match': all(x['match'] for x in checks) if checks else None, 'checks': checks},
                'legend_bottom_mm': round(legend_bottom, 1)}
    (out / f'{ID}_rev{REV}.manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    print('wrote', svg.relative_to(ROOT), png.relative_to(ROOT), f'cross-check {sum(x["match"] for x in checks)}/{len(checks)} match',
          f'legend bottom {legend_bottom:.1f} mm', f'jaw_above {jaw_above}')


if __name__ == '__main__':
    main()
