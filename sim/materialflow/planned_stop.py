"""Goal 2 M1 W5: the PLC-level planned stop and its twin (docs/scenarios/S1_W5_PLANNED_STOP_20261204_EN.md).

Dry part (block C): a command (sequence, command word) is applied once per sequence: stop in RUN -> STOPPING, resume in
STOPPED -> RESUMING, anything else is refused. In STOPPING and STOPPED the robot cell's ready list is withheld (no new
pick); block S blocks departures from the external boundary zones (STOPPING) or every inbound zone (STOPPED). At the end
of block C the in-flight mask is evaluated; STOPPING -> STOPPED when it is zero and the wet lines report held, RESUMING ->
RUN when they report free.

Wet part (plant programs): while the dry state is STOPPING or STOPPED, no line charges a batch or starts a CIP, and a
cooled batch waits at its release point. A line is held at wait (code 1), the release point (8) or done (10) with no
buffer discharge open (and, in gate C, its mapped head quiet).

This module holds the plan-key check, the twin's statement-order logic, the wet held condition, the wet word image and
the driver schedule. Pure Python, no plant imports.
"""
from __future__ import annotations

import math

DECLARATION = 'docs/scenarios/S1_W5_PLANNED_STOP_20261204_EN.md#design'
KEYS = ('declaration', 'stop_at_s', 'hold_s', 'stop_timeout_s')
TICKS_PER_S = 600  # dry block ticks
RUN, STOPPING, STOPPED, RESUMING = 0, 1, 2, 3
STATE_NAMES = ('RUN', 'STOPPING', 'STOPPED', 'RESUMING')
CMD_STOP, CMD_RESUME = 1, 2
# In-flight mask bits (PStopInFlight).
BIT_INBOUND, BIT_OUTBOUND, BIT_CAP, BIT_FILL, BIT_WEIGH, BIT_ROBOT = 1, 2, 4, 16, 64, 256
FILL_IN_FLIGHT = ('CLAMP', 'LOWER', 'TAIL', 'RAISE', 'UNCLAMP', 'FAULT')  # FILL waits on its dose (a wet-side term)
CAP_QUIET = ('IDLE', 'DONE')
# Wet held codes: phase + 1 (plan P phase numbers 0 wait, 7 cool at the release point, 9 done).
HELD_WAIT, HELD_RELEASE, HELD_DONE = 1, 8, 10
DRAINED_RECEIVER_KG = 0.74775 + 1.0 + 0.25  # the gate-C grant threshold, as the PLC evaluates it
# Appended wet registers (standalone numbering; the plant adds +400).
QW_ON, QW_HELD, QW_HOLD = 118, 119, 121
N_QW = 122


def check_config(key):
    """Raise ValueError unless the plan key is the declared shape; return it."""
    if not isinstance(key, dict) or tuple(sorted(key)) != tuple(sorted(KEYS)):
        raise ValueError('planned_stop must have exactly the keys ' + repr(KEYS))
    if key['declaration'] != DECLARATION:
        raise ValueError('planned_stop.declaration must be ' + DECLARATION)
    for k in KEYS[1:]:
        v = key[k]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0:
            raise ValueError(f'planned_stop.{k} must be a positive finite number')
    for k in ('stop_at_s', 'hold_s'):
        if abs(key[k] * 10 - round(key[k] * 10)) > 1e-9:
            raise ValueError(f'planned_stop.{k} must lie on the 0.1 s grid')
    if key['stop_timeout_s'] < 60:
        raise ValueError('planned_stop.stop_timeout_s must be at least 60 s')
    return key


def from_plan(plan):
    """The checked key of a plan, or None when the plan does not declare it."""
    key = (plan or {}).get('planned_stop')
    return None if key is None else check_config(key)


# ---------------------------------------------------------------- dry twin (block C / block S), PLC statement order
def new_state():
    return {'state': RUN, 'ack': 0, 'refused': 0, 'mask': 0, 'held_orders': 0}


