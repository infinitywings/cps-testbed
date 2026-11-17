"""Checkpoint and restore of a native OpenModelica owner (phase C3).

capture() reads every variable the owner's embedded OPC UA server publishes (all continuous and discrete
variables, states and inputs included; parameters are not published and never change) at one native time,
through the same client the owner steps with, and writes them as an OpenModelica MAT v4 result file holding that
one instant. A fresh process of the same build restarts from it with the runtime's own initialisation-file flags
(restore_flags): -iif/-iit import the values as start values, -iim=none keeps them (no initial-equation solve), and
the start time is overridden to the checkpoint time. Physics and parameters are unchanged; the integrator restarts
its history, so the continuation is not bitwise the uninterrupted one. What the restore must reproduce is declared
and measured by the C3 readers, not assumed here.
"""
import hashlib
import json
import math
from pathlib import Path
import struct
import subprocess

CONTROL_PREFIX='OpenModelica.'


def restore_flags(restore):
    t=float(restore['time']);path=str(restore['file']);h=float(restore['step_size'])
    if not math.isfinite(t) or t<0 or not math.isfinite(h) or h<=0:raise ValueError('Finite restore time and step size required')
    return ['-iif='+path,'-iit='+repr(t),'-iim=none','-startTime='+repr(t),'-stepSize='+repr(h)]


def parameter_flags(path):
    """One initialisation of the same build at its own start time, all variables and parameters to MAT (no stepping)."""
    return ['-stopTime=0','-outputFormat=mat','-variableFilter=.*','-emit_protected','-r='+str(path),'-lv=LOG_STATS']


async def published_nodes(client):
    out={}
    for node in await client.nodes.objects.get_children():
        name=(await node.read_browse_name()).Name
        if name.startswith(CONTROL_PREFIX) or name in ('Server','Aliases'):continue
        out[name]=node
    return out


def _matrix(f,name,rows,cols,typ,payload):
    f.write(struct.pack('<5i',typ,rows,cols,0,len(name)+1));f.write(name.encode()+b'\0');f.write(payload)


def _chars(strings,width):
    # binTrans: one string per column, column-major (each string contiguous, space padded).
    return b''.join(s.encode().ljust(width,b' ') for s in strings)


def write_mat(path,time,values,parameters=None):
    """values: name -> float (booleans as 0/1), one instant stored as two identical time points (binTrans);
    parameters: name -> float, written to data_1 (constant over the run)."""
    parameters=parameters or {}
    names=['time',*parameters,*values];width=max(len(n) for n in names)+1
    with open(path,'xb') as f:
        _matrix(f,'Aclass',4,11,51,_aclass())
        _matrix(f,'name',width,len(names),51,_chars(names,width))
        _matrix(f,'description',1,len(names),51,b' '*len(names))
        info=[0,1,0,-1]
        for k in range(len(parameters)):info+=[1,k+2,0,0]
        for k in range(len(values)):info+=[2,k+2,0,-1]
        _matrix(f,'dataInfo',4,len(names),20,struct.pack(f'<{len(info)}i',*info))
        p=[time,*[float(v) for v in parameters.values()]]
        _matrix(f,'data_1',len(p),2,0,struct.pack(f'<{len(p)}d',*p)*2)
        column=[time,*[float(v) for v in values.values()]]
        _matrix(f,'data_2',len(column),2,0,struct.pack(f'<{len(column)}d',*column)*2)


def _aclass():
    rows=['Atrajectory','1.1','','binTrans'];cols=11
    return bytes(ord(rows[r].ljust(cols)[c]) for c in range(cols) for r in range(4))


async def capture(owner,folder,label):
    """Read every published variable of a live owner at its current time; write <label>.mat and <label>.json."""
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    nodes=await published_nodes(owner.client);names=sorted(nodes);values={}
    for k in range(0,len(names),2000):
        chunk=names[k:k+2000]
        for n,v in zip(chunk,await owner.client.read_values([nodes[n] for n in chunk])):
            if isinstance(v,bool):v=float(v)
            if isinstance(v,(int,float)) and math.isfinite(v):values[n]=float(v)
    t=values.pop('time',None)
    if t is None:t=float(owner.snapshot['time'])
    if t!=owner.snapshot['time']:raise RuntimeError('Checkpoint time differs from the owner snapshot')
    mat=folder/(label+'.mat');write_mat(mat,t,values)
    inputs={n:values[n] for n in [*[v['node'] for v in owner.spec['payload'].values()],owner.spec['epoch'],owner.spec['commit']]}
    record={'label':label,'native_time_s':t,'inputs':inputs,'variables':len(values),'published_nodes':len(nodes),
        'owner_epoch':owner.epoch,'owner_commit_bit':owner.commit_bit,'owner_native_requests':owner.native_requests,
        'mat_sha256':hashlib.sha256(mat.read_bytes()).hexdigest(),'snapshot':owner.snapshot}
    (folder/(label+'.json')).write_text(json.dumps(record,indent=1,allow_nan=False)+'\n')
    owner.record('checkpoint_captured',**{k:record[k] for k in ('label','native_time_s','variables','mat_sha256','owner_epoch')})
    return record,values


