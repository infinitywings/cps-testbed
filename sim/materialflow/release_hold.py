"""Goal 2 M1 W3b: the per-batch release hold and its twin (docs/scenarios/S1_W3B_PER_BATCH_JOIN_20261204_EN.md).

A line's next batch is held at its release point (cool -> release, phase 7 -> 8) until the line's receiver has drained to
the declared heel: no buffer discharge open, the line's mapped head not dosing (grant state 2) or settling (state 4), and
the public receiver mass below 0.74775 + 1.0 + 0.25 kg. A line's first batch is never held. While held, the cooled batch
stays in the reactor under the cool phase's control; charging, CIP and the next recipe's production are not held.

Changeover: the next batch is planned to blend with the declared planning heel (1.75 kg, RQ-HFIX DC1 v1) instead of the
buffer + receiver measured at its charge, which under this hold still holds the previous batch being filled.

This module holds the declared constants, the plan-key check, the hold condition in the plant program's statement order
and doubles (`update`, run before the recipe twin's scan, reading the grant twin's states of the previous scan), the twin
image of the appended wet registers and the changeover arithmetic used by reports. Pure Python, no plant imports.
"""
from __future__ import annotations

DECLARATION = 'docs/scenarios/S1_W3B_PER_BATCH_JOIN_20261204_EN.md#design'
RECEIVER_LOW_KG = 0.74775  # dose_grant.RECEIVER_LOW_KG, as written in plan P
DRAINED_RECEIVER_KG = RECEIVER_LOW_KG + 1.0 + 0.25  # the PLC's literal expression, evaluated in the same order
PLANNING_HEEL_KG = 1.75  # RQ-HFIX DC1 v1 downstream heels at the second charge: 1.731 (line 1), 1.760 (line 2)
KEY = {'declaration': DECLARATION, 'hold_point': 'cool_to_release', 'drained_receiver_kg': 1.99775,
       'planning_heel_kg': PLANNING_HEEL_KG, 'changeover': 'heel_compensated_blend'}
JOIN_RULE = 'first_batch'
GATE_C_LANE_HEADS = {'A': (1, 'A'), 'B': (2, 'B')}
SCALE = 2 ** 40
# Appended wet registers (standalone numbering; the plant adds +400 / +200).
QW_ON, QW_HOLD, QW_HELD, QW_EPISODES = 111, 112, 114, 116
QL_HEEL = 19
N_QW, N_QL = 118, 21
DOSING_STATES = (2, 4)  # dose_grant: 2 dose (head open), 4 tail (settling)


def check_config(release_hold):
    """Raise ValueError unless the plan key equals the declared constants exactly; return it."""
    if not isinstance(release_hold, dict) or release_hold != KEY:
        raise ValueError('native_line.release_hold must equal the W3b declaration exactly: ' + repr(KEY))
    if repr(DRAINED_RECEIVER_KG) != repr(KEY['drained_receiver_kg']):
        raise ValueError('Drained receiver threshold differs from the declared literal')
    return release_hold


def lane_heads(native_line):
    return {L: (int(v[0]), v[1]) for L, v in (native_line.get('lane_heads') or {}).items()}


def check_native_line(native_line):
    """Admit a native_line with the per-batch join: join rule first_batch, the declared release hold, gate C's heads.

    Returns the release-hold key, or None when the plan declares neither; raises when it declares one without the other."""
    rule, key = native_line.get('join_rule'), native_line.get('release_hold')
    if key is None and rule != JOIN_RULE:
        return None
    if rule != JOIN_RULE or key is None:
        raise ValueError('The per-batch join needs both join_rule "first_batch" and native_line.release_hold')
    check_config(key)
    if lane_heads(native_line) != GATE_C_LANE_HEADS or len(native_line.get('lines') or []) != 2:
        raise ValueError('The release hold is declared for the gate-C dual line: lane A on line 1 head A, lane B on line 2 head B')
    return key


def update(recipe, dose, heads, row):
    """Set recipe.release_hold[i] for this scan, before recipe.scan: the plant program's W_RHold1/2.

    dose: the grant twin (its lane states are those of the previous scan); heads: lane -> (line, head)."""
    for L in recipe.lines:
        i = L.line
        busy = any(dose.lanes[M].state in DOSING_STATES for M, (n, _) in heads.items() if n == i)
        drained = (not recipe.discharge[i]['open']) and not busy and row[f'line[{i}].measuredReceiverMass'] < 0.74775 + 1.0 + 0.25
        recipe.release_hold[i] = L.released > 0 and not drained


def image(recipe):
    """The twin's appended words: {'on', 'hold': [..], 'held': [..], 'episodes': [..], 'heel_q': [..]} (lines 1, 2)."""
    lines = sorted(recipe.lines, key=lambda L: L.line)
    pad = lambda xs: (xs + [0, 0])[:2]
    return {'on': 1, 'hold': pad([int(recipe.release_hold[L.line]) for L in lines]),
            'held': pad([int(L.held_now) for L in lines]), 'episodes': pad([L.held_episodes for L in lines]),
            'heel_q': pad([int(L.release_heel_kg * SCALE) for L in lines])}


def decode(qw, ql):
    """The PLC's appended words from a wet image read with release_hold=True (standalone indices)."""
    return {'on': qw[QW_ON], 'hold': qw[QW_HOLD:QW_HOLD + 2], 'held': qw[QW_HELD:QW_HELD + 2],
            'episodes': qw[QW_EPISODES:QW_EPISODES + 2], 'heel_q': ql[QL_HEEL:QL_HEEL + 2]}


def compare(got, want):
    """Differences between the PLC's appended words and the twin (heel within one 2^-40 step)."""
    diff = {}
    for k in want:
        for j, (g, w) in enumerate(zip(got[k], want[k]) if isinstance(want[k], list) else [(got[k], want[k])]):
            if (abs(g - w) > 1) if k == 'heel_q' else g != w:
                diff[f'release_hold.{k}[{j}]'] = (g, w)
    return diff


def zero(got):
    """True when every appended word is zero (programs generated without the key)."""
    return all(v == 0 for k, x in got.items() for v in (x if isinstance(x, list) else [x]))


def changeover_share(recipe_share, heel_share, batch_kg, planned_heel_kg, actual_heel_kg):
    """Receiver share after release with an actual heel, for a batch planned against planned_heel_kg.

    Planned batch share s_b = s + (s - s_heel) D_h / B; mixed share (s_b B + s_heel D_a) / (B + D_a)."""
    s_b = recipe_share + (recipe_share - heel_share) * planned_heel_kg / batch_kg
    return (s_b * batch_kg + heel_share * actual_heel_kg) / (batch_kg + actual_heel_kg)
