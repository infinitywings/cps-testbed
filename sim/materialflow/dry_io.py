"""Register map of the dry-line PLC (sub-phase R4), generated from one spec for both ST and Python.

A field is (name, kind, count): kind 'w' = one 16-bit word (UINT), 'd' = a 32-bit DWORD carried as two words (low
word first), 'l' = a 64-bit LINT (2^-40 fixed point or a tick). Inputs and outputs are laid out in declaration order:
words first (%IW / %QW), then LINTs (%IL / %QL). `st_declarations()` emits the located ST variables;
`st_unpack()` copies located inputs into the program's working arrays (DWORDs assembled from two words) and
`st_pack()` copies working values into located outputs. Python packs and unpacks the same layout.
"""
from __future__ import annotations

import struct

# ---- inputs -----------------------------------------------------------------------------------------------------
INPUTS = [
    ('Req', 'w', 1), ('Block', 'w', 1),
    # block C: the cell (R2 image without ready/claimed/replies) + outbound zones and entries + pick candidates
    ('CFlags', 'w', 1), ('CTokKind', 'w', 1), ('CTokState', 'w', 1), ('CTokItem', 'w', 1), ('CQTag', 'w', 1),
    ('CBodyTag', 'w', 1), ('CLidTag', 'w', 1), ('CScrap', 'w', 1), ('CEntryTag', 'w', 2), ('CPickCand', 'w', 2),
    ('CEFlags', 'w', 1), ('OAvail', 'w', 1),
    ('OPres', 'd', 16), ('OFully', 'd', 16), ('OAppr', 'd', 16), ('OSeat', 'd', 16), ('OStop', 'd', 16),
    # block K: two cappers
    ('KBody', 'w', 2), ('KSrcLid', 'w', 2), ('KLid', 'w', 2), ('KBits', 'd', 2), ('KExit', 'w', 2),
    # block S: inbound zones, fillers, weighers, pick workspace
    ('SAvail', 'd', 1),
    ('SPres', 'd', 32), ('SFully', 'd', 32), ('SAppr', 'd', 32), ('SSeat', 'd', 32), ('SStop', 'd', 32),
    ('FItem', 'w', 2), ('FBits', 'w', 2), ('WBody', 'w', 2), ('WBits', 'w', 2), ('PickClear', 'w', 1),
    # S0-6P (appended, block C): a Python reconciliation decision of a held robot delivery; 0 = none
    ('ORecSeq', 'w', 1), ('ORecItem', 'w', 1), ('ORecOutcome', 'w', 1),
    # S1 W1 (appended, block C): boundary collection pause (0 = collect, the default; 1 = paused)
    ('OColPause', 'w', 1),
    # S1 W4 (appended): identity slots. Block C: IdExit = code of a body exchanged out (frees its slot); OHi = per
    # outbound zone, the body in slots 33..64 (bits 0-6 slot, 7 more than one, 8-12 present/fully/approach/seated/
    # stopped). Block S: IdBind = per lane, the code of a body entering at the boundary (binds a slot); SHi = per inbound
    # zone, as OHi. The DWORD zone masks carry slots 1..32.
    ('IdExit', 'w', 1), ('OHi', 'w', 16), ('IdBind', 'w', 2), ('SHi', 'w', 32),
    # S1 W5 (appended, block C): planned-stop command (sequence, 0 none; command 1 stop, 2 resume)
    ('PStopSeq', 'w', 1), ('PStopCmd', 'w', 1),
    # LINTs
    ('Tick', 'l', 1),
    ('CGripLoad', 'l', 1), ('CQLoad', 'l', 1), ('CProof', 'l', 21), ('CEntryLoad', 'l', 2),
    ('OEnc', 'l', 16), ('OBelt', 'l', 16),
    ('KPress', 'l', 2),
    ('SEnc', 'l', 32), ('SBelt', 'l', 32),
    ('FLoad', 'l', 2), ('FFlow', 'l', 2), ('FValve', 'l', 2), ('WGross', 'l', 2),
]
# ---- outputs ----------------------------------------------------------------------------------------------------
OUTPUTS = [
    ('Ack', 'w', 1), ('BlockEcho', 'w', 1), ('SafeLatched', 'w', 1), ('ClockFault', 'w', 1),
    # block C: the R2 cell output words 3..63 (as cell_plc.QW_FIELDS[3:]) and outbound status
    ('CellQ', 'w', 61),
    ('ORState', 'w', 18), ('ONPending', 'w', 1), ('OPdItem', 'w', 4), ('OPdRoute', 'w', 4),
    ('OLoc', 'w', 18), ('OPItem', 'w', 16), ('OPBits', 'w', 16), ('ONActive', 'w', 1), ('OAItem', 'w', 4),
    ('OASender', 'w', 4), ('OAReceiver', 'w', 4), ('OTransfers', 'w', 1), ('OLastSeq', 'w', 1),
    # block K
    ('KState', 'w', 2), ('KCBody', 'w', 2), ('KCLid', 'w', 2), ('KCmd', 'w', 2), ('KPusher', 'w', 2), ('KNClaims', 'w', 2),
    # block S
    ('FState', 'w', 2), ('FCItem', 'w', 2), ('FCmd', 'w', 2), ('FNDone', 'w', 2),
    ('WItem', 'w', 2), ('WNSamples', 'w', 2), ('WPermit', 'w', 2), ('WNClaims', 'w', 2),
    ('SLoc', 'w', 18), ('SPItem', 'w', 32), ('SPBits', 'w', 32), ('SNActive', 'w', 1), ('SAItem', 'w', 8),
    ('SASender', 'w', 8), ('SAReceiver', 'w', 8), ('STransfers', 'w', 1), ('SNExt', 'w', 1), ('SXState', 'w', 4),
    ('SXLastSeq', 'w', 1), ('Overflow', 'w', 1),
    # S0-6P (appended): per-route reconciliation request (item code, 0 none), last applied decision and its reason
    ('ORecReq', 'w', 2), ('ORecAck', 'w', 1), ('ORecReason', 'w', 1),
    # S1 W1 (appended): per-route boundary collection request and timed resting body (item codes, 0 none), bodies
    # shipped, collection paused, dock_full refusals, unloading holding on dock_full, Q502 job outside the seated domain
    ('OColReq', 'w', 2), ('OColRest', 'w', 2), ('OShipped', 'w', 1), ('OColPaused', 'w', 1), ('ODockRefusals', 'w', 1),
    ('OUDockHold', 'w', 1), ('OQ502Outside', 'w', 1),
    # S1 W4 (appended): identity fault and offending code/slot/zone, boundary bindings and frees since start, the slot of
    # each lane's last binding, overflow flags (bit 0 outbound pending table, 1 inbound external table, 2 cell completed
    # ring wrapped) and the status of slots 19..64 (SLoc + 64 * OLoc + 2048 * ORState)
    ('IdFault', 'w', 1), ('IdFaultCode', 'w', 1), ('IdBinds', 'w', 1), ('IdFrees', 'w', 1), ('IdBindSlot', 'w', 2),
    ('IdOverflow', 'w', 1), ('IdSlotHi', 'w', 46),
    # S1 W5 (appended): planned stop (docs/scenarios/S1_W5_PLANNED_STOP_20261204_EN.md): state (0 run, 1 stopping,
    # 2 stopped, 3 resuming), last applied sequence, refused commands, in-flight bitmask, withheld ready orders, wet flags
    ('PStopState', 'w', 1), ('PStopAck', 'w', 1), ('PStopRefused', 'w', 1), ('PStopInFlight', 'w', 1),
    ('PStopHeldOrders', 'w', 1), ('PStopWet', 'w', 1),
    # LINTs
    ('TickEcho', 'l', 1), ('CellL', 'l', 23), ('OCmd', 'l', 16), ('OPdStable', 'l', 4), ('OPdRecv', 'l', 4),
    ('KSince', 'l', 2), ('KStateSince', 'l', 2), ('KClaimTick', 'l', 2),
    ('FFiltered', 'l', 2), ('FSince', 'l', 2), ('FSettle', 'l', 2), ('FDoneLoad', 'l', 2),
    ('WSince', 'l', 2), ('WClaimGross', 'l', 2),
    ('SCmd', 'l', 32), ('SPRem', 'l', 32), ('SPParkTick', 'l', 32),
]


