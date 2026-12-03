"""C3-P1: causal open-loop replay of a coupled C2 cycle through the C3 plant PLC, with declared runtime restarts.

Run inside the CPS WSL distro with the OPC UA client interpreter. The order is C2-P1's: wet ticks 1 .. join-1, then the
dry trace in file order with the wet transaction of macro step i (tick join+i-1) just before the S transaction of frame
12*i. Inputs are the recorded registers and rows of the C2 run; every output image (dry, and wet including the heads)
must equal that run's recording, because the C3 program is the C2 program with its variables retained.

Restarts (--restart N:MODE, N = completed transactions before the event, any number of events):
  stop      graceful SIGTERM after transaction N, restart, recover;
  kill      SIGKILL of the runtime after transaction N, restart, recover (journal re-drive from the retained state);
  inflight  transaction N+1 is written (Req included) and the runtime is killed before its outputs are read; restart,
            recover; the in-flight transaction's outputs come from the recovery.
Criteria: every output image equals the recording (including the in-flight ones and every re-driven one); after each
restart the retained acknowledgements form one journal prefix; the number of transactions applied equals the
recording's (none lost, none twice); the run ends with the recording's final images.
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
from sim.materialflow.line_channels import thermal_line_spec  # noqa: E402
from sim.materialflow.plc_restart import PLCJournal, RetainPlantRuntime, dry_drive, wet_drive  # noqa: E402


def main():
    p = argparse.ArgumentParser()
    p.add_argument('case', type=Path, help='coupled C2 cycle attempt folder')
    p.add_argument('--build', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--restart', action='append', default=[], help='N:MODE with MODE stop, kill or inflight')
    a = p.parse_args()
    out = a.output
    out.mkdir(parents=True, exist_ok=False)
    events = {}
    for spec_ in a.restart:
        n, mode = spec_.split(':')
        if mode not in ('stop', 'kill', 'inflight'):
            raise SystemExit('restart mode must be stop, kill or inflight')
        events[int(n)] = mode
    c = a.case
    m = json.loads((c / 'manifest.json').read_text())
    nl = m['plan']['native_line']
    jt = json.loads((c / 'native_line/join.json').read_text())['join_tick']
    spec, hw = thermal_line_spec(1, cip=True, filling=True, steady_local=nl.get('steady_local', False))
    public = list(dict.fromkeys(hw['public_controller_channels'] + ['hot.reservoirTemperature', 'cold.reservoirTemperature']))
    cfg = wet_plc.config({'n_lines': 1, 'lines': [{'program': nl['program'], 'start_s': nl['start_s']}], 'purge': False})
    recorded_wet = [json.loads(x) for x in (c / 'native_line/wet_plc_trace.jsonl').open()]
    rows = csv.DictReader((c / 'native_line/line_res.csv').open())
    next(rows)
    runtime = RetainPlantRuntime(a.build, out / 'runtime')
    receipt = runtime.start()
    journal = PLCJournal(out / 'journal.jsonl')
    st = {'transactions': 0, 'dry': 0, 'wet': 0, 'dry_mismatch': 0, 'wet_mismatch': 0, 'restarts': []}
    first = []
    chain = hashlib.sha256()
    result = {'case': str(c), 'events': {str(k): v for k, v in events.items()}, 'build_receipt': receipt}
    clients = {}

    def connect(previous=None):
        clients['wet'] = wet_plc.WetPLCClient(port=15206)
        clients['dry'] = dry_plc.DryPLCClient()
        if previous:
            for k in ('wet', 'dry'):
                clients[k].sequence = previous[k]

    def disconnect():
        seqs = {k: clients[k].sequence for k in clients}
        for cl in clients.values():
            try:
                cl.close()
            except OSError:
                pass
        return seqs

    def check(channel, key, qw, ql, rqw, rql):
        if channel == 'dry':  # S0-6P: compare and chain the legacy part; appended output words must stay zero
            qw, appended = dry_io.legacy_qw(qw)
            st['appended_nonzero'] = st.get('appended_nonzero', 0) + appended
            bad = qw != rqw or ql != rql or bool(appended)
        else:
            bad = qw != rqw or ql != rql
        st[channel + '_mismatch'] += bad
        if bad and len(first) < 10:
            first.append({'channel': channel, 'at': key})
        chain.update(json.dumps([channel, key, qw, ql], separators=(',', ':')).encode())

    def restart(mode, inflight=None):
        seqs = disconnect()
        ev = runtime.restart('stop' if mode == 'stop' else 'kill')
        connect(seqs)
        report, res = journal.recover(clients['dry'], clients['wet'], inflight=inflight)
        ev.update(recovery=report, at_transaction=st['transactions'], requested=mode)
        st['restarts'].append(ev)
        return res

    def transact(channel, regs_fn, rec_key, rqw, rql):
        n = st['transactions']
        if events.get(n) in ('stop', 'kill'):
            restart(events[n])
        cl = clients[channel]
        seq = cl.sequence % 65535 + 1
        cl.sequence = seq
        regs = regs_fn(seq)
        if events.get(n) == 'inflight':
            if channel == 'dry':
                for start in range(1, dry_io.N_IW, 123):
                    cl.write(start, regs[start:min(start + 123, dry_io.N_IW)])
                for start in range(dry_io.N_IW, len(regs), 120):
                    cl.write(start, regs[start:min(start + 120, len(regs))])
                cl.write(0, [seq])
            else:
                cl.write_image(regs)
            qw, ql = restart('inflight', inflight=(channel, seq, regs))
        elif channel == 'dry':
            qw, ql = dry_drive(cl, regs, seq)
        else:
            qw, ql = wet_drive(cl, regs, seq)
        journal.record(channel, seq, regs, qw, ql)
        st['transactions'] += 1
        st[channel] += 1
        check(channel, rec_key, qw, ql, rqw, rql)
        return qw, ql

    try:
        connect()

        def wet_tick(tick, row):
            seen = {k: float(row[k]) for k in public}
            rec = recorded_wet[tick - 1]
            if rec['tick'] != tick:
                raise ValueError('recorded wet trace misaligned')
            transact('wet', lambda seq: wet_plc.input_image(seq, tick, cfg, seen), tick, rec['qw'], rec['ql'])

        for tick in range(1, jt):
            wet_tick(tick, next(rows))
        step = 0
        for raw in gzip.open(c / 'dry_plc_trace.jsonl.gz', 'rt'):
            r = json.loads(raw)
            if r['block'] == 'S':
                step += 1
                if r['frame'] != 12 * step:
                    raise ValueError('S transaction frame does not match the macro step')
                wet_tick(jt + step - 1, next(rows))
            written = dry_io.from_legacy_written(r['written'])  # S0-6P: legacy-layout trace
            transact('dry', lambda seq: [seq] + written[1:], (r['frame'], r['block']), r['qw'], r['ql'])
        expected = len(recorded_wet) + sum(1 for _ in gzip.open(c / 'dry_plc_trace.jsonl.gz', 'rt'))
        result.update(stats=st, first_differences=first, chain_sha256=chain.hexdigest(), steps=step, expected_transactions=expected)
        recs = st['restarts']
        result['passed'] = (st['dry_mismatch'] == 0 and st['wet_mismatch'] == 0 and st['transactions'] == expected
                            and len(recs) == len(events) and all(r['recovery']['re_driven_mismatches'] == 0 for r in recs))
    finally:
        disconnect() if clients else None
        result['runtime_exit'] = runtime.stop()
        (out / 'summary.json').write_text(json.dumps(result, indent=2, default=str))
    print(json.dumps({k: v for k, v in result.items() if k not in ('build_receipt',)}, indent=1, default=str)[:4000])
    raise SystemExit(0 if result.get('passed') else 1)


if __name__ == '__main__':
    main()
