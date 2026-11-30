"""Draw the README overview figures from one layout: the testbed boundary and its components, and the G0-G7 status.

Each figure is written twice from the same coordinates:
- docs/figures/<name>.svg, a plain SVG that GitHub renders in the README;
- <canvas dir>/project/<Board>.dc.html, an artboard for the Claude Design canvas where the figures are edited by hand
  (cards, labels and arrows are separate elements there, so each can be moved or retyped).

    python setup/make_overview_figures.py [--canvas <dir>]

Edit the layout below and rerun; the status card texts are dated and must follow docs/PLAN_NEXT_STEPS_20261109_EN.md.
"""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
FIG = ROOT / 'docs/figures'
FONT = "Inter, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif"
INK, MUTED, LINE = '#1f2933', '#52606d', '#52606d'
WET, DRY, CTRL, PLUG, CLOCK = '#2f6db5', '#2e8a57', '#a35f0f', '#6b4fa8', '#52606d'
STATUS = {'passed': ('#e7f4ec', '#2e8a57', '#1f6b41'), 'progress': ('#fdf3e1', '#b26b16', '#8a4f0c'),
          'todo': ('#f3f4f6', '#9aa5b1', '#52606d')}
AS_OF = '30 November 2026'


class Fig:
    """A figure as a list of elements; bands first, then arrows, cards and labels (paint and click order)."""

    def __init__(self, name, board, w, h, title, subtitle=None, bg='#ffffff'):
        self.name, self.board, self.w, self.h, self.bg, self.title = name, board, w, h, bg, title
        self.bands, self.arrows, self.cards, self.labels = [], [], [], []
        if subtitle is not None:
            self.text(64, 48, w - 128, title, 28, 700, INK)
            self.text(64, 92, w - 128, subtitle, 15, 400, MUTED)

    def band(self, x, y, w, h, label, fill, stroke, dashed=False, label_color=MUTED):
        self.bands.append(dict(x=x, y=y, w=w, h=h, fill=fill, stroke=stroke, dashed=dashed))
        self.text(x + 20, y + 14, w - 40, label, 13, 700, label_color, spacing=True)

    def card(self, x, y, w, h, title, lines=(), stroke=INK, fill='#ffffff', dashed=False, status=None, status_color=None,
             ink=INK, sub=MUTED):
        self.cards.append(dict(x=x, y=y, w=w, h=h, title=title, lines=list(lines), stroke=stroke, fill=fill, dashed=dashed,
                               status=status, status_color=status_color, ink=ink, sub=sub))

    def arrow(self, tail, tip, name, head=True, label=None, label_y=None):
        """A straight horizontal or vertical segment; `tip` already stops 1px short of the card it points at."""
        (x1, y1), (x2, y2) = tail, tip
        assert x1 == x2 or y1 == y2, 'segments are horizontal or vertical'
        self.arrows.append(dict(tail=tail, tip=tip, name=name, head=head))
        if label:
            if y1 == y2:  # above a horizontal segment, centred on it
                lw = 8 * len(label) + 8
                self.text(round((x1 + x2) / 2 - lw / 2), y1 - 28, lw, label, 13, 400, MUTED, center=True)
            else:  # beside a vertical segment
                self.text(x1 + 12, label_y if label_y is not None else round((y1 + y2) / 2) - 8, 8 * len(label) + 8, label, 13, 400, MUTED)

    def text(self, x, y, w, s, size, weight, color, center=False, spacing=False):
        self.labels.append(dict(x=x, y=y, w=w, s=s, size=size, weight=weight, color=color, center=center, spacing=spacing))

    # ---------------------------------------------------------------- SVG (GitHub)
    def svg(self):
        out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" viewBox="0 0 {self.w} {self.h}" '
               f'font-family="{escape(FONT)}" role="img" aria-label="{escape(self.title)}">',
               f'<defs><marker id="head" orient="auto" markerWidth="5" markerHeight="5" refX="2" refY="2" overflow="visible">'
               f'<path d="M0 0 L4 2 L0 4 Z" fill="{LINE}"/></marker></defs>',
               f'<rect x="0" y="0" width="{self.w}" height="{self.h}" fill="{self.bg}"/>']
        for b in self.bands:
            dash = ' stroke-dasharray="10 6"' if b['dashed'] else ''
            out.append(f'<rect x="{b["x"]}" y="{b["y"]}" width="{b["w"]}" height="{b["h"]}" rx="14" fill="{b["fill"]}" '
                       f'stroke="{b["stroke"]}" stroke-width="{2 if b["dashed"] else 1.2}"{dash}/>')
        for a in self.arrows:
            (x1, y1), (x2, y2) = a['tail'], a['tip']
            if a['head']:  # stop the line 4px short of the tip, under the head, as on the canvas
                n = abs(x2 - x1) + abs(y2 - y1)
                f = (n - 4) / n
                x2, y2 = x1 + (x2 - x1) * f, y1 + (y2 - y1) * f
            mark = ' marker-end="url(#head)"' if a['head'] else ''
            out.append(f'<path d="M {x1} {y1} L {x2:g} {y2:g}" fill="none" stroke="{LINE}" stroke-width="2" '
                       f'stroke-linecap="round"{mark}/>')
        for c in self.cards:
            dash = ' stroke-dasharray="6 4"' if c['dashed'] else ''
            out.append(f'<rect x="{c["x"]}" y="{c["y"]}" width="{c["w"]}" height="{c["h"]}" rx="10" fill="{c["fill"]}" '
                       f'stroke="{c["stroke"]}" stroke-width="1.5"{dash}/>')
            rows = [(t, 15, 700, c['ink'], 20) for t in c['title'].split('\n')]
            if c['status']:
                rows.append((c['status'], 12, 700, c['status_color'], 20))
            rows += [(t, 13, 400, c['sub'], 18) for t in c['lines']]
            y = c['y'] + c['h'] / 2 - sum(r[4] for r in rows) / 2
            for t, size, weight, color, lh in rows:
                y += lh
                spacing = ' letter-spacing="0.06em"' if size == 12 else ''
                out.append(f'<text x="{c["x"] + c["w"] / 2:g}" y="{y - (lh - size) / 2 - 2:g}" font-size="{size}" '
                           f'font-weight="{weight}" fill="{color}" text-anchor="middle"{spacing}>{escape(t)}</text>')
        for t in self.labels:
            anchor, x = ('middle', t['x'] + t['w'] / 2) if t['center'] else ('start', t['x'])
            spacing = ' letter-spacing="0.06em"' if t['spacing'] else ''
            out.append(f'<text x="{x:g}" y="{t["y"] + t["size"]:g}" font-size="{t["size"]}" font-weight="{t["weight"]}" '
                       f'fill="{t["color"]}" text-anchor="{anchor}"{spacing}>{escape(t["s"])}</text>')
        out.append('</svg>')
        return '\n'.join(out) + '\n'

    # ---------------------------------------------------------------- Claude Design artboard
    def dc(self):
        e = []
        for b in self.bands:
            border = f'2px dashed {b["stroke"]}' if b['dashed'] else f'1px solid {b["stroke"]}'
            e.append(f'<div style="position: absolute; left: {b["x"]}px; top: {b["y"]}px; width: {b["w"]}px; height: {b["h"]}px; '
                     f'box-sizing: border-box; background: {b["fill"]}; border: {border}; border-radius: 14px"></div>')
        for i, a in enumerate(self.arrows, 1):
            e.append(self._dc_arrow(a, i))
        for c in self.cards:
            parts = ['<br>'.join(f'<b>{escape(t)}</b>' for t in c['title'].split('\n'))]
            if c['status']:
                parts.append(f'<span style="font-size: 12px; font-weight: 700; letter-spacing: 0.06em; color: {c["status_color"]}">'
                             f'{escape(c["status"])}</span>')
            if c['lines']:
                parts.append(f'<span style="font-size: 13px; line-height: 18px; color: {c["sub"]}">'
                             + '<br>'.join(escape(t) for t in c['lines']) + '</span>')
            border = f'1.5px {"dashed" if c["dashed"] else "solid"} {c["stroke"]}'
            e.append(f'<div style="position: absolute; left: {c["x"]}px; top: {c["y"]}px; width: {c["w"]}px; height: {c["h"]}px; '
                     f'box-sizing: border-box; padding: 8px; display: flex; align-items: center; justify-content: center; '
                     f'text-align: center; font-size: 15px; line-height: 20px; color: {c["ink"]}; background: {c["fill"]}; '
                     f'border: {border}; border-radius: 10px"><span>{"<br>".join(parts)}</span></div>')
        for t in self.labels:
            extra = '; letter-spacing: 0.06em' if t['spacing'] else ''
            align = '; text-align: center' if t['center'] else ''
            e.append(f'<div style="position: absolute; left: {t["x"]}px; top: {t["y"]}px; width: {t["w"]}px; '
                     f'font-size: {t["size"]}px; line-height: {round(t["size"] * 1.25)}px; font-weight: {t["weight"]}; '
                     f'color: {t["color"]}{align}{extra}">{escape(t["s"])}</div>')
        body = '\n'.join(e)
        props = json.dumps({'$preview': {'width': self.w, 'height': self.h}})
        return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{escape(self.title)}</title>
