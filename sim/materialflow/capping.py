"""Instrument-driven capper and a separate physical reference-retention law.

The controller cannot read or create a fastener. The retention model receives
actual geometry/contact witnesses from the native physics adapter only.
"""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class CapReading:
    body_id: str|None=None
    body_present: bool=False
    indexed: bool=False
    stopped: bool=False
    guides_closed: bool=False
    guides_open: bool=True
    body_stop_up: bool=True
    body_stop_down: bool=False
    source_lid_id: str|None=None
    source_ready: bool=False
    source_stop_up: bool=True
    source_stop_down: bool=False
    pusher_home: bool=True
    pusher_feed: bool=False
    pusher_relieved: bool=False
    pusher_up: bool=True
    pusher_down: bool=False
    fingers_in: bool=True
    fingers_out: bool=False
    head_up: bool=True
    head_down: bool=False
    lid_id: str|None=None
    lid_at_nest: bool=False
    lid_seated: bool=False
    press_force_N: float=0.

    def __post_init__(self):
        for name in ('body_id','source_lid_id','lid_id'):
            v=getattr(self,name)
            if v is not None and (not isinstance(v,str) or not v):raise ValueError('Invalid tag: '+name)
        for name,value in self.__dict__.items():
            if name not in ('body_id','source_lid_id','lid_id','press_force_N') and type(value) is not bool:
                raise ValueError('Boolean capper indication required: '+name)
        if not math.isfinite(self.press_force_N):raise ValueError('Nonfinite press load')


class CapControl:
    def __init__(self,plan):
        self.plan=plan;self.state='IDLE';self.body=None;self.lid=None;self.last_tick=-1
        self.since=None;self.state_since=0;self.claims={};self.events=[]

    def step(self,tick,image):
        if type(tick) is not int or tick<=self.last_tick or not isinstance(image,CapReading):raise ValueError('Invalid capper scan')
        self.last_tick=tick;old=self.state
        if self.state=='IDLE' and image.body_id and image.body_present and image.stopped:
            self.body=image.body_id;self.state='CENTER';self.since=None
        if self.state=='CENTER':
            ready=image.indexed and image.stopped and image.guides_closed and image.body_stop_up
            self.since=(tick if self.since is None else self.since) if ready else None
            if self.since is not None and tick-self.since>=round(self.plan['body_center_stability_s']*600):self.state='WAIT_LID'
        if self.state=='WAIT_LID' and image.source_ready and image.source_lid_id and image.fingers_in and image.head_up and image.pusher_home and image.pusher_up and image.source_stop_up:
            self.lid=image.source_lid_id;self.state='LOWER_PUSH'
        elif self.state=='LOWER_PUSH' and image.pusher_down:self.state='OPEN_ESCAPE'
        elif self.state=='OPEN_ESCAPE' and image.source_stop_down:self.state='PUSH'
        elif self.state=='PUSH' and image.pusher_feed and image.lid_at_nest:
            self.lid=image.lid_id;self.state='RELIEVE'
        elif self.state=='RELIEVE' and image.pusher_relieved:self.state='LIFT_PUSH'
        elif self.state=='LIFT_PUSH' and image.pusher_up:self.state='RETRACT_PUSH'
        elif self.state=='RETRACT_PUSH' and image.pusher_home:self.state='DROP'
        elif self.state=='DROP' and image.fingers_out and image.lid_seated:self.state='PRESS';self.since=None
        elif self.state=='PRESS':
            ready=image.head_down and image.lid_seated and image.press_force_N>=self.plan['press_qualification_N']
            self.since=(tick if self.since is None else self.since) if ready else None
            if self.since is not None and tick-self.since>=round(self.plan['platen_hold_s']*600):self.state='UNLOAD'
        elif self.state=='UNLOAD' and image.head_up:self.state='OPEN_GUIDES'
        elif self.state=='OPEN_GUIDES' and image.guides_open:self.state='LOWER_BODY_STOP'
        elif self.state=='LOWER_BODY_STOP' and image.body_stop_down:
            self.claims[self.body]={'lid_id':self.lid,'tick':tick,'kind':'reported_closed_not_physical_proof'};self.state='DONE'
        elif self.state=='DONE' and image.body_id!=self.body:
            self.state='IDLE';self.body=None;self.lid=None;self.since=None
        if self.state not in ('IDLE','DONE','CENTER','FAULT') and (image.body_id!=self.body or not image.indexed or not image.stopped):
            self.state='FAULT'
        if self.state not in ('IDLE','DONE','WAIT_LID','FAULT') and tick-self.state_since>30*600 and old==self.state:self.state='FAULT'
        if old!=self.state:
            self.events.append({'tick':tick,'from':old,'to':self.state,'body_id':self.body,'lid_id':self.lid});self.state_since=tick
        state=self.state
        pusher='feed' if state=='PUSH' else ('relieve' if state in ('RELIEVE','LIFT_PUSH') else 'home')
        command={'hold':state=='FAULT','guides_close':state not in ('IDLE','OPEN_GUIDES','LOWER_BODY_STOP','DONE'),
          'body_stop_down':state in ('LOWER_BODY_STOP','DONE'),
          'source_stop_down':state in ('OPEN_ESCAPE','PUSH','RELIEVE'),
          'pusher_down':state in ('LOWER_PUSH','OPEN_ESCAPE','PUSH','RELIEVE'),
          'pusher_position':pusher,'fingers_out':state in ('DROP','PRESS','UNLOAD','OPEN_GUIDES','LOWER_BODY_STOP','DONE'),
          'head_down':state=='PRESS','creep':state=='CENTER' and not image.indexed,
          'source_belt':not image.source_ready and image.pusher_home and image.pusher_up and image.source_stop_up,
          'departure':state=='DONE' and image.body_id==self.body}
        if command['hold']:command['source_belt']=False;command['creep']=False;command['departure']=False
        return command


