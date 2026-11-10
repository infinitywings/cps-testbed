"""Prepared actual-motor unload paths; no payload position/velocity authority.

Import after SimulationApp. Qualification still requires the complete new scene
and actual original-body pickup, rotation, supported placement and receipt.
"""
import numpy as np
from scipy.spatial.transform import Rotation
from .native_q502 import InspectRobot
from .unloading import target_pose
from .path_planning import cartesian_joint_path


class CycleRobot(InspectRobot):
    def __init__(self,stage,app,root,plan,package,body_paths,output,*,unload_plan,outbound_plan):
        self.unload_plan=unload_plan;self.outbound_plan=outbound_plan;self.route='GOOD'
        if any(plan['motion_durations_s'].get(k)!=v for k,v in unload_plan['motion_durations_s'].items()):
            raise ValueError('Freeze all unloaded/loaded motion durations in the initial transfer manifest')
        super().__init__(stage,app,root,plan,package,body_paths,output)

    def _target(self,name,lane):
        if name not in self.unload_plan['motion_durations_s']:return super()._target(name,lane)
        pose=target_pose(name,self.plan,self.package,self.outbound_plan,self.route);T=np.eye(4)
        T[:3,3]=pose['position_m'];T[:3,:3]=Rotation.from_euler('z',pose['yaw_rad']).as_matrix()
        return T

    def _cartesian_path(self,start_T,target,q,points):
        return cartesian_joint_path(self.fk,self.world_root,start_T,target,q,points)

    def apply(self,command,frame):
        if self.job_bridge:
            # R3: motions come from the robot job server; only the gripper I/O follows the PLC here.
            if not command['fault']:self.mode=command['grip_mode']
            return None
        if command.get('route') in self.outbound_plan['routes']:self.route=command['route']
        if command['fault'] and self.freeze_target is None:
            # Hold the measured joint pose via motor targets. An unreachable
            # former target must not keep pushing a fixture after a fault.
            self.freeze_target=self.robot.get_dof_positions().numpy()[0,self.idx].astype(float)
        previous=len(self.events);result=super().apply(command,frame)
        if len(self.events)>previous:self.events[-1].update(route=self.route,lane=command['lane'])
        return result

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
