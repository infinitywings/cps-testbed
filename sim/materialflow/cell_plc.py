"""Robot-cell supervisor on the IEC PLC (sub-phase R2): codes, register map, twin witness and Modbus client.

The PLC program is plc/robot_cell/RobotCellControl.st. It holds CellControl (InspectHandlingControl + UnloadControl +
order sequencing), ProofControl (Q502) and the cycle driver's cell glue. OutboundControl and the inbound transport
endpoint stay in Python and remain the receiving parties of the cell's sequenced messages (declared in
docs/PLAN_NEXT_STEPS_20261109_EN.md, R2a).

This module holds protocol and witness work only:
- identities, state names, tokens and fault reasons <-> integer codes;
- the input image (2^-40 fixed point, as in plan P) and its dequantized twin view;
- `CellTwin`: the unchanged Python controllers plus the driver glue copied from native_robot_cycle.py, fed the
  dequantized image; its encoded outputs must equal the PLC's on every scan;
- the decoded PLC outputs -> the exact command dicts and messages the Python controllers would have produced;
- the Modbus/TCP client (direct, or through the WSL stdio relay) and the in-distro runtime owner.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import re
import shutil
import socket
import struct
import subprocess
import time

ROOT = Path(__file__).resolve().parents[2]
SCALE = 2 ** 40
INV = 2.0 ** -40  # the PLC multiplies by 9.094947017729282E-13, the same double
PORT = 15204
EPOCH = 1

# Handling-side state names (loading, unloading and cell). Codes are 1-based positions.
STATES = ('HOME', 'IDLE', 'PICK_HOVER', 'PICK_LOW', 'CLOSE', 'PICK_CONTACT', 'PICK_CLEAR', 'Q_HOVER', 'Q_LOW', 'SOFT_Q',
          'OPEN_Q', 'Q_RETRACT', 'HOLD_Q', 'Q_SAFE', 'WAIT_PROOF', 'FAULT',
          'U_Q_HOVER', 'U_Q_LOW', 'U_CLOSE', 'U_BIND', 'U_COMMIT', 'U_Q_CONTACT', 'U_Q_CLEAR', 'U_DEPART', 'U_OUT_HOVER',
          'U_OUT_LOW', 'U_SOFT', 'U_OPEN', 'U_OUT_RETRACT', 'U_OUT_CLEAR', 'U_OUT_SAFE', 'U_WAIT_RECEIPT', 'DONE',
          'FAULT_HELD', 'ORDERS_COMPLETE')
PROOF_STATES = ('IDLE', 'CLAMP', 'DOCK', 'LOWER', 'HOOK', 'SEEK', 'PROOF', 'FINE_HOME', 'UNHOOK', 'RAISE', 'PARK',
                'UNCLAMP', 'READY_UNLOAD', 'FAULT_HELD', 'SCRAP_LIFT', 'SCRAP_TRAVEL', 'SCRAP_LOWER', 'SCRAP_RELEASE',
                'SCRAP_RAISE')
# Endpoint denial reasons (receiving.py, transfers.SequencedCommands, handling.HandlingDryChain); 'unknown' when absent.
REASONS = ('unknown', 'invalid_route_or_stale_scan', 'invalid_reported_mass', 'entry_unavailable',
           'original_body_already_in_outbound', 'entry_transport_busy', 'delivery_identity_conflict',
           'unknown_robot_operation', 'invalid_or_stale_envelope', 'sequence_payload_conflict', 'out_of_order',
           'execution_uncertain', 'dock_full')  # S1 W1: dock_full (13), receiving.py boundary back-pressure
# Handling faults: (code, needs state, needs reason)
FAULTS = {1: 'phase_timeout:', 2: 'inspection_body_identity_mismatch', 3: 'unqualified_inspection_verdict',
          4: 'transport_receipt_denied:', 5: 'fixture_not_clear_for_pickup', 6: 'receiver_binding_denied:',
          7: 'plc_safe_latch', 8: 'dock_full_hold_timeout'}  # S1 W1: 8, unloading.py S0-1N hold timeout
PROOF_REASONS = ('robot_intrusion_or_lost_body_tag', 'insufficient_or_invalid_supported_mass',
                 'lid_tag_missing_or_outside_fixture_domain', 'body_tag_outside_fixture_alignment_travel',
                 'body_moved_or_support_lost', 'lid_relative_separation', 'fine_axis_hardstop', 'measured_contact_proof',
                 'retained_lid_outside_seated_domain')  # S1 W1: 9, Q502 v9 (q502.py)
VERDICTS = ('PASS', 'REJECT', 'INDETERMINATE')
GRIP = ('OPEN', 'HOLD', 'SOFT')
FINE = ('HOME', 'SEEK', 'FORCE', 'HOLD')
LANES = ('A', 'B')
ROUTES = ('GOOD', 'REJECT')
IN_OPS = ('declare_pick', 'robot_received')
OUT_OPS = ('reserve_original_body', 'commit_robot_delivery')
MODES = ('LOAD', 'UNLOAD', 'COMPLETE')
OWNERS = ('Q502', 'ROBOT', 'ROUTE')  # unloading reported owner of its item; ROUTE = '<route>_00'

N_IW, N_IL, N_QW, N_QL = 32, 30, 64, 24
IMAGE_REGS = N_IW + 4 * N_IL
QW_BASE, QL_BASE = 256, 512
MAX_READY = MAX_CLAIMED = 4


class ImageRefused(ValueError):
    """The adapter cannot represent this plant image in the frozen register map; the run must hold, not guess."""


def code(table, name, *, none=0):
    if name is None:
        return none
    if name not in table:
        raise ImageRefused(f'no code for {name!r}')
    return table.index(name) + 1


def name(table, value):
    return None if value == 0 else table[value - 1]


_ITEM = re.compile(r'^([AB])(\d{3})$')


def item_code(item):
    if item is None:
        return 0
    m = _ITEM.match(item) if isinstance(item, str) else None
    if not m or m.group(2) == '999':  # index 999 would read as the next lane in the PLC's integer division
        raise ImageRefused(f'unsupported identity {item!r}')
    return 1000 * (LANES.index(m.group(1)) + 1) + int(m.group(2)) + 1


def item_name(c):
    if c == 0:
        return None
    lane, n = divmod(c - 1, 1000)
    return f'{LANES[lane - 1]}{n:03d}'


def lid_code(lid):
    if lid is None:
        return 0
    if not isinstance(lid, str) or not lid.startswith('L'):
        raise ImageRefused(f'unsupported lid identity {lid!r}')
    return item_code(lid[1:])


def lid_name(c):
    return None if c == 0 else 'L' + item_name(c)


def quantize(x):
    n = round(float(x) * SCALE)
    if abs(n) >= 2 ** 53:
        raise ImageRefused(f'measurement {x!r} outside the exact fixed-point range')
    return n


def dequantize(n):
    return n * INV


def iec_round(y):
    """std::round (half away from zero), as STruC++ LREAL_TO_LINT."""
    f = math.floor(y)
    d = y - f
    if y >= 0:
        return int(f) + (1 if d >= .5 else 0)
    return int(f) + (1 if d > .5 else 0)


def out_fixed(x):
    return iec_round(x * float(SCALE))


def token_code(token):
    if token == '':
        return (0, 0, 0)
    if token == 'CELL_HOLD':
        return (3, 0, 0)
    parts = token.split(':') if isinstance(token, str) else []
    if len(parts) == 2:
        return (1, code(STATES, parts[0]), 0 if parts[1] == 'startup' else item_code(parts[1]))
    if len(parts) == 3 and parts[1] == 'unload':
        return (2, code(STATES, parts[0]), 0 if parts[2] == 'idle' else item_code(parts[2]))
    raise ImageRefused(f'unsupported motion token {token!r}')


def token_name(kind, state, item):
    if kind == 0:
        return ''
    if kind == 3:
        return 'CELL_HOLD'
    s = name(STATES, state)
    if kind == 1:
        return s + ':' + (item_name(item) if item else 'startup')
    return s + ':unload:' + (item_name(item) if item else 'idle')


def fault_code(reason):
    if reason is None:
        return (0, 0, 0)
    for c, text in FAULTS.items():
        if text.endswith(':') and reason.startswith(text):
            rest = reason[len(text):]
            if c == 1:
                return (c, code(STATES, rest), 0)
            return (c, 0, code(REASONS, rest))
        if reason == text:
            return (c, 0, 0)
    raise ImageRefused(f'unsupported fault {reason!r}')


def fault_name(c, state, reason):
    if c == 0:
        return None
    text = FAULTS[c]
    if c == 1:
        return text + name(STATES, state)
    if c in (4, 6):
        return text + name(REASONS, reason)
    return text


def proof_reason_code(reason):
    if reason is None:
        return 0
    for prefix, base in (('phase_timeout:', 100), ('reject_recovery_timeout:', 200)):
        if reason.startswith(prefix):
            return base + code(PROOF_STATES, reason[len(prefix):])
    return code(PROOF_REASONS, reason)


def proof_reason_name(c):
    if c == 0:
        return None
    if c > 200:
        return 'reject_recovery_timeout:' + PROOF_STATES[c - 201]
    if c > 100:
        return 'phase_timeout:' + PROOF_STATES[c - 101]
    return PROOF_REASONS[c - 1]


# ----------------------------------------------------------------------------------------------------- input image
IW_FIELDS = ('req', 'flags', 'tok_kind', 'tok_state', 'tok_item', 'q_tag', 'body_tag', 'lid_tag', 'scrap_count',
             'entry_tag_good', 'entry_tag_reject', 'n_ready', 'ready1', 'ready2', 'ready3', 'ready4',
             'claimed1', 'claimed2', 'claimed3', 'claimed4', 'out_reply_seq', 'out_reply_accepted', 'out_reply_reason',
             'out_reply_epoch', 'in_reply_seq', 'in_reply_accepted', 'in_reply_reason', 'n_out_replies', 'n_in_replies')
IL_FIELDS = ('tick', 'gross1', 'gross2', 'gross3', 'gross4', 'grip_load', 'q_load', 'body_x', 'body_y', 'body_z',
             'body_speed', 'deck_load', 'lid_rel_z', 'lid_gap', 'clamp_contact1', 'clamp_contact2', 'clamp_stroke1',
             'clamp_stroke2', 'gantry_y', 'coarse_z', 'fine_z', 'fine_velocity', 'hook_stroke1', 'hook_stroke2',
             'lid_pull', 'lid_x', 'lid_y', 'lid_z', 'entry_load_good', 'entry_load_reject')
FLAG_BITS = ('motion_done', 'jaws_closed', 'jaws_open', 'source_clear', 'q_ready', 'q_stopped', 'robot_clear',
             'lid_position_present', 'good_robot_clear', 'good_gripper_released', 'good_stopped',
             'reject_robot_clear', 'reject_gripper_released', 'reject_stopped')
assert len(IW_FIELDS) <= N_IW and len(IL_FIELDS) == N_IL and len(FLAG_BITS) <= 16


def _reply_fields(replies, prefix):
    if len(replies) > 1:
        raise ImageRefused(f'more than one {prefix} reply in one scan')
    if not replies:
        return {prefix + '_seq': 0, prefix + '_accepted': 0, prefix + '_reason': 0}
    r = replies[0]
    accepted = r.get('accepted') is True
    return {prefix + '_seq': r['sequence'], prefix + '_accepted': int(accepted),
            prefix + '_reason': 0 if accepted else code(REASONS, r.get('reason', 'unknown'))}


def build_inputs(tick, hi, proof_image, entries, claimed_items, outbound_replies, inbound_replies):
    """Plant/bus image of one scan -> named integers (the only things the PLC and the twin are given)."""
    if len(hi.ready_bodies) > MAX_READY or len(claimed_items) > MAX_CLAIMED:
        raise ImageRefused('ready or claimed slots exceeded')
    if any(not math.isfinite(v) for v in (hi.grip_load_kg, hi.q_load_kg)):
        raise ImageRefused('nonfinite handling instrument')
    g, r = entries['GOOD'], entries['REJECT']
    bits = dict(motion_done=hi.motion_done, jaws_closed=hi.jaws_closed, jaws_open=hi.jaws_open,
                source_clear=hi.source_clear, q_ready=hi.q_ready, q_stopped=hi.q_stopped,
                robot_clear=proof_image.robot_clear, lid_position_present=proof_image.lid_position_m is not None,
                good_robot_clear=g.robot_clear, good_gripper_released=g.gripper_released, good_stopped=g.stopped,
                reject_robot_clear=r.robot_clear, reject_gripper_released=r.gripper_released, reject_stopped=r.stopped)
    kind, tstate, titem = token_code(hi.motion_token)
    v = {'flags': sum(1 << i for i, k in enumerate(FLAG_BITS) if bits[k]), 'tok_kind': kind, 'tok_state': tstate,
         'tok_item': titem, 'q_tag': item_code(hi.q_tag), 'body_tag': item_code(proof_image.body_tag),
         'lid_tag': lid_code(proof_image.lid_tag), 'scrap_count': proof_image.scrap_count,
         'entry_tag_good': item_code(g.tag), 'entry_tag_reject': item_code(r.tag), 'n_ready': len(hi.ready_bodies),
         'out_reply_epoch': outbound_replies[0].get('epoch', 0) if outbound_replies else 0,
         'n_out_replies': len(outbound_replies), 'n_in_replies': len(inbound_replies), 'tick': tick}
    if not 0 <= proof_image.scrap_count < 65536:
        raise ImageRefused('scrap count outside the register range')
    for i in range(MAX_READY):
        body = hi.ready_bodies[i] if i < len(hi.ready_bodies) else None
        if body is not None and item_code(body.item_id) // 1000 != LANES.index(body.lane) + 1:
            raise ImageRefused('ready body lane does not match its identity')
        v[f'ready{i + 1}'] = item_code(body.item_id) if body else 0
        v[f'gross{i + 1}'] = quantize(body.gross_kg) if body else 0
    claimed = sorted(item_code(c) for c in claimed_items)
    for i in range(MAX_CLAIMED):
        v[f'claimed{i + 1}'] = claimed[i] if i < len(claimed) else 0
    v.update(_reply_fields(outbound_replies, 'out_reply'))
    v.update(_reply_fields(inbound_replies, 'in_reply'))
    lid = proof_image.lid_position_m or (0., 0., 0.)
    floats = dict(grip_load=hi.grip_load_kg, q_load=hi.q_load_kg, body_x=proof_image.body_position_m[0],
                  body_y=proof_image.body_position_m[1], body_z=proof_image.body_position_m[2],
                  body_speed=proof_image.body_speed_m_s, deck_load=proof_image.deck_load_kg,
                  lid_rel_z=proof_image.lid_relative_z_m, lid_gap=proof_image.lid_gap_m,
                  clamp_contact1=proof_image.clamp_contact_N[0], clamp_contact2=proof_image.clamp_contact_N[1],
                  clamp_stroke1=proof_image.clamp_strokes_m[0], clamp_stroke2=proof_image.clamp_strokes_m[1],
                  gantry_y=proof_image.gantry_y_m, coarse_z=proof_image.coarse_z_m, fine_z=proof_image.fine_z_m,
                  fine_velocity=proof_image.fine_velocity_m_s, hook_stroke1=proof_image.hook_strokes_m[0],
                  hook_stroke2=proof_image.hook_strokes_m[1], lid_pull=proof_image.lid_pull_N,
                  lid_x=lid[0], lid_y=lid[1], lid_z=lid[2], entry_load_good=g.load_kg, entry_load_reject=r.load_kg)
    v.update({k: quantize(x) for k, x in floats.items()})
    return v


def twin_view(v):
    """Named integers -> the typed Python images the unchanged controllers take (dequantized)."""
    from sim.materialflow.handling import HandlingImage, ReadyBody
    from sim.materialflow.q502 import ProofImage
    from sim.materialflow.receiving import EntryReading
    bit = lambda k: bool(v['flags'] >> FLAG_BITS.index(k) & 1)
    d = lambda k: dequantize(v[k])
    ready = tuple(ReadyBody(item_name(v[f'ready{i}']), item_name(v[f'ready{i}'])[0], d(f'gross{i}'))
                  for i in range(1, v['n_ready'] + 1))
    hi = HandlingImage(ready_bodies=ready, motion_token=token_name(v['tok_kind'], v['tok_state'], v['tok_item']),
                       motion_done=bit('motion_done'), jaws_closed=bit('jaws_closed'), jaws_open=bit('jaws_open'),
                       grip_load_kg=d('grip_load'), source_clear=bit('source_clear'), q_tag=item_name(v['q_tag']),
                       q_ready=bit('q_ready'), q_load_kg=d('q_load'), q_stopped=bit('q_stopped'))
    proof = ProofImage(body_tag=item_name(v['body_tag']), lid_tag=lid_name(v['lid_tag']), robot_clear=bit('robot_clear'),
                       body_position_m=(d('body_x'), d('body_y'), d('body_z')), body_speed_m_s=d('body_speed'),
                       deck_load_kg=d('deck_load'), lid_relative_z_m=d('lid_rel_z'), lid_gap_m=d('lid_gap'),
                       clamp_contact_N=(d('clamp_contact1'), d('clamp_contact2')),
                       clamp_strokes_m=(d('clamp_stroke1'), d('clamp_stroke2')), gantry_y_m=d('gantry_y'),
                       coarse_z_m=d('coarse_z'), fine_z_m=d('fine_z'), fine_velocity_m_s=d('fine_velocity'),
                       hook_strokes_m=(d('hook_stroke1'), d('hook_stroke2')), lid_pull_N=d('lid_pull'),
                       scrap_count=v['scrap_count'],
                       lid_position_m=(d('lid_x'), d('lid_y'), d('lid_z')) if bit('lid_position_present') else None)
    entries = {route: EntryReading(tag=item_name(v['entry_tag_' + route.lower()]), load_kg=d('entry_load_' + route.lower()),
                                   robot_clear=bit(route.lower() + '_robot_clear'),
                                   gripper_released=bit(route.lower() + '_gripper_released'),
                                   stopped=bit(route.lower() + '_stopped')) for route in ROUTES}
    claimed = {item_name(v[f'claimed{i}']) for i in range(1, MAX_CLAIMED + 1) if v[f'claimed{i}']}
    out = [] if not v['n_out_replies'] else [
        {'accepted': bool(v['out_reply_accepted']), 'epoch': v['out_reply_epoch'], 'sequence': v['out_reply_seq'],
         **({} if v['out_reply_accepted'] else {'reason': name(REASONS, v['out_reply_reason'])})}]
    inbound = [] if not v['n_in_replies'] else [
        {'accepted': bool(v['in_reply_accepted']), 'sequence': v['in_reply_seq'],
         **({} if v['in_reply_accepted'] else {'reason': name(REASONS, v['in_reply_reason'])})}]
    return hi, proof, entries, claimed, out, inbound


def registers(v, seq):
    iw = [v.get(k, 0) for k in IW_FIELDS] + [0] * (N_IW - len(IW_FIELDS))
    iw[0] = seq
    if any(not 0 <= x < 65536 for x in iw):
        raise ImageRefused('word outside the register range')
    regs = list(iw)
    for k in IL_FIELDS:
        regs += list(struct.unpack('>4H', struct.pack('>q', v[k])))
    return regs


# ---------------------------------------------------------------------------------------------- output image
QW_FIELDS = ('ack', 'safe_latched', 'clock_fault', 'mode', 'cmd_state', 'cmd_item', 'cmd_lane', 'cmd_route',
             'cmd_motion', 'tok_kind', 'tok_state', 'tok_item', 'grip_mode', 'fault_code', 'fault_state',
             'fault_reason', 'proof_bits', 'fine_mode', 'proof_state', 'pad19', 'in_seq', 'in_op', 'in_item', 'in_lane',
             'in_job', 'out_seq', 'out_op', 'out_item', 'out_route', 'pad29', 'load_state', 'load_item', 'load_lane',
             'jobs', 'load_sequence', 'q502_active', 'target', 'next_lane', 'reset_needed', 'n_completed',
             'completed1', 'completed2', 'completed3', 'completed4', 'next_sequence', 'unload_state', 'unload_item',
             'unload_route', 'unload_sequence', 'awaiting_seq', 'awaiting_op', 'unload_owner', 'proof_item',
             'proof_lid', 'verdict', 'proof_reason', 'hold_samples', 'scrap_reserved', 'scrap_before', 'proof_resets',
             'cell_fault_code', 'cell_fault_state', 'cell_fault_reason', 'load_fault_code')
QL_FIELDS = ('tick_echo', 'gantry_target', 'pull_target', 'out_gross', 'load_mass', 'proof_gross', 'force_min',
             'force_max', 'max_rel', 'qualified_since', 'proof_since', 'load_state_since', 'unload_state_since',
             'proof_state_since', 'load_since', 'unload_stable_since', 'proof_stable_since', 'scrap_since',
             'baseline_lid_z', 'baseline_x', 'baseline_y', 'baseline_z', 'load_fault_state', 'load_fault_reason')
PROOF_BITS = ('clamp_close', 'gantry_dock', 'coarse_lower', 'hooks_close', 'hold_all', 'coarse_z_target')
assert len(QW_FIELDS) == N_QW and len(QL_FIELDS) == N_QL
COMPARED_QW = tuple(k for k in QW_FIELDS if k not in ('ack', 'safe_latched', 'clock_fault', 'pad19', 'pad29'))
COMPARED_QL = tuple(k for k in QL_FIELDS if k != 'tick_echo')


def decode(qw, ql):
    out = dict(zip(QW_FIELDS, qw))
    out.update(zip(QL_FIELDS, ql))
    return out


def _tick(t):
    return -1 if t is None else t


def encode_twin(twin, command, proof_command, inbound, outbound, tick, completed_ring=False):
    """The twin's controllers after one scan -> the output image the PLC must produce.

    `completed_ring` (S1 W4, the dry-line program only): the completed orders are a ring of 4 with a running count, as
    gen_dry_plc patches the lifted R2 statements; the standalone R2 program refuses a fifth order."""
    cell, load, proof = twin.cell, twin.cell.loading, twin.proof
    unl = cell.unloading
    if len(inbound) > 1 or len(outbound) > 1:
        raise ImageRefused('more than one message of a kind in one scan')
    kind, tstate, titem = token_code(command['motion_token'])
    fc, fs, fr = fault_code(command['fault'])
    cfc, cfs, cfr = fault_code(cell._fault)
    lfc, lfs, lfr = fault_code(load.fault_reason)
    v = {'mode': code(MODES, cell.mode), 'cmd_state': code(STATES, command['state']),
         'cmd_item': item_code(command['item_id']), 'cmd_lane': code(LANES, command['lane']),
         'cmd_route': code(ROUTES, command['route']) if 'route' in command else 0,
         'cmd_motion': code(STATES, command['motion']), 'tok_kind': kind, 'tok_state': tstate, 'tok_item': titem,
         'grip_mode': code(GRIP, command['grip_mode']), 'fault_code': fc, 'fault_state': fs, 'fault_reason': fr,
         'proof_bits': sum(1 << i for i, k in enumerate(PROOF_BITS)
                           if (proof_command['coarse_z_target_m'] is not None if k == 'coarse_z_target' else proof_command[k])),
         'fine_mode': code(FINE, proof_command['fine_mode']), 'proof_state': code(PROOF_STATES, proof_command['state']),
         'gantry_target': out_fixed(proof_command['gantry_y_target_m']), 'pull_target': out_fixed(proof_command['pull_target_N'])}
    m = inbound[0] if inbound else None
    v.update(in_seq=m['sequence'] if m else 0, in_op=code(IN_OPS, m['operation']) if m else 0,
             in_item=item_code(m['payload']['item_id']) if m else 0,
             in_lane=code(LANES, m['payload']['source'][len('PICK_'):]) if m else 0,
             in_job=int(m['payload']['transfer_id'].split('_')[1]) if m else 0)
    r = outbound[0] if outbound else None
    v.update(out_seq=r['sequence'] if r else 0, out_op=code(OUT_OPS, r['operation']) if r else 0,
             out_item=item_code(r['payload']['item_id']) if r else 0, out_route=code(ROUTES, r['payload']['route']) if r else 0,
             out_gross=out_fixed(r['payload']['gross_kg']) if r else 0)
    completed = [item_code(c) for c in cell.completed]
    n_completed = len(completed)
    if completed_ring:
        ring = [0] * 4
        for j, c in enumerate(completed):
            ring[j % 4] = c
        completed = ring
    elif len(completed) > 4:
        raise ImageRefused('more than four completed orders')
    v.update(load_state=code(STATES, load.state), load_item=item_code(load.item), load_lane=code(LANES, load.lane),
             jobs=load.jobs, load_sequence=load.sequence, q502_active=int(bool(load.receiver.by_item)),
             target=item_code(load.plan['target_body_id']), next_lane=code(LANES, cell.next_lane),
             reset_needed=int(cell.inspection_reset_needed), n_completed=n_completed,
             next_sequence=cell.next_sequence, load_mass=out_fixed(load.mass) if load.mass is not None else 0,
             load_state_since=load.state_since, load_since=_tick(load.since),
             cell_fault_code=cfc, cell_fault_state=cfs, cell_fault_reason=cfr, load_fault_code=lfc,
             load_fault_state=lfs, load_fault_reason=lfr)
    for i in range(4):
        v[f'completed{i + 1}'] = completed[i] if i < len(completed) else 0
    owner = 0
    if unl and unl.item:
        o = unl.reported_owner.get(unl.item)
        owner = 1 if o == 'Q502' else 2 if o == 'ROBOT' else 3 if o == unl.route + '_00' else 0
    v.update(unload_state=code(STATES, unl.state) if unl else 0, unload_item=item_code(unl.item) if unl else 0,
             unload_route=code(ROUTES, unl.route) if unl else 0, unload_sequence=unl.sequence if unl else 0,
             awaiting_seq=unl.awaiting['sequence'] if unl and unl.awaiting else 0,
             awaiting_op=code(OUT_OPS, unl.awaiting['operation']) if unl and unl.awaiting else 0, unload_owner=owner,
             unload_state_since=unl.state_since if unl else 0, unload_stable_since=_tick(unl.stable_since) if unl else -1)
    held = proof.hold_samples > 0
    v.update(proof_item=item_code(proof.item), proof_lid=lid_code(proof.lid), verdict=code(VERDICTS, proof.verdict),
             proof_reason=proof_reason_code(proof.reason), hold_samples=proof.hold_samples,
             scrap_reserved=int(proof.scrap_reserved), scrap_before=0 if proof.scrap_before is None else proof.scrap_before + 1,
             proof_resets=twin.proof_resets, proof_gross=out_fixed(proof.gross) if proof.gross is not None else 0,
             force_min=out_fixed(proof.force_range[0]) if held else 0, force_max=out_fixed(proof.force_range[1]) if held else 0,
             max_rel=out_fixed(proof.maximum_relative_motion), qualified_since=_tick(proof.qualified_since),
             proof_since=_tick(proof.proof_since), proof_state_since=proof.state_since,
             proof_stable_since=_tick(proof.stable_since), scrap_since=_tick(proof.scrap_since),
             baseline_lid_z=out_fixed(proof.baseline[1]) if proof.baseline else 0,
             baseline_x=out_fixed(proof.baseline[0][0]) if proof.baseline else 0,
             baseline_y=out_fixed(proof.baseline[0][1]) if proof.baseline else 0,
             baseline_z=out_fixed(proof.baseline[0][2]) if proof.baseline else 0)
    return v


def commands(o, tick, proof_plan):
    """Decoded PLC image -> the exact handling command, Q502 command and messages the Python controllers produce."""
    item = item_name(o['cmd_item'])
    cmd = {'state': name(STATES, o['cmd_state']), 'item_id': item, 'lane': name(LANES, o['cmd_lane'])}
    if o['cmd_route']:
        cmd['route'] = name(ROUTES, o['cmd_route'])
    cmd.update(motion=name(STATES, o['cmd_motion']), motion_token=token_name(o['tok_kind'], o['tok_state'], o['tok_item']),
               grip_mode=name(GRIP, o['grip_mode']), fault=fault_name(o['fault_code'], o['fault_state'], o['fault_reason']))
    bits = {k: bool(o['proof_bits'] >> i & 1) for i, k in enumerate(PROOF_BITS)}
    proof = {'clamp_close': bits['clamp_close'], 'gantry_dock': bits['gantry_dock'], 'coarse_lower': bits['coarse_lower'],
             'gantry_y_target_m': dequantize(o['gantry_target']), 'hooks_close': bits['hooks_close'],
             'fine_mode': name(FINE, o['fine_mode']), 'pull_target_N': dequantize(o['pull_target']),
             'hold_all': bits['hold_all'], 'state': name(PROOF_STATES, o['proof_state']),
             'coarse_z_target_m': proof_plan['scrap_release_coarse_z_m'] if bits['coarse_z_target'] else None}
    inbound = []
    if o['in_seq']:
        it, lane = item_name(o['in_item']), name(LANES, o['in_lane'])
        inbound.append({'epoch': EPOCH, 'sequence': o['in_seq'], 'operation': name(IN_OPS, o['in_op']),
                        'payload': {'item_id': it, 'source': 'PICK_' + lane, 'receiver': 'ROBOT',
                                    'transfer_id': f"grip_{o['in_job']}_{it}", 'tick': tick}})
    outbound = []
    if o['out_seq']:
        it = item_name(o['out_item'])
        outbound.append({'epoch': EPOCH, 'sequence': o['out_seq'], 'operation': name(OUT_OPS, o['out_op']),
                         'payload': {'tick': tick, 'transfer_id': f'outbound_{EPOCH}_{it}', 'item_id': it,
                                     'route': name(ROUTES, o['out_route']), 'gross_kg': dequantize(o['out_gross'])}})
    return cmd, proof, inbound, outbound


def mismatches(plc, twin):
    return {k: (plc[k], twin[k]) for k in COMPARED_QW + COMPARED_QL if plc[k] != twin[k]}


# --------------------------------------------------------------------------------------------------- twin witness
class CellTwin:
    """Unchanged Python controllers + the cycle driver's cell glue (native_robot_cycle.py, handling scan block).

    Declared difference from the driver: an inbound-transport denial faults the cell at the next scan, before the
    cell step (the driver faults it in the same scan, after the step). Nothing else differs.
    """

    def __init__(self, transfer_plan, unload_plan, proof_plan, order_count):
        from sim.materialflow.cell_control import CellControl
        from sim.materialflow.inspect_handling import InspectHandlingControl
        from sim.materialflow.q502 import ProofControl
        self.ProofControl = ProofControl
        self.proof_plan = proof_plan
        self.cell = CellControl(InspectHandlingControl(transfer_plan.copy()), unload_plan, order_count=order_count)
        self.proof = ProofControl(proof_plan)
        self.proof_resets = 0
        self.inspection_histories = {}

    def scan(self, tick, hi, proof_image, entries, claimed_items, outbound_replies, inbound_replies):
        from sim.materialflow.cell_control import fixture_is_parked
        cell = self.cell
        parked = fixture_is_parked(proof_image, self.proof_plan)
        if cell.inspection_reset_needed and proof_image.body_tag is None and parked and self.proof.state == 'READY_UNLOAD':
            self.inspection_histories[self.proof.item] = {'summary': self.proof.summary(), 'events': list(self.proof.events),
                                                          'reset_tick': tick}
            self.proof = self.ProofControl(self.proof_plan)
            self.proof_resets += 1
        request = cell.item if cell.state == 'WAIT_PROOF' else None
        proof_command = self.proof.step(tick, proof_image, request_body=request, reported_gross_kg=cell.mass)
        claimed = None
        if cell.unloading and cell.unloading.item in claimed_items:
            claimed = cell.unloading.item
        for reply in inbound_replies:
            if not reply['accepted'] and not cell._fault:
                cell.fault('transport_receipt_denied:' + reply.get('reason', 'unknown'), tick)
        command = cell.step(tick, hi, inspection=self.proof.summary(), fixture_clear=parked, entries=entries,
                            receiver_claimed_item=claimed, replies=outbound_replies)
        return command, proof_command, cell.drain_messages(), cell.drain_outbound_requests()


# ------------------------------------------------------------------------------------------------------- client
class CellPLCClient:
    """One exchange = one simulated scan: write the image in parts (request register last), wait for the Ack."""

    def __init__(self, port=PORT, timeout=5., relay=None):
        if relay is not None:
            self.socket = relay
        else:
            self.socket = socket.create_connection(('127.0.0.1', port), timeout=timeout)
            self.socket.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.socket.settimeout(timeout)
        self.transaction = 0
        self.sequence = 0
        self.polls = 0

    def _read(self, size):
        out = b''
        while len(out) < size:
            block = self.socket.recv(size - len(out))
            if not block:
                raise EOFError('PLC Modbus connection closed')
            out += block
        return out

    def request(self, pdu):
        self.transaction = (self.transaction + 1) & 65535
        self.socket.sendall(struct.pack('>HHHB', self.transaction, 0, len(pdu) + 1, 1) + pdu)
        transaction, protocol, size, unit = struct.unpack('>HHHB', self._read(7))
        if (transaction, protocol, unit) != (self.transaction, 0, 1) or not 2 <= size <= 254:
            raise ConnectionError('Invalid MBAP response')
        reply = self._read(size - 1)
        if reply[0] & 128:
            raise ConnectionError(f'Modbus exception function={reply[0] & 127} code={reply[1]}')
        return reply

    def read(self, address, count):
        reply = self.request(struct.pack('>BHH', 3, address, count))
        if len(reply) != 2 + 2 * count:
            raise ConnectionError('Wrong register response length')
        return list(struct.unpack('>' + 'H' * count, reply[2:]))

    def write(self, address, regs):
        pdu = struct.pack('>BHHB', 16, address, len(regs), 2 * len(regs)) + struct.pack('>' + 'H' * len(regs), *regs)
        if self.request(pdu) != pdu[:5]:
            raise ConnectionError('Wrong write acknowledgement')

    def exchange(self, v, timeout=5.):
        """Commit one scan image; return (decoded outputs, raw qw, raw ql, written registers)."""
        self.sequence = self.sequence % 65535 + 1
        regs = registers(v, self.sequence)
        for start in range(1, IMAGE_REGS, 123):
            self.write(start, regs[start:min(start + 123, IMAGE_REGS)])
        self.write(0, regs[:1])
        deadline = time.monotonic() + timeout
        while True:
            qw = self.read(QW_BASE, N_QW)
            self.polls += 1
            if qw[0] == self.sequence:
                break
            if time.monotonic() >= deadline:
                raise TimeoutError('PLC did not acknowledge the committed image')
            time.sleep(.0005)
        raw = self.read(QL_BASE, 4 * N_QL)
        ql = [struct.unpack('>q', struct.pack('>4H', *raw[4 * i:4 * i + 4]))[0] for i in range(N_QL)]
        return decode(qw, ql), qw, ql, regs

    def close(self):
        self.socket.close()


CONTROL_SOCKET = Path('/run/runtime/plc_runtime.socket')


class CellPLCRuntime:
    """Own one official OpenPLC child in this WSL distro, in a fresh run directory (cf. wet_plc.WetPLCRuntime)."""

    def __init__(self, build, run_dir, port=PORT):
        self.build = Path(build).resolve()
        self.dir = Path(run_dir).resolve()
        self.port = port
        self.process = None

    def start(self):
        import hashlib
        receipt = json.loads((self.build / 'build_receipt.json').read_text())
        for record in receipt['files']:
            if hashlib.sha256((ROOT / record['path']).read_bytes()).hexdigest() != record['sha256']:
                raise RuntimeError('PLC build receipt mismatch: ' + record['path'])
        if CONTROL_SOCKET.exists():
            probe = socket.socket(socket.AF_UNIX)
            try:
                probe.connect(str(CONTROL_SOCKET))
            except (ConnectionRefusedError, FileNotFoundError):
                pass
            else:
                raise RuntimeError('Another OpenPLC runtime owns this distro')
            finally:
                probe.close()
        CONTROL_SOCKET.parent.mkdir(parents=True, exist_ok=True)
        self.dir.mkdir(parents=True, exist_ok=False)
        (self.dir / 'build').mkdir()
        for lib in ('libplc_cell.so', 'cps_modbus.so'):
            shutil.copyfile(self.build / 'build' / lib, self.dir / 'build' / lib)
        for f in ('plugins.conf', 'build_receipt.json'):
            shutil.copyfile(self.build / f, self.dir / f)
        self.log = (self.dir / 'runtime.log').open('w')
        self.process = subprocess.Popen(
            [ROOT / 'external/openplc-runtime/build/plc_main', '--print-logs'], cwd=self.dir, stdout=self.log,
            stderr=subprocess.STDOUT,
            env=os.environ | {'LD_LIBRARY_PATH': '/opt/cps-modelica/python/cpython-3.13.13-linux-x86_64-gnu/lib',
                              'CPS_PLC_PORT': str(self.port)})
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline and self.process.poll() is None:
            status = socket.socket(socket.AF_UNIX)
            try:
                status.settimeout(1)
                status.connect(str(CONTROL_SOCKET))
                status.sendall(b'STATUS\n')
                if b'STATUS:RUNNING' in status.recv(1024):
                    (self.dir / 'ready.json').write_text(json.dumps({'pid': self.process.pid, 'port': self.port,
                                                                     'runtime_revision': receipt['runtime_revision']}))
                    return receipt
            except OSError:
                pass
            finally:
                status.close()
            time.sleep(.1)
        self.stop()
        raise RuntimeError('Official PLC did not enter RUNNING')

    def stop(self):
        code_ = None
        if self.process:
            if self.process.poll() is None:
                self.process.terminate()
                self.process.wait(timeout=20)
            code_ = self.process.returncode
            self.log.close()
        (self.dir / 'exit.json').write_text(json.dumps({'runtime_exit': code_}))
        return code_
