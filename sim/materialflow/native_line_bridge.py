"""Windows proxy to the native production-and-filling plant owner (plan F2); same calls as WetBridge."""
import json
import os
from pathlib import Path
import queue
import subprocess
import threading
from sim.processnet.bridge import ProcessBridge,linux_command,linux_path


class NativeLineBridge(ProcessBridge):
    def __init__(self,plan,output,wet_plc_port=None,dose_grant=False):
        root=Path(__file__).resolve().parents[2];output=Path(output);cfg=plan['native_line']
        self.step_timeout=cfg.get('step_wall_timeout_s',120)+30;self.sequence=0;self.snapshot={};self.responses=queue.Queue();self.closed=False
        self.log=(output/'wet_worker.stderr.log').open('w',encoding='utf-8')
        self.audit=(output/'wet_transactions.jsonl').open('w',encoding='utf-8',buffering=1)
        self.process=subprocess.Popen(linux_command(root,['/opt/cps-modelica/opcua-client-2.1.0/bin/python','-m','sim.materialflow.native_line_worker']),cwd=root,
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.log,text=True,encoding='utf-8',bufsize=1,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
        def reader():
            try:
                for line in self.process.stdout:self.responses.put(json.loads(line))
            except BaseException as exc:self.responses.put(exc)
            finally:self.responses.put(EOFError('Native line owner closed'))
        self.reader=threading.Thread(target=reader,daemon=True);self.reader.start()
        payload={'build':linux_path(root/cfg['build']),'input_bridge':linux_path(root/cfg['input_bridge']),'output':linux_path(output/'native_line'),
            'program':cfg['program'],'start_s':cfg['start_s'],'join_receiver_kg':cfg['join_receiver_kg'],'maximum_join_s':cfg['maximum_join_s'],
            'steady_local':cfg.get('steady_local',False),'step_wall_timeout_s':cfg.get('step_wall_timeout_s',120)}
        if wet_plc_port:payload['wet_plc_port']=wet_plc_port  # phase C1: wet commands from the plant PLC
        if dose_grant:payload['dose_grant']=True  # phase C2: the plant PLC grants the dry fillers' requests
        try:self.initial=self.call('initialize',payload,timeout=cfg['join_wall_timeout_s'])
        except BaseException:self.abort();raise

    def step(self,commands,incoming=None):
        if incoming:raise ValueError('The native plant has no external inlet port')
        self.call('step',{'commands':commands},timeout=self.step_timeout);return self.snapshot

    def close(self):
        if self.closed:return
        try:self.call('close',timeout=300);self.process.stdin.close();self.process.wait(timeout=60)
        finally:self.abort()
