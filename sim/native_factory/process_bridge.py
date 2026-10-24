"""Windows owner of one persistent native-factory FMU worker."""
import json
import os
from pathlib import Path
import queue
import subprocess
import threading
from sim.processnet.bridge import ProcessBridge, linux_path

class NativeProcessBridge(ProcessBridge):
    def __init__(self, config, output):
        root = Path(__file__).resolve().parents[2]; output = Path(output)
        self.sequence = 0; self.snapshot = {}; self.responses = queue.Queue(); self.closed = False
        self.log = (output / 'process_worker.stderr.log').open('w', encoding='utf-8')
        self.audit = (output / 'process_transactions.jsonl').open('w', encoding='utf-8', buffering=1)
        command = ['wsl', '-d', 'CPS-OpenModelica-1.27.1', '--cd', linux_path(root), '--',
                   '/opt/cps-modelica/venv/bin/python', '-m', 'sim.native_factory.process_worker']
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.log,
            text=True, encoding='utf-8', bufsize=1, creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        def reader():
            try:
                for line in self.process.stdout:
                    self.responses.put(json.loads(line))
            except BaseException as exc:
                self.responses.put(exc)
            finally:
                self.responses.put(EOFError('Native FMU worker closed its protocol'))
        self.reader = threading.Thread(target=reader, daemon=True); self.reader.start()
        try:
            self.prefix = self.call('initialize', {'config': config, 'output': linux_path(output / 'process_manifest')}, timeout=1800)
        except BaseException:
            self.abort(); raise

    def step(self, fill_permits):
        self.call('step', {'fill_permits': fill_permits})

    def claim_physically_held(self, item_id):
        return self.call('claim', {'item_id': item_id})

    def complete(self, job_id, delivered, evidence):
        return self.call('complete', {'job_id': job_id, 'delivered': delivered, 'evidence': evidence})