<script src="./support.js"></script>
</head>
<body>
<x-dc>
<helmet>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;700&amp;display=swap">
<style>
body{{margin:0}}
a{{color:{WET}}}a:hover{{color:{INK}}}
</style>
</helmet>
<div style="position: relative; width: {self.w}px; height: {self.h}px; background: {self.bg}; font-family: {FONT.replace("'", "&#39;")}; color: {INK}">
{body}
</div>
</x-dc>
<script type="text/x-dc" data-dc-script data-props='{props}'>
class Component extends DCLogic {{
renderVals() {{
return {{}};
}}
}}
</script>
</body>
</html>
'''

    def _dc_arrow(self, a, i):
        (x1, y1), (x2, y2) = a['tail'], a['tip']
        h = 4 if a['head'] else 0
        if y1 == y2:
            n = abs(x2 - x1)
            left, top, w, ht = min(x1, x2), y1 - 4, n, 8
            d = f'M 0 4 L {n - h} 4' if x2 > x1 else f'M {n} 4 L {h} 4'
        else:
            n = abs(y2 - y1)
            left, top, w, ht = x1 - 4, min(y1, y2), 8, n
            d = f'M 4 0 L 4 {n - h}' if y2 > y1 else f'M 4 {n} L 4 {h}'
        access = f'role="img" aria-label="{escape(a["name"])}"' if a['name'] else 'aria-hidden="true"'
        defs = mark = ''
        if a['head']:
            mid = f'dc-arrow-head-filled-{i}'
            defs = (f'<defs><marker id="{mid}" orient="auto" markerWidth="5" markerHeight="5" refX="2" refY="2" overflow="visible">'
                    f'<path d="M0 0 L4 2 L0 4 Z" fill="{LINE}" stroke="none" style="stroke: none; fill: {LINE}; fill: context-stroke"/>'
                    f'</marker></defs>')
            mark = f' marker-end="url(#{mid})"'
        return (f'<svg {access} width="{w}" height="{ht}" viewBox="0 0 {w} {ht}" preserveAspectRatio="none" '
                f'style="position: absolute; left: {left}px; top: {top}px; width: {w}px; height: {ht}px; overflow: visible; '
                f'fill: none; stroke: {LINE}; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round">{defs}'
                f'<path d="{d}"{mark}></path></svg>')


def overview():
    f = Fig('overview', 'Main', 1280, 1240, 'PlantArena: boundary and components',
            f'What the testbed contains, what plugs into it, and where material enters and leaves. Status as of {AS_OF}.')
    # Outside, on top: the experiment layer that plugs into the testbed.
    f.band(64, 160, 1152, 176, 'OUTSIDE THE TESTBED · EXPERIMENT LAYER (PLUGS IN THROUGH VERSIONED INTERFACES, G6)',
           '#f6f3fc', '#cbbfe8', label_color='#5a3f94')
    ex = [104, 328, 552, 776, 1000]
    cards = [('Experiment runner', ['sim/runner', 'campaigns, seeds']), ('Detectors', ['GDN · MinMax']),
             ('Testers', ['Random · GA', 'Qwen LLM']), ('Faults & oracles', ['bounded faults', 'oracles O1–O3']),
             ('Readers', ['independent', 'audit_*.py'])]
    for x, (t, lines) in zip(ex, cards):
        f.card(x, 208, 176, 96, t, lines, stroke=PLUG)
    # Testbed boundary.
    f.band(64, 432, 1152, 536, 'TESTBED BOUNDARY · CAUSALLY CLOSED PLANT AND CONTROL ON ONE CLOCK', '#ffffff', INK, dashed=True,
           label_color=INK)
    # Experiment layer <-> testbed (through the band edge).
    f.arrow((192, 304), (192, 431), 'From the experiment runner into the testbed: starts and stops runs', label='runs')
    f.arrow((416, 432), (416, 305), 'From the testbed to the detectors: sensor and PLC observations', label='observations')
    f.arrow((640, 304), (640, 431), 'From the testers into the testbed: attacks on signals', label='attacks on signals')
    f.arrow((864, 304), (864, 431), 'From faults and oracles into the testbed: injected faults', label='faults')
    f.arrow((1088, 432), (1088, 305), 'From the testbed to the readers: raw traces and witnesses', label='raw traces')
    # Control layer.
    cx = [104, 384, 664, 944]
    for x, (t, lines) in zip(cx, [('Wet-line PLC', ['IEC 61131-3 · OpenPLC']), ('Dry-cell PLC', ['supervisor + dry controllers']),
                                 ('UR10 robot control', ['ROS2 Jazzy · ros2_control']), ('Protections', ['level and thermal trips'])]):
        f.card(x, 488, 232, 88, t, lines, stroke=CTRL)
        f.arrow((x + 116, 576), (x + 116, 624), None, head=False)
    f.card(104, 624, 1072, 64, 'One causal clock · lockstep coupling',
           ['OPC UA input bridge · Modbus/TCP · Zenoh · restart and epoch handling'], stroke=CLOCK, fill='#f6f7f9')
    f.arrow((356, 688), (356, 736), None, head=False)
    f.arrow((924, 688), (924, 736), None, head=False)
    # Plant.
    f.band(96, 736, 520, 200, 'WET PROCESS · OPENMODELICA 1.27.1', '#eef4fb', '#a9c3e3', label_color='#24548c')
    f.band(664, 736, 520, 200, 'DRY CHAIN · ISAAC SIM 6.2 (PHYSX)', '#eff7f2', '#a6cfb4', label_color='#1f6b41')
    wet = [(122, 'Supplies', ['finite water', 'and stock']), (294, 'Lines L1 · L2', ['mix · reactor']),
           (466, 'Buffer · dosing', ['CIP · shared', 'utilities'])]
    dry = [(690, 'Fill · cap', ['weigh check']), (862, 'UR10 cell', ['grip · Q502', 'lid proof']), (1034, 'Export dock', ['GOOD · REJECT'])]
    for x, t, lines in wet:
        f.card(x, 784, 124, 104, t, lines, stroke=WET)
    for x, t, lines in dry:
        f.card(x, 784, 124, 104, t, lines, stroke=DRY)
    f.arrow((246, 836), (293, 836), 'From supplies to lines L1 and L2')
    f.arrow((418, 836), (465, 836), 'From lines L1 and L2 to the buffer and dosing heads')
    f.arrow((590, 836), (689, 836), 'From the dosing heads into the containers at fill and cap', label='product')
    f.arrow((814, 836), (861, 836), 'From fill and cap to the UR10 cell')
    f.arrow((986, 836), (1033, 836), 'From the UR10 cell to the export dock')
    # Outside, below: where containers enter and packages leave.
    f.card(664, 1064, 176, 80, 'Empty containers', ['ingress (G2, open)'], stroke='#9aa5b1', dashed=True)
    f.card(1008, 1064, 176, 80, 'Customer collection', ['boundary sink (S0-1)'], stroke='#9aa5b1', dashed=True)
    f.arrow((752, 1064), (752, 889), 'From the empty-container supply to fill and cap', label='enter', label_y=1008)
    f.arrow((1096, 888), (1096, 1063), 'From the export dock to customer collection, after 60 s at rest', label='leave', label_y=1008)
    f.text(64, 1184, 1152, 'Dashed outline: the testbed boundary. Dashed cards: outside the boundary. Arrows: material, '
           'signal or data flow. Finite stocks, utilities and CIP are inside the plant model.', 13, 400, MUTED)
    return f


def gates():
    f = Fig('gates', 'Gates', 1280, 704, 'PlantArena completion gates G0–G7',
            f'The testbed counts as done only when all eight gates pass. Status as of {AS_OF}.')
    rows = [('G0 · Process rationale', 'progress', 'IN PROGRESS', ['S0 design fixes: 2 closed,', '2 coded, 2 open; then', 'the design freeze']),
            ('G1 · Wet loop', 'progress', 'PARTLY QUALIFIED', ['dual lines, CIP, trips pass;', 'open: concentration, mix-low', 'switch, recirculation valve']),
            ('G2 · Discrete loop', 'progress', 'PARTLY QUALIFIED', ['fill → robot → export passes;', 'open: container ingress,', 'dock sink, filled grip']),
            ('G3 · Control and clock', 'passed', 'PASSED', ['PLC + ROS2 (R1–R4),', 'restart (C1–C3), one clock', '(Gate C, 19 November)']),
            ('G4 · Sustained operation', 'todo', 'NOT STARTED', ['S1 campaigns at', '18.5 packages per hour']),
            ('G5 · Faults and recovery', 'todo', 'NOT STARTED', ['S2 fault matrix with', 'matched references']),
            ('G6 · Interfaces', 'todo', 'NOT STARTED', ['versioned contracts for', 'controller, detector, threat']),
            ('G7 · Reproducible evidence', 'todo', 'NOT STARTED', ['frozen identities, recordings,', 'Linux replication (L1–L4)'])]
    for i, (t, kind, status, lines) in enumerate(rows):
        fill, stroke, ink = STATUS[kind]
        f.card(72 + (i % 4) * 296, 160 + (i // 4) * 208, 248, 168, t, lines, stroke=stroke, fill=fill, status=status, status_color=ink)
    for x, kind, word in [(72, 'passed', 'Passed'), (272, 'progress', 'In progress'), (472, 'todo', 'Not started')]:
        fill, stroke, ink = STATUS[kind]
        f.card(x, 592, 152, 48, word, stroke=stroke, fill=fill)
    f.text(672, 596, 536, 'Stress tests Q1 (faults) and Q2 (attacks) ran on the qualified slice;', 13, 400, MUTED)
    f.text(672, 616, 536, 'they are exploratory and not gate evidence.', 13, 400, MUTED)
    return f


def banner():
    """The README banner: the name, one line on what it is, and the four parts of the testbed."""
    f = Fig('banner', 'Banner', 1280, 344, 'PlantArena', bg='#14202b')
    f.text(64, 72, 640, 'PlantArena', 72, 700, '#ffffff')
    f.text(64, 176, 720, 'A physically closed factory testbed for evaluating', 24, 400, '#d5dee6')
    f.text(64, 208, 720, 'anomaly detectors and attackers on industrial control.', 24, 400, '#d5dee6')
    f.text(64, 264, 720, 'Research preview · gate G3 passed · G0–G2 in progress · G4–G7 open', 15, 400, '#93a7b8')
    for i, (t, sub, col) in enumerate([('Wet process', 'OpenModelica', '#6aa5e8'), ('Dry chain and robot', 'Isaac Sim · UR10', '#5cc08a'),
                                       ('Control', 'OpenPLC (IEC 61131-3) · ROS 2', '#e3a557'),
                                       ('One causal clock', 'lockstep bridges', '#a9b6c3')]):
        f.card(880, 52 + i * 64, 336, 48, t, [sub], stroke=col, fill='#1c2c3a', ink='#ffffff', sub='#b8c6d2')
    return f


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--canvas', type=Path, help='also write the Claude Design canvas files under this folder')
    args = ap.parse_args()
    figs = [overview(), gates(), banner()]
    FIG.mkdir(parents=True, exist_ok=True)
    for f in figs:
        (FIG / f'{f.name}.svg').write_text(f.svg(), encoding='utf-8')
        print('wrote', FIG / f'{f.name}.svg')
    if args.canvas:
        proj = args.canvas / 'project'
        proj.mkdir(parents=True, exist_ok=True)
        boards, order, x = {}, [], 0
        for f in figs:
            path = f'{f.board}.dc.html'
            (proj / path).write_text(f.dc(), encoding='utf-8')
            boards[path] = {'x': x, 'y': 0, 'w': f.w, 'h': f.h, 'title': f.title}
            order.append(path)
            x += f.w + 80
        now = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        index = {'v': 3, 'createdOnFiles': {'v': 1, 'at': now}, 'title': 'CPS testbed overview diagrams',
                 'launch': {'view': 'canvas'}, 'pages': [], 'boards': boards, 'order': order, 'notes': {}, 'designSystems': []}
        (proj / 'canvas.json').write_text(json.dumps(index, indent=1) + '\n', encoding='utf-8')
        print('wrote canvas files under', proj)


if __name__ == '__main__':
    main()
