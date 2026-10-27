"""Windows native-loop proxy to one persistent, pinned FMI dosing owner."""
import json
import os
from pathlib import Path
import queue
import subprocess
import threading
from sim.processnet.bridge import ProcessBridge,linux_path


class WetBridge(ProcessBridge):
    def __init__(self,plan,output):
        root=Path(__file__).resolve().parents[2];output=Path(output)
        self.sequence=0;self.snapshot={};self.responses=queue.Queue();self.closed=False
        self.log=(output/'wet_worker.stderr.log').open('w',encoding='utf-8')
        self.audit=(output/'wet_transactions.jsonl').open('w',encoding='utf-8',buffering=1)
        self.process=subprocess.Popen(['wsl','-d','CPS-OpenModelica-1.27.1','--cd',linux_path(root),'--',
            '/opt/cps-modelica/venv/bin/python','-m','sim.materialflow.wet_worker'],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.log,text=True,encoding='utf-8',bufsize=1,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
        def reader():
            try:
                for line in self.process.stdout:self.responses.put(json.loads(line))
            except BaseException as exc:self.responses.put(exc)
            finally:self.responses.put(EOFError('Dosing owner closed'))
        self.reader=threading.Thread(target=reader,daemon=True);self.reader.start()
        try:self.initial=self.call('initialize',{'fmu':linux_path(root/plan['fmu']),'sha256':plan['fmu_sha256'],'dt':plan['coupling_period_s']},timeout=45)
        except BaseException:self.abort();raise

    def step(self,commands,incoming=None):
        self.call('step',{'commands':commands,'incoming':incoming or {}});return self.snapshot
