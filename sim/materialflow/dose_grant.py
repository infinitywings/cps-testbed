"""Python twin of the plant PLC's DoseGrant function block (phase C2, setup/gen_plant_c2_plc.py).

Same statements in the same order, same doubles: the dry filler's feed request is granted by the wet line from the
receiver (plan P / F1 sequencer rule), held until the request drops, and metered from the head totaliser; the dose is
reported once the totaliser has been quiet for 0.5 s. States: 1 idle, 2 dose (head open), 3 wait, 4 tail.
"""
from __future__ import annotations

RECEIVER_LOW_KG = 0.74775
LANES = ('A', 'B')


class DoseGrant:
    def __init__(self):
        self.state = 1
        self.fill = 0.
        self.dones = 0
        self.last_open_tick = 0
        self.last_reported_kg = 0.
        self.start_kg = self.last_kg = self.last_move = 0.
        self.open_tick = 0

    def __call__(self, request, line_open, other_dosing, now, total, receiver_kg, tick):
        if self.state == 4:
            if total > self.last_kg + 1.0E-6:
                self.last_kg = total
                self.last_move = now
            if now - self.last_move >= 0.5:
                self.last_open_tick = self.open_tick
                self.last_reported_kg = total - self.start_kg
                self.dones += 1
                self.state = 1
        if self.state == 2 and not request:
            self.state = 4
            self.last_kg = total
            self.last_move = now
        if self.state == 3 and not request:
            self.state = 1
        if self.state in (1, 3) and request:
            if line_open and receiver_kg >= RECEIVER_LOW_KG + 1.0 * float((1 if other_dosing else 0) + 1) + 0.25:
                self.state = 2
                self.start_kg = total
                self.open_tick = tick
            else:
                self.state = 3
        self.fill = 1. if self.state == 2 else 0.

    def image(self):
        return {'state': self.state, 'fill': round(self.fill * 1000), 'dones': self.dones,
                'last_open_tick': self.last_open_tick, 'last_reported_kg': self.last_reported_kg}


class DoseTwin:
    """Both lanes of line 1, called as the plant program calls W_GA1 then W_GB1 after the recipe scan."""

    def __init__(self):
        self.lanes = {'A': DoseGrant(), 'B': DoseGrant()}

    def scan(self, tick, recipe, row, request):
        """recipe: the RecipePLC twin after this tick's scan; row: the quantized public row; request: {'A','B'} bools."""
        line = recipe.lines[0]
        line_open = line.released > 0 and line.phase != 'release' and not recipe.discharge[1]['open']
        now = float(tick) * 0.1
        receiver = row['line[1].measuredReceiverMass']
        a, b = self.lanes['A'], self.lanes['B']
        a(bool(request['A']), line_open, b.state == 2, now, row['line[1].fillA.transferredMass'], receiver, tick)
        b(bool(request['B']), line_open, a.state == 2, now, row['line[1].fillB.transferredMass'], receiver, tick)

    def compare(self, cmd, status, numbers):
        """Differences between the PLC's decoded line-1 head image and the twin (reported kg within one 2^-40 step)."""
        diff = {}
        for L, g in self.lanes.items():
            want = g.image()
            got = {'state': status['heads'][f'1{L}']['state'], 'fill': cmd[f'line1_fill_{L.lower()}'],
                   'dones': status['heads'][f'1{L}']['dones'], 'last_open_tick': numbers[f'1{L}']['last_open_tick'],
                   'last_reported_kg': numbers[f'1{L}']['last_reported_kg']}
            for k in want:
                ok = abs(got[k] - want[k]) <= 2. ** -40 if k == 'last_reported_kg' else got[k] == want[k]
                if not ok:
                    diff[f'{L}.{k}'] = (got[k], want[k])
        return diff
