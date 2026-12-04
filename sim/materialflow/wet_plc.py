"""Wet-line IEC PLC (plan P): register map, fixed-point measurement path, Modbus/TCP client, runtime owner and the
reconstruction of controller records from the PLC's completed output image.

The PLC program is plc/wet_line/WetLineControl.st on the pinned official OpenPLC v4 runtime; this module contains no
control logic. It encodes the public instruments as 2^-40 fixed point, commits one complete input image per simulated
tick (Req last), waits for the acknowledgement of that tick and decodes the completed scan. `twin_image` maps the Python
reference controller (recipe_plc / fill_sequencer) to the same integer image, so both can be compared tick by tick.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import socket
import struct
import subprocess
import time

from sim.materialflow import fill_sequencer

ROOT=Path(__file__).resolve().parents[2]
SCALE=2**40  # fixed-point resolution 2^-40 (about 9.1e-13 in the instrument's unit)
PHASES=('wait','water','stock','mix','transfer','heat','hold','cool','release','done',
        'cip_fill','cip_transfer','cip_heat','cip_circulate','cip_drain')
LANE_STATES=('index','wait','fill','tail')
STEP_CODES={'R1':1,'R2':2,'CIP':3}
STEP_NAMES={v:k for k,v in STEP_CODES.items()}
LINE_SIGNALS=('measuredMixMass','measuredReactorMass','measuredBufferMass','measuredFraction1','measuredFraction2',
              'measuredReceiverMass','fillA.transferredMass','fillB.transferredMass')
GLOBAL_COMMANDS=('water_pump','stock_pump','hot_pump','cold_pump','hot_source','cold_source')
LINE_COMMANDS=('water_inlet','stock_inlet','recirculate','to_reactor','hot_jacket','cold_jacket','to_buffer','to_waste',
               'to_receiver','fill_a','fill_b')
N_IW,N_IL,N_QW,N_QL=16,23,112,19
QW_BASE,QL_BASE=256,512
PORT=15203
CONTROL_SOCKET=Path('/run/runtime/plc_runtime.socket')


def input_names():
    """IL3..IL22 in order; line-2 slots are zero on a single-line plant."""
    return [f'line[{i}].{n}' for i in (1,2) for n in LINE_SIGNALS]+['measuredReactorTemperature[1]','measuredReactorTemperature[2]',
        'hot.reservoirTemperature','cold.reservoirTemperature']


def quantize(x):
    n=round(float(x)*SCALE)
    if abs(n)>=2**53:raise ValueError(f'measurement {x!r} outside the exact fixed-point range')
    return n


def dequantize(n):return n*2**-40  # the PLC computes LINT_TO_LREAL(n) * 9.094947017729282E-13, the same double


def config(plan):
    words=[]
    for i in (1,2):
        steps=plan['lines'][i-1]['program'].split(',') if i<=plan['n_lines'] else []
        if len(steps)>4:raise ValueError('at most four programme steps per line')
        words.append(sum(STEP_CODES[s]<<(4*k) for k,s in enumerate(steps)))
    starts=[quantize(plan['lines'][i-1]['start_s']) if i<=plan['n_lines'] else 0 for i in (1,2)]
    return {'lines':plan['n_lines'],'purge':int(bool(plan.get('purge'))),'steps':words,'starts':starts}


def input_image(seq,tick,cfg,row):
    """The complete HR0..107 image: IW0..15 then IL0..22, four registers per word (most significant first)."""
    iw=[seq,cfg['lines'],cfg['purge'],cfg['steps'][0],cfg['steps'][1]]+[0]*(N_IW-5)
    il=[tick]+cfg['starts']+[quantize(row[k]) if k in row else 0 for k in input_names()]
    regs=list(iw)
    for w in il:
        u=w&0xFFFFFFFFFFFFFFFF;regs+=[(u>>48)&65535,(u>>32)&65535,(u>>16)&65535,u&65535]
    return regs


def _words(regs):
    out=[]
    for k in range(0,len(regs),4):
        u=(regs[k]<<48)|(regs[k+1]<<32)|(regs[k+2]<<16)|regs[k+3];out.append(u-(1<<64) if u>=1<<63 else u)
    return out


def decode(qw,ql,n_lines):
    """Completed scan image -> commands (per mille), integer status per line/head, and report-only numbers."""
    cmd={k:qw[8+j] for j,k in enumerate(GLOBAL_COMMANDS)}
    lines={};heads={};numbers={'clock_echo':ql[0]}
    for i in range(1,n_lines+1):
        for j,n in enumerate(LINE_COMMANDS):cmd[f'line{i}_{n}']=qw[16*i+j]
        b=48+24*(i-1);s=qw[b:b+24]
        lines[i]={'phase':s[0],'step':s[1],'released':s[2],'accepted':s[3],'rinse':s[4],'discharge_open':s[5],'discharge_stalls':s[6],
            'hold':s[7],'transitions':[(s[9+2*k],s[10+2*k]) for k in range(s[8])],'charges':s[17]}
        for k,L in enumerate('AB'):
            r=96+4*(2*(i-1)+k)
            heads[f'{i}{L}']={'state':s[18+k],'dones':s[20+k],'primed':s[22+k],'last_kind':qw[r],'last_rejected':qw[r+1],'opens':qw[r+2]}
            numbers[f'{i}{L}']={'last_open_tick':ql[11+4*(i-1)+2*k],'last_reported_kg':ql[12+4*(i-1)+2*k]/SCALE}
        p=1+5*(i-1);numbers[i]={'planned_share':ql[p]/SCALE,'heel_d':ql[p+1]/SCALE,'batch_b':ql[p+2]/SCALE,'stock_target':ql[p+3]/SCALE,'hold_s':ql[p+4]/SCALE}
    status={'ack':qw[0],'safe_latched':qw[1],'configured':qw[2],'fault':qw[3],'all_done':qw[4],
        'config_echo':[qw[5],qw[6],qw[7],qw[14]],'lines':lines,'heads':heads}
    return cmd,status,numbers


def twin_image(plc,fillers,payload,all_done,seen_logs):
    """The Python reference controller's state in the PLC's integer image (commands in per mille).

    seen_logs carries the controller-log lengths of the previous tick so that this tick's transitions can be listed.
    """
    cmd={k:round(v*1000) for k,v in payload.items()}
    lines={};heads={}
    for L in plc.lines:
        i=L.line;new=L.log[seen_logs.get(i,0):];seen_logs[i]=len(L.log)
        lines[i]={'phase':PHASES.index(L.phase),'step':L.step,'released':L.released,'accepted':sum(1<<k for k in L.accepted),'rinse':L.rinse,
            'discharge_open':int(plc.discharge[i]['open']),'discharge_stalls':sum(e.get('event')=='DISCHARGE STALLED' for e in L.log),
            'hold':int(plc.downstream_hold[i]),'transitions':[(PHASES.index(e['to']),e['step']) for e in new if 'to' in e],
            'charges':sum(e.get('event')=='charge_plan' for e in L.log)}
    for f in fillers:
        for L,s in f.lanes.items():
            done=[e for e in f.log if e['lane']==L.upper() and e['event']=='done']
            heads[f'{f.line}{L.upper()}']={'state':LANE_STATES.index(s['state']),'dones':len(done),'primed':int(s['primed']),
                'last_kind':0 if not done else (2 if done[-1]['package'].endswith('PURGE') else 1),
                'last_rejected':int(done[-1]['rejected']) if done else 0,
                'opens':sum(e['lane']==L.upper() and e['event']=='open' for e in f.log)}
    return cmd,{'all_done':int(all_done),'lines':lines,'heads':heads}


class ModbusError(RuntimeError):
    pass


class WetPLCClient:
    """Wire-level Modbus/TCP client; one exchange is one simulated tick.

    release_hold=True (W3b, plant wet channel only): the same two reads also return the appended release-hold words
    (QW111..117, QL19..20 in standalone numbering; sim.materialflow.release_hold.decode). Default: the plan P image.
    planned_stop=True (S1 W5, plant wet channel only): also the appended planned-stop words QW118..121
    (sim.materialflow.planned_stop.decode); implies the release-hold sizes."""

    def __init__(self,port=PORT,timeout=5.,release_hold=False,planned_stop=False):
        self.socket=socket.create_connection(('127.0.0.1',port),timeout=timeout);self.socket.settimeout(timeout)
        self.socket.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
        self.transaction=0;self.sequence=0;self.polls=0
        self.n_qw,self.n_ql=(122,21) if planned_stop else (118,21) if release_hold else (N_QW,N_QL)

    def _read(self,size):
        out=b''
        while len(out)<size:
            block=self.socket.recv(size-len(out))
            if not block:raise EOFError('PLC Modbus connection closed')
            out+=block
        return out

    def request(self,pdu):
        self.transaction=(self.transaction+1)&65535
        self.socket.sendall(struct.pack('>HHHB',self.transaction,0,len(pdu)+1,1)+pdu)
        transaction,protocol,size,unit=struct.unpack('>HHHB',self._read(7))
        if (transaction,protocol,unit)!=(self.transaction,0,1) or not 2<=size<=254:raise ModbusError('Invalid MBAP response')
        reply=self._read(size-1)
        if reply[0]&128:raise ModbusError(f'Modbus exception function={reply[0]&127} code={reply[1]}')
        if reply[0]!=pdu[0]:raise ModbusError('Wrong Modbus function')
        return reply

    def read(self,address,count):
        reply=self.request(struct.pack('>BHH',3,address,count))
        if len(reply)!=2+2*count or reply[1]!=2*count:raise ModbusError('Wrong register response length')
        return list(struct.unpack('>'+'H'*count,reply[2:]))

    def write_image(self,regs):
        pdu=struct.pack('>BHHB',16,0,len(regs),2*len(regs))+struct.pack('>'+'H'*len(regs),*regs)
        if self.request(pdu)!=pdu[:5]:raise ModbusError('Wrong write acknowledgement')

    def exchange(self,tick,cfg,row,timeout=5.):
        """Commit the image of this tick, wait for its acknowledgement, return (qw, ql, input readback)."""
        self.sequence=self.sequence%65535+1
        regs=input_image(self.sequence,tick,cfg,row);self.write_image(regs);deadline=time.monotonic()+timeout
        while True:
            qw=self.read(QW_BASE,self.n_qw);self.polls+=1
            if qw[0]==self.sequence:break
            if time.monotonic()>=deadline:raise TimeoutError('PLC did not acknowledge the committed image')
            time.sleep(.0005)
        ql=_words(self.read(QL_BASE,4*self.n_ql))
        if ql[0]!=tick:raise RuntimeError(f'PLC acknowledged tick {ql[0]} for tick {tick}')
        return qw,ql,regs

    def close(self):self.socket.close()


class WetPLCRuntime:
    """Own one official OpenPLC child in this WSL distro, in a fresh run directory (cf. sim/native_factory/plc_runtime.py)."""

    def __init__(self,build,run_dir,port=PORT):
        self.build=Path(build).resolve();self.dir=Path(run_dir).resolve();self.port=port;self.process=None

    def start(self):
        import hashlib
        receipt=json.loads((self.build/'build_receipt.json').read_text())
        for record in receipt['files']:
            if hashlib.sha256((ROOT/record['path']).read_bytes()).hexdigest()!=record['sha256']:
                raise RuntimeError('PLC build receipt mismatch: '+record['path'])
        if CONTROL_SOCKET.exists():
            probe=socket.socket(socket.AF_UNIX)
            try:probe.connect(str(CONTROL_SOCKET))
            except (ConnectionRefusedError,FileNotFoundError):pass
            else:raise RuntimeError('Another OpenPLC runtime owns this distro')
            finally:probe.close()
        CONTROL_SOCKET.parent.mkdir(parents=True,exist_ok=True)
        self.dir.mkdir(parents=True,exist_ok=False);(self.dir/'build').mkdir()
        for name in ('libplc_wet.so','cps_modbus.so'):shutil.copyfile(self.build/'build'/name,self.dir/'build'/name)
        shutil.copyfile(self.build/'plugins.conf',self.dir/'plugins.conf');shutil.copyfile(self.build/'build_receipt.json',self.dir/'build_receipt.json')
        self.log=(self.dir/'runtime.log').open('w')
        self.process=subprocess.Popen([ROOT/'external/openplc-runtime/build/plc_main','--print-logs'],cwd=self.dir,stdout=self.log,
            stderr=subprocess.STDOUT,env=os.environ|{'LD_LIBRARY_PATH':'/opt/cps-modelica/python/cpython-3.13.13-linux-x86_64-gnu/lib','CPS_PLC_PORT':str(self.port)})
        deadline=time.monotonic()+30
        while time.monotonic()<deadline and self.process.poll() is None:
            status=socket.socket(socket.AF_UNIX)
            try:
                status.settimeout(1);status.connect(str(CONTROL_SOCKET));status.sendall(b'STATUS\n')
                if b'STATUS:RUNNING' in status.recv(1024):
                    (self.dir/'ready.json').write_text(json.dumps({'pid':self.process.pid,'port':self.port,'runtime_revision':receipt['runtime_revision']}))
                    return receipt
            except OSError:pass
            finally:status.close()
            time.sleep(.1)
        self.stop();raise RuntimeError('Official PLC did not enter RUNNING')

    def stop(self):
        code=None
        if self.process:
            if self.process.poll() is None:self.process.terminate();self.process.wait(timeout=20)
            code=self.process.returncode;self.log.close()
        (self.dir/'exit.json').write_text(json.dumps({'runtime_exit':code}))
        return code


class RecordBuilder:
    """Controller log, charge plans, packages and purges reconstructed from the PLC's decoded images and the public
    head totalisers, in the record format of the Python runner (read by setup/audit_native_line_filling.py)."""

    def __init__(self,plan):
        self.plan=plan;self.programs={i:L['program'].split(',') for i,L in enumerate(plan['lines'],1)}
        self.prev=None;self.controller_log=[];self.filler_log=[];self.packages=[];self.purges=[]

    def update(self,t,status,numbers,seen):
        prev=self.prev or {'lines':{i:{'phase':0,'charges':0,'discharge_stalls':0} for i in status['lines']},
                           'heads':{h:{'dones':0,'opens':0,'primed':None} for h in status['heads']}}
        for i,s in status['lines'].items():
            phase=PHASES[prev['lines'][i]['phase']]
            if s['charges']>prev['lines'][i]['charges']:
                n=numbers[i];self.controller_log.append({'time_s':round(t,1),'line':i,'step':next((st for to,st in s['transitions'] if to==1),s['step']),
                    'event':'charge_plan','planned_batch_share':n['planned_share'],'downstream_heel_kg':n['heel_d'],'delivered_batch_kg':n['batch_b'],'source':'IEC'})
            for to,step in s['transitions']:
                prog=self.programs[i];self.controller_log.append({'time_s':round(t,1),'line':i,'step':step,'program_step':prog[step] if step<len(prog) else None,
                    'from':phase,'to':PHASES[to],'why':'IEC transition'});phase=PHASES[to]
            if s['discharge_stalls']>prev['lines'][i]['discharge_stalls']:
                self.controller_log.append({'time_s':round(t,1),'line':i,'event':'DISCHARGE STALLED','buffer_kg':round(seen[f'line[{i}].measuredBufferMass'],3)})
        for h,s in status['heads'].items():
            i,L=int(h[0]),h[1]
            if s['opens']>prev['heads'][h]['opens']:self.filler_log.append({'time_s':round(t,1),'line':i,'lane':L,'event':'open'})
            if s['dones']>prev['heads'][h]['dones']:
                n=numbers[h];record={'package':None,'line':i,'lane':L,'start_s':round(n['last_open_tick']*.1,1),'done_s':round(t,1),
                    'reported_kg':n['last_reported_kg'],'rejected':bool(s['last_rejected'])}
                if s['last_kind']==1:
                    record['package']=f'L{i}{L}{sum(p["lane"]==L and p["line"]==i for p in self.packages):03d}';self.packages.append(record)
                else:record['package']=f'L{i}{L}PURGE';self.purges.append({**record,'kind':'purge'})
                self.filler_log.append({'time_s':round(t,1),'line':i,'lane':L,'event':'done','package':record['package'],'rejected':record['rejected']})
        self.prev=status


class PythonTwin:
    """The reference controller with the per-tick glue of setup/run_native_recipe.run (filling plants), on given rows.

    The glue is copied, not imported, so that rows can be served without the native owner; `staged` must equal a
    recorded run's transactions on that run's rows (checked by setup/check_wet_plc_replay.py).
    """

    def __init__(self,plan):
        from sim.materialflow.recipe_plc import RecipePLC
        from sim.materialflow.fill_sequencer import FillSequencer
        from sim.materialflow.line_channels import thermal_line_spec
        from setup.run_native_recipe import public_channels
        n=plan['n_lines'];spec,_=thermal_line_spec(n,cip=plan['cip'],filling=plan['filling'],steady_local=plan['steady_local'])
        if not plan['filling']:raise ValueError('the wet-line PLC is declared for the filling plants')
        self.public=public_channels(n,True);self.payload={k:0. for k in spec['payload']}
        self.plc=RecipePLC([(r['program'],r['start_s']) for r in plan['lines']])
        self.fillers=[FillSequencer(i,purge=plan.get('purge',False)) for i in range(1,n+1)]
        self.staged=[];self.seen_logs={}

    def drained(self,f,seen):
        return (f.idle() and not self.plc.discharge[f.line]['open'] and seen[f'line[{f.line}].measuredReceiverMass']<
            fill_sequencer.RECEIVER_LOW_KG+fill_sequencer.TARGET_KG+fill_sequencer.START_MARGIN_KG)

    def step(self,tick,row):
        plc,fillers,payload=self.plc,self.fillers,self.payload;seen={k:row[k] for k in self.public}
        for f in fillers:plc.downstream_hold[f.line]=plc.lines[f.line-1].released>0 and not self.drained(f,seen)
        nxt=plc.scan(tick*.1,seen,payload)
        cmd=dict(payload if nxt is None else nxt)
        for f in fillers:
            L=plc.lines[f.line-1]
            f.scan(tick*.1,seen,cmd,production_open=L.released>0 and L.phase!='release' and not plc.discharge[f.line]['open'])
        nxt=cmd if cmd!=payload else None
        if nxt is not None:self.payload=nxt;self.staged.append((tick,dict(nxt)))
        all_done=all(L.phase=='done' for L in plc.lines) and all(self.drained(f,seen) for f in fillers)
        return all_done

    def image(self,all_done):return twin_image(self.plc,self.fillers,self.payload,all_done,self.seen_logs)

    def records(self):
        return {'controller_log':[e for L in self.plc.lines for e in L.log],'packages':[p for f in self.fillers for p in f.packages],
            'purges':[p for f in self.fillers for p in f.purges]}