def layout(fields):
    """name -> (kind, count, first register within its word or LINT area); plus totals."""
    words, lints, out = 0, 0, {}
    for name, kind, count in fields:
        if kind == 'l':
            out[name] = (kind, count, lints)
            lints += count
        else:
            out[name] = (kind, count, words)
            words += count * (2 if kind == 'd' else 1)
    return out, words, lints


IN, N_IW, N_IL = layout(INPUTS)
OUT, N_QW, N_QL = layout(OUTPUTS)
# S0-6P: the reconciliation words were appended to the word areas on 3 December 2026. Traces recorded before then
# carry the legacy layout; replays convert their written registers and compare the legacy part of the output words.
LEGACY_N_IW, LEGACY_N_QW = IN['ORecSeq'][2], OUT['ORecReq'][2]
# S1 W1: the collection/parity words were appended after the S0-6P words, also on 3 December 2026.
S06P_N_IW, S06P_N_QW = IN['OColPause'][2], OUT['OColReq'][2]
# S1 W4: the identity-slot words were appended after the W1 words on 4 December 2026.
W1_N_IW, W1_N_QW = IN['IdExit'][2], OUT['IdFault'][2]
# S1 W5: the planned-stop words were appended after the W4 words on 4 December 2026.
W4_N_IW, W4_N_QW = IN['PStopSeq'][2], OUT['PStopState'][2]
WRITTEN_WORD_LAYOUTS = (LEGACY_N_IW, S06P_N_IW, W1_N_IW, W4_N_IW, N_IW)


