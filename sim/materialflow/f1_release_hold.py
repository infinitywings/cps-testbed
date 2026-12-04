"""F1-RH (docs/scenarios/S1_F1_RELEASE_HOLD_20261204_EN.md): the release-hold F1 run's controller additions and its
physical check. Pure Python, no plant imports; setup/run_native_recipe.py uses them only with --release-hold.

- hold_flags: W3b's release-hold condition for the headless F1 filler (sim.materialflow.fill_sequencer), set before each
  recipe scan. Busy means any head of the line filling or settling (the filler not idle), the gate-C clause with both
  heads of the line, because F1 fills with both heads.
- FillPacer: the declared paced filling. A line's heads may open a new package (or purge) only period_s after that
  line's last opening, until the line has been held at its release point for hold_dwell_s or has completed a held
  episode; from then on the line is unpaced.
- held_transfer: the reactor -> buffer transfer during each held interval, from the recorded rows.
"""
from __future__ import annotations

from sim.materialflow import release_hold as rh


def hold_flags(plc, fillers, seen):
    """Set plc.release_hold[line] for this scan (before plc.scan), from this tick's public row and the filler and
    discharge states of the previous scan."""
    for f in fillers:
        i = f.line
        drained = (f.idle() and not plc.discharge[i]['open']
                   and seen[f'line[{i}].measuredReceiverMass'] < rh.DRAINED_RECEIVER_KG)
        plc.release_hold[i] = plc.lines[i - 1].released > 0 and not drained


class FillPacer:
    def __init__(self, period_s, hold_dwell_s):
        if not period_s > 0 or not hold_dwell_s >= 0:
            raise ValueError('Paced filling needs period_s > 0 and hold_dwell_s >= 0')
        self.period_s, self.hold_dwell_s = float(period_s), float(hold_dwell_s)
        self.held_since = {}
        self.unpaced = {}

    def update(self, t, plc):
        """After plc.scan: note each line's held state of this scan."""
        for L in plc.lines:
            if L.held_now:
                self.held_since.setdefault(L.line, t)
            else:
                self.held_since.pop(L.line, None)
            since = self.held_since.get(L.line)
            if L.held_episodes > 0 or (since is not None and t - since >= self.hold_dwell_s - 1e-9):
                self.unpaced[L.line] = True

    def allow(self, t, filler):
        if self.unpaced.get(filler.line):
            return True
        last = next((e['time_s'] for e in reversed(filler.log) if e['event'] == 'open'), None)
        return last is None or t - last >= self.period_s - 1e-9

    def describe(self):
        return {'period_s': self.period_s, 'hold_dwell_s': self.hold_dwell_s}


def held_transfer(rows, line, start_s, end_s):
    """Increase of line[i].toBuffer.transferredMass over [start_s, end_s] in the recorded rows (None without rows)."""
    key = f'line[{line}].toBuffer.transferredMass'
    window = [float(r[key]) for r in rows if start_s - 1e-6 <= float(r['time']) <= end_s + 1e-6]
    return max(window) - window[0] if window else None
