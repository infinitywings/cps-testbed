"""Independent reader of a closed-loop robot-cell PLC run (gate R2-P2).

Reads only the run folder. It re-decodes every logged PLC output image itself (sim/materialflow/cell_plc.py codes) and
compares the result with what the plant and the transport endpoints actually received:
- one Modbus transaction per handling scan, in order, each acknowledged with its own request number and tick echo;
  no safe latch;
- every scan's twin comparison clean (no output mismatch, rebuilt commands equal), and no divergence recorded;
- the handling command applied at every physics frame equals the PLC command of the latest scan, and it changes only
  at a scan (every command change is one transaction);
- every outbound request and inbound transport message equals, in order, the messages decoded from the PLC images;
- the manifest declares PLC cell control and the PLC build receipt matches the recorded source hashes.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sim.materialflow import cell_plc  # noqa: E402


def records(path):
    with gzip.open(path, 'rt', encoding='utf-8') as f:
        for line in f:
            yield json.loads(line)


def audit(folder):
    m = json.loads((folder / 'manifest.json').read_text())
    result_path = folder / 'result.json'
    r = json.loads(result_path.read_text()) if result_path.exists() else json.loads((folder / 'failure.json').read_text())
    summary = json.loads((folder / 'cell_plc_summary.json').read_text())
    dt = m['plan']['physics_dt_s']
    scan = round(m['robot_transfer_plan']['control_period_s'] / dt)
    proof_plan = m['q502_proof_plan']
    checks = {}
    checks['manifest_declares_plc_cell_control'] = (m.get('cell_control') == 'plc_iec' and m.get('actual_PLC_cell_control') is True
                                                   and r.get('actual_PLC_cell_control') is True)
    receipt_ok = True
    for record in summary['build_receipt']['files']:
        name = record['path']
        if name in m['source_sha256']:
            receipt_ok &= m['source_sha256'][name] == record['sha256']
    for name in ('plc/robot_cell/RobotCellControl.st', 'plc/robot_cell/modbus_io.c', 'sim/materialflow/cell_plc.py'):
        receipt_ok &= name in m['source_sha256']
    checks['build_receipt_matches_recorded_sources'] = receipt_ok
    rows = list(records(folder / 'cell_plc_trace.jsonl.gz'))
    checks['one_transaction_per_scan'] = bool(rows) and all(
        row['seq'] == k + 1 and row['frame'] == (k + 1) * scan and row['tick'] == round(row['frame'] * dt * 600)
        for k, row in enumerate(rows))
    checks['every_scan_acknowledged'] = all(row['qw'][0] == row['seq'] and row['ql'][0] == row['tick'] for row in rows)
    checks['no_safe_latch'] = all(row['qw'][1] == 0 and row['qw'][2] == 0 for row in rows)
    checks['twin_witness_clean'] = (all(not row['mismatch'] and row['rebuilt_ok'] for row in rows)
                                    and summary['divergence'] is None and summary['mismatched_scans'] == 0)
    decoded = {}
    redecode_ok = True
    out_msgs, in_msgs = [], []
    for row in rows:
        o = cell_plc.decode(row['qw'], row['ql'])
        cmd, proof, inbound, outbound = cell_plc.commands(o, row['tick'], proof_plan)
        redecode_ok &= cmd == row['command'] and proof == row['proof_command'] and inbound == row['inbound'] and outbound == row['outbound']
        decoded[row['frame']] = cmd
        out_msgs += outbound
        in_msgs += [{'operation': x['operation'], **{k: x['payload'][k] for k in ('transfer_id', 'item_id', 'source', 'tick')}}
                    for x in inbound]
    checks['logged_commands_redecode'] = redecode_ok
    applied_ok, change_ok, last, current = True, True, None, None
    for a in records(folder / 'handling_physics_witnesses.jsonl.gz'):
        f = a['frame']
        if f in decoded:
            current = decoded[f]
        applied_ok &= a['command'] == current
        if a['command'] != last and f not in decoded:
            change_ok = False
        last = a['command']
    checks['applied_handling_command_is_plc_command'] = applied_ok
    checks['every_command_change_is_one_transaction'] = change_ok
    recorded_out = [e['request'] for e in json.loads((folder / 'outbound_message_events.json').read_text())]
    recorded_in = [{k: e[k] for k in ('operation', 'transfer_id', 'item_id', 'source', 'tick')}
                   for e in json.loads((folder / 'handling_transport_messages.json').read_text())]
    checks['outbound_requests_are_plc_messages'] = recorded_out == out_msgs
    checks['inbound_messages_are_plc_messages'] = recorded_in == in_msgs
    exchange = [row['exchange_ms'] for row in rows]
    return {'passed': all(checks.values()), 'checks': checks, 'scans': len(rows),
            'outbound_messages': len(out_msgs), 'inbound_messages': len(in_msgs),
            'exchange_ms': {'mean': sum(exchange) / len(exchange) if exchange else None, 'max': max(exchange) if exchange else None},
            'auditor_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'scope': 'Robot-cell supervisor transactions only; plant physics are judged by the cycle reader.'}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('folder', type=Path)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    try:
        result = audit(a.folder)
    except Exception as exc:
        result = {'passed': False, 'error': repr(exc)}
    a.output.write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result['passed'] else 1)


if __name__ == '__main__':
    main()
