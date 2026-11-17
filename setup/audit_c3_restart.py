"""C3-P2 reader: coordinated restart of the closed-loop cell (plant PLC, native wet owner, Isaac) (phase C3).

Reads segment 1 (checkpoint at frame F, declared crash at frame G) and segment 2 (every participant restored, Isaac
re-executed to F from the journals, live afterwards) and their robot job-server traces. Criteria:
  R1 segment 1 ended by its declared crash after its checkpoint: c3_checkpoint.json at F, c3_crash.json at G > F, the
     series classified c3_declared_crash; segment 2 wrote result.json and c3_resumed_live.json at F;
  R2 the restored peers start where the checkpoint left them: the PLC's retained dry acknowledgement equals the
     journal's last dry sequence at F, its wet acknowledgement equals the worker's checkpoint sequence, and the
     restored wet owner reopened at the checkpoint epoch;
  R3 Isaac re-execution reproduced the journal: segment 2's replayed dry transactions equal segment 1's journal up
     to F (frame, block, tick, sequence, written registers, output words) one for one, and its replayed wet steps equal
     segment 1's (commands and snapshots);
  R4 Isaac was deterministic up to F: every robot plc_command (frame, sim time, PLC words, measured joints) and every
     job reply up to F is identical in the two job-server traces;
  R5 no transaction lost or applied twice after the restore: segment 2's dry sequences advance by exactly one over the
     whole run; its wet PLC trace has every tick once, in order, with sequences advancing by one; its native
     transactions carry consecutive epochs from 1, all consumed with matching receipts, and the first one after the
     restore takes the checkpoint epoch + 1.
Reported, not judged: segment 1 vs segment 2 between F and G (redone work), the restored wet owner's pre-step
differences, the plant rows after F against segment 1's.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path


def jl(path):
    return [json.loads(x) for x in Path(path).open() if x.strip()]


def job_events(path, upto=None):
    out = {'plc_command': {}, 'job_reply': {}}
    for e in jl(path):
        if e.get('event') in out and (upto is None or e['frame'] <= upto):
            if e['event'] == 'plc_command':
                out['plc_command'][e['frame']] = (e['sim_s'], e['qw'], e['q'])
            else:
                out['job_reply'][e['frame']] = e['job']
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument('segment1', type=Path, help='segment-1 attempt folder')
    p.add_argument('segment2', type=Path, help='segment-2 attempt folder')
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    s1, s2 = a.segment1, a.segment2
    series1 = json.loads((s1.parent / 'series.json').read_text())
    att1 = next(x for x in series1['attempts'] if Path(x['output']).name == s1.name)
    ck = json.loads((s1 / 'c3_checkpoint.json').read_text())
    crash = json.loads((s1 / 'c3_crash.json').read_text())
    F, G = ck['frame'], crash['frame']
    live = json.loads((s2 / 'c3_resumed_live.json').read_text()) if (s2 / 'c3_resumed_live.json').exists() else {}
    r1 = att1['classification'] == 'c3_declared_crash' and G > F and (s2 / 'result.json').exists() and live.get('frame') == F
    rest = json.loads((s2 / 'c3_restore.json').read_text())
    j1 = jl(s1 / 'dry_plc_journal.jsonl')
    upto = [r for r in j1 if r['frame'] <= F]
    wr = rest['wet_restore']
    r2 = (rest['plc']['restored_dry_ack'] == upto[-1]['seq'] == rest['plc']['journal_last_seq']
          and wr['wet_ack'] == wr['wet_sequence'] == ck['wet']['wet_sequence']
          and wr['checkpoint']['owner_epoch'] == ck['wet']['owner_epoch'])
    rows2 = [json.loads(x) for x in gzip.open(s2 / 'dry_plc_trace.jsonl.gz', 'rt')]
    rep = [r for r in rows2 if r.get('replayed')]
    keys = ('frame', 'block', 'tick', 'seq', 'written', 'qw', 'ql')
    dry_equal = len(rep) == len(upto) and all(all(x[k] == y[k] for k in keys) for x, y in zip(rep, upto))
    w1 = [x for x in jl(s1 / 'wet_transactions.jsonl') if x['request']['operation'] == 'step'][:F // 12]
    w2 = [x for x in jl(s2 / 'wet_transactions.jsonl') if x.get('replayed')]
    wet_equal = len(w2) == len(w1) == F // 12 and all(
        x['request']['payload']['commands'] == y['request']['payload']['commands'] and x['response']['snapshot'] == y['response']['snapshot']
        for x, y in zip(w2, w1))
    r3 = dry_equal and wet_equal
    t1 = s1.parent / f'{s1.name}_motion_client_trace.jsonl'
    t2 = s2.parent / f'{s2.name}_motion_client_trace.jsonl'
    e1, e2 = job_events(t1, F), job_events(t2, F)
    r4 = bool(e1['plc_command']) and e1 == e2
    after1, after2 = job_events(t1, G), job_events(t2, G)
    redo = {'plc_command_frames': sum(1 for f in after1['plc_command'] if f > F),
            'plc_command_equal': sum(1 for f, v in after1['plc_command'].items() if f > F and after2['plc_command'].get(f) == v)}
    seqs = [r['seq'] for r in rows2]
    dry_cont = all(b == a_ % 65535 + 1 for a_, b in zip(seqs, seqs[1:]))
    wet_trace = jl(s2 / 'native_line' / 'wet_plc_trace.jsonl')
    ticks = [x['tick'] for x in wet_trace]
    wseq = [x['seq'] for x in wet_trace]
    wet_cont = ticks == list(range(ticks[0], ticks[0] + len(ticks))) and all(b == a_ % 65535 + 1 for a_, b in zip(wseq, wseq[1:]))
    res = json.loads((s2 / 'native_line' / 'result.json').read_text())
    txs = sorted(res['transactions'].values(), key=lambda t: t['epoch'])
    epochs = [t['epoch'] for t in txs]
    after = [t for t in txs if t['epoch'] > ck['wet']['owner_epoch']]
    epochs_ok = (epochs == list(range(1, len(epochs) + 1)) and all(t['status'] == 'consumed' and t.get('payload_matches') for t in txs)
                 and bool(after) and after[0]['epoch'] == ck['wet']['owner_epoch'] + 1)
    r5 = dry_cont and wet_cont and epochs_ok
    checks = {'R1_declared_crash_and_resume': r1, 'R2_peers_restored_at_checkpoint': r2, 'R3_reexecution_equals_journal': r3,
              'R4_isaac_deterministic_to_checkpoint': r4, 'R5_no_loss_no_duplicate': r5}
    out = {'segment1': str(s1), 'segment2': str(s2), 'checkpoint_frame': F, 'crash_frame': G, 'checks': checks,
           'passed': all(checks.values()),
           'detail': {'dry_replayed': len(rep), 'dry_journal_to_F': len(upto), 'dry_equal': dry_equal, 'wet_replayed': len(w2),
                      'wet_equal': wet_equal, 'plc_commands_to_F': len(e1['plc_command']), 'dry_transactions_seg2': len(rows2),
                      'dry_sequence_continuous': dry_cont, 'wet_trace_continuous': wet_cont, 'wet_ticks': [ticks[0], ticks[-1]],
                      'native_epochs': [epochs[0], epochs[-1]] if epochs else None, 'epochs_ok': epochs_ok,
                      'first_epoch_after_restore': after[0]['epoch'] if after else None,
                      'checkpoint_owner_epoch': ck['wet']['owner_epoch'], 'restore': rest,
                      'redone_between_F_and_G': redo, 'segment1_attempt': att1},
           'reader_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    a.output.write_text(json.dumps(out, indent=2, default=str) + '\n')
    print(json.dumps({k: out[k] for k in ('checks', 'passed')}, indent=1))
    raise SystemExit(0 if out['passed'] else 1)


if __name__ == '__main__':
    main()