class ReferenceRetainer:
    """Single-use brittle connector, engaged after physical seating and unload.

No sensor report or controller completion is an input. This is a declared
reference constitutive law, not a commercial polymer snap-fit or pressure seal.
"""
    def __init__(self,plan):
        self.plan=plan;self.pairs={};self.used_lids=set();self.records={};self.events=[]

    def observe(self,frame,dt,body,lid,seated,compression_N,relative_speed,create):
        if not math.isfinite(compression_N) or relative_speed<0 or dt<=0:raise ValueError('Invalid physical retainer sample')
        key=(body,lid);row=self.pairs.setdefault(key,{'frame':-1,'frames':0,'armed':False})
        if frame<=row['frame']:raise ValueError('Nonmonotone physical sample')
        row['frame']=frame
        if lid in self.used_lids:return
        if not seated:row.update(frames=0,armed=False);return
        if compression_N>=self.plan['fastener_compression_N']:
            row['frames']+=1
            if row['frames']>=math.ceil(self.plan['fastener_compression_s']/dt-1e-9):row['armed']=True
        elif not row['armed']:row['frames']=0
        if row['armed'] and compression_N<=self.plan['fastener_unload_N'] and relative_speed<.02:
            path=create(body,lid)
            self.used_lids.add(lid);self.records[lid]={'body_id':body,'joint_path':path,'formed_frame':frame,'broken':False}
            self.events.append({'event':'physical_retention_engaged','frame':frame,'body_id':body,'lid_id':lid,'joint_path':path,
                                'compression_frames':row['frames'],'unload_N':compression_N})

    def broken(self,path,frame):
        for lid,row in self.records.items():
            if row['joint_path']==path and not row['broken']:
                row.update(broken=True,broken_frame=frame)
                self.events.append({'event':'native_joint_break','frame':frame,'lid_id':lid,'body_id':row['body_id'],'joint_path':path})