def apply_command(st, seq, cmd):
    """Top of block C. Returns True when a new sequence was applied."""
    if seq == 0 or seq == st['ack']:
        return False
    st['ack'] = seq
    if cmd == CMD_STOP and st['state'] == RUN:
        st['state'] = STOPPING
    elif cmd == CMD_RESUME and st['state'] == STOPPED:
        st['state'] = RESUMING
    else:
        st['refused'] += 1
    return True


def withholding(st):
    return st['state'] in (STOPPING, STOPPED)


def in_flight(inbound_active, outbound_active, cap_states, fill_states, weighers, robot_busy):
    """cap_states / fill_states: two state names (lanes A, B); weighers: two (item, permit) pairs."""
    m = 0
    if inbound_active:
        m += BIT_INBOUND
    if outbound_active:
        m += BIT_OUTBOUND
    for k, s in enumerate(cap_states):
        if s not in CAP_QUIET:
            m += BIT_CAP << k
    for k, s in enumerate(fill_states):
        if s in FILL_IN_FLIGHT:
            m += BIT_FILL << k
    for k, (item, permit) in enumerate(weighers):
        if item and not permit:
            m += BIT_WEIGH << k
    if robot_busy:
        m += BIT_ROBOT
    return m


def robot_busy(cell):
    """The PLC's `CellFault <> 0 OR ((Mode <> 1 OR L.State <> IDLE OR ResetNeeded) AND Mode <> 3)` on the R2 twin
    (W5 revision R1: written without NOT over an expression, which STruC++ cannot compile)."""
    if cell._fault is not None:
        return True
    quiet = (cell.mode == 'LOAD' and cell.loading.state == 'IDLE' and not cell.inspection_reset_needed) or cell.mode == 'COMPLETE'
    return not quiet


def transition(st, wet):
    """End of block C. wet: bit 0 held, bit 1 free (PStopWet)."""
    if st['state'] == STOPPING and st['mask'] == 0 and wet & 1:
        st['state'] = STOPPED
    elif st['state'] == RESUMING and wet & 2:
        st['state'] = RUN


def gate_permits(st, permits, ext_zones, all_zones):
    """Block S override, after the station permits: permits is zone -> bool (the twin's departure permits)."""
    if st['state'] == STOPPING:
        for z in ext_zones:
            permits[z] = False
    elif st['state'] == STOPPED:
        for z in all_zones:
            permits[z] = False
    return permits


def outputs(st, wet):
    return {'PStopState': [st['state']], 'PStopAck': [st['ack']], 'PStopRefused': [st['refused']],
            'PStopInFlight': [st['mask']], 'PStopHeldOrders': [st['held_orders']], 'PStopWet': [wet]}


ZERO_OUTPUTS = {'PStopState': [0], 'PStopAck': [0], 'PStopRefused': [0], 'PStopInFlight': [0], 'PStopHeldOrders': [0],
                'PStopWet': [0]}


# ---------------------------------------------------------------- wet twin
def wet_hold(dry_state):
    """W_PHold: the wet lines hold while the dry state is STOPPING or STOPPED."""
    return dry_state in (STOPPING, STOPPED)


def set_wet_hold(recipe, hold):
    """Set RecipePLC.pstop_hold for this scan (before recipe.scan)."""
    recipe.pstop_hold = {L.line: bool(hold) for L in recipe.lines}


def head_quiet(state, receiver_kg):
    """Gate C: the mapped grant block is neither dosing (2) nor settling (4) nor a request it could grant (3)."""
    return state != 2 and state != 4 and (state != 3 or receiver_kg < 0.74775 + 1.0 + 0.25)


def held_codes(recipe, quiet=None):
    """W_PHeld1/2 after the recipe scans. quiet: line -> bool (gate C head term) or None (no head term)."""
    codes = []
    for L in sorted(recipe.lines, key=lambda x: x.line):
        hold = bool(recipe.pstop_hold and recipe.pstop_hold.get(L.line))
        code = 0
        if hold and not recipe.discharge[L.line]['open'] and (quiet is None or quiet[L.line]):
            if L.phase == 'wait':
                code = HELD_WAIT
            elif L.phase == 'done':
                code = HELD_DONE
            elif L.pheld_now:
                code = HELD_RELEASE
        codes.append(code)
    return (codes + [0, 0])[:2]


