"""Isaac-side tending cell, native surface gripping and independent part oracle."""
import json
import gc
import copy
import numpy as np
from scipy.spatial.transform import Rotation
from pathlib import Path
from pxr import Gf, Usd, UsdGeom, UsdPhysics, PhysxSchema
from isaacsim.core.experimental.prims import RigidPrim, Articulation
from isaacsim.core.simulation_manager import SimulationManager
from isaacsim.robot.surface_gripper import GripperView
from isaacsim.ros2.control.urdf_synth import build_full_urdf
from usd.schema.isaac import robot_schema
from sim.robotcell.kinematics import URDFKinematics, transform


class TendingCell:
    PART = "/World/Workpiece"
    def __init__(self, stage, spec, output, fault="none", cell_config=None):
        self.stage, self.spec, self.output, self.fault = stage, spec, output, fault
        self.config=copy.deepcopy(cell_config) if cell_config is not None else json.loads((Path(__file__).resolve().parents[2]/"configs/robot/tending_cell.json").read_text())
        self.stations={k:np.array(v) for k,v in self.config["stations"].items()}
        self.history, self.events = [], []
        self.process_started = None
        self.process_complete = False
        self.clamped = self.door_closed = False
        self.maximum_lift = 0.0
        self.ever_held = False
        self.stable_output_since = None
        self.last_publish = -1.0
        self.arrived=False
        self.arrival_time=None
        for name, center in self.stations.items():
            if name!="input":self.box("/World/"+name+"_fixture", (center[0], center[1], self.config["fixture"]["surface_z_m"]/2), self.config["fixture"]["size_m"], (.2, .4, .5))
        belt=self.config["conveyor"]
        self.box("/World/Infeed",belt["center_m"],belt["size_m"],(.12,.14,.16))
        belt_prim=stage.GetPrimAtPath("/World/Infeed")
        UsdPhysics.RigidBodyAPI.Apply(belt_prim).CreateKinematicEnabledAttr(True)
        self.belt_velocity=PhysxSchema.PhysxSurfaceVelocityAPI.Apply(belt_prim).CreateSurfaceVelocityAttr(Gf.Vec3f(0,0,0))
        position = self.stations["input"].copy()
        position[0]=belt["spawn_x_m"]
        if fault == "pose_offset":
            position[1] += self.config["pose_offset_fault_m"]
        self.initial_part_position=position.copy()
        self.create_workpiece(position)
        self.gripper_path = spec["robot_prim"] + "/ee_link/SurfaceGripper"
        gripper_prim = stage.GetPrimAtPath(self.gripper_path)
        if not gripper_prim:
            raise ValueError("Native surface gripper missing from selected robot variant")
        attachments = gripper_prim.GetRelationship(robot_schema.Relations.ATTACHMENT_POINTS.name).GetTargets()
        if len(attachments) != 1:
            raise ValueError(f"Expected one physical attachment point, got {attachments}")
        joint = UsdPhysics.Joint(stage.GetPrimAtPath(attachments[0]))
        self.grasp_body_path = str(joint.GetBody0Rel().GetTargets()[0])
        local_pos, local_rot = joint.GetLocalPos0Attr().Get(), joint.GetLocalRot0Attr().Get()
        self.grasp_local = transform(list(local_pos), [local_rot.GetReal(), *local_rot.GetImaginary()])
        axis_attr=joint.GetPrim().GetAttribute("isaac:forwardAxis")
        self.forward_axis=str(axis_attr.Get() if axis_attr and axis_attr.Get() else "X").upper()
        xml = build_full_urdf(stage, spec["robot_prim"])
        (output/"robot.urdf").write_text(xml)
        self.kinematics = URDFKinematics(xml, spec["joints"], self.grasp_body_path.split("/")[-1])

    def create_workpiece(self, position):
        """Legacy single-job cell; continuous native cell overrides the birth boundary."""
        self.box(self.PART, position, self.config["part"]["size_m"], (.85, .3, .1), mass=self.config["part"]["mass_kg"])

    def initialize_robot(self):
        self.robot_view=Articulation(self.spec["robot_prim"])
        home=dict(zip(self.spec["joints"],[-1.5707963268]*4+[1.5707963268,0.0]))
        q=np.array([[home[name] for name in self.robot_view.dof_names]])
        self.robot_view.set_dof_positions(q)
        self.robot_view.set_dof_velocities(np.zeros_like(q))
        self.robot_view.set_dof_position_targets(q)
        self.events.append({"time_s":SimulationManager.get_simulation_time(),"event":"initial_robot_reset","joints":q.tolist()})

    def calibrate(self):
        # The asset's authored rest state is not q=0. Use a settled, measured
        # commissioning posture to align the URDF and USD link frames.
        position,orientation=self.tool.get_world_poses()
        actual=transform(position.numpy()[0],orientation.numpy()[0])
        q=dict(zip(self.robot_view.dof_names,self.robot_view.get_dof_positions().numpy()[0]))
        measured_joints=[float(q[n]) for n in self.spec["joints"]]
        # Calibration always starts from the bare URDF flange chain. A second
        # calibration must not include the previously installed tool offset.
        self.kinematics.tip=np.eye(4)
        self.urdf_to_body=np.linalg.inv(self.kinematics.forward(measured_joints))@actual
        self.kinematics.tip=self.urdf_to_body@self.grasp_local
        self.calibration_joints=list(measured_joints)
        self.calibration_history=getattr(self,'calibration_history',[])+[{
            'physics_time_s':SimulationManager.get_simulation_time(),'measured_joints':measured_joints,
            'urdf_to_body':self.urdf_to_body.tolist(),'tip_transform':self.kinematics.tip.tolist()}]
        (self.output/'calibration_history.json').write_text(json.dumps(self.calibration_history,indent=2))
        self.make_plan()

    def box(self, path, position, scale, color, mass=None):
        geom = UsdGeom.Cube.Define(self.stage, path)
        geom.CreateSizeAttr(1)
        geom.AddTranslateOp().Set(Gf.Vec3d(*[float(x) for x in position]))
        geom.AddScaleOp().Set(Gf.Vec3d(*scale))
        geom.CreateDisplayColorAttr([Gf.Vec3f(*color)])
        UsdPhysics.CollisionAPI.Apply(geom.GetPrim())
        if mass is not None:
            UsdPhysics.RigidBodyAPI.Apply(geom.GetPrim())
            UsdPhysics.MassAPI.Apply(geom.GetPrim()).CreateMassAttr(mass)

    def make_plan(self):
        q = np.array([-1.5707963268]*4 + [1.5707963268, 0.0])
        plan = {"home": {"positions": q.tolist(), "duration_s": 5.0}}
        # Respect the actual attachment's authored ray axis, not a guessed tool axis.
        axis=np.eye(3)[{"X":0,"Y":1,"Z":2}[self.forward_axis]]
        rotation,_=Rotation.align_vectors(np.array([[0.,0.,-1.]]),axis[None,:])
        xyzw=rotation.as_quat();orientation=(xyzw[3],*xyzw[:3])
        for name, center in self.stations.items():
            motion=self.config["motion"]
            for phase, height in (("hover", motion["hover_z_m"]), ("pick", center[2] + self.config["part"]["size_m"][2]/2 + motion["pick_above_part_top_m"]), ("place", center[2] + motion["place_above_part_center_m"])):
                target = transform([center[0], center[1], height], orientation)
                q, errors = self.kinematics.solve(target, q)
                plan[name+"_"+phase] = {"positions": q.tolist(), "duration_s": motion["minimum_duration_s"], "tcp_target": target[:3,3].tolist(), **errors}
        (self.output/"planned_goals.json").write_text(json.dumps(plan, indent=2))
        (self.output/"gripper_contract.json").write_text(json.dumps({"body":self.grasp_body_path,"local_transform":self.grasp_local.tolist(),"urdf_to_body":self.urdf_to_body.tolist(),"fk_tip_transform":self.kinematics.tip.tolist(),"forward_axis":self.forward_axis,"calibration_joints":self.calibration_joints,
            "attachment_points":[str(x) for x in self.stage.GetPrimAtPath(self.gripper_path).GetRelationship(robot_schema.Relations.ATTACHMENT_POINTS.name).GetTargets()],
            "max_acquisition_distance_m":self.config["gripper"]["ray_distance_m"],"attachment_target_above_part_m":self.config["motion"]["pick_above_part_top_m"],"coaxial_force_limit_n":self.config["gripper"]["coaxial_limit_n"],"shear_force_limit_n":self.config["gripper"]["shear_limit_n"],
            "model":"Native Isaac surface-adhesion constraint; not a suction-fluid or deformable seal model."},indent=2))

    def bind(self, node):
        from std_msgs.msg import String
        from std_srvs.srv import SetBool, Trigger
        self.part = RigidPrim(self.PART)
        self.tool = RigidPrim(self.grasp_body_path)
        self.gripper = GripperView(paths=self.gripper_path)
        grip=self.config["gripper"]
        self.gripper.set_surface_gripper_properties(max_grip_distance=[grip["ray_distance_m"]], coaxial_force_limit=[grip["coaxial_limit_n"]], shear_force_limit=[grip["shear_limit_n"]], retry_interval=[grip["retry_s"]])
        self.gripper.apply_gripper_action([-0.5])
        self.String = String
        self.publisher = node.create_publisher(String, "/cps_cell/cell_state", 10)
        def grip(req, response):
            close = req.data and self.fault != "no_grip"
            self.gripper.apply_gripper_action([0.5 if close else -0.5])
            response.success, response.message = True, "Command accepted; holding is reported separately"
            self.events.append({"time_s":SimulationManager.get_simulation_time(),"event":"grip_command","requested":req.data,"applied":close})
            return response
        def process(req, response):
            state = self.state()
            if not state["machine_present"] or state["holding"] or not state["robot_clear"] or self.process_started is not None:
                response.success, response.message = False, "Interlock: part seated, gripper released, robot clear and machine idle required"
            else:
                self.process_started = SimulationManager.get_simulation_time()
                self.clamped = self.door_closed = True
                response.success, response.message = True, "Processing started"
            self.events.append({"time_s":SimulationManager.get_simulation_time(),"event":"process_request","accepted":response.success})
            return response
        self.services = [node.create_service(SetBool, "/cps_cell/gripper/set", grip), node.create_service(Trigger, "/cps_cell/machine/start", process)]

    def poses(self):
        pos, quat = self.part.get_world_poses()
        part = pos.numpy()[0].astype(float)
        velocity = self.part.get_velocities()[0].numpy()[0]
        tpos, tquat = self.tool.get_world_poses()
        tcp = transform(tpos.numpy()[0], tquat.numpy()[0]) @ self.grasp_local
        return part, velocity, tcp

    def state(self):
        part, velocity, tcp = self.poses()
        held = self.gripper.get_gripped_objects()[0]
        return {"time_s":SimulationManager.get_simulation_time(),"holding":bool(held),
                "input_ready":self.arrived,
                "tcp_position":tcp[:3,3].tolist(),
                "machine_present":bool(np.linalg.norm(part-self.stations["machine"])<self.config["inspection"]["position_tolerance_m"] and np.linalg.norm(velocity)<self.config["inspection"]["speed_tolerance_m_s"]),
                "robot_clear":bool(np.linalg.norm(tcp[:3,3]-self.stations["machine"])>self.config["inspection"]["robot_clearance_m"]),
                "process_complete":self.process_complete,"clamped":self.clamped,"door_closed":self.door_closed}

    def step(self):
        if not hasattr(self,"publisher"):
            return
        now=SimulationManager.get_simulation_time()
        part, velocity, tcp=self.poses()
        direction=np.sign(self.config["conveyor"]["speed_m_s"])
        if not self.arrived and direction*(part[0]-self.stations["input"][0])>=-self.config["conveyor"]["stop_margin_m"]:
            self.arrived=True;self.arrival_time=now
            self.events.append({"time_s":now,"event":"infeed_arrived","position":part.tolist()})
        self.belt_velocity.Set(Gf.Vec3f(self.config["conveyor"]["speed_m_s"] if not self.arrived and self.fault!="infeed_stopped" else 0,0,0))
        held=self.gripper.get_gripped_objects()[0]
        self.ever_held |= self.PART in held
        self.maximum_lift=max(self.maximum_lift,float(part[2]-self.stations["input"][2]))
        state=self.state()
        if self.process_started is not None and not self.process_complete:
            if not state["robot_clear"] or not state["machine_present"]:
                self.events.append({"time_s":now,"event":"process_interlock_abort"})
                self.process_started=None
                self.clamped=self.door_closed=False
            elif now-self.process_started>=self.config["inspection"]["dwell_s"]:
                self.process_complete=True
                self.clamped=self.door_closed=False
                self.events.append({"time_s":now,"event":"process_complete"})
        output=bool(np.linalg.norm(part-self.stations["output"])<self.config["oracle"]["output_position_tolerance_m"] and np.linalg.norm(velocity)<self.config["oracle"]["output_speed_tolerance_m_s"] and not held)
        self.stable_output_since=(now if self.stable_output_since is None else self.stable_output_since) if output else None
        if now-self.last_publish>=.05:
            self.publisher.publish(self.String(data=json.dumps(self.state())))
            self.history.append({"time_s":now,"part_position":part.tolist(),"part_orientation_wxyz":self.part.get_world_poses()[1].numpy()[0].astype(float).tolist(),"part_velocity":velocity.tolist(),"tcp_position":tcp[:3,3].tolist(),"tcp_rotation":tcp[:3,:3].tolist(),"held_objects":list(held),"process_complete":self.process_complete,"input_ready":self.arrived})
            self.last_publish=now

    def save(self):
        part,velocity,tcp=self.poses()
        success=self.arrived and self.ever_held and self.maximum_lift>self.config["oracle"]["minimum_lift_m"] and self.process_complete and self.stable_output_since is not None and SimulationManager.get_simulation_time()-self.stable_output_since>=self.config["oracle"]["stable_output_s"]
        summary={"task_success":bool(success),"ever_physically_held":bool(self.ever_held),"maximum_lift_m":self.maximum_lift,
                 "process_complete":self.process_complete,"infeed_arrived":self.arrived,"arrival_time_s":self.arrival_time,"initial_part_position":self.initial_part_position.tolist(),"final_part_position":part.tolist(),"final_speed_m_s":float(np.linalg.norm(velocity)),"fault":self.fault,
                 "model_limit":"Native surface adhesion; machine clamp/door are logical interlocks and dwell, not a cutting or clamp-force model."}
        (self.output/"task_oracle.json").write_text(json.dumps(summary,indent=2))
        attachments=self.stage.GetPrimAtPath(self.gripper_path).GetRelationship(robot_schema.Relations.ATTACHMENT_POINTS.name).GetTargets()
        (self.output/"attachment_details.json").write_text(json.dumps({str(path):{a.GetName():str(a.Get()) for a in self.stage.GetPrimAtPath(path).GetAttributes()} for path in attachments},indent=2))
        for name,rows in (("part_trace",self.history),("cell_events",self.events)):
            with (self.output/(name+".jsonl")).open("w") as stream:
                for row in rows:stream.write(json.dumps(row)+"\n")

    def close(self, node):
        for service in getattr(self,"services",[]):node.destroy_service(service)
        if hasattr(self,"publisher"):node.destroy_publisher(self.publisher)
        self.part = self.tool = self.gripper = self.robot_view = None
        gc.collect()
