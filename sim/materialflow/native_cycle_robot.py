"""Prepared actual-motor unload paths; no payload position/velocity authority.

Import after SimulationApp. Qualification still requires the complete new scene
and actual original-body pickup, rotation, supported placement and receipt.
"""
import numpy as np
from scipy.spatial.transform import Rotation
from .native_q502 import InspectRobot


class CycleRobot(InspectRobot):
    def __init__(self,stage,app,root,plan,package,body_paths,output,*,unload_plan,outbound_plan):
        self.unload_plan=unload_plan;self.outbound_plan=outbound_plan;self.route='GOOD'
        if any(plan['motion_durations_s'].get(k)!=v for k,v in unload_plan['motion_durations_s'].items()):
            raise ValueError('Freeze all unloaded/loaded motion durations in the initial transfer manifest')
        super().__init__(stage,app,root,plan,package,body_paths,output)

    def _target(self,name,lane):
        if name not in self.unload_plan['motion_durations_s']:return super()._target(name,lane)
        p=self.plan;o=self.outbound_plan;T=np.eye(4)
        q=np.array(p['q502_body_center_m'],float)
        if name.startswith('U_Q_'):
            q[2]+={'U_Q_HOVER':p['hover_above_body_m'],'U_Q_LOW':0.,'U_Q_CONTACT':p['contact_lift_m'],'U_Q_CLEAR':p['hover_above_body_m']}[name]
            T[:3,3]=q
        elif name=='U_DEPART':T[:3,3]=o['robot_departure_waypoint_m']
        elif name=='U_OUT_SAFE':T[:3,3]=p['robot_safe_tcp_m']
        else:
            y=o['entry_y0_m']+o['internal_zone_lengths_m'][0]/2
            z=o['deck_z_m']+self.package['body_size_m'][2]/2+p['hover_above_body_m']
            if name=='U_OUT_LOW':z=p['q502_unload_tcp_z_m']
            T[:3,3]=[o['routes'][self.route]['world_x_m'],y,z]
            T[:3,:3]=Rotation.from_euler('z',o['required_body_yaw_rad']).as_matrix()
        return T

    def apply(self,command,frame):
        if command.get('route') in self.outbound_plan['routes']:self.route=command['route']
        if command['fault'] and self.freeze_target is None:
            # Hold the measured joint pose via motor targets. An unreachable
            # former target must not keep pushing a fixture after a fault.
            self.freeze_target=self.robot.get_dof_positions().numpy()[0,self.idx].astype(float)
        return super().apply(command,frame)

    def _preflight(self,q):
        super()._preflight(q)
        safe=self.planned['Q_SAFE'];result={}
        old_route=self.route
        for route in self.outbound_plan['routes']:
            self.route=route;current=np.array(safe['path'][-1]);start=np.array(safe['target']);route_paths={}
            for name in self.unload_plan['motion_durations_s']:
                target=self._target(name,self.plan['target_body_id'][0])
                path=self._cartesian_path(start,target,current,self.plan['cartesian_path_points']);current=path[-1]
                route_paths[name]={'path':path.tolist(),'start':start.tolist(),'target':target.tolist()};start=target
            result[route]=route_paths
        self.route=old_route;self.write('robot_unload_preflight_paths.json',result)
