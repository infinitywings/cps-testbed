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
        # S0-1 boundary sink (opt-in by plan key, so traces of earlier plans replay unchanged). The last zone of each
        # route is the testbed boundary: a body resting there for rest_s is requested for external collection; it
        # is recorded as shipped only once the zone images no longer show it (removal is the native side's act).
        self.collection=plan.get('boundary_collection')
        if self.collection is not None:
            rest=self.collection.get('rest_s')
            if not isinstance(rest,(int,float)) or not math.isfinite(rest) or rest<=0:raise ValueError('Positive finite boundary rest time required')
            self.rest_ticks=round(rest*600)
        n=plan['external_storage_slots_per_route']
        self.storage={route:path[-n:] for route,path in self.paths.items()}
        self.terminal={route:path[-1] for route,path in self.paths.items()}
        self.collection_enabled=True;self.rest_start={};self.collect_requests={};self.shipped=[]

    def set_collection(self,enabled):
        """External customer collection on/off (S2 full-stocks case); a request already issued stays issued."""
        if type(enabled) is not bool:raise ValueError('Collection switch must be Boolean')
        if enabled!=self.collection_enabled:self.events.append({'tick':self.now,'operation':'boundary_collection_'+('resumed' if enabled else 'paused')})
        self.collection_enabled=enabled

    def reconciliation_requests(self):
        """S0-6P: route -> item of the pending robot delivery held past its arrival deadline without a receipt.

        The controller (and its PLC port) only requests; the decision is ReceiverReservations.reconcile_held on a
        native witness, applied through reconcile_held below. A timeout never decides."""
        return {row['route']:row['item_id'] for tid,row in self.pending.items()
                if self.robot_book.records[tid].state=='FAULT_HELD' and row['reported_received_tick'] is None}

    def reconcile_held(self,item_id,witness,tick):
        """S0-6P: resolve the held delivery of item_id on a trusted, current, supported location witness.

        On the route's entry the body enters the outbound transport as on a stable receipt (RECONCILED_RECEIVED);
        anywhere else the delivery is closed and the body gets no outbound location (RECONCILED_DIVERTED; the custody
        ledger must still witness the physical move). A refused witness raises ValueError and changes nothing."""
        if type(tick) is not int or tick<self.now:raise ValueError('Invalid reconciliation tick')
        held=[tid for tid,row in self.pending.items() if row['item_id']==item_id and self.robot_book.records[tid].state=='FAULT_HELD'
              and row['reported_received_tick'] is None]
        if len(held)!=1:raise ValueError('No held robot delivery of this item')
        tid=held[0];row=self.pending[tid]
        snapshot=self.robot_book.reconcile_held(tid,witness,epoch=1,now=tick)
        if snapshot['state']=='RECONCILED_RECEIVED':
            self.transport.locations[item_id]=row['entry'];row['reported_received_tick']=tick
            operation='held_delivery_reconciled_received'
        else:
            row['reconciled_diverted_tick']=tick;operation='held_delivery_reconciled_diverted'
        self.events.append({'tick':tick,'operation':operation,'item_id':item_id,'transfer_id':tid,'route':row['route'],
                            'witnessed_zone':witness['zone'],'kind':'decided_on_native_witness'})
        return snapshot

    def dock_full(self,route):
        """All storage zones of the route hold a body (controller location or present in the zone image)."""
        return all(any(z==name for z in self.transport.locations.values()) or (self.last_images is not None and self.last_images[name].present)
                   for name in self.storage[route])

    def _collect(self,tick,images):
        for route,zone in self.terminal.items():
            req=self.collect_requests.get(route)
            if req is not None:
                if any(req['item_id'] in images[z].present for z in images):continue
                self.transport.locations.pop(req['item_id'],None)
                row={**req,'shipped_tick':tick,'kind':'boundary_shipped_after_physical_absence'}
                self.shipped.append(row);del self.collect_requests[route];self.rest_start.pop(route,None)
                self.events.append({'tick':tick,'operation':'boundary_shipped','item_id':req['item_id'],'route':route,'zone':zone})
                continue
            p=self.transport.positioners[zone];img=images[zone];item=p.item
            resting=(item is not None and p.parked and self.transport.locations.get(item)==zone and item in img.fully_inside and item in img.stopped
                     and len(img.present)==1 and not any(zone in (r['sender'],r['receiver']) for r in self.transport.active.values()))
            if not resting:
                self.rest_start.pop(route,None);continue
            if self.rest_start.get(route,(None,))[0]!=item:self.rest_start[route]=(item,tick)
            start=self.rest_start[route][1]
            if self.collection_enabled and tick-start>=self.rest_ticks:
                self.collect_requests[route]={'item_id':item,'route':route,'zone':zone,'rest_start_tick':start,'requested_tick':tick}
                self.events.append({'tick':tick,'operation':'boundary_collection_requested','item_id':item,'route':route,'zone':zone,'rested_ticks':tick-start})

    def collection_requests(self):
        """Items the native side must remove from the model at the boundary (one per route at most)."""
        return [dict(r) for r in self.collect_requests.values()]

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
            if self.collection is not None and self.dock_full(route):
                self.events.append({'tick':self.now,'operation':'dock_full_refusal','item_id':uid,'route':route})
                return {'accepted':False,'reason':'dock_full'}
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
        # After transport.step so the terminal positioner reflects this scan's image.
        if self.collection is not None:self._collect(tick,images)
        for route,name in self.entries.items():
            # No transport while a robot may still support/occupy the entry.
            if not entries[route].robot_clear or any(row['entry']==name and self.robot_book.records[tid].state in ('RESERVED','IN_TRANSIT','FAULT_HELD') for tid,row in self.pending.items()):
                commands[name]=0.
        return commands

    def summary(self):
        return {'mode':'finite_outbound_control_unqualified_native','transport':self.transport.summary(),
                'robot_receiving':self.robot_book.checkpoint(),'pending':self.pending,
                'boundary_collection':None if self.collection is None else {'plan':self.collection,'enabled':self.collection_enabled,
                    'requests':self.collection_requests(),'shipped':list(self.shipped)},
                'physical_custody_authority':False,'whole_testbed_qualified':False}