def from_legacy_written(regs):
    """Written registers of a legacy-layout (pre-S0-6P), S0-6P-layout, W1-layout or W4-layout trace in the current layout (the
    appended input words are zero)."""
    regs = list(regs)
    for n_iw in WRITTEN_WORD_LAYOUTS:
        if len(regs) == n_iw + 4 * N_IL:
            return regs[:n_iw] + [0] * (N_IW - n_iw) + regs[n_iw:]
    raise ValueError(f'written image of {len(regs)} registers matches no layout')


def legacy_qw(qw):
    """(legacy part of the output words, number of nonzero appended output words)."""
    return list(qw[:LEGACY_N_QW]), sum(1 for x in qw[LEGACY_N_QW:] if x)


def st_declarations():
    lines = []
    for fields, table, w, l in ((INPUTS, IN, 'IW', 'IL'), (OUTPUTS, OUT, 'QW', 'QL')):
        for name, kind, count in fields:
            _, _, base = table[name]
            for i in range(count):
                if kind == 'l':
                    lines.append(f'  {name}_{i + 1} AT %{l}{base + i} : LINT;')
                elif kind == 'd':
                    lines.append(f'  {name}_{i + 1}_L AT %{w}{base + 2 * i} : UINT; {name}_{i + 1}_H AT %{w}{base + 2 * i + 1} : UINT;')
                else:
                    lines.append(f'  {name}_{i + 1} AT %{w}{base + i} : UINT;')
    return '\n'.join(lines)


def st_unpack(names):
    """Working arrays named V<name>[1..count] from located inputs (DWORD from two words, LINT kept, words to INT)."""
    lines = []
    for name, kind, count in INPUTS:
        if name not in names:
            continue
        for i in range(1, count + 1):
            if kind == 'd':
                lines.append(f'  V{name}[{i}] := UINT_TO_DWORD({name}_{i}_L) OR SHL(UINT_TO_DWORD({name}_{i}_H), 16);')
            elif kind == 'l':
                lines.append(f'  V{name}[{i}] := {name}_{i};')
            else:
                lines.append(f'  V{name}[{i}] := UINT_TO_INT({name}_{i});')
    return '\n'.join(lines)


def st_working(names):
    out = []
    for name, kind, count in INPUTS:
        if name in names:
            t = {'d': 'DWORD', 'l': 'LINT', 'w': 'INT'}[kind]
            out.append(f'  V{name} : ARRAY[1..{count}] OF {t};')
    return '\n'.join(out)


# ---- Python side --------------------------------------------------------------------------------------------------
def pack_inputs(values):
    """values: name -> list of ints (words/dwords/lints). Returns (word registers, lint values)."""
    words = [0] * N_IW
    lints = [0] * N_IL
    for name, kind, count in INPUTS:
        v = list(values.get(name, [0] * count))
        if len(v) != count:
            raise ValueError(f'{name}: {len(v)} values for {count}')
        _, _, base = IN[name]
        for i, x in enumerate(v):
            if kind == 'l':
                lints[base + i] = int(x)
            elif kind == 'd':
                if not 0 <= x < 2 ** 32:
                    raise ValueError(f'{name} DWORD out of range')
                words[base + 2 * i], words[base + 2 * i + 1] = x & 0xFFFF, x >> 16
            else:
                if not 0 <= x < 65536:
                    raise ValueError(f'{name} word out of range: {x}')
                words[base + i] = x
    return words, lints


def registers(words, lints):
    regs = list(words)
    for x in lints:
        regs += list(struct.unpack('>4H', struct.pack('>q', x)))
    return regs


def unpack_outputs(qw, ql):
    out = {}
    for name, kind, count in OUTPUTS:
        _, _, base = OUT[name]
        if kind == 'l':
            out[name] = list(ql[base:base + count])
        elif kind == 'd':
            out[name] = [qw[base + 2 * i] | qw[base + 2 * i + 1] << 16 for i in range(count)]
        else:
            out[name] = list(qw[base:base + count])
    return out
