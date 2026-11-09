"""Windows-side proxy for one persistent WSL FMU owner with bounded RPC waits."""
import json
import os
from pathlib import Path
import queue
import subprocess
import threading


def linux_path(path):
    path=Path(path).resolve()
    if os.name!='nt':return str(path)
    return '/mnt/'+path.drive[0].lower()+'/'+path.as_posix()[3:]


MODELICA_DISTRO=os.environ.get('CPS_MODELICA_DISTRO','CPS-OpenModelica-1.27.1')


def linux_command(root,argv):
    """argv for the Modelica runtime, run from the repository root: through the dedicated WSL distro on Windows, directly
    on a Linux host (where /opt/cps-modelica is installed natively; the caller passes cwd=root)."""
    if os.name=='nt':return ['wsl','-d',MODELICA_DISTRO,'--cd',linux_path(root),'--',*argv]
    return list(argv)


class DownstreamProxy:
    def __init__(self,bridge):self.bridge=bridge
    @property
    def queue(self):return self.bridge.snapshot['queue']
    @property
    def shipped(self):return self.bridge.snapshot['shipped']
    def custody_valid(self):return self.bridge.snapshot['custody_valid']
    def claim(self,now,backend):return self.bridge.call('claim',{'time':now,'backend':backend})
    def complete(self,job_id,now,delivered,evidence):
        return self.bridge.call('complete',{'job_id':job_id,'time':now,'delivered':delivered,'evidence':evidence})


class ProcessBridge:
    def __init__(self,config,output):
        root=Path(__file__).resolve().parents[2];output=Path(output)
        self.sequence=0;self.snapshot={};self.responses=queue.Queue();self.closed=False
        self.log=(output/'process_worker.stderr.log').open('w',encoding='utf-8')
        self.audit=(output/'process_transactions.jsonl').open('w',encoding='utf-8',buffering=1)
        command=linux_command(root,['/opt/cps-modelica/venv/bin/python','-m','sim.processnet.worker'])
        self.process=subprocess.Popen(command,cwd=root,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.log,
            text=True,encoding='utf-8',bufsize=1,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
        def reader():
            try:
                for line in self.process.stdout:self.responses.put(json.loads(line))
            except BaseException as exc:self.responses.put(exc)
            finally:self.responses.put(EOFError('Process worker closed its protocol'))
        self.reader=threading.Thread(target=reader,daemon=True);self.reader.start()
        try:self.prefix=self.call('initialize',{'config':config,'output':linux_path(output/'process_manifest')},timeout=1800)
        except BaseException:self.abort();raise
        self.downstream=DownstreamProxy(self)

    def call(self,operation,payload=None,timeout=30):
        if self.closed:raise RuntimeError('Process bridge closed')
        self.sequence+=1
        request={'sequence':self.sequence,'operation':operation,'payload':payload or {}}
        self.process.stdin.write(json.dumps(request)+'\n');self.process.stdin.flush()
        try:reply=self.responses.get(timeout=timeout)
        except queue.Empty:
            self.abort();raise TimeoutError('FMU transaction timed out; no success inferred')
        if isinstance(reply,BaseException):raise reply
        self.audit.write(json.dumps({'request':request,'response':reply})+'\n')
        if reply['sequence']!=self.sequence or not reply['ok']:raise RuntimeError('FMU transaction rejected: '+str(reply))
        self.snapshot=reply['snapshot'];return reply['result']

    @property
    def time(self):return self.snapshot['time']
    @property
    def dt(self):return self.snapshot['dt']
    def step(self):self.call('step')
    def balance(self):return self.snapshot['balance']
    def summary(self):return self.snapshot['summary']
    def save(self,output):self.call('save',{'output':linux_path(output)},timeout=120)
    def abort(self):
        self.closed=True
        if self.process.poll() is None:self.process.kill()
        self.process.wait(timeout=30);self.log.close();self.audit.close()
    def close(self):
        if self.closed:return
        try:self.call('close');self.process.stdin.close();self.process.wait(timeout=30)
        finally:self.abort()