def wet_flags(codes):
    """PStopWet as written by the wet statements: bit 0 all held, bit 1 none held."""
    return int(all(c != 0 for c in codes)) + 2 * int(all(c == 0 for c in codes))


def image(codes, hold):
    return {'on': 1, 'held': list(codes), 'hold': int(bool(hold))}


def decode(qw):
    """The PLC's appended W5 wet words from a wet image read with planned_stop=True (standalone indices)."""
    return {'on': qw[QW_ON], 'held': list(qw[QW_HELD:QW_HELD + 2]), 'hold': qw[QW_HOLD]}


def compare(got, want):
    diff = {}
    for k in want:
        for j, (g, w) in enumerate(zip(got[k], want[k]) if isinstance(want[k], list) else [(got[k], want[k])]):
            if g != w:
                diff[f'planned_stop.{k}[{j}]'] = (g, w)
    return diff


def zero(got):
    return all(v == 0 for x in got.values() for v in (x if isinstance(x, list) else [x]))


# ---------------------------------------------------------------- driver schedule
class PlannedStopTimeout(RuntimeError):
    pass


class Schedule:
    """Issue stop and resume commands from the plan key, reading only the PLC's reported state.

    probe_tick (parity only): a resume command issued while RUN at the first block C at or after that tick; the PLC must
    refuse it. Sequences are numbered in issue order."""

    def __init__(self, key, probe_tick=None):
        check_config(key)
        self.key = key
        self.stop_tick = round(key['stop_at_s'] * TICKS_PER_S)
        self.hold_ticks = round(key['hold_s'] * TICKS_PER_S)
        self.timeout_ticks = round(key['stop_timeout_s'] * TICKS_PER_S)
        self.probe_tick = probe_tick
        self.seq, self.cmd = 0, 0
        self.probe_at = self.stop_issued = self.stopped_at = self.resume_issued = self.resumed_at = None
        self.events = []

    def _issue(self, tick, cmd, what):
        self.seq += 1
        self.cmd = cmd
        self.events.append({'tick': tick, 'event': what, 'seq': self.seq, 'cmd': cmd})

    def words(self, tick):
        """(PStopSeq, PStopCmd) to write into the block C transaction at this tick."""
        if self.probe_tick is not None and self.probe_at is None and tick >= self.probe_tick:
            self.probe_at = tick
            self._issue(tick, CMD_RESUME, 'probe_issued')
        elif self.stop_issued is None and tick >= self.stop_tick and (self.probe_tick is None or self.probe_at is not None):
            self.stop_issued = tick
            self._issue(tick, CMD_STOP, 'stop_issued')
        elif self.stopped_at is not None and self.resume_issued is None and tick >= self.stopped_at + self.hold_ticks:
            self.resume_issued = tick
            self._issue(tick, CMD_RESUME, 'resume_issued')
        return self.seq, self.cmd

    def observe(self, tick, state):
        """After a block C: the PLC's PStopState. Raises PlannedStopTimeout when a phase exceeds stop_timeout_s."""
        if self.stop_issued is not None and self.stopped_at is None:
            if state == STOPPED:
                self.stopped_at = tick
                self.events.append({'tick': tick, 'event': 'stopped'})
            elif tick - self.stop_issued > self.timeout_ticks:
                self.events.append({'tick': tick, 'event': 'stop_timeout'})
                raise PlannedStopTimeout(f'no STOPPED within {self.key["stop_timeout_s"]} s of the stop command')
        if self.resume_issued is not None and self.resumed_at is None:
            if state == RUN:
                self.resumed_at = tick
                self.events.append({'tick': tick, 'event': 'resumed'})
            elif tick - self.resume_issued > self.timeout_ticks:
                self.events.append({'tick': tick, 'event': 'resume_timeout'})
                raise PlannedStopTimeout(f'no RUN within {self.key["stop_timeout_s"]} s of the resume command')

    @property
    def done(self):
        return self.resumed_at is not None

    def record(self):
        return {'key': self.key, 'events': self.events, 'stop_issued': self.stop_issued, 'stopped_at': self.stopped_at,
                'resume_issued': self.resume_issued, 'resumed_at': self.resumed_at}
