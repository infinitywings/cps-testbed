"""Native runtime identity and endpoint ownership helpers."""
import hashlib
import os
from pathlib import Path


def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def owns_listener(pid,port):
    sockets=set()
    try:
        for path in (Path('/proc')/str(pid)/'fd').iterdir():
            try:
                value=os.readlink(path)
                if value.startswith('socket:['):sockets.add(value[8:-1])
            except OSError:pass
        for name in ['tcp','tcp6']:
            for line in (Path('/proc/net')/name).read_text().splitlines()[1:]:
                fields=line.split()
                if fields[3]=='0A' and int(fields[1].rsplit(':',1)[1],16)==port and fields[9] in sockets:return True
    except OSError:return False
    return False
