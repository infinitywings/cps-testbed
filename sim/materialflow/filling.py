"""Station I/O control, conservative liquid routing and mass-property coupling.

FillerControl has no ledger/physics handle. Contents is a separate physical
material owner and does not grant actuator permission or correct the controller.
"""
import copy
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class FillerReading:
    item_id: str|None=None
    indexed: bool=False
    stopped: bool=False
    clamp_closed: bool=False
    clamp_open: bool=True
    nozzle_down: bool=False
    nozzle_up: bool=True
    load_kg: float=0.
    nozzle_flow_kg_s: float=0.
    valve_position: float=0.

    def __post_init__(self):
        if self.item_id is not None and (not isinstance(self.item_id,str) or not self.item_id):raise ValueError('Invalid instrument tag')
        for name in ('indexed','stopped','clamp_closed','clamp_open','nozzle_down','nozzle_up'):
            if type(getattr(self,name)) is not bool:raise ValueError('Boolean station indication required: '+name)
        if not all(math.isfinite(v) for v in (self.load_kg,self.nozzle_flow_kg_s,self.valve_position)):raise ValueError('Nonfinite station measurement')


class FillerControl:
    def __init__(self,plan):
        self.plan=plan;self.state='IDLE';self.item=None;self.completed={};self.events=[]
        self.settle_since=None;self.clamp_since=None;self.last_tick=-1;self.filtered_load=0.

    def step(self,tick,image):
        if tick<=self.last_tick or not isinstance(image,FillerReading):raise ValueError('Invalid filler scan')
        self.last_tick=tick;old=self.state
        self.filtered_load += (image.load_kg-self.filtered_load)*(1-math.exp(-self.plan['control_period_s']/.2))
        if self.state=='IDLE' and image.item_id and image.indexed and image.stopped:
            self.item=image.item_id;self.state='CLAMP';self.filtered_load=image.load_kg
        if self.state=='CLAMP':
            stable=image.clamp_closed and image.stopped
            self.clamp_since=(tick if self.clamp_since is None else self.clamp_since) if stable else None
            if self.clamp_since is not None and tick-self.clamp_since>=round(self.plan.get('clamp_stability_s',.3)*600):self.state='LOWER'
        if self.state=='LOWER' and image.nozzle_down:self.state='FILL'
        if self.state=='FILL' and self.filtered_load>=self.plan['early_close_contents_kg']:self.state='TAIL'
        if self.state=='TAIL':
            quiet=image.nozzle_flow_kg_s<1e-6 and image.valve_position<1e-4
            self.settle_since=(tick if self.settle_since is None else self.settle_since) if quiet else None
            if self.settle_since is not None and tick-self.settle_since>=round(self.plan['settle_s']*600):self.state='RAISE'
        if self.state=='RAISE' and image.nozzle_up:self.state='UNCLAMP'
        if self.state=='UNCLAMP' and image.clamp_open:
            self.completed[self.item]={'tick':tick,'reported_load_kg':self.filtered_load};self.state='DONE'
        if self.state=='DONE' and image.item_id!=self.item:
            self.state='IDLE';self.item=None;self.settle_since=None;self.clamp_since=None
        if self.state not in ('IDLE','DONE') and (image.item_id!=self.item or not image.indexed
                or (self.state in ('LOWER','FILL','TAIL') and not image.stopped)):
            self.state='FAULT';self.events.append({'tick':tick,'event':'station_presence_or_motion_fault','expected_item':self.item})
        if old!=self.state:self.events.append({'tick':tick,'event':'state','from':old,'to':self.state,'item_id':self.item})
        return {'clamp_close':self.state in ('CLAMP','LOWER','FILL','TAIL','RAISE'),
                'nozzle_lower':self.state in ('LOWER','FILL','TAIL'),
                'valve':float(self.state=='FILL'),'departure':self.state=='DONE' and image.item_id==self.item}


def protect_feed(command,independent,high_high_kg=1.1):
    """Declared separate beam/limit/load inputs, not physical-custody truth."""
    return float(bool(command and independent.indexed and independent.stopped and independent.item_id
        and independent.clamp_closed and independent.nozzle_down and independent.load_kg<high_high_kg))


