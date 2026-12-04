"""Generate plc/dry_line/DryLineControl.st (sub-phase R4) from the frozen templates and one run manifest.

Parts, in order:
1. the R2 template plc/robot_cell/RobotCellControl.st.in rendered exactly as gen_cell_plc.py renders it; its functions
   and function blocks are kept verbatim; its PROGRAM's statements are lifted into block 1 of the new program, with
   its located variables redeclared as plain variables of the same type (so the statements compile unchanged);
2. plc/dry_line/Stations.st.in, Transport.st.in, Outbound.st.in;
3. plc/dry_line/DryLineProgram.st.in with the generated I/O (sim/materialflow/dry_io.py), configuration and status.
Constants are computed with the controllers' own float arithmetic. Writes the program and plan_constants.json.

S1 W4 (identity slots): three declared, anchor-checked replacements in the lifted R2 statements (`cell_patches`):
the completed orders become a ring of 4 with a running count, the "already completed" checks read the ring, and an
order count of 0 means unbounded (the cell never enters COMPLETE). The R2 template itself is unchanged.

S1 W5 (planned stop, docs/scenarios/S1_W5_PLANNED_STOP_20261204_EN.md): the template's planned-stop statements run only
under the literal `pstop_mode`, TRUE only when the manifest's plan declares a valid `planned_stop` key
(sim/materialflow/planned_stop.check_config); the status words are written inside the same literal.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'setup'))
import gen_cell_plc  # noqa: E402
from sim.materialflow import cell_plc, dry_io, planned_stop  # noqa: E402
from sim.materialflow.receiving import topology as outbound_topology  # noqa: E402

DIR = ROOT / 'plc/dry_line'
PARTS = [DIR / 'Stations.st.in', DIR / 'Transport.st.in', DIR / 'Outbound.st.in']
PROGRAM_TEMPLATE = DIR / 'DryLineProgram.st.in'
OUTPUT = DIR / 'DryLineControl.st'
CONSTANTS = DIR / 'plan_constants.json'
CAP_STATES = ('IDLE', 'CENTER', 'WAIT_LID', 'LOWER_PUSH', 'OPEN_ESCAPE', 'PUSH', 'RELIEVE', 'LIFT_PUSH', 'RETRACT_PUSH',
              'DROP', 'PRESS', 'UNLOAD', 'OPEN_GUIDES', 'LOWER_BODY_STOP', 'DONE', 'FAULT')
FILL_STATES = ('IDLE', 'CLAMP', 'LOWER', 'FILL', 'TAIL', 'RAISE', 'UNCLAMP', 'DONE', 'FAULT')
st_real = gen_cell_plc.st_real


RUN_LIMITS = ('maximum_simulation_s', 'maximum_wall_s')


def run_plan(plan):
    """The process plan without the per-run limits the driver writes into it."""
    return {k: v for k, v in plan.items() if k not in RUN_LIMITS}


def zone_tables(m):
    inbound = {z['id']: z for z in m['zones']}
    order = [name for path in m['lane_paths'].values() for name in path]
    if set(order) != set(inbound) or len(order) != 32:
        raise ValueError('Inbound zone set differs from the declared 32-zone layout')
    zones, paths = outbound_topology(m['outbound_plan'])
    out_order = [name for path in paths.values() for name in path]
    if len(out_order) != 16 or list(paths) != ['GOOD', 'REJECT']:
        raise ValueError('Outbound zone set differs from the declared 16-zone layout')
    out_specs = {z.id: z for z in zones}
    nxt = {a: b for path in m['lane_paths'].values() for a, b in zip(path, path[1:])}
    out_nxt = {a: b for path in paths.values() for a, b in zip(path, path[1:])}
    return order, inbound, nxt, out_order, out_specs, out_nxt, paths


def constants(m):
    plan, cap, pkg, op = m['plan'], m['capper_plan'], m['package'], m['outbound_plan']
    order, inbound, nxt, out_order, out_specs, out_nxt, paths = zone_tables(m)
    t = lambda s: round(s * 600)
    if t(plan['weigh_settle_s']) // t(plan['control_period_s']) + 1 > 64:
        raise ValueError('Weigher sample buffer too small')
    # S1 W4: pre-placed bodies are bound to slots 1..2n at configuration (n per lane, 1..32); boundary entries bind more
    bpl = plan.get('bodies_per_lane')
    if type(bpl) is not int or not 1 <= bpl <= 32 or len(m['robot_transfer_plan']['pickup_centers_m']) != 2:
        raise ValueError('The dry-line image is declared for 2 lanes x 1..32 pre-placed bodies')
    if type(m['order_count']) is not int or m['order_count'] < 0:
        raise ValueError('Order count must be a non-negative integer (0 = unbounded)')
    c = dict(
        cap_center_ticks=t(cap['body_center_stability_s']), cap_press_qualification_N=st_real(cap['press_qualification_N']),
        cap_platen_hold_ticks=t(cap['platen_hold_s']),
        fill_filter_gain=st_real(1 - math.exp(-plan['control_period_s'] / .2)), fill_clamp_ticks=t(plan.get('clamp_stability_s', .3)),
        fill_early_close_kg=st_real(plan['early_close_contents_kg']), fill_settle_ticks=t(plan['settle_s']),
        weigh_settle_ticks=t(plan['weigh_settle_s']), weigh_nominal_kg=st_real(pkg['nominal_sealed_gross_kg']),
        weigh_tolerance_kg=st_real(plan['weigh_gross_tolerance_kg']),
        out_ready_validity_ticks=t(op['ready_validity_s']), out_receiving_deadline_ticks=t(op['robot_receiving_deadline_s']),
        out_entry_min_fraction=st_real(op['entry_minimum_supported_weight_fraction']), out_entry_stability_ticks=t(op['entry_stability_s']),
        bodies_per_lane=bpl, scan_c_ticks=t(m['robot_transfer_plan']['control_period_s']),
        scan_k_ticks=t(cap['control_period_s']), scan_s_ticks=t(plan['control_period_s']),
        cs_done=CAP_STATES.index('DONE') + 1, cs_idle=CAP_STATES.index('IDLE') + 1)
    # S1 W1: boundary collection and dock_full (receiving.py, opt-in by boundary_collection). Both routes are 8
    # contiguous zones in the declared order (GOOD then REJECT); storage is the last n of each, the terminal the last.
    route_zones = len(paths['GOOD'])
    n = op['external_storage_slots_per_route']
    if (len(paths['REJECT']) != route_zones or out_order != list(paths['GOOD']) + list(paths['REJECT'])
            or not 0 < n <= route_zones):
        raise ValueError('Outbound routes differ from the declared equal contiguous layout')
    collection = op.get('boundary_collection')
    if collection is not None and not (isinstance(collection.get('rest_s'), (int, float)) and math.isfinite(collection['rest_s'])
                                       and collection['rest_s'] > 0):
        raise ValueError('Positive finite boundary rest time required')
    c.update(out_collection='TRUE' if collection is not None else 'FALSE',
             out_rest_ticks=t(collection['rest_s']) if collection is not None else 0,
             out_route_zones=route_zones, out_storage_offset=route_zones - n)
    for L, lane in (('a', 'A'), ('b', 'B')):
        for station in ('cap', 'weigh', 'pick', 'fill'):
            c[f'zone_{station}_{L}'] = order.index(f'{station.upper()}_{lane}') + 1
        c[f'zone_ext_{L}'] = order.index(f'EXT_{lane}') + 1  # S1 W5: the external boundary zone of the lane
    # S1 W5: planned-stop mode (opt-in by plan key) and the R2 code of the robot's IDLE state
    c.update(pstop_mode='TRUE' if planned_stop.from_plan(plan) is not None else 'FALSE',
             cell_idle=cell_plc.code(cell_plc.STATES, 'IDLE'))
    return c, (order, inbound, nxt, out_order, out_specs, out_nxt, paths)


def config_lines(m, tables):
    plan, op = m['plan'], m['outbound_plan']
    order, inbound, nxt, out_order, out_specs, out_nxt, paths = tables
    design = json.loads((ROOT / 'configs/design/material_chain_v2.json').read_text())
    lines = [f'    TI.Configure(Count := 32, AnchorM := {st_real(plan["encoder_anchor_distance_m"])}, '
             f'AccelM := {st_real(design["mechanical_rules"]["acceleration_limit_m_s2"])}, Scan := {st_real(plan["control_period_s"])});']
    for k, name in enumerate(order, 1):
        z = inbound[name]
        lines.append(f'    TI.Zone(Z := {k}, OrderPos := {k}, NextZone := {order.index(nxt[name]) + 1 if name in nxt else 0}, '
                     f'SpeedLimit := {st_real(z["speed_limit"])}, HoldTicks := {z["dry_hold_ticks"]}, '
                     f'ExternalSource := {"TRUE" if z["external_source"] else "FALSE"});')
    lines.append(f'    O.Configure(Count := 16, EntryGood := {out_order.index(paths["GOOD"][0]) + 1}, '
                 f'EntryReject := {out_order.index(paths["REJECT"][0]) + 1}, AnchorM := {st_real(op["encoder_anchor_distance_m"])}, '
                 f'AccelM := {st_real(op["acceleration_m_s2"])}, Scan := {st_real(op["control_period_s"])});')
    for k, name in enumerate(out_order, 1):
        z = out_specs[name]
        lines.append(f'    O.Zone(Z := {k}, OrderPos := {k}, NextZone := {out_order.index(out_nxt[name]) + 1 if name in out_nxt else 0}, '
                     f'SpeedLimit := {st_real(z.speed_limit)}, HoldTicks := {z.dry_hold_ticks}, '
                     f'ExternalSource := {"TRUE" if z.external_source else "FALSE"});')
    return '\n'.join(lines)


FIX = '1099511627776.0'


def status_lines(pstop_mode='FALSE'):
    L = []
    a = L.append
    for i in range(1, 19):
        a(f'  ORState_{i} := INT_TO_UINT(O.RState[{i}]); OLoc_{i} := INT_TO_UINT(O.T.LocZone[{i}]); SLoc_{i} := INT_TO_UINT(TI.LocZone[{i}]);')
    a('  ONPending_1 := INT_TO_UINT(O.NPending); ONActive_1 := INT_TO_UINT(O.T.NActive); OTransfers_1 := INT_TO_UINT(O.T.TransferCount);')
    a('  OLastSeq_1 := INT_TO_UINT(O.LastSeq);')
    a('  ORecReq_1 := INT_TO_UINT(Ids.CodeOf(Slot := O.RecReq[1])); ORecReq_2 := INT_TO_UINT(Ids.CodeOf(Slot := O.RecReq[2]));'
      ' ORecAck_1 := INT_TO_UINT(O.RecAck); ORecReason_1 := INT_TO_UINT(O.RecReason);')
    a('  OColReq_1 := INT_TO_UINT(Ids.CodeOf(Slot := O.ColReq[1])); OColReq_2 := INT_TO_UINT(Ids.CodeOf(Slot := O.ColReq[2]));'
      ' OColRest_1 := INT_TO_UINT(Ids.CodeOf(Slot := O.RestItem[1])); OColRest_2 := INT_TO_UINT(Ids.CodeOf(Slot := O.RestItem[2]));')
    a('  OShipped_1 := INT_TO_UINT(O.NShipped); OColPaused_1 := BOOL_TO_UINT(O.Paused); ODockRefusals_1 := INT_TO_UINT(O.DockRefusals);'
      ' OUDockHold_1 := BOOL_TO_UINT(U.DockFullSince >= 0); OQ502Outside_1 := BOOL_TO_UINT(P.OutsideSeated);')
    for k in range(1, 5):
        a(f'  OPdItem_{k} := INT_TO_UINT(O.PdItem[{k}]); OPdRoute_{k} := INT_TO_UINT(O.PdRoute[{k}]);'
          f' OPdStable_{k} := O.PdStable[{k}]; OPdRecv_{k} := O.PdReceivedTick[{k}];')
        a(f'  IF {k} <= O.T.NActive THEN OAItem_{k} := INT_TO_UINT(O.T.AItem[{k}]); OASender_{k} := INT_TO_UINT(O.T.ASender[{k}]);'
          f' OAReceiver_{k} := INT_TO_UINT(O.T.AReceiver[{k}]); ELSE OAItem_{k} := 0; OASender_{k} := 0; OAReceiver_{k} := 0; END_IF;')
    for z in range(1, 17):
        a(f'  OPItem_{z} := INT_TO_UINT(O.T.PItem[{z}]); OPBits_{z} := BOOL_TO_UINT(O.T.PParked[{z}]) + 2 * BOOL_TO_UINT(O.T.PReleased[{z}])'
          f' + 4 * BOOL_TO_UINT(O.T.PHasRem[{z}]); OCmd_{z} := LREAL_TO_LINT(O.T.Cmd[{z}] * {FIX});')
    for i, (cap, fil, wei) in enumerate((('CapA', 'FA', 'WA'), ('CapB', 'FB', 'WB')), 1):
        a(f'  KState_{i} := INT_TO_UINT({cap}.State); KCBody_{i} := INT_TO_UINT({cap}.Body); KCLid_{i} := INT_TO_UINT({cap}.Lid);'
          f' KPusher_{i} := INT_TO_UINT({cap}.CPusher); KNClaims_{i} := INT_TO_UINT({cap}.NClaims);')
        a(f'  KCmd_{i} := BOOL_TO_UINT({cap}.CHold) + 2 * BOOL_TO_UINT({cap}.CGuidesClose) + 4 * BOOL_TO_UINT({cap}.CBodyStopDown)'
          f' + 8 * BOOL_TO_UINT({cap}.CSourceStopDown) + 16 * BOOL_TO_UINT({cap}.CPusherDown) + 32 * BOOL_TO_UINT({cap}.CFingersOut)'
          f' + 64 * BOOL_TO_UINT({cap}.CHeadDown) + 128 * BOOL_TO_UINT({cap}.CCreep) + 256 * BOOL_TO_UINT({cap}.CSourceBelt)'
          f' + 512 * BOOL_TO_UINT({cap}.CDeparture);')
        a(f'  KSince_{i} := {cap}.Since; KStateSince_{i} := {cap}.StateSince;'
          f' IF {cap}.NClaims > 0 THEN KClaimTick_{i} := {cap}.ClaimTick[{cap}.LastClaim]; ELSE KClaimTick_{i} := -1; END_IF;')
        a(f'  FState_{i} := INT_TO_UINT({fil}.State); FCItem_{i} := INT_TO_UINT({fil}.Item); FNDone_{i} := INT_TO_UINT({fil}.NDone);')
        a(f'  FCmd_{i} := BOOL_TO_UINT({fil}.CClamp) + 2 * BOOL_TO_UINT({fil}.CNozzle) + 4 * BOOL_TO_UINT({fil}.CValve)'
          f' + 8 * BOOL_TO_UINT({fil}.CDeparture) + 16 * BOOL_TO_UINT({fil}.CFeed);')
        a(f'  FFiltered_{i} := LREAL_TO_LINT({fil}.Filtered * {FIX}); FSince_{i} := {fil}.ClampSince; FSettle_{i} := {fil}.SettleSince;'
          f' IF {fil}.NDone > 0 THEN FDoneLoad_{i} := LREAL_TO_LINT({fil}.DoneLoad[{fil}.LastDone] * {FIX}); ELSE FDoneLoad_{i} := 0; END_IF;')
        a(f'  WItem_{i} := INT_TO_UINT({wei}.Item); WNSamples_{i} := INT_TO_UINT({wei}.NSamples); WPermit_{i} := BOOL_TO_UINT({wei}.Permit);'
          f' WNClaims_{i} := INT_TO_UINT({wei}.NClaims); WSince_{i} := {wei}.Since;'
          f' IF {wei}.NClaims > 0 THEN WClaimGross_{i} := LREAL_TO_LINT({wei}.LastGross * {FIX}); ELSE WClaimGross_{i} := 0; END_IF;')
    for z in range(1, 33):
        a(f'  SPItem_{z} := INT_TO_UINT(TI.PItem[{z}]); SPBits_{z} := BOOL_TO_UINT(TI.PParked[{z}]) + 2 * BOOL_TO_UINT(TI.PReleased[{z}])'
          f' + 4 * BOOL_TO_UINT(TI.PHasRem[{z}]); SCmd_{z} := LREAL_TO_LINT(TI.Cmd[{z}] * {FIX}); SPParkTick_{z} := TI.PParkTick[{z}];'
          f' IF TI.PHasRem[{z}] THEN SPRem_{z} := LREAL_TO_LINT(TI.PRem[{z}] * {FIX}); ELSE SPRem_{z} := 0; END_IF;')
    for k in range(1, 9):
        a(f'  IF {k} <= TI.NActive THEN SAItem_{k} := INT_TO_UINT(TI.AItem[{k}]); SASender_{k} := INT_TO_UINT(TI.ASender[{k}]);'
          f' SAReceiver_{k} := INT_TO_UINT(TI.AReceiver[{k}]); ELSE SAItem_{k} := 0; SASender_{k} := 0; SAReceiver_{k} := 0; END_IF;')
    a('  SNActive_1 := INT_TO_UINT(TI.NActive); STransfers_1 := INT_TO_UINT(TI.TransferCount); SNExt_1 := INT_TO_UINT(TI.NExt);'
      ' SXLastSeq_1 := INT_TO_UINT(TI.XLastSeq);')
    for k in range(1, 5):
        a(f'  SXState_{k} := INT_TO_UINT(TI.XState[{k}]);')
    a('  Overflow_1 := BOOL_TO_UINT(TI.Overflow OR O.Overflow OR O.T.Overflow OR WA.Overflow OR WB.Overflow);')
    # S1 W4: identity table, fault, overflow flags, and the status of slots 19..64 (SLoc + 64 * OLoc + 2048 * ORState)
    a('  IdFault_1 := INT_TO_UINT(Ids.Fault); IdFaultCode_1 := INT_TO_UINT(Ids.FaultCode); IdBinds_1 := INT_TO_UINT(Ids.NBinds);'
      ' IdFrees_1 := INT_TO_UINT(Ids.NFrees); IdBindSlot_1 := INT_TO_UINT(Ids.BindSlot[1]); IdBindSlot_2 := INT_TO_UINT(Ids.BindSlot[2]);')
    a('  IdOverflow_1 := BOOL_TO_UINT(O.Overflow) + 2 * BOOL_TO_UINT(TI.XOverflow) + 4 * BOOL_TO_UINT(NCompleted > 4);')
    for k, s in enumerate(range(19, 65), 1):
        a(f'  IdSlotHi_{k} := INT_TO_UINT(TI.LocZone[{s}] + 64 * O.T.LocZone[{s}] + 2048 * O.RState[{s}]);')
    # S1 W5: planned-stop status, written only in planned-stop mode (zero otherwise)
    a(f'  IF {pstop_mode} THEN')
    a('    PStopState_1 := INT_TO_UINT(PsState); PStopAck_1 := INT_TO_UINT(PsAck); PStopRefused_1 := INT_TO_UINT(PsRefused);')
    a('    PStopInFlight_1 := INT_TO_UINT(PsMask); PStopHeldOrders_1 := INT_TO_UINT(PsHeld);')
    a('    PStopWet_1 := BOOL_TO_UINT(PStopWetHeld) + 2 * BOOL_TO_UINT(PStopWetFree);')
    a('  END_IF;')
    return '\n'.join(L)


def split_r2(text):
    head, prog = text[:text.index('PROGRAM RobotCellControl')], text[text.index('PROGRAM RobotCellControl'):]
    var_block = prog[prog.index('VAR\n') + 4:prog.index('END_VAR')]
    located = {}
    plain = []
    for line in var_block.splitlines():
        for name, area, num in re.findall(r'(\w+) AT %(IW|IL|QW|QL)(\d+)', line):
            located[(area, int(num))] = name
        plain.append(re.sub(r' AT %(?:IW|IL|QW|QL)\d+', '', line))
    lines = prog.splitlines()
    start = next(i for i, l in enumerate(lines) if '(* cell_control.fixture_is_parked *)' in l)
    latched = next(i for i, l in enumerate(lines) if l == '  IF Latched THEN')
    echo = next(i for i, l in enumerate(lines) if l.strip() == 'ClockEcho := SimTick;')
    if lines[latched - 1].strip() != 'END_IF;':
        raise ValueError('R2 template structure changed')
    body = '\n'.join(lines[start:latched - 1])
    qout = '    END_IF;\n' + '\n'.join(lines[latched:echo])
    return head, '\n'.join(plain), body, qout, located


def cell_copy(located):
    out = []
    for k, field in enumerate(cell_plc.QW_FIELDS[3:], 1):
        name = located.get(('QW', k + 2))
        out.append(f'  CellQ_{k} := {name if name else "0"};')
    for k, field in enumerate(cell_plc.QL_FIELDS[1:], 1):
        name = located.get(('QL', k))
        out.append(f'  CellL_{k} := {name if name else "0"};')
    return '\n'.join(out)


# S1 W4: (anchor in the rendered R2 statements, replacement); each anchor must occur exactly `count` times.
def cell_patches(order_count):
    return [
        ('          IF NCompleted < 4 THEN NCompleted := NCompleted + 1; Completed[NCompleted] := U.Item; END_IF;\n',
         '          NCompleted := NCompleted + 1; Completed[(NCompleted - 1) MOD 4 + 1] := U.Item;  (* S1 W4: ring of 4 *)\n', 1),
        (f'          IF NCompleted >= {order_count} THEN\n',
         f'          IF {order_count} > 0 AND NCompleted >= {order_count} THEN  (* S1 W4: order count 0 = unbounded *)\n', 1),
        ('FOR J := 1 TO NCompleted DO\n', 'FOR J := 1 TO MIN(NCompleted, 4) DO  (* S1 W4: the ring *)\n', 2),
    ]


def patch_cell(body, order_count):
    for old, new, count in cell_patches(order_count):
        if body.count(old) != count:
            raise ValueError('R2 cell patch anchor changed: ' + old.strip())
        body = body.replace(old, new)
    return body


def assemble(m):
    """The program text, constants, zone tables and R2 constants for one manifest (no files written)."""
    r2c = gen_cell_plc.constants(m['robot_transfer_plan'], m['unload_plan'], m['q502_proof_plan'], m['order_count'])
    r2 = gen_cell_plc.render(r2c)
    head, plain_vars, body, qout, located = split_r2(r2)
    body = patch_cell(body, r2c['order_count'])
    c, tables = constants(m)
    parts = [substitute(part.read_text(encoding='utf-8'), c) for part in PARTS]
    program = substitute(PROGRAM_TEMPLATE.read_text(encoding='utf-8'), c)
    names = {n for n, _, _ in dry_io.INPUTS}
    program = (program.replace('{{IO_DECLS}}', dry_io.st_declarations()).replace('{{CELL_VARS}}', plain_vars)
               .replace('{{WORKING}}', dry_io.st_working(names)).replace('{{UNPACK}}', dry_io.st_unpack(names))
               .replace('{{CONFIG}}', config_lines(m, tables)).replace('{{CELL_BODY}}', body)
               .replace('{{CELL_QOUT}}', qout + '\n' + cell_copy(located)).replace('{{STATUS_OUT}}', status_lines(c['pstop_mode'])))
    return head + '\n'.join(parts) + '\n' + program, c, tables, r2c


def substitute(text, c):
    text = re.sub(r'\bCS#([A-Z_]+)', lambda m: str(CAP_STATES.index(m.group(1)) + 1), text)
    text = re.sub(r'\bFS#([A-Z_]+)', lambda m: str(FILL_STATES.index(m.group(1)) + 1), text)
    return re.sub(r'\$([a-zA-Z0-9_]+)\$', lambda m: str(c[m.group(1)]), text)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--manifest', type=Path, required=True)
    a = p.parse_args()
    m = json.loads(a.manifest.read_text())
    text, c, tables, r2c = assemble(m)
    left = re.findall(r'\{\{\w+\}\}|\$[a-zA-Z0-9_]+\$|\b(?:P?S|CS|FS)#[A-Z_]+', text)
    if left:
        raise ValueError(f'unresolved placeholders: {left[:5]}')
    OUTPUT.write_text(text, encoding='utf-8', newline='\n')
    plans = {k: gen_cell_plc.plan_hash(run_plan(m[k]) if k == 'plan' else m[k])
             for k in ('robot_transfer_plan', 'unload_plan', 'q502_proof_plan', 'plan', 'capper_plan', 'outbound_plan', 'package')}
    record = {'program_sha256': hashlib.sha256(text.encode()).hexdigest(), 'plan_sha256': plans, 'order_count': m['order_count'],
              'source_manifest': str(a.manifest), 'constants': c, 'r2_constants': r2c,
              'templates_sha256': {str(f.relative_to(ROOT)): hashlib.sha256(f.read_bytes()).hexdigest()
                                   for f in [gen_cell_plc.TEMPLATE, *PARTS, PROGRAM_TEMPLATE]},
              'zone_order': {'inbound': tables[0], 'outbound': tables[3]}}
    CONSTANTS.write_text(json.dumps(record, indent=2), encoding='utf-8')
    print(json.dumps({k: v for k, v in record.items() if k not in ('constants', 'r2_constants', 'zone_order')}, indent=2))


if __name__ == '__main__':
    main()
