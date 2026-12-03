"""Actual support/geometry witnesses only. No control or actuator authority."""
import math
import numpy as np
from setup.audit_capping import local,world


class HandlingObserver:
    def __init__(self,ledger,plan,package):
        self.ledger=ledger;self.plan=plan;self.package=package;self.stable={};self.events=[]
        self.tray_witnesses={}  # S0-2N: item -> current DROP_TRAY rest witness (this tick only)

    def _stable(self,key,condition,tick):
        if not condition:self.stable.pop(key,None);return False
        self.stable.setdefault(key,tick)
        return tick-self.stable[key]>=round(self.plan['physical_receipt_stability_s']*600)

    @staticmethod
    def _witness(row,raw,zone,kind,tick,checks,metrics):
        return {'observer':'native.robot_contact','tick':tick,'body_path':row['body_path'],'zone':zone,'kind':kind,
            'checks':{k:bool(v) for k,v in checks.items()},'position_world_m':row['position_world_m'],'orientation_wxyz':row['orientation_wxyz'],
            'aabb_min_world_m':row['aabb_min_world_m'],'aabb_max_world_m':row['aabb_max_world_m'],
            'support_forces_N':row['support_forces_N'],'handling_contact_forces_N':row['handling_contact_forces_N'],
            'friction_forces_N':row['friction_forces_N'],'tool':raw['tool'],'metrics':metrics}

    @staticmethod
    def tray_condition(row,weight,tray,receipt):
        """S0-2N: body fully inside the DROP_TRAY volume, carried by the tray, and stationary."""
        lo=row['aabb_min_world_m'];hi=row['aabb_max_world_m'];top=tray['floor_top_z_m']
        inside=(all(lo[k]>=tray['inner_min_xy_m'][k] and hi[k]<=tray['inner_max_xy_m'][k] for k in range(2))
            and lo[2]>=top-.003 and hi[2]<=top+tray['wall_height_m']+.1)
        support=sum(v[2] for group in ('handling_contact_forces_N','friction_forces_N') for k,v in row[group].items() if k.startswith('DROP_TRAY:'))
        speed=math.sqrt(sum(v*v for v in row['velocity'][:3]))
        return inside,support,speed,bool(inside and support>=receipt['support_weight_fraction']*weight and speed<receipt['stationary_speed_m_s'])

    def step(self,items,raw,masses,tick):
        p=self.plan;self.tray_witnesses={};drop=p.get('_drop_recovery');tool=raw['tool'];G=tool['carrier'];qcenter=p['q502_body_center_m'];envelope=p['q502_acceptance_volume_m']
        for uid,row in items.items():
            body={'p':row['position_world_m'],'q':row['orientation_wxyz']};normal=row['handling_contact_forces_N'];weight=masses[uid]*p['gravity_m_s2']
            foot=sum(normal.get(k,[0,0,0])[2] for k in ('ROBOT_JAW_MINUS','ROBOT_JAW_PLUS'))
            grip=foot+sum(row['friction_forces_N'].get(k,[0,0,0])[2] for k in ('ROBOT_JAW_MINUS','ROBOT_JAW_PLUS'))
            Q=normal.get('Q502',[0,0,0])[2]+row['friction_forces_N'].get('Q502',[0,0,0])[2]
            source_support=sum(f[2] for f in row['support_forces_N'].values());source_deck=p['pickup_centers_m'][uid[0]][2]-self.package['body_size_m'][2]/2; height=row['aabb_min_world_m'][2]-source_deck
            rel=local(body['p'],G);toe_errors=[]
            for j,sign in enumerate((-1,1)):
                gp=self.package['body_size_m'];grip_plan=p['_gripper_geometry']
                point=[0,-sign*(grip_plan['jaw_stem_size_m'][1]/2+grip_plan['ledge_size_m'][1]/2),grip_plan['ledge_center_z_m']+grip_plan['ledge_size_m'][2]/2]
                point=local(world(point,tool['jaws'][j]),body);toe_errors.append(abs(point[2]+gp[2]/2))
            metrics={'body_weight_N':weight,'ledge_normal_N':foot,'total_grip_vertical_N':grip,'q502_support_N':Q,'source_support_N':source_support,
                'lift_above_source_m':height,'body_relative_to_tool_m':rel,'toe_floor_errors_m':toe_errors}
            owner=self.ledger.items[uid]['owner'];pickup='PICK_'+uid[0]
            actual_gripped=foot>=p['physical_ledge_min_weight_fraction']*weight and abs(source_support)<p['physical_source_support_max_weight_fraction']*weight
            if owner==pickup and height>.005 and actual_gripped:
                tid='physical_robot_pick_'+uid
                self.ledger.observe_departure(tid,uid,pickup,'ROBOT',self._witness(row,raw,pickup,'departure',tick,{'crossed_source_boundary':True},metrics),now=tick)
            if self.ledger.items[uid]['in_transit']=='physical_robot_pick_'+uid:
                inside=abs(rel[0])<.025 and abs(rel[1])<.008 and abs(rel[2]+.005)<.004 and max(toe_errors)<.002
                ready=actual_gripped and inside and height>=p['minimum_observed_robot_lift_m']
                if self._stable((uid,'robot'),ready,tick):
                    self.ledger.observe_arrival('physical_robot_pick_'+uid,self._witness(row,raw,'ROBOT','arrival',tick,{'fully_inside':True,'supported':True,'released':True},metrics),now=tick)
                    self.events.append({'event':'original_body_robot_receipt','tick':tick,'item_id':uid,'metrics':metrics})
            lo=row['aabb_min_world_m'];hi=row['aabb_max_world_m']
            inside_q=all(lo[k]>=qcenter[k]-envelope[k]/2 and hi[k]<=qcenter[k]+envelope[k]/2 for k in range(3))
            stable_q=inside_q and Q>=p['q502_support_min_weight_fraction']*weight and abs(grip)<p['q502_unloaded_grip_max_weight_fraction']*weight and raw['jaws_open'] and math.sqrt(sum(v*v for v in row['velocity'][:3]))<p['stationary_speed_m_s']
            if self.ledger.items[uid]['owner']=='ROBOT' and self._stable((uid,'q502'),stable_q,tick):
                tid='physical_robot_place_'+uid;self.ledger.observe_departure(tid,uid,'ROBOT','Q502',self._witness(row,raw,'ROBOT','departure',tick,{'crossed_source_boundary':True},metrics),now=tick)
                self.ledger.observe_arrival(tid,self._witness(row,raw,'Q502','arrival',tick,{'fully_inside':True,'supported':True,'released':True},metrics),now=tick)
                self.events.append({'event':'original_body_supported_q502_receipt','tick':tick,'item_id':uid,'metrics':metrics})
            if drop:
                tray=drop['drop_tray'];receipt=drop['tray_receipt']
                inside,support,speed,resting=self.tray_condition(row,weight,tray,receipt)
                key=(uid,'tray');self.stable.setdefault(key,tick) if resting else self.stable.pop(key,None)
                if resting and tick-self.stable[key]>=round(receipt['stability_s']*600):
                    tmetrics={**metrics,'tray_support_N':support,'speed_m_s':speed}
                    if self.ledger.items[uid]['owner']=='ROBOT':
                        tid='physical_robot_drop_'+uid
                        self.ledger.observe_departure(tid,uid,'ROBOT',tray['zone'],self._witness(row,raw,'ROBOT','departure',tick,{'crossed_source_boundary':True},tmetrics),now=tick)
                        self.ledger.observe_arrival(tid,self._witness(row,raw,tray['zone'],'arrival',tick,{'fully_inside':True,'supported':True,'released':True},tmetrics),now=tick)
                        self.events.append({'event':'original_body_drop_tray_receipt','tick':tick,'item_id':uid,'metrics':tmetrics})
                    if self.ledger.items[uid]['owner']==tray['zone']:
                        self.tray_witnesses[uid]={**self._witness(row,raw,tray['zone'],'rest',tick,{'fully_inside':True,'supported':True},tmetrics),'item_id':uid}
