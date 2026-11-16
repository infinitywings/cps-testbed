"""Ordered call trace of the dry-line controllers (sub-phase R4-0); pure Python, no Isaac.

`CallTrace.wrap(obj, name, methods)` replaces the listed bound methods on that instance with recording wrappers. Each
call writes one JSON row (frame, owner, method, arguments, return value) before it returns, in call order. Dataclass
arguments are written with their class name so a replay can rebuild them. `note()` records driver glue inputs. The
wrapped objects behave exactly as before; the trace never feeds anything back.
"""
from __future__ import annotations

from dataclasses import asdict, is_dataclass
import gzip
import json


def encode(value):
    if is_dataclass(value) and not isinstance(value, type):
        return {'__dataclass__': type(value).__name__, **{k: encode(v) for k, v in asdict(value).items()}}
    if isinstance(value, dict):
        return {str(k): encode(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [encode(v) for v in value]
    return value


class CallTrace:
    def __init__(self, path):
        self.stream = gzip.open(path, 'wt', encoding='utf-8', compresslevel=1)
        self.frame = 0
        self.rows = 0

    def write(self, row):
        self.stream.write(json.dumps({'frame': self.frame, **row}, separators=(',', ':'), allow_nan=False) + '\n')
        self.rows += 1

    def wrap(self, obj, name, methods):
        for method in methods:
            bound = getattr(obj, method)

            def recorded(*args, _bound=bound, _method=method, **kwargs):
                result = _bound(*args, **kwargs)
                self.write({'kind': 'call', 'owner': name, 'method': _method, 'args': encode(list(args)),
                            'kwargs': encode(kwargs), 'result': encode(result)})
                return result
            setattr(obj, method, recorded)
        return obj

    def note(self, kind, **values):
        self.write({'kind': 'note', 'note': kind, **encode(values)})

    def close(self):
        self.stream.close()