def read_mat(path):
    """Minimal OpenModelica MAT v4 reader: returns (parameters {name: value}, variables {name: [values over time]})."""
    data=Path(path).read_bytes();pos=0;mats={}
    while pos<len(data):
        typ,rows,cols,imag,nl=struct.unpack_from('<5i',data,pos);pos+=20
        name=data[pos:pos+nl-1].decode();pos+=nl
        p=(typ//10)%10;size={0:8,1:4,2:4,5:1}[p];n=rows*cols
        raw=data[pos:pos+n*size];pos+=n*size
        fmt={0:'d',1:'f',2:'i',5:'B'}[p];mats[name]=(rows,cols,struct.unpack(f'<{n}{fmt}',raw))
    r,c,v=mats['name'];names=[bytes(v[k*r:(k+1)*r]).decode().rstrip(' \0') for k in range(c)]
    _,_,info=mats['dataInfo'];r1,c1,d1=mats['data_1'];r2,c2,d2=mats['data_2']
    params={};series={}
    for k,n in enumerate(names):
        m,idx=info[4*k],info[4*k+1];sign=-1. if idx<0 else 1.;idx=abs(idx)-1
        if m==1:params[n]=sign*d1[idx]
        elif m in (0,2):series[n]=[sign*d2[t*r2+idx] for t in range(c2)]
    return params,series


def merge_parameters(checkpoint_mat,parameter_mat,out):
    """Checkpoint values plus the build's own initialisation parameters (fixed=false ones included) in data_1."""
    params,_=read_mat(parameter_mat);_,series=read_mat(checkpoint_mat)
    t=series.pop('time')[0];values={k:v[0] for k,v in series.items()}
    write_mat(out,t,values,parameters={k:v for k,v in params.items() if k!='time'})


class _CommandShim:
    """Stand-in for native_io's `subprocess` during one RestoredNativeIOOwner.open(): Popen of the plant executable gets
    the restore flags appended (after the build's parameter initialisation); everything else is the real module."""
    def __init__(self,real,hook):
        self._real=real;self._hook=hook

    def __getattr__(self,name):return getattr(self._real,name)

    def Popen(self,command,*args,**kw):
        return self._real.Popen(self._hook(command,kw.get('cwd')),*args,**kw)


def _restore_owner_class():
    from copy import deepcopy
    import xml.etree.ElementTree as ET
    from . import native_io
    from .native_runtime import sha

    class RestoredNativeIOOwner(native_io.NativeIOOwner):
        """The F1-qualified NativeIOOwner, unchanged, started from a checkpoint (C3).

        open() runs the qualified open() with one difference in the plant command: before it starts, this build's own
        initialisation parameters are produced (parameter_flags) and merged into the checkpoint file (merge_parameters),
        and the restore flags are appended (restore_flags). After the qualified open() has connected, the protocol
        inputs (payload, epoch, commit bit) are written back to their checkpoint values (no commit edge: the latch keeps
        its restored bit), the snapshot is re-read, and the owner's commit reference is the restored bit."""

        def __init__(self,*args,restore,**kw):
            super().__init__(*args,**kw);self.restore=deepcopy(restore)

        def _hook(self,command,cwd):
            exe=Path(command[0])
            if exe.name!=self.model or self.restore.get('applied'):return command
            params=self.output/'restore_parameters.mat';merged=self.output/'restore_state.mat'
            with (self.output/'restore_parameters.log').open('x') as plog:
                code=subprocess.run([str(exe),*parameter_flags(params)],cwd=cwd,stdout=plog,stderr=subprocess.STDOUT,timeout=300).returncode
            if code!=0 or not params.exists():raise RuntimeError('Build parameter initialisation for restore failed')
            merge_parameters(self.restore['file'],params,merged)
            step=float(ET.parse(exe.parent/(self.model+'_init.xml')).getroot().find('DefaultExperiment').get('stepSize'))
            flags=restore_flags({'file':merged,'time':self.restore['time'],'step_size':step})
            self.restore['applied']=True
            self.record('checkpoint_restore_selected',restore={k:v for k,v in self.restore.items() if k!='inputs'},flags=flags,
                parameter_sha256=sha(params),state_sha256=sha(merged),physical_parameters_unchanged=True)
            return [*command,*flags]

        async def open(self):
            real=native_io.subprocess;native_io.subprocess=_CommandShim(real,self._hook)
            try:await super().open()
            finally:native_io.subprocess=real
            if not self.restore.get('applied'):raise RuntimeError('Restore flags were not applied to the plant command')
            names=[*[v['node'] for v in self.spec['payload'].values()],self.spec['epoch']]
            await self.client.write_values([self.nodes[n] for n in names],[float(self.restore['inputs'][n]) for n in names])
            await self.nodes[self.spec['commit']].write_value(bool(self.restore['inputs'][self.spec['commit']]))
            self.writes+=len(names)+1;self.record('checkpoint_inputs_restored',inputs=self.restore['inputs'])
            self.snapshot=await self._read();self._observe()
            # The written commit input is applied at the next step; the owner's toggle reference is the restored bit.
            self.commit_bit=bool(self.restore['inputs'][self.spec['commit']])
            return self

    return RestoredNativeIOOwner


def RestoredNativeIOOwner(*args,**kw):
    return _restore_owner_class()(*args,**kw)