class Contents:
    def __init__(self,ids,capacity_kg,tray_capacity_kg=1.,numerical_packet_limits=None,numerical_total_limits=None):
        self.items={item:[0.,0.,0.] for item in ids};self.capacity=capacity_kg
        self.tray=[0.,0.,0.];self.floor=[0.,0.,0.];self.tray_capacity=tray_capacity_kg
        self.seen={};self.events=[];self.numerical=[0.,0.,0.]
        self.numerical_packet_limits=numerical_packet_limits;self.numerical_total_limits=numerical_total_limits

    def receive(self,packet_id,packet,actual_receiver,tick):
        signature=(tuple(packet),actual_receiver,tick)
        if packet_id in self.seen:
            if self.seen[packet_id]!=signature:raise ValueError('Packet replay changed')
            return 'replay'
        if len(packet)!=3 or not all(math.isfinite(v) for v in packet):
            raise ValueError('Invalid physical liquid packet')
        if any(v<0 for v in packet):
            if (self.numerical_packet_limits is None or self.numerical_total_limits is None
                    or any(abs(v)>limit for v,limit in zip(packet,self.numerical_packet_limits))):raise ValueError('Signed outlet increment exceeds numerical budget')
            proposed=[a+b for a,b in zip(self.numerical,packet)]
            if any(abs(v)>limit for v,limit in zip(proposed,self.numerical_total_limits)):raise ValueError('Cumulative numerical account exceeds budget')
            self.numerical=proposed;self.seen[packet_id]=signature
            self.events.append({'tick':tick,'packet_id':packet_id,'outlet_packet':list(packet),'actual_receiver':actual_receiver,
                                'classification':'numerical_roundoff','body_received':[0.,0.,0.],
                                'tray_received':[0.,0.,0.],'floor_received':[0.,0.,0.],'numerical_received':list(packet)})
            return 'numerical'
        if packet[1]>packet[0]+1e-10:raise ValueError('Tracer exceeds total packet mass')
        self.seen[packet_id]=signature;remaining=list(packet);accepted=[0.,0.,0.]
        if actual_receiver is not None:
            if actual_receiver not in self.items:raise ValueError('Unknown physical receiving body')
            room=max(0.,self.capacity-self.items[actual_receiver][0]);fraction=min(1.,room/packet[0]) if packet[0]>0 else 0.
            accepted=[v*fraction for v in packet];self.items[actual_receiver]=[a+b for a,b in zip(self.items[actual_receiver],accepted)]
            remaining=[v-a for v,a in zip(packet,accepted)]
        room=max(0.,self.tray_capacity-self.tray[0]);fraction=min(1.,room/remaining[0]) if remaining[0]>0 else 0.
        caught=[v*fraction for v in remaining];self.tray=[a+b for a,b in zip(self.tray,caught)]
        self.floor=[a+b-c for a,b,c in zip(self.floor,remaining,caught)]
        self.events.append({'tick':tick,'packet_id':packet_id,'outlet_packet':list(packet),'actual_receiver':actual_receiver,
                            'classification':'physical','body_received':accepted,'tray_received':caught,'floor_received':[v-c for v,c in zip(remaining,caught)]})
        return 'physical'

    def totals(self):return [sum(v[j] for v in self.items.values())+self.tray[j]+self.floor[j]+self.numerical[j] for j in range(3)]
    def snapshot(self):return copy.deepcopy({'items':self.items,'tray':self.tray,'floor':self.floor,'numerical_roundoff':self.numerical})


def body_properties(size,wall,tare,contents,density=1000.):
    """Exact rigid-shell box sums plus a quasi-static, uniformly level liquid."""
    x,y,z=size;t=wall;parts=[]
    geometry=[((x,y,t),(0,0,-z/2+t/2))]
    for sign in (-1,1):
        geometry.extend([((t,y,z-t),(sign*(x/2-t/2),0,t/2)),((x-2*t,t,z-t),(0,sign*(y/2-t/2),t/2))])
    volumes=[math.prod(s) for s,_ in geometry];total=sum(volumes)
    parts=[(tare*v/total,s,p) for v,(s,p) in zip(volumes,geometry)]
    height=contents/(density*(x-2*t)*(y-2*t))
    if height>z-t+1e-8 or contents<0:raise ValueError('Liquid exceeds actual shell cavity')
    if contents:parts.append((contents,(x-2*t,y-2*t,height),(0,0,-z/2+t+height/2)))
    mass=tare+contents;com=[sum(m*p[i] for m,_,p in parts)/mass for i in range(3)]
    diag=[sum(m*((s[(i+1)%3]**2+s[(i+2)%3]**2)/12+sum((p[j]-com[j])**2 for j in range(3) if j!=i)) for m,s,p in parts) for i in range(3)]
    return mass,com,[diag[0],0.,0.,0.,diag[1],0.,0.,0.,diag[2]]
