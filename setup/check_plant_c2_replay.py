"""C2-P1 / C2-P1d: one causal open-loop replay of a coupled cycle through the C2 plant PLC (both channels, one runtime).

Run inside the CPS WSL distro with the OPC UA client interpreter. Order is the cycle's: wet ticks 1 .. join-1
(production, before any dry transaction), then the dry trace in file order (K, C every 6 frames, S every 12), with the
wet transaction of macro step i (tick join+i-1) issued just before the S transaction of frame 12*i.
Dry inputs are the recorded registers verbatim; wet inputs are the recorded line rows (2^-40 quantized by the client).
The dose request reaching the twin is the feed bit of the previous S output, exactly what the driver passes the worker.

Criteria (C2-P1): every dry output image equals the recording; every wet non-head command and line status equals the
recording; the head image equals the DoseGrant twin at every tick; every request is granted at its first tick and the
staged head equals the request; DONE count 4 per lane. RecipePLC twin clean throughout.
C2-P1d (--deny-kg 1.5, both lanes WAIT) and C2-P1d2 (--deny-kg 2.5 --expect-wait B: lane A is granted under the one-lane
rule, B waits on the reservation): the receiver reading seen by the PLC and the twins is replaced from the first request
tick for 30 s; criteria: 0 twin differences, WAIT observed on exactly the expected lanes with the head closed throughout,
their grant at the first tick after the window, the others granted at the first request tick (dry and non-head images are
not compared: the inputs differ).
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sim.materialflow import dry_io, dry_plc, wet_plc  # noqa: E402
from sim.materialflow.dose_grant import DoseTwin  # noqa: E402
from sim.materialflow.dry_plc import PlantPLCRuntime  # noqa: E402
from sim.materialflow.line_channels import thermal_line_spec  # noqa: E402
from sim.materialflow.recipe_plc import RecipePLC  # noqa: E402

HEADS = ('line1_fill_a', 'line1_fill_b')
RECEIVER = 'line[1].measuredReceiverMass'


def dry_exchange(client, regs, timeout=5.):
    """DryPLCClient.exchange with the recorded registers written verbatim (same chunking, fresh sequence)."""
    client.sequence = client.sequence % 65535 + 1
    total = len(regs)
    for start in range(1, dry_io.N_IW, 123):
        client.write(start, regs[start:min(start + 123, dry_io.N_IW)])
    for start in range(dry_io.N_IW, total, 120):
        client.write(start, regs[start:min(start + 120, total)])
    client.write(0, [client.sequence])
    deadline = time.monotonic() + timeout
    while client.read(2048, 1)[0] != client.sequence:
        if time.monotonic() >= deadline:
            raise TimeoutError('dry channel did not acknowledge')
        time.sleep(.0005)
    qw = []
    for start in range(0, dry_io.N_QW, 125):
        qw += client.read(2048 + start, min(125, dry_io.N_QW - start))
    raw = []
    for start in range(0, 4 * dry_io.N_QL, 124):
        raw += client.read(4096 + start, min(124, 4 * dry_io.N_QL - start))
    import struct
    ql = [struct.unpack('>q', struct.pack('>4H', *raw[4 * i:4 * i + 4]))[0] for i in range(dry_io.N_QL)]
    return qw, ql


def main():
    p = argparse.ArgumentParser()
    p.add_argument('case', type=Path, help='coupled C1 cycle attempt folder')
    p.add_argument('--build', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--deny-kg', type=float)
    p.add_argument('--deny-s', type=float, default=30.)
    p.add_argument('--expect-wait', default='AB', help='lanes expected to WAIT in the denial window (others granted at once)')
    a = p.parse_args()
    out = a.output
    out.mkdir(parents=True, exist_ok=False)
    c = a.case
    m = json.loads((c / 'manifest.json').read_text())
    nl = m['plan']['native_line']
    jt = json.loads((c / 'native_line/join.json').read_text())['join_tick']
    spec, hw = thermal_line_spec(1, cip=True, filling=True, steady_local=nl.get('steady_local', False))
    public = list(dict.fromkeys(hw['public_controller_channels'] + ['hot.reservoirTemperature', 'cold.reservoirTemperature']))
    cfg = wet_plc.config({'n_lines': 1, 'lines': [{'program': nl['program'], 'start_s': nl['start_s']}], 'purge': False})
    recipe = RecipePLC([(nl['program'], nl['start_s'])])
    dose = DoseTwin()
    payload = {k: 0. for k in spec['payload']}
    recorded_wet = [json.loads(x) for x in (c / 'native_line/wet_plc_trace.jsonl').open()]
    recorded_steps = [json.loads(x)['request']['payload']['commands'] for x in (c / 'wet_transactions.jsonl').open()
                      if json.loads(x)['request']['operation'] == 'step']
    rows = csv.DictReader((c / 'native_line/line_res.csv').open())
    next(rows)
    deny = a.deny_kg is not None
    runtime = PlantPLCRuntime(a.build, out / 'runtime')
    receipt = runtime.start()
    result = {'case': str(c), 'mode': 'deny' if deny else 'replay', 'deny_kg': a.deny_kg, 'deny_s': a.deny_s, 'build_receipt': receipt}
    wet = dry = None
    st = {'wet': 0, 'dry': 0, 'dry_image_mismatch': 0, 'wet_nonhead_mismatch': 0, 'twin_recipe_diff': 0, 'twin_dose_diff': 0,
          'protocol_errors': 0, 'request_not_granted_at_once': 0, 'head_ne_request': 0, 'request_ne_recorded': 0,
          'wait_ticks': {'A': 0, 'B': 0}, 'head_open_in_wait': 0, 'first_request_tick': None, 'grant_ticks': {'A': [], 'B': []}}
    first = []
    chain = hashlib.sha256()
    deny_until = None
    try:
        wet = wet_plc.WetPLCClient(port=15206)
        dry = dry_plc.DryPLCClient()
        feed = {'A': 0., 'B': 0.}

        def wet_tick(tick, row, request):
            nonlocal payload, deny_until
            seen = {k: float(row[k]) for k in public}
            if deny and request and (request['A'] or request['B']) and st['first_request_tick'] is None:
                st['first_request_tick'] = tick
                deny_until = tick + round(a.deny_s / .1)
            if deny and deny_until is not None and tick < deny_until:
                seen[RECEIVER] = a.deny_kg
            qw, ql, _ = wet.exchange(tick, cfg, seen)
            cmd, status, numbers = wet_plc.decode(qw, ql, 1)
            st['wet'] += 1
            st['protocol_errors'] += bool(status['configured'] != 1 or status['safe_latched'] or status['fault'] or ql[0] != tick)
            q = {k: wet_plc.dequantize(wet_plc.quantize(v)) for k, v in seen.items()}
            scanned = recipe.scan(tick * .1, q, payload)
            twin = dict(payload if scanned is None else scanned)
            req = request or {'A': 0., 'B': 0.}
            dose.scan(tick, recipe, q, req)
            plc = {k: cmd[k] / 1000 for k in payload}
            rdiff = {k: (plc[k], twin[k]) for k in twin if k not in HEADS and plc[k] != twin[k]}
            ddiff = dose.compare(cmd, status, numbers)
            st['twin_recipe_diff'] += bool(rdiff)
            st['twin_dose_diff'] += bool(ddiff)
            for i, L in enumerate('AB'):
                g = dose.lanes[L]
                if g.state == 3:
                    st['wait_ticks'][L] += 1
                    st['head_open_in_wait'] += cmd[HEADS[i]] != 0
                if g.state == 2 and g.open_tick == tick:
                    st['grant_ticks'][L].append(tick)
                if not deny:
                    st['request_not_granted_at_once'] += bool(req[L]) and g.state != 2
                    st['head_ne_request'] += (cmd[HEADS[i]] == 1000) != bool(req[L])
            if not deny:
                rec = recorded_wet[tick - 1]
                if rec['tick'] != tick:
                    raise ValueError('recorded wet trace misaligned')
                rcmd, rstatus, _ = wet_plc.decode(rec['qw'], rec['ql'], 1)
                nonhead = any(cmd[k] != rcmd[k] for k in cmd if k not in HEADS) or status['lines'] != rstatus['lines']
                st['wet_nonhead_mismatch'] += nonhead
            else:
                nonhead = False
            if (rdiff or ddiff or nonhead) and len(first) < 10:
                first.append({'tick': tick, 'recipe': rdiff, 'dose': ddiff, 'nonhead': nonhead})
            staged = dict(plc)
            payload = staged
            line = json.dumps({'tick': tick, 'qw': qw, 'ql': ql, 'req': [req['A'], req['B']],
                               'dose': [dose.lanes[L].state for L in 'AB']}, separators=(',', ':'))
            chain.update(line.encode())

        for tick in range(1, jt):
            wet_tick(tick, next(rows), None)
        step = 0
        for raw in gzip.open(c / 'dry_plc_trace.jsonl.gz', 'rt'):
            r = json.loads(raw)
            if r['block'] == 'S':
                step += 1
                if r['frame'] != 12 * step:
                    raise ValueError('S transaction frame does not match the macro step')
                if not deny and {k: float(v) for k, v in recorded_steps[step - 1].items()} != feed:
                    st['request_ne_recorded'] += 1
                wet_tick(jt + step - 1, next(rows), dict(feed))
            qw, ql = dry_exchange(dry, dry_io.from_legacy_written(r['written']))  # S0-6P: legacy-layout trace
            st['dry'] += 1
            old_qw, appended = dry_io.legacy_qw(qw)
            st['appended_nonzero'] = st.get('appended_nonzero', 0) + appended
            if not deny and (old_qw != r['qw'] or ql != r['ql'] or appended):
                st['dry_image_mismatch'] += 1
                if len(first) < 10:
                    first.append({'frame': r['frame'], 'block': r['block'], 'dry_image_mismatch': True})
            if r['block'] == 'S':
                o = dry_io.unpack_outputs(qw, ql)
                feed = {L: float(bool(o['FCmd'][i] & 16)) for i, L in enumerate('AB')}
        dones = {L: dose.lanes[L].dones for L in 'AB'}
        result.update(stats=st, dones=dones, first_differences=first, chain_sha256=chain.hexdigest(), steps=step,
                      reported_kg={L: dose.lanes[L].last_reported_kg for L in 'AB'})
        if deny:
            restored = deny_until
            grants = {L: st['grant_ticks'][L] for L in 'AB'}
            result['restored_tick'] = restored
            result['passed'] = (st['twin_recipe_diff'] == 0 and st['twin_dose_diff'] == 0 and st['protocol_errors'] == 0
                                and all((st['wait_ticks'][L] > 0) == (L in a.expect_wait) for L in 'AB') and st['head_open_in_wait'] == 0
                                and all(grants[L] and grants[L][0] == (restored if L in a.expect_wait else st['first_request_tick']) for L in 'AB'))
        else:
            result['passed'] = (all(st[k] == 0 for k in ('dry_image_mismatch', 'wet_nonhead_mismatch', 'twin_recipe_diff', 'twin_dose_diff',
                                                         'protocol_errors', 'request_not_granted_at_once', 'head_ne_request', 'request_ne_recorded'))
                                and dones == {'A': 4, 'B': 4} and st['wet'] == len(recorded_wet))
    finally:
        for client in (wet, dry):
            if client:
                try:
                    client.close()
                except OSError:
                    pass
        result['runtime_exit'] = runtime.stop()
        (out / 'summary.json').write_text(json.dumps(result, indent=2, default=str))
    print(json.dumps({k: v for k, v in result.items() if k not in ('build_receipt',)}, indent=1, default=str)[:3000])
    raise SystemExit(0 if result.get('passed') else 1)


if __name__ == '__main__':
    main()
