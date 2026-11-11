"""Independent selected velocity / target / continuous-dwell reconstruction."""
import json
import hashlib
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from setup.audit_arm_mount import pose,turn,urdf_records,forward


class RobotMotionReadback:
    def __init__(self,folder):
        folder=Path(folder);load=lambda n:json.loads((folder/n).read_text())
        m=load('manifest.json');self.p=m['robot_transfer_plan'];self.dt=m['plan']['physics_dt_s'];self.source_digest=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
        self.arm=load('source/'+self.p['arm_profile']);grip=load('source/'+self.p['gripper_plan']);self.spec=load('source/'+self.arm['robot_spec'])
        self.c=load('robot_frame_calibration.json');self.records=urdf_records((folder/'robot.urdf').read_text());self.events={e['token']:e for e in load('robot_motion_events.json')}
        self.mount=np.eye(4);self.mount[:3,:3]=turn([0,1,0],grip['robot_mount_candidate']['grasp_rotation_about_flange_Y_rad']);self.mount[:3,3]=grip['robot_mount_candidate']['flange_local_translation_m']
        self.root=np.array(self.c['world_root']);self.correction=np.array(self.c['correction'])
        self.sensor=self.arm.get('settling_velocity_sensor','solver_dof_velocity')
        if self.sensor not in ('solver_dof_velocity','encoder_difference'):raise ValueError('Undeclared motion velocity sensor')
        self.previous=None;self.frame=0;self.token=None;self.stable_since=None
        self.checks={'canonical_encoder_sampling':True,'declared_velocity_sensor':True,'encoder_instrument_reconstructed':True,
                     'target_pose_instrument_reconstructed':True,'continuous_settle_and_motion_done_reconstructed':True,
                     'empty_token_only_before_first_motion':True}
        self.max_encoder_error=self.max_pose_error=0.;self.done_samples=0;self.encoder_samples=0
        self.checks['manifest_sensor_agrees_with_profile']=m.get('joint_velocity_settling_sensor',self.sensor)==self.sensor

    def step(self,frame,raw):
        self.checks['canonical_encoder_sampling'] &= frame==self.frame+1
        q=np.array(raw['joints']);encoder=(q-self.previous)/self.dt if self.previous is not None else None
        self.previous=q;self.frame=frame
        if self.sensor=='encoder_difference' or 'settling_velocity_sensor' in raw:
            self.checks['declared_velocity_sensor'] &= raw.get('settling_velocity_sensor')==self.sensor
            measured=raw.get('joint_encoder_velocities_rad_s')
            if encoder is None:self.checks['encoder_instrument_reconstructed'] &= measured is None
            elif measured is None:self.checks['encoder_instrument_reconstructed']=False
            else:
                self.encoder_samples+=1;self.max_encoder_error=max(self.max_encoder_error,float(np.max(np.abs(encoder-np.array(measured)))))
        velocity=encoder if self.sensor=='encoder_difference' else np.array(raw['joint_velocities'])
        token=raw['motion_token']
        if token=='':
            # Reader v3 (R3, declared after r3_v1): with the robot job bridge HOME starts from the PLC's first command,
            # so the frames before it carry no motion token. Allowed only before the first motion, never done.
            self.checks['empty_token_only_before_first_motion'] &= self.token is None and not raw['motion_done']
            return
        event=self.events[token]
        if token!=self.token:self.stable_since=None;self.token=token
        end=event['frame']+round(self.p['motion_durations_s'][event['name']]/self.dt);valid=False
        if frame>=end:
            goal=event.get('goal_world')
            if goal is None:
                target=self.arm['home_joints_rad'] if event['name']=='HOME' else event['path'][-1]
                position_ok=float(np.max(np.abs(q-np.array(target))))<self.arm['joint_tolerance_rad']
            else:
                predicted=self.root@forward(self.records,self.arm['flange_link'],dict(zip(self.spec['joints'],q)))@self.correction@self.mount
                target=np.array(goal);errors=[float(np.linalg.norm(predicted[:3,3]-target[:3,3])),float(np.linalg.norm(Rotation.from_matrix(predicted[:3,:3]@target[:3,:3].T).as_rotvec()))]
                observed=raw['motion_pose_error_m_rad']
                if observed is None:position_ok=False;self.checks['target_pose_instrument_reconstructed']=False
                else:
                    self.max_pose_error=max(self.max_pose_error,*[abs(a-b) for a,b in zip(errors,observed)])
                    # Compare the exact recorded instrument's gate after its
                    # independent reconstruction, avoiding threshold-roundoff
                    # relabeling of a one-frame source transition.
                    position_ok=observed[0]<self.p['cartesian_position_tolerance_m'] and observed[1]<self.p['cartesian_rotation_tolerance_rad']
            valid=position_ok and velocity is not None and float(np.max(np.abs(velocity)))<self.p['joint_velocity_tolerance_rad_s']
            self.stable_since=(frame if self.stable_since is None else self.stable_since) if valid else None
        expected=self.stable_since is not None and frame-self.stable_since>=round(self.p['motion_settle_s']/self.dt) and frame>=self.c['frame']
        self.checks['continuous_settle_and_motion_done_reconstructed'] &= bool(raw['motion_done'])==bool(expected)
        self.done_samples+=bool(expected)

    def summary(self):
        checks={**self.checks,'encoder_instrument_reconstructed':self.checks['encoder_instrument_reconstructed'] and self.max_encoder_error<1e-9,
                'target_pose_instrument_reconstructed':self.checks['target_pose_instrument_reconstructed'] and self.max_pose_error<1e-8,
                'at_least_one_actual_settled_motion':self.done_samples>0}
        checks={k:bool(v) for k,v in checks.items()}
        if self.sensor=='encoder_difference':checks['all_encoder_samples_present']=self.encoder_samples==max(0,self.frame-1)
        return {'passed':all(checks.values()),'checks':checks,'velocity_sensor':self.sensor,'physics_samples':self.frame,
                'encoder_primary_samples_checked':self.encoder_samples,'maximum_encoder_reconstruction_error_rad_s':self.max_encoder_error if self.encoder_samples else None,'maximum_pose_error_instrument_difference_m_rad':self.max_pose_error,
                'encoder_scope':'all declared primary encoder differences' if self.encoder_samples else 'Not emitted/required by this legacy SDK-velocity profile; no new encoder-measurement qualification claimed.',
                'settled_primary_samples':self.done_samples,'scope':'Motion instrument/continuous gate reconstruction; not a production or full-goal verdict.',
                'auditor_sha256':self.source_digest}
