"""Sensor-driven conveyor commissioning control, with no physics handles.

Dry holds are explicitly not filling/capping/production. Positioning uses an
approach beam, belt encoder and nest/stopped indications; it never reads poses.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass
import math

from .transfers import ReceiverReservations, SequencedCommands

TICKS_PER_SECOND=600


@dataclass(frozen=True)
class ZoneSpec:
    id: str
    lane: str
    inlet_x: float
    outlet_x: float
    stop_x: float
    y: float
    deck_z: float
    width: float
    speed_limit: float
    dry_hold_ticks: int=0
    external_source: bool=False
    terminal: bool=False


@dataclass(frozen=True)
class ZoneReading:
    present: tuple[str,...]=()
    fully_inside: tuple[str,...]=()
    approach: tuple[str,...]=()
    seated: tuple[str,...]=()
    stopped: tuple[str,...]=()
    encoder_m: float=0.
    belt_speed_m_s: float=0.
    available: bool=True

    def __post_init__(self):
        for name in ('present','fully_inside','approach','seated','stopped'):
            values=getattr(self,name)
            if not isinstance(values,tuple) or any(not isinstance(v,str) or not v for v in values) or len(set(values))!=len(values):
                raise ValueError('Invalid sensor ID tuple: '+name)
        if type(self.available) is not bool or not math.isfinite(self.encoder_m) or not math.isfinite(self.belt_speed_m_s):
            raise ValueError('Invalid encoder/readiness sample')


def topology(design,bodies_per_lane=9,lanes=('A','B')):
    if type(bodies_per_lane) is not int or not 1<=bodies_per_lane<=12:
        raise ValueError('Commissioning fixture requires 1..12 bodies per lane')
    if not lanes or len(set(lanes))!=len(lanes) or set(lanes)-{'A','B'}:
        raise ValueError('Explicit unique lane selection required')
    zones=[];initial={};paths={}
    for lane in design['lanes']:
        L=lane['id']
        if L not in lanes:continue
        y=lane['y_m'];deck=lane['segments'][0]['deck_z_m']
        staging=[]
        for n in range(bodies_per_lane-1,0,-1):
            xi=4.7+.4*n;xo=xi-.4
            staging.append(ZoneSpec(f'STAGE{n:02d}_{L}',L,xi,xo,(xi+xo)/2,y,deck,.24,.04,external_source=True))
        staging.append(ZoneSpec('EXT_'+L,L,4.7,4.4,4.55,y,deck,.24,.04,external_source=True))
        main=[]
        for s in lane['segments']:
            prefix=s['id'].split('_')[0]
            hold={'FILL':600,'CAP':600,'WEIGH':300}.get(prefix,0)
            main.append(ZoneSpec(s['id'],L,s['in_port'][0],s['out_port'][0],s['stop_at_cell_m'][0],
                y,s['deck_z_m'],s['width_m'],.04 if prefix in ('IN','FILL','CAP') else .08,
                dry_hold_ticks=hold,terminal=prefix=='PICK'))
        path=staging+main;zones.extend(path);paths[L]=[s.id for s in path]
        for n in range(bodies_per_lane):
            source='EXT_'+L if n==0 else f'STAGE{n:02d}_{L}'
            initial[f'{L}{n:03d}']=source
    return zones,initial,paths


class BeltDrive:
    def __init__(self,acceleration):
        if not math.isfinite(acceleration) or acceleration<=0:raise ValueError('Positive acceleration required')
        self.acceleration=acceleration;self.speed=0.;self.encoder=0.

    def step(self,target,dt):
        if not math.isfinite(target) or target<0 or not math.isfinite(dt) or dt<=0:raise ValueError('Invalid drive request')
        self.speed+=max(-self.acceleration*dt,min(self.acceleration*dt,target-self.speed))
        self.encoder+=self.speed*dt
        return self.speed


class Positioner:
    def __init__(self,hold_ticks,anchor_distance=.052):
        self.hold_ticks=hold_ticks;self.anchor_distance=anchor_distance;self.item=None;self.remaining=None
        self.last_encoder=None;self.parked=False;self.park_tick=None;self.released=False

    def update(self,image,now):
        old=(self.item,self.parked)
        if self.item is not None and self.item not in image.present:
            self.item=None;self.remaining=None;self.last_encoder=None
            self.parked=False;self.park_tick=None;self.released=False
        if self.item is None:
            ready=[i for i in image.seated if i in image.stopped]
            if len(ready)==1:
                self.item=ready[0];self.parked=True;self.park_tick=now
            elif len(image.approach)==1:
                self.item=image.approach[0];self.remaining=self.anchor_distance
        if self.item is not None:
            if self.last_encoder is not None and self.remaining is not None and not self.released:
                self.remaining-=max(0.,image.encoder_m-self.last_encoder)
            if not self.released and self.item in image.seated and self.item in image.stopped:
                if not self.parked:self.park_tick=now
                self.parked=True
            self.last_encoder=image.encoder_m
        return old!=(self.item,self.parked)

    def must_stop(self,image,acceleration,scan_s=.1):
        if self.released:return False
        if self.parked:return True
        if self.remaining is None:return False
        v=abs(image.belt_speed_m_s)
        return self.remaining<=v*v/(2*acceleration)+v*scan_s+.0002

    def done(self,now):
        return self.parked and self.park_tick is not None and now-self.park_tick>=self.hold_ticks

    def release(self,item):
        if self.item!=item or not self.parked:raise ValueError('Source is not indexed for release')
        self.released=True;self.parked=False


class DryChainController:
    """Online dry transport control; physical custody is an external auditor."""
    def __init__(self,zones,lane_paths,*,receipt_delay=None,epoch=1,body_length=.16,
                 acceleration=.10,scan_s=.1,anchor_distance=.052):
        self.zones={z.id:z for z in zones};self.paths=lane_paths
        if len(self.zones)!=len(zones):raise ValueError('Duplicate zones')
        self.next={a:b for path in lane_paths.values() for a,b in zip(path,path[1:])}
        self.order=[name for path in lane_paths.values() for name in path]
        if any(not math.isfinite(v) or v<=0 for v in (body_length,acceleration,scan_s,anchor_distance)):
            raise ValueError('Positive finite control geometry/timing required')
        self.positioners={name:Positioner(z.dry_hold_ticks,anchor_distance) for name,z in self.zones.items()}
        self.book=ReceiverReservations({name:['slot'] for name in self.zones},epoch=epoch)
        self.epoch=epoch;self.body_length=body_length;self.receipt_delay=receipt_delay or (lambda row,now:0)
        self.locations={};self.active={};self.declarations={};self.events=[]
        self.outbox=[];self.queued=set();self.peer_seq={name:0 for name in self.zones}
        self.endpoints={name:SequencedCommands(lambda req,peer=name:self._receive(peer,req),epoch=epoch) for name in self.zones}
        self.now=0;self.transfer_count=0;self.delayed_transfer=None
        self.commands={name:0. for name in self.zones};self.blocked={};self.wait_ticks={name:0 for name in self.zones};self._last_reason={}
        self.acceleration=acceleration;self.scan_s=scan_s

    def _event(self,kind,**values):self.events.append({'event':kind,'tick':self.now,**values})

    def _receive(self,peer,request):
        payload=request['payload'];tid=payload['transfer_id']
        if request['operation']!='receive' or payload['receiver']!=peer:raise ValueError('Invalid receiving peer request')
        row=self.active[tid]
        self.book.receiver_claim(tid,epoch=self.epoch,receiver=peer,now=self.now)
        self.locations[row['item_id']]=peer
        del self.active[tid]
        self._event('control_receipt_committed',transfer_id=tid,item_id=row['item_id'],receiver=peer)
        return {'accepted':True,'transfer_id':tid}

    def _queue_receipts(self,images):
        for tid,row in list(self.active.items()):
            receiver=row['receiver'];image=images[receiver]
            if tid in self.queued or row['item_id'] not in image.fully_inside:continue
            self.queued.add(tid);self.peer_seq[receiver]+=1
            request={'epoch':self.epoch,'sequence':self.peer_seq[receiver],'operation':'receive',
                     'payload':{'transfer_id':tid,'receiver':receiver}}
            delay=self.receipt_delay(copy.deepcopy(row),self.now)
            if type(delay) is not int or delay<0:raise ValueError('Receipt delay must be nonnegative integer ticks')
            if delay and self.delayed_transfer is None:self.delayed_transfer=tid
            self.outbox.append({'receiver':receiver,'request':request,'due':self.now+delay,'created':self.now})
            self._event('local_receiver_receipt_queued',transfer_id=tid,receiver=receiver,delay_ticks=delay)

    def _deliver(self):
        pending=[]
        for row in self.outbox:
            if row['due']>self.now:pending.append(row);continue
            endpoint=self.endpoints[row['receiver']]
            reply=endpoint.handle(row['request'])
            replay=endpoint.handle(copy.deepcopy(row['request']))
            if reply!=replay or not reply.get('accepted'):raise RuntimeError('Receipt protocol failed: '+str(reply))
            self._event('receipt_link_delivered',receiver=row['receiver'],transfer_id=row['request']['payload']['transfer_id'],
                        created_tick=row['created'],replay_identical=True)
        self.outbox=pending

    def step(self,now,images,departure_permits=None):
        if type(now) is not int or now<self.now:raise ValueError('Invalid controller clock')
        if set(images)!=set(self.zones) or any(not isinstance(i,ZoneReading) for i in images.values()):
            raise ValueError('Controller requires only the declared zone instrument image')
        departure_permits={} if departure_permits is None else departure_permits
        if set(departure_permits)-set(self.zones) or any(type(v) is not bool for v in departure_permits.values()):
            raise ValueError('Station departure permits must be declared Boolean inputs')
        delta=now-self.now
        for name in self.blocked:self.wait_ticks[name]+=delta
        self.now=now
        for name,image in images.items():
            occupied=image.present[0] if len(image.present)==1 else ('CONFLICT' if image.present else None)
            self.book.report_slot(name,'slot',occupied,now=now)
            if self.positioners[name].update(image,now):
                p=self.positioners[name];self._event('positioner_state',zone=name,item_id=p.item,parked=p.parked,dry_operation=True)
            if self.zones[name].external_source:
                for item in image.fully_inside:
                    if item not in self.locations:
                        self.locations[item]=name;self._event('external_tag_discovered',zone=name,item_id=item)
        self.book.advance_timeouts(now)
        self._queue_receipts(images);self._deliver()
        sending={row['sender'] for row in self.active.values()}
        receiving={row['receiver'] for row in self.active.values()}
        current_blocked={}
        for source in reversed(self.order):
            p=self.positioners[source];image=images[source];reason=None
            item=p.item
            if item is None or not p.done(now) or self.locations.get(item)!=source or source in sending or source in receiving:
                continue
            if not departure_permits.get(source,True):
                current_blocked[source]='station_operation_pending'
                continue
            target=self.next.get(source)
            if target is None:reason='terminal_retained_no_robot_in_commissioning'
            elif not images[target].available:
                reason='receiver_not_ready'
            elif images[target].present:reason='receiver_occupied'
            elif target in sending or target in receiving:reason='receiver_protocol_busy'
            if reason is not None:
                if self._last_reason.get(source)!=reason:self._event('upstream_wait',zone=source,receiver=target,item_id=item,reason=reason)
                self._last_reason[source]=reason;current_blocked[source]=reason;continue
            speed=min(self.zones[source].speed_limit,self.zones[target].speed_limit)
            distance=self.zones[source].stop_x-(self.zones[target].inlet_x-self.body_length/2)
            estimate=max(0.,distance)/speed+speed/self.acceleration+1.5
            self.transfer_count+=1;tid=f't{self.transfer_count:05d}'
            self.book.reserve(tid,item,source,target,'slot',epoch=self.epoch,now=now,
                ready_until_tick=now+TICKS_PER_SECOND,expected_arrival_tick=now+math.ceil(estimate*TICKS_PER_SECOND),reported_ready=True)
            self.book.depart(tid,epoch=self.epoch,now=now);p.release(item)
            row={'transfer_id':tid,'item_id':item,'sender':source,'receiver':target,'speed_m_s':speed,'created_tick':now}
            self.active[tid]=row;self.declarations[tid]=copy.deepcopy(row)
            sending.add(source);receiving.add(target);self._last_reason.pop(source,None)
            self._event('transfer_released',**row)
        command={name:0. for name in self.zones}
        for row in self.active.values():
            sender,receiver,item=row['sender'],row['receiver'],row['item_id']
            if item in images[sender].present:command[sender]=max(command[sender],row['speed_m_s'])
            command[receiver]=max(command[receiver],row['speed_m_s'])
        for item,name in self.locations.items():
            if item in self.book.by_item:continue
            if item in images[name].present and not self.positioners[name].parked:
                command[name]=max(command[name],self.zones[name].speed_limit)
        for name,image in images.items():
            if len(image.present)>1 or self.positioners[name].must_stop(image,self.acceleration,self.scan_s):command[name]=0.
        self.commands=command;self.blocked=current_blocked
        return copy.deepcopy(command)

    def summary(self):
        return {'mode':'dry_transport_commissioning','locations':copy.deepcopy(self.locations),
            'active_transfers':copy.deepcopy(self.active),'delayed_transfer':self.delayed_transfer,
            'positioners':{name:{'item_id':p.item,'parked':p.parked,'released':p.released,'remaining_m':p.remaining} for name,p in self.positioners.items()},
            'blocked_reasons':copy.deepcopy(self.blocked),'receiver_wait_ticks':copy.deepcopy(self.wait_ticks),
            'reservations':self.book.checkpoint(),'functional_fill_cap_or_production_performed':False}
