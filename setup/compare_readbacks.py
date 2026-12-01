"""Compare two reader readbacks field by field (reader-revision regressions).

    python setup/compare_readbacks.py --base <readback.json> --revised <readback.json> [--allow-extra KEY ...]

Prints every differing JSON path and exits 1 if any differ. --allow-extra names top-level keys the revised readback may
add (none by default), so a regression claim of "identical" is exact.
"""
import argparse
import json
from pathlib import Path


def diff(a, b, path='$'):
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k in sorted(set(a) | set(b), key=str):
            if k not in a or k not in b:
                out.append(f'{path}.{k}: only in {"revised" if k in b else "base"}')
            else:
                out += diff(a[k], b[k], f'{path}.{k}')
        return out
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return [f'{path}: length {len(a)} != {len(b)}']
        return [d for k, (x, y) in enumerate(zip(a, b)) for d in diff(x, y, f'{path}[{k}]')]
    return [] if a == b else [f'{path}: {a!r} != {b!r}']


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('--base', type=Path, required=True)
    p.add_argument('--revised', type=Path, required=True)
    p.add_argument('--allow-extra', nargs='*', default=[])
    a = p.parse_args()
    base, revised = json.loads(a.base.read_text()), json.loads(a.revised.read_text())
    for k in a.allow_extra:
        if k not in base:
            revised.pop(k, None)
    found = diff(base, revised)
    print(json.dumps({'base': str(a.base), 'revised': str(a.revised), 'identical': not found, 'differences': found[:50],
                      'difference_count': len(found)}, indent=2))
    raise SystemExit(0 if not found else 1)


if __name__ == '__main__':
    main()
