"""S1 W4 supplementary check: the W1-layout projection of a W4 R4-P1 replay trace equals W1's trace row by row.

A W4 trace row has the W4 layout (written = N_IW input words + 4 * N_IL, qw = N_QW words). Dropping the words appended
by W4 (input words W1_N_IW..N_IW, output words W1_N_QW..N_QW) gives a W1-layout row, which must equal the row W1
recorded for the same replay; the dropped words must all be zero.
"""
import argparse
import gzip
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sim.materialflow import dry_io  # noqa: E402


def rows(path):
    with gzip.open(path, 'rt') as f:
        for line in f:
            yield json.loads(line)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--w4-trace', type=Path, required=True)
    ap.add_argument('--w1-trace', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    a = ap.parse_args()
    n = differ = nonzero = 0
    first = []
    digest = hashlib.sha256()
    for w4, w1 in zip(rows(a.w4_trace), rows(a.w1_trace), strict=True):
        written, qw = w4['written'], w4['qw']
        if any(written[dry_io.W1_N_IW:dry_io.N_IW]) or any(qw[dry_io.W1_N_QW:]):
            nonzero += 1
        proj = {**w4, 'written': written[:dry_io.W1_N_IW] + written[dry_io.N_IW:], 'qw': qw[:dry_io.W1_N_QW]}
        if proj != w1:
            differ += 1
            if len(first) < 5:
                first.append({'frame': w4.get('frame'), 'block': w4.get('block'), 'tick': w4.get('tick')})
        digest.update(json.dumps(proj, separators=(',', ':'), sort_keys=True).encode())
        n += 1
    out = {'w4_trace': a.w4_trace.as_posix(), 'w1_trace': '/'.join(a.w1_trace.parts[-3:]), 'rows': n,
           'rows_differing_from_w1_after_projection': differ, 'rows_with_nonzero_appended_words': nonzero,
           'first_differences': first, 'projected_sha256': digest.hexdigest(),
           'passed': n > 0 and differ == 0 and nonzero == 0}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(out, indent=2) + '\n')
    print(json.dumps(out))
    return 0 if out['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
