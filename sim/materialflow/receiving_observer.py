"""Independent existing-body Q re-pick, outbound custody and supported export.

The observer has no controller, motor, body-authoring or repair methods. Receiver
claims can disagree with these physical observations; they cannot overwrite them.
"""
import math
from .handling_observer import HandlingObserver
from .receiving import topology
from setup.audit_capping import local,world


class ReceivingObserver:
    def __init__(self,ledger,handling_plan,package,outbound_plan,gripper_plan):
        self.ledger=ledger;self.p=handling_plan;self.package=package;self.o=outbound_plan;self.grip=gripper_plan
        zones,self.paths=topology(outbound_plan);self.zones={z.id:z for z in zones}
        self.stable={};self.events=[];self.exported={}

    def _stable(self,key,condition,tick):
        if not condition:self.stable.pop(key,None);return False
        self.stable.setdefault(key,tick)
        return tick-self.stable[key]>=round(self.p['physical_receipt_stability_s']*600)

    def _witness(self,row,raw,zone,kind,tick,checks,metrics):
        witness=HandlingObserver._witness(row,raw,zone,kind,tick,checks,metrics)
        witness['observer']='native.outbound_contact'
        return witness

    def _support(self,row,name):
        return sum(row[group].get(name,[0,0,0])[2] for group in ('handling_contact_forces_N','friction_forces_N'))

    def _inside_zone(self,row,zone):
        lo,hi=row['aabb_min_world_m'],row['aabb_max_world_m']
        return (lo[0]>=zone.y-zone.width/2 and hi[0]<=zone.y+zone.width/2
                and lo[1]>-zone.inlet_x and hi[1]<-zone.outlet_x
                and abs(lo[2]-zone.deck_z)<.005)

    def step(self,items,raw,masses,tick,transport_declarations):
        p=self.p;tool=raw['tool'];G=tool['carrier'];deck=p['q502_body_center_m'][2]-self.package['body_size_m'][2]/2
        for uid,row in items.items():
            weight=masses[uid]*p['gravity_m_s2'];body={'p':row['position_world_m'],'q':row['orientation_wxyz']}
            qforce=self._support(row,'Q502')
            normal=sum(row['handling_contact_forces_N'].get(k,[0,0,0])[2] for k in ('ROBOT_JAW_MINUS','ROBOT_JAW_PLUS'))
            grip=sum(self._support(row,k) for k in ('ROBOT_JAW_MINUS','ROBOT_JAW_PLUS'))
            lift=row['aabb_min_world_m'][2]-deck
            metrics={'actual_body_weight_N':weight,'q502_support_N':qforce,'ledge_normal_N':normal,'grip_vertical_N':grip,'lift_m':lift}
            actual_grip=normal>=p['physical_ledge_min_weight_fraction']*weight and abs(qforce)<p['physical_source_support_max_weight_fraction']*weight
            tid='physical_robot_q_pick_'+uid
            if self.ledger.items[uid]['owner']=='Q502' and lift>.005 and actual_grip:
                self.ledger.observe_departure(tid,uid,'Q502','ROBOT',self._witness(row,raw,'Q502','departure',tick,{'crossed_source_boundary':True},metrics),now=tick)
            if self.ledger.items[uid]['in_transit']==tid:
                rel=local(body['p'],G);toe_errors=[]
                for index,sign in enumerate((-1,1)):
                    point=[0,-sign*(self.grip['jaw_stem_size_m'][1]+self.grip['ledge_size_m'][1])/2,
                           self.grip['ledge_center_z_m']+self.grip['ledge_size_m'][2]/2]
                    point=local(world(point,tool['jaws'][index]),body)
                    toe_errors.append(abs(point[2]+self.package['body_size_m'][2]/2))
                inside=abs(rel[0])<.025 and abs(rel[1])<.008 and abs(rel[2]+.005)<.004 and max(toe_errors)<.002
                if self._stable((uid,'q_repick'),inside and actual_grip and lift>=p['minimum_observed_robot_lift_m'],tick):
                    self.ledger.observe_arrival(tid,self._witness(row,raw,'ROBOT','arrival',tick,{'fully_inside':True,'supported':True,'released':True},metrics),now=tick)
                    self.events.append({'event':'original_body_q502_robot_receipt','tick':tick,'item_id':uid,'metrics':metrics})
            for route,path in self.paths.items():
                zone=self.zones[path[0]];force=self._support(row,'OUTBOUND:'+zone.id)
                stable=(self._inside_zone(row,zone) and force>=p['q502_support_min_weight_fraction']*weight
                        and abs(grip)<p['q502_unloaded_grip_max_weight_fraction']*weight and raw['jaws_open']
                        and math.sqrt(sum(v*v for v in row['velocity'][:3]))<p['stationary_speed_m_s'])
                if self.ledger.items[uid]['owner']=='ROBOT' and self._stable((uid,'placed',route),stable,tick):
                    place='physical_robot_outbound_place_'+uid
                    self.ledger.observe_departure(place,uid,'ROBOT',zone.id,self._witness(row,raw,'ROBOT','departure',tick,{'crossed_source_boundary':True},metrics),now=tick)
                    self.ledger.observe_arrival(place,self._witness(row,raw,zone.id,'arrival',tick,{'fully_inside':True,'supported':True,'released':True},dict(metrics,receiving_support_N=force)),now=tick)
                    self.events.append({'event':'original_body_supported_outbound_receipt','tick':tick,'item_id':uid,'receiver':zone.id})
        for source_tid,tx in transport_declarations.items():
            uid=tx['item_id'];row=items[uid];sender=self.zones[tx['sender']];receiver=self.zones[tx['receiver']]
            tid='physical_outbound_'+source_tid;weight=masses[uid]*p['gravity_m_s2']
            metrics={'actual_body_weight_N':weight,'receiving_support_N':self._support(row,'OUTBOUND:'+receiver.id)}
            if tid not in self.ledger.transfers and self.ledger.items[uid]['owner']==sender.id and row['aabb_max_world_m'][1]>-sender.outlet_x:
                self.ledger.observe_departure(tid,uid,sender.id,receiver.id,self._witness(row,raw,sender.id,'departure',tick,{'crossed_source_boundary':True},metrics),now=tick)
            if tid in self.ledger.transfers and self.ledger.transfers[tid]['received_tick'] is None:
                if self._inside_zone(row,receiver) and metrics['receiving_support_N']>=p['q502_support_min_weight_fraction']*weight:
                    self.ledger.observe_arrival(tid,self._witness(row,raw,receiver.id,'arrival',tick,{'fully_inside':True,'supported':True,'released':True},metrics),now=tick)
                    if receiver.id==self.paths[receiver.lane][self.o['zone_count_before_export']] and uid not in self.exported:
                        if row['aabb_min_world_m'][1]<=self.o['supported_export_plane_y_m']:raise ValueError('Premature physical export witness')
                        record={'event':'supported_external_body_export','tick':tick,'item_id':uid,'body_path':row['body_path'],
                                'receiver':receiver.id,'route':receiver.lane,'body_trailing_edge_y_m':row['aabb_min_world_m'][1],
                                'export_plane_y_m':self.o['supported_export_plane_y_m'],'receiving_support_N':metrics['receiving_support_N'],
                                'actor_retired':False}
                        self.exported[uid]=record;self.events.append(record)
