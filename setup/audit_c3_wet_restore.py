"""C3-W1 reader: checkpoint/restore of the native wet plant owner (phase C3).

Reads one setup/probe_native_checkpoint.py output folder and the recording it replayed. Criteria (plan, C3-W1):
  W1 the uninterrupted owner A equals the recording's line_res.csv bit for bit (every row up to K+M);
  W2 the restored owner's epoch and commit reference equal the checkpoint's;
  W3 every transaction in the window has the same epoch in A and B and is consumed in both, with matching receipts
     (io_events model_receipt_observed payloads equal the staged payloads);
  W4 over the window (B's stepped rows), |B - A| <= 1e-6 kg on every mass (names ending in mass/Mass, tracer masses
     and transferred masses), <= 1e-5 K on temperatures, <= 1 J on energies (energy, enthalpy, heat, exchange, work);
  W5 discrete (boolean) differences only in B's pre-step row; reported.
Other channels (flows, levels, positions) are reported, not judged.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path


def num(v):
    if v in ('True', 'true'):
        return 1.
    if v in ('False', 'false'):
        return 0.
    return float(v)


def kind(name):
    n = name.lower()
    if n.endswith('mass') or 'transferredmass' in n or n.endswith('tracermass'):
        return 'mass'
    if 'temperature' in n or n.endswith('.t'):
        return 'temperature'
    if any(k in n for k in ('energy', 'enthalpy', 'heat', 'exchange', 'work')):
        return 'energy'
    return 'other'


BOUND = {'mass': 1e-6, 'temperature': 1e-5, 'energy': 1.}


def receipts(folder):
    out = {}
    for line in (folder / 'io_events.jsonl').open():
        e = json.loads(line)
        if e['event'] == 'model_receipt_observed':
            out[e['transaction_id']] = e['receipt']
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument('probe', type=Path)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    d = a.probe
    pr = json.loads((d / 'probe.json').read_text())
    K, M = pr['checkpoint_tick'], pr['horizon']
    ref = list(csv.DictReader((Path(pr['reference']) / 'line_res.csv').open()))
    A = list(csv.DictReader((d / 'rows_A.csv').open()))
    B = list(csv.DictReader((d / 'rows_B.csv').open()))
    w1 = len(A) == K + M + 1 and all(num(r[k]) == num(ref[i][k]) for i, r in enumerate(A) for k in r)
    ro = pr['restore_open']
    w2 = ro['owner_epoch'] == ro['checkpoint_epoch'] and ro['owner_commit_bit'] == ro['checkpoint_commit_bit']
    ta, tb = pr['A_transactions_after_K'], pr['B_transactions']
    ra, rb = receipts(d / 'A'), receipts(d / 'B')
    w3 = (set(ta) == set(tb) and all(ta[t] == tb[t] and tb[t]['status'] == 'consumed' for t in ta)
          and all(ra[t]['payload'] == rb[t]['payload'] and ra[t]['epoch'] == rb[t]['epoch'] for t in ta))
    worst = {}
    bools = {}
    for i, (x, y) in enumerate(zip(A[K:], B)):
        for k in x:
            if k == 'time':
                continue
            if x[k] in ('True', 'False'):
                if x[k] != y[k]:
                    bools.setdefault(k, []).append(i)
                continue
            dd = abs(num(x[k]) - num(y[k]))
            if i and dd > worst.get(k, (0.,))[0]:
                worst[k] = (dd, float(x['time']))
    by = {}
    for k, (dd, t) in worst.items():
        c = kind(k)
        if dd > by.get(c, (0., None, None))[0]:
            by[c] = (dd, k, t)
    w4 = len(B) == M + 1 and all(by.get(c, (0.,))[0] <= BOUND[c] for c in BOUND)
    w5 = all(v == [0] for v in bools.values())
    checks = {'W1_uninterrupted_equals_recording': w1, 'W2_restored_epoch_and_commit': w2,
              'W3_window_transactions_same_epoch_consumed': w3, 'W4_bounded_continuation': w4,
              'W5_discrete_only_pre_step': w5}
    out = {'probe': str(d), 'checkpoint_tick': K, 'horizon': M, 'checks': checks, 'passed': all(checks.values()),
           'window_transactions': {t: tb[t]['epoch'] for t in tb}, 'restore_open': ro,
           'worst_by_kind': {c: {'abs': v[0], 'channel': v[1], 'time_s': v[2]} for c, v in by.items()},
           'boolean_differences': bools, 'bounds': BOUND,
           'reader_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    a.output.write_text(json.dumps(out, indent=2) + '\n')
    print(json.dumps({k: out[k] for k in ('checks', 'passed', 'worst_by_kind')}, indent=1))
    raise SystemExit(0 if out['passed'] else 1)


if __name__ == '__main__':
    main()
