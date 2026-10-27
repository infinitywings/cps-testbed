"""Finite outbound conveyor control using existing tags, drives and reservations.

All zones have external_source=False: a tag appearing on a receiver cannot create
a controller product. The robot declares the original ID and a separate measured
receipt releases transport. Actual global physical custody belongs to an observer.
"""
from dataclasses import dataclass
import math
from .dry_chain import DryChainController, ZoneSpec, ZoneReading
from .transfers import ReceiverReservations, SequencedCommands


def topology(plan):
    zones=[];paths={}
    lengths=plan['internal_zone_lengths_m']+[plan['zone_length_m']]*(1+plan['external_storage_slots_per_route'])
    if len(plan['internal_zone_lengths_m'])!=plan['zone_count_before_export'] or any(not math.isfinite(x) or x<=.2 for x in lengths):
        raise ValueError('Invalid finite supported conveyor layout')
    if abs(plan['entry_y0_m']+sum(plan['internal_zone_lengths_m'])-plan['supported_export_plane_y_m'])>1e-9:
        raise ValueError('Export plane must coincide with the external dock inlet')
    for route, spec in plan['routes'].items():
        names=[]
        start=plan['entry_y0_m']
        for index,length in enumerate(lengths):
            name=f'{route}_{index:02d}'
            stop=start+length/2
            end=start+length
            zones.append(ZoneSpec(name,route,-start,-end,-stop,spec['world_x_m'],plan['deck_z_m'],
                                  plan['transport_width_m'],
                                  plan['speed_limit_m_s'],terminal=index==len(lengths)-1))
            names.append(name)
            start=end
        paths[route]=names
    return zones,paths


@dataclass(frozen=True)
class EntryReading:
    tag: str | None = None
    load_kg: float = 0.
    robot_clear: bool = False
    gripper_released: bool = False
    stopped: bool = False

    def __post_init__(self):
        if not math.isfinite(self.load_kg) or any(type(getattr(self,n)) is not bool for n in ('robot_clear','gripper_released','stopped')):
            raise ValueError('Invalid public receiver instruments')


class OutboundControl:
    def __init__(self,plan,*,receipt_delay=None):
        self.plan=plan;zones,self.paths=topology(plan)
        self.transport=DryChainController(zones,self.paths,body_length=.16,
            acceleration=plan['acceleration_m_s2'],scan_s=plan['control_period_s'],
            anchor_distance=plan['encoder_anchor_distance_m'],receipt_delay=receipt_delay)
        self.entries={route:path[0] for route,path in self.paths.items()}
        self.robot_book=ReceiverReservations({name:['slot'] for name in self.entries.values()},epoch=1)
        self.pending={};self.stable={};self.events=[];self.now=0;self.last_images=None;self.last_entries=None
        self.endpoint=SequencedCommands(self._robot_message,epoch=1)

    def _robot_message(self,request):
        payload=request['payload'];tid=payload['transfer_id'];uid=payload['item_id'];route=payload['route']
        if (route not in self.entries or type(payload['tick']) is not int or payload['tick']>self.now
                or self.now-payload['tick']>=round(self.plan['ready_validity_s']*600)):
            return {'accepted':False,'reason':'invalid_route_or_stale_scan'}
        entry=self.entries[route]
        if request['operation']=='reserve_original_body':
            mass=payload['gross_kg']
            if not isinstance(mass,(int,float)) or not math.isfinite(mass) or mass<=0:
                return {'accepted':False,'reason':'invalid_reported_mass'}
            if self.last_images is None or not self.last_images[entry].available or self.last_images[entry].present or not self.last_entries[route].robot_clear:
                return {'accepted':False,'reason':'entry_unavailable'}
            if uid in self.transport.locations or any(t['item_id']==uid for t in self.transport.active.values()):
                return {'accepted':False,'reason':'original_body_already_in_outbound'}
            if (entry,'slot') in self.transport.book.by_slot or any(entry in (t['receiver'],t['sender']) for t in self.transport.active.values()):
                return {'accepted':False,'reason':'entry_transport_busy'}
            self.robot_book.reserve(tid,uid,'ROBOT',entry,'slot',epoch=1,now=self.now,
                ready_until_tick=self.now+round(self.plan['ready_validity_s']*600),
                expected_arrival_tick=self.now+round(self.plan['robot_receiving_deadline_s']*600),reported_ready=True)
            self.pending[tid]={'item_id':uid,'route':route,'entry':entry,'gross_kg':mass,'reported_received_tick':None}
        elif request['operation']=='commit_robot_delivery':
            row=self.pending[tid]
            if (row['item_id'],row['route'])!=(uid,route):return {'accepted':False,'reason':'delivery_identity_conflict'}
            self.robot_book.depart(tid,epoch=1,now=self.now)
        else:return {'accepted':False,'reason':'unknown_robot_operation'}
        self.events.append({'tick':self.now,'operation':request['operation'],'transfer_id':tid,'item_id':uid,'route':route,'kind':'control_belief_only'})
        return {'accepted':True,'transfer_id':tid}

    def step(self,tick,images,entries):
        if type(tick) is not int or tick<self.now or set(entries)!=set(self.entries) or any(not isinstance(v,EntryReading) for v in entries.values()):
            raise ValueError('Invalid outbound clock/entry image')
        if set(images)!=set(self.transport.zones) or any(not isinstance(v,ZoneReading) for v in images.values()):
            raise ValueError('Complete outbound zone image required')
        self.now=tick;self.last_images=images;self.last_entries=entries
        for route,name in self.entries.items():self.robot_book.report_slot(name,'slot',entries[route].tag,now=tick)
        self.robot_book.advance_timeouts(tick)
        for tid,row in self.pending.items():
            reservation=self.robot_book.records[tid]
            if reservation.state not in ('IN_TRANSIT','FAULT_HELD') or row['reported_received_tick'] is not None:continue
            i=entries[row['route']];z=images[row['entry']];uid=row['item_id']
            received=(i.tag==uid and uid in z.fully_inside and i.load_kg>=self.plan['entry_minimum_supported_weight_fraction']*row['gross_kg']
                      and i.robot_clear and i.gripper_released and i.stopped)
            self.stable[tid]=(tick if self.stable.get(tid) is None else self.stable[tid]) if received else None
            if self.stable[tid] is not None and tick-self.stable[tid]>=round(self.plan['entry_stability_s']*600):
                self.robot_book.receiver_claim(tid,epoch=1,receiver=row['entry'],now=tick)
                self.transport.locations[uid]=row['entry'];row['reported_received_tick']=tick
                self.events.append({'tick':tick,'operation':'original_body_receiver_claim','item_id':uid,'transfer_id':tid,
                                    'receiver':row['entry'],'kind':'control_claim_not_physical_proof'})
        permits={name:entries[route].robot_clear for route,name in self.entries.items()}
        commands=self.transport.step(tick,images,permits)
        for route,name in self.entries.items():
            # No transport while a robot may still support/occupy the entry.
            if not entries[route].robot_clear or any(row['entry']==name and self.robot_book.records[tid].state in ('RESERVED','IN_TRANSIT','FAULT_HELD') for tid,row in self.pending.items()):
                commands[name]=0.
        return commands

    def summary(self):
        return {'mode':'finite_outbound_control_unqualified_native','transport':self.transport.summary(),
                'robot_receiving':self.robot_book.checkpoint(),'pending':self.pending,
                'physical_custody_authority':False,'whole_testbed_qualified':False}
