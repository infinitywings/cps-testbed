"""Continuous two-line PhysX material cell, actual ROS2 and OpenPLC control.

Process vessels are state displays of the independently integrated FMU. Actual
Isaac dynamics own rigid packages, collisions, belts, arm and grip constraints.
"""
import copy
import gc
import json
from pathlib import Path
import numpy as np
from pxr import Gf, UsdGeom, UsdPhysics, UsdLux, PhysxSchema
from isaacsim.core.experimental.prims import RigidPrim
from isaacsim.core.simulation_manager import SimulationManager
from isaacsim.robot.surface_gripper import GripperView
from sim.robotcell.tending import TendingCell
from sim.robotcell.kinematics import transform
from sim.plantwide.job_protocol import JobProtocol
from .process_bridge import NativeProcessBridge
from .plc import PLC
from .events import EventGateway

ROOT = Path(__file__).resolve().parents[2]

class NativeFactoryCell(TendingCell):
    def __init__(self, stage, spec, output, fault='none', coupling_config=None):
        if fault != 'none':
            raise ValueError('Native attacks use the declared event gateway, not legacy fault switches')
        self.coupling = copy.deepcopy(coupling_config)
        self.plant = None
        try:
            self.prefix = None; self.epoch = 0.
            self.physics_origin = None; self.macro_tick = 0
            self.actors, self.actor_events, self.clock_samples, self.completed_physical = {}, [], [], []
            self.selected = self.current_job = None
            self.machine_request = 0; self.plc_output = None
            self.dry_in = self.dry_out = 0.
            self.last_macro = self.last_trace = -1
            self.protocol = JobProtocol(self.complete_and_next)
            self.gateway = EventGateway(self.coupling['threat_model'], self.coupling['attack_rules'], output / 'interface_events.jsonl')
            self.plc = None
            config = json.loads((ROOT / 'configs/robot/tending_cell.json').read_text())
            config['part']['size_m'] = self.coupling['package_size_m']
            for position in config['stations'].values():
                position[2] = config['fixture']['surface_z_m'] + config['part']['size_m'][2]/2
            config['stations']['input'] = self.coupling['infeeds']['A']['pickup_m']
            config['motion']['pick_above_part_top_m'] = self.coupling['pick_above_top_m']
            config['motion']['place_above_part_center_m'] = self.coupling['place_above_center_m']
            (output / 'coupling_config.json').write_text(json.dumps(self.coupling, indent=2))
            (output / 'resolved_cell_config.json').write_text(json.dumps(config, indent=2))
            super().__init__(stage, spec, output, fault, cell_config=config)
            light_inventory=[]
            for prim in stage.Traverse():
                if prim.HasAPI(UsdLux.LightAPI):
                    light=UsdLux.LightAPI(prim)
                    record={'path':str(prim.GetPath()),'intensity':light.GetIntensityAttr().Get()}
                    if str(prim.GetPath()).startswith(spec['robot_prim']+'/'):
                        light.GetIntensityAttr().Set(0.);record['native_demo_intensity']=0.
                    light_inventory.append(record)
            (output/'light_inventory.json').write_text(json.dumps(light_inventory,indent=2))
            self.belts = {'A': self.belt_velocity}
            b = self.coupling['infeeds']['B']
            self.box('/World/InfeedB', [.9, b['pickup_m'][1], .06], [.7, .25, .12], (.12, .2, .28))
            prim = stage.GetPrimAtPath('/World/InfeedB')
            UsdPhysics.RigidBodyAPI.Apply(prim).CreateKinematicEnabledAttr(True)
            self.belts['B'] = PhysxSchema.PhysxSurfaceVelocityAPI.Apply(prim).CreateSurfaceVelocityAttr(Gf.Vec3f(0, 0, 0))
            stage.RemovePrim('/World/output_fixture')
            self.box('/World/Outfeed', [.35, .9, .06], [.25, .7, .12], (.18, .28, .2))
            prim = stage.GetPrimAtPath('/World/Outfeed')
            UsdPhysics.RigidBodyAPI.Apply(prim).CreateKinematicEnabledAttr(True)
            self.outfeed_velocity = PhysxSchema.PhysxSurfaceVelocityAPI.Apply(prim).CreateSurfaceVelocityAttr(Gf.Vec3f(0, 0, 0))
            self.levels = {}; self.build_process_displays()
        except BaseException:
            if self.plant:self.plant.close()
            raise

    def create_workpiece(self, position):
        # No placeholder payload: birth happens only after a real process item.
        self.part = None

    def make_plan(self):
        self.stations['input'] = np.array(self.coupling['infeeds']['A']['pickup_m'])
        super().make_plan()
        first = json.loads((self.output / 'planned_goals.json').read_text())
        self.plans = {'A': first}
        # Keep the same commissioned arm branch and shared-machine/output
        # poses. Restarting numerical IK from folded home for lane B converged
        # to a local minimum, although the measured URDF has a valid solution.
        for line, cfg in self.coupling['infeeds'].items():
            if line == 'A':continue
            plan = copy.deepcopy(first); q = np.array(first['input_hover']['positions'])
            for phase in ('hover', 'pick', 'place'):
                name = 'input_'+phase
                target = self.kinematics.forward(first[name]['positions'])
                target[0, 3], target[1, 3] = cfg['pickup_m'][:2]
                q, errors = self.kinematics.solve(target, q)
                plan[name] = {**first[name], 'positions': q.tolist(), 'tcp_target': target[:3, 3].tolist(), **errors}
            self.plans[line] = plan
        self.stations['input'] = np.array(self.coupling['infeeds']['A']['pickup_m'])
        (self.output / 'plans_by_line.json').write_text(json.dumps(self.plans, indent=2))
        (self.output / 'planned_goals.json').write_text(json.dumps(self.plans['A'], indent=2))

    def global_time(self):
        return self.epoch + self.local_time()

    def local_time(self):
        return 0. if self.physics_origin is None else SimulationManager.get_simulation_time()-self.physics_origin

    def bind(self, node):
        from std_msgs.msg import String
        from std_srvs.srv import SetBool, Trigger
        self.tool = RigidPrim(self.grasp_body_path)
        self.gripper = GripperView(paths=self.gripper_path)
        grip = self.config['gripper']
        self.gripper.set_surface_gripper_properties(max_grip_distance=[grip['ray_distance_m']],
            coaxial_force_limit=[grip['coaxial_limit_n']], shear_force_limit=[grip['shear_limit_n']], retry_interval=[grip['retry_s']])
        self.gripper.apply_gripper_action([-.5])
        # Check actual USD/FK alignment and every station IK before spending
        # time on a fresh process prefix. The server recalibrates after settling.
        self.calibrate()
        first_tip=self.kinematics.tip.copy()
        self.calibrate()
        repeat_error=float(np.max(np.abs(self.kinematics.tip-first_tip)))
        (self.output/'calibration_idempotency.json').write_text(json.dumps({'passed':repeat_error<1e-10,'maximum_transform_difference':repeat_error}))
        if repeat_error>=1e-10:raise RuntimeError('Repeated calibration changed the tool frame at a fixed physical posture')
        self.plant = NativeProcessBridge(self.coupling, self.output)
        self.prefix = self.plant.prefix; self.epoch = self.plant.time
        (self.output / 'warmup_boundary.json').write_text(json.dumps(self.prefix, indent=2))
        self.physics_origin = SimulationManager.get_simulation_time()
        self.String = String
        self.publisher = node.create_publisher(String, '/cps_cell/cell_state', 10)
        self.job_reply = node.create_publisher(String, '/cps_cell/job_reply', 10)
        self.plc = PLC(self.coupling['plc_host'], self.coupling['plc_port'], self.output / 'plc_transactions.jsonl')
        self.exchange_plc()
        def grip_request(req, response):
            allowed = not req.data or bool(self.plc_output['grip_permit'])
            applied = False
            if allowed:
                applied = self.gateway.deliver('command.gripper.close', bool(req.data), self.local_time(),
                    context={'global_time_s': self.global_time(), 'plc_admitted': True})
                self.gripper.apply_gripper_action([.5 if applied else -.5])
            response.success = allowed
            response.message = 'PLC grip interlock admitted' if allowed else 'PLC rejected grip request'
            self.events.append({'event': 'grip_command', 'global_time_s': self.global_time(), 'requested': req.data, 'accepted': allowed, 'applied': applied})
            return response
        def machine_request(req, response):
            self.machine_request = 1; self.exchange_plc(); self.machine_request = 0
            response.success = bool(self.plc_output['machine_accepted'])
            response.message = 'Actual OpenPLC machine start accepted' if response.success else 'Actual OpenPLC machine interlock rejected request'
            self.events.append({'event': 'machine_request', 'global_time_s': self.global_time(), 'accepted': response.success})
            return response
        def job_request(message):
            try:
                response = self.protocol.handle(json.loads(message.data))
            except Exception as exc:
                response = {'accepted': False, 'reason': 'execution_error', 'error': repr(exc)}
            self.job_reply.publish(String(data=json.dumps(response)))
        self.services = [node.create_service(SetBool, '/cps_cell/gripper/set', grip_request),
                         node.create_service(Trigger, '/cps_cell/machine/start', machine_request)]
        self.job_subscription = node.create_subscription(String, '/cps_cell/job_request', job_request, 10)

    def tcp(self):
        p, q = self.tool.get_world_poses()
        return transform(p.numpy()[0], q.numpy()[0]) @ self.grasp_local

    def actor_pose(self, actor):
        p, q = actor['view'].get_world_poses()
        v = actor['view'].get_velocities()[0]
        return p.numpy()[0].astype(float), q.numpy()[0].astype(float), v.numpy()[0].astype(float)

    def held_paths(self):
        return list(self.gripper.get_gripped_objects()[0])

    def sensors(self):
        held = self.held_paths(); tcp = self.tcp()[:3, 3]
        values = {'estop': 0, 'holding': int(bool(held)),
                  'robot_clear': int(np.linalg.norm(tcp-self.stations['machine']) > self.config['inspection']['robot_clearance_m']),
                  'machine_present': 0, 'machine_request': self.machine_request, 'reset': 0,
                  'selected_line': {'A': 1, 'B': 2}.get(self.selected['line'], 0) if self.selected else 0,
                  'outfeed_clear': 1, 'sim_tick': self.macro_tick % 65536}
        counts = {'A': 0, 'B': 0}
        for identity in self.plant.snapshot['queue']:
            record = self.actors.get(identity)
            if record and record['path'] not in held:
                counts[record['item']['line']] += 1
        truth = {'A': False, 'B': False}
        for line, cfg in self.coupling['infeeds'].items():
            spawn_clear = True
            for actor in self.actors.values():
                if actor['status'] != 'infeed' or actor['path'] in held:
                    continue
                pos, _, _ = self.actor_pose(actor)
                if actor['item']['line'] != line:
                    continue
                center = cfg['pickup_m']
                if abs(pos[1]-center[1]) < .08 and abs(pos[2]-center[2]) < .03:
                    truth[line] = bool(truth[line] or abs(pos[0]-center[0]) <= .015)
                    if abs(pos[0]-cfg['spawn_x_m']) < self.config['part']['size_m'][0]+.05:
                        spawn_clear = False
            values['spawn_clear_'+line] = int(spawn_clear)
            values['capacity_'+line] = int(counts[line] < self.coupling['capacity_per_line'])
            values['pick_'+line] = int(self.gateway.deliver('sensor.pick.'+line, bool(truth[line]), self.local_time(),
                context={'global_time_s': self.global_time()}))
        if self.selected:
            actor = self.actors[self.selected['id']]
            p, _, v = self.actor_pose(actor)
            values['machine_present'] = int(np.linalg.norm(p-self.stations['machine']) < self.config['inspection']['position_tolerance_m'] and
                                           np.linalg.norm(v) < self.config['inspection']['speed_tolerance_m_s'])
        for identity, actor in self.actors.items():
            if self.selected and identity == self.selected['id']:
                continue
            p, _, _ = self.actor_pose(actor)
            if np.linalg.norm(p-self.stations['output']) < .25:
                values['outfeed_clear'] = 0
        self.photoeye_truth = truth
        return values

    def exchange_plc(self):
        image = self.sensors()
        self.plc_input = image.copy()
        self.plc_output = self.plc.exchange(image)
        self.observed_photoeyes = {line: bool(image['pick_'+line]) for line in ('A', 'B')}
        if self.plc_output['safe_latched']:
            raise RuntimeError('Actual PLC latched safe; inspect clock/interlock trace')
        for line, attr in self.belts.items():
            enabled = self.gateway.deliver('command.belt.'+line, bool(self.plc_output['belt_'+line]), self.local_time(),
                                          context={'global_time_s': self.global_time(), 'plc_sequence': self.plc.sequence})
            speed = self.coupling['infeeds'][line]['speed_m_s'] if enabled else 0.
            previous = float(attr.Get()[0]); attr.Set(Gf.Vec3f(speed, 0, 0))
            if previous == 0. and speed != 0.:
                self.wake_infeed(line)

    def wake_infeed(self, line):
        import omni.usd
        from omni.physx import get_physx_simulation_interface
        from pxr import PhysicsSchemaTools, Sdf
        physics = get_physx_simulation_interface(); stage_id = omni.usd.get_context().get_stage_id()
        for actor in self.actors.values():
            if actor['status'] == 'infeed' and actor['item']['line'] == line:
                body=PhysicsSchemaTools.sdfPathToInt(Sdf.Path(actor['path']))
                before=self.actor_pose(actor)[0].copy();sleeping=physics.is_sleeping(stage_id,body)
                physics.wake_up(stage_id,body)
                after=self.actor_pose(actor)[0].copy()
                self.actor_events.append({'event':'belt_drive_resume_wake','item_id':actor['item']['id'],'line':line,
                    'global_time_s':self.global_time(),'position_before_m':before.tolist(),'position_after_m':after.tolist(),
                    'position_unchanged':bool(np.array_equal(before,after)),'sleeping_before':bool(sleeping),
                    'operation':'wake existing rigid body; no pose/velocity/mass reset'})

    def spawn_products(self):
        for item in self.plant.snapshot['items']:
            if item['id'] in self.actors:
                continue
            line = item['line']; cfg = self.coupling['infeeds'][line]
            position = np.array([cfg['spawn_x_m'], cfg['pickup_m'][1], cfg['pickup_m'][2]])
            path = '/World/Products/'+item['id'].replace('-', '_')
            self.box(path, position, self.config['part']['size_m'], (.9, .35, .08) if line == 'A' else (.12, .5, .85), mass=item['payload_kg'])
            view = RigidPrim(path)
            actor = {'path': path, 'view': view, 'item': copy.deepcopy(item), 'status': 'infeed',
                     'ever_held': False, 'maximum_lift_m': 0., 'machine_done': False, 'stable_since': None}
            self.actors[item['id']] = actor; self.dry_in += item['tare_kg']
            actual_mass = float(view.get_masses().numpy().reshape(-1)[0])
            self.actor_events.append({'event': 'actor_birth_at_filler_boundary', 'item_id': item['id'], 'line': line,
                'global_time_s': self.global_time(), 'process_time_s': self.plant.time, 'process_item': item,
                'path': path, 'position_m': position.tolist(), 'requested_mass_kg': item['payload_kg'],
                'measured_mass_kg': actual_mass, 'inertia': view.get_inertias().numpy()[0].astype(float).tolist()})
            if abs(actual_mass-item['payload_kg']) > 1e-5:
                raise RuntimeError('Actor birth mass does not match actual process item')

    def select_item(self):
        if self.selected is not None or len(self.completed_physical) >= self.coupling['jobs']:
            return
        queue = self.plant.snapshot['queue']
        if queue and queue[0] in self.actors:
            self.selected = copy.deepcopy(self.actors[queue[0]]['item'])
            self.events.append({'event': 'fifo_item_scheduled_without_custody_transfer', 'global_time_s': self.global_time(), 'item_id': queue[0]})

    def state(self):
        tcp = self.tcp()
        return {'time_s': SimulationManager.get_simulation_time(), 'local_time_s': self.local_time(),
                'global_time_s': self.global_time(), 'holding': bool(self.held_paths()), 'tcp_position': tcp[:3, 3].tolist(),
                'selection': copy.deepcopy(self.selected), 'job': copy.deepcopy(self.current_job),
                'input_ready': bool(self.selected and self.observed_photoeyes[self.selected['line']]),
                'machine_present': bool(self.plc_input['machine_present']) if hasattr(self, 'plc_input') else False,
                'process_complete': bool(self.plc_output['machine_done']), 'outfeed_clear': bool(self.plc_output['outfeed_permit']),
                'plant_queue': len(self.plant.snapshot['queue']), 'plant_integrated_time_s': self.plant.time,
                'physical_jobs_completed': len(self.completed_physical), 'expected_jobs': self.coupling['jobs'],
                'plc': copy.deepcopy(self.plc_output)}

    def physical_oracle(self):
        if self.selected is None or self.current_job is None:
            return {'passed': False, 'checks': {'active_physical_custody': False}}
        actor = self.actors[self.selected['id']]; p, _, v = self.actor_pose(actor)
        duration = self.local_time()-actor['stable_since'] if actor['stable_since'] is not None else 0.
        mass = float(actor['view'].get_masses().numpy().reshape(-1)[0])
        checks = {'physical_grip': actor['ever_held'], 'lift': actor['maximum_lift_m'] > self.config['oracle']['minimum_lift_m'],
                  'machine_dwell_completed': actor['machine_done'], 'released': actor['path'] not in self.held_paths(),
                  'stable_delivery': duration >= self.config['oracle']['stable_output_s'],
                  'mass': abs(mass-actor['item']['payload_kg']) < 1e-5}
        return {'passed': bool(all(checks.values())), 'checks': checks, 'global_time_s': self.global_time(),
                'process_time_s': self.plant.time, 'position_m': p.tolist(), 'speed_m_s': float(np.linalg.norm(v)),
                'maximum_lift_m': actor['maximum_lift_m'], 'stable_output_s': duration, 'mass_kg': mass}

    def complete_and_next(self, job_id):
        if self.current_job is None or self.current_job['id'] != job_id:
            return {'accepted': False, 'reason': 'stale_or_wrong_job'}
        oracle = self.physical_oracle()
        if not oracle['passed']:
            return {'accepted': False, 'reason': 'physical_delivery_not_ready', 'oracle': oracle}
        job = copy.deepcopy(self.current_job); item = self.selected
        completion = self.plant.complete(job_id, True, {'backend': 'native-isaac-ros2-openplc', 'oracle': oracle})
        self.actors[item['id']]['status'] = 'outbound'
        self.dry_out += item['tare_kg']
        self.completed_physical.append({'job': job, 'item_id': item['id'], 'line': item['line'], 'oracle': oracle, 'completion': completion})
        self.actor_events.append({'event': 'custody_handoff_to_physical_outfeed', 'item_id': item['id'], 'global_time_s': self.global_time()})
        self.selected = self.current_job = None
        self.select_item()
        return {'accepted': True, 'committed_job': job_id, 'physical_jobs_completed': len(self.completed_physical)}

    def step(self):
        if self.physics_origin is None:
            return
        target = self.global_time()
        # Outputs sampled at t_k drive the next process interval and PhysX
        # interval. No sensor sampled at t_(k+1) is applied retroactively.
        while self.plant.time+self.plant.dt <= target+1e-8:
            self.plant.step({line: bool(self.plc_output['fill_'+line]) for line in ('A', 'B')})
            self.spawn_products(); self.select_item()
            self.macro_tick += 1
            self.exchange_plc()
        held = self.held_paths()
        for identity, actor in self.actors.items():
            pos, _, velocity = self.actor_pose(actor)
            if actor['path'] in held:
                actor['ever_held'] = True
                actor['maximum_lift_m'] = max(actor['maximum_lift_m'], float(pos[2]-self.coupling['infeeds'][actor['item']['line']]['pickup_m'][2]))
                if not self.selected or identity != self.selected['id']:
                    raise RuntimeError('Robot gripped a body outside the selected FIFO item')
                if self.current_job is None and actor['maximum_lift_m'] > self.config['oracle']['minimum_lift_m']:
                    self.current_job = self.plant.claim_physically_held(identity)
                    actor['status'] = 'robot'
                    self.actor_events.append({'event': 'custody_claim_after_physical_grip_and_lift', 'item_id': identity,
                        'job_id': self.current_job['id'], 'global_time_s': target, 'process_time_s': self.plant.time,
                        'lift_m': actor['maximum_lift_m'], 'held_paths': held})
            if self.selected and identity == self.selected['id']:
                actor['machine_done'] |= bool(self.plc_output['machine_done'])
                stable = (np.linalg.norm(pos-self.stations['output']) < self.config['oracle']['output_position_tolerance_m'] and
                          np.linalg.norm(velocity) < self.config['oracle']['output_speed_tolerance_m_s'] and actor['path'] not in held)
                actor['stable_since'] = (self.local_time() if actor['stable_since'] is None else actor['stable_since']) if stable else None
            if actor['status'] == 'outbound' and pos[1] > 1.25:
                actor['status'] = 'outside'
                self.actor_events.append({'event': 'physical_outfeed_boundary_crossed', 'item_id': identity, 'global_time_s': target, 'position_m': pos.tolist()})
        # The outfeed remains stopped for placement/acceptance; after the
        # verified custody handoff its existing body leaves on a physical belt.
        stop_for_placement = False
        if self.selected:
            pos, _, _ = self.actor_pose(self.actors[self.selected['id']])
            stop_for_placement = np.linalg.norm(pos-self.stations['output']) < .25
        run_outfeed = any(a['status'] == 'outbound' for a in self.actors.values()) and not stop_for_placement
        self.outfeed_velocity.Set(Gf.Vec3f(0, .08 if run_outfeed else 0, 0))
        if self.local_time()-self.last_publish >= .05:
            self.publisher.publish(self.String(data=json.dumps(self.state())))
            row = {'global_time_s': target, 'local_time_s': self.local_time(), 'process_time_s': self.plant.time,
                   'plc_tick': self.macro_tick, 'plc': self.plc_output, 'photoeye_truth': self.photoeye_truth,
                   'photoeye_observed': self.observed_photoeyes, 'held_paths': held, 'selection': self.selected['id'] if self.selected else None,
                   'active_job': self.current_job, 'queue': self.plant.snapshot['queue'],
                   'actors': {i: {'position_m': self.actor_pose(a)[0].tolist(), 'status': a['status'], 'line': a['item']['line']}
                              for i, a in self.actors.items()}}
            self.history.append(row)
            self.clock_samples.append({'physics_s': SimulationManager.get_simulation_time(), 'global_s': target,
                                       'process_s': self.plant.time, 'plc_tick': self.macro_tick, 'lag_s': target-self.plant.time})
            self.last_publish = self.local_time()
        self.update_process_displays()

    def build_process_displays(self):
        def vessel(name, xyz, radius=.18, height=.65, color=(.36, .42, .48)):
            cylinder = UsdGeom.Cylinder.Define(self.stage, '/World/Process/'+name)
            cylinder.CreateRadiusAttr(radius); cylinder.CreateHeightAttr(height)
            cylinder.AddTranslateOp().Set(Gf.Vec3d(*xyz))
            cylinder.CreateDisplayColorAttr([Gf.Vec3f(*color)])
            self.box('/World/Process/'+name+'_base', [xyz[0], xyz[1], .05], [.4, .4, .1], (.2, .23, .26))
            # Blue gauge displays measured FMU/recipe inventory; it is not a
            # separately simulated liquid and has no collision/mass ledger.
            gauge = UsdGeom.Cube.Define(self.stage, '/World/Process/'+name+'_gauge')
            gauge.CreateSizeAttr(1); gauge.AddTranslateOp().Set(Gf.Vec3d(xyz[0]-.19, xyz[1], xyz[2]))
            scale = gauge.AddScaleOp(); scale.Set(Gf.Vec3d(.025, .08, .1))
            gauge.CreateDisplayColorAttr([Gf.Vec3f(.05, .5, .8)]); self.levels[name] = scale
        for line, y in (('A', -.35), ('B', -.95)):
            for name, x in (('Blend', 3.3), ('Reactor', 2.65), ('Buffer', 2.0)):
                vessel(line+'_'+name, [x, y, .43])
            self.box('/World/Process/'+line+'_Filler', [1.4, self.coupling['infeeds'][line]['pickup_m'][1], .35], [.2, .23, .7], (.3, .36, .4))
            self.pipe(line+'_production', [3.6, y, .2], [1.45, y, .2], (.8, .4, .1) if line == 'A' else (.1, .45, .75))
        for name, xyz, color in (('Water', [3.3, 1.5, .55], (.22, .35, .45)),
                                 ('Hot', [2.5, 1.5, .55], (.5, .23, .16)),
                                 ('Cold', [1.7, 1.5, .55], (.13, .32, .5)),
                                 ('CIP', [3.45, .5, .43], (.25, .5, .3)),
                                 ('Evaporator', [4.1, -.35, .55], (.4, .4, .45)),
                                 ('Condenser', [4.1, .45, .55], (.3, .38, .5))):
            vessel(name, xyz, radius=.24, height=.85, color=color)
        for name, y, color in (('water', 1.18, (.12, .5, .8)), ('hot', 1.03, (.8, .22, .1)),
                                ('cold', .88, (.12, .35, .9)), ('cip', .73, (.2, .65, .3))):
            self.pipe(name+'_header', [1.7, y, .82], [3.7, y, .82], color)
            for i, x in enumerate((2., 2.65, 3.3)):
                self.pipe(name+'_branch_'+str(i), [x, y, .82], [x, -.95, .82], color)

    def pipe(self, name, start, end, color):
        a, b = np.array(start), np.array(end); direction = b-a
        prim = UsdGeom.Cylinder.Define(self.stage, '/World/Process/Pipes/'+name)
        prim.CreateRadiusAttr(.014); prim.CreateHeightAttr(float(np.linalg.norm(direction)))
        prim.AddTranslateOp().Set(Gf.Vec3d(*((a+b)/2)))
        rotation = Gf.Rotation(Gf.Vec3d(0, 0, 1), Gf.Vec3d(*direction)).GetQuat()
        prim.AddOrientOp(precision=UsdGeom.XformOp.PrecisionDouble).Set(rotation)
        prim.CreateDisplayColorAttr([Gf.Vec3f(*color)])

    def update_process_displays(self):
        state = self.plant.snapshot
        fractions = {'Water': state['physical']['waterLevel']/1.5,
                     'Hot': state['physical']['hotM']/50., 'Cold': state['physical']['coldM']/40.,
                     'CIP': state['cip_buffer'][0]/6,
                     'Evaporator': state['physical'].get('phaseLiquidM', 0)/5,
                     'Condenser': state['physical'].get('phaseCondensateM', 0)/5}
        for line in state['lines']:
            inventory = line['inventory']
            fractions[line['name']+'_Blend'] = (inventory[2][0]+inventory[3][0])/8.
            fractions[line['name']+'_Reactor'] = inventory[4][0]/8.
            fractions[line['name']+'_Buffer'] = inventory[5][0]/8.
        for name, scale in self.levels.items():
            scale.Set(Gf.Vec3d(.025, .08, .6*min(1., max(.01, fractions.get(name, .1)))) )

    def save(self):
        if self.plant is None:return
        self.plant.save(self.output / 'plant_final')
        dry_inventory = sum(a['item']['tare_kg'] for a in self.actors.values() if a['status'] in ('infeed', 'robot'))
        dry = {'incoming_kg': self.dry_in, 'outgoing_kg': self.dry_out, 'inventory_kg': dry_inventory,
               'residual_kg': self.dry_in-self.dry_out-dry_inventory}
        balance = self.plant.balance()
        checks = {'expected_physical_deliveries': len(self.completed_physical) == self.coupling['jobs'],
                  'each_physical_delivery': all(r['oracle']['passed'] for r in self.completed_physical),
                  'dry_packaging': abs(dry['residual_kg']) < 1e-8,
                  'process_conservation': max(balance['relative']) < 1e-6,
                  'custody': self.plant.snapshot['custody_valid'],
                  'clock': all(-1e-6 <= r['lag_s'] < self.plant.dt+1e-6 for r in self.clock_samples),
                  'zero_event_service_completions': self.prefix['event_service_jobs'] == 0}
        result = {'passed': bool(all(checks.values())), 'checks': checks, 'physical_deliveries': len(self.completed_physical),
                  'physical_jobs': self.completed_physical, 'dry_packaging': dry, 'plant_balance': balance,
                  'prefix': self.prefix, 'final_state': self.state(), 'gateway_counts': self.gateway.counts,
                  'model_limits': self.coupling['model_limits']}
        (self.output / 'integrated_result.json').write_text(json.dumps(result, indent=2))
        for name, rows in (('material_trace', self.history), ('cell_events', self.events), ('actor_events', self.actor_events),
                           ('clock_contract', self.clock_samples), ('job_protocol', self.protocol.trace)):
            with (self.output / (name+'.jsonl')).open('w') as stream:
                for row in rows:
                    stream.write(json.dumps(row,default=lambda value:value.item() if isinstance(value,np.generic) else value.tolist(),allow_nan=False)+'\n')

    def close(self, node):
        if hasattr(self, 'job_subscription'):
            node.destroy_subscription(self.job_subscription)
        if hasattr(self, 'job_reply'):
            node.destroy_publisher(self.job_reply)
        for service in getattr(self, 'services', []):
            node.destroy_service(service)
        if hasattr(self, 'publisher'):
            node.destroy_publisher(self.publisher)
        if self.plc:
            self.plc.close()
        self.gateway.close()
        if self.plant:self.plant.close()
        self.actors.clear(); self.tool = self.gripper = self.robot_view = None
        gc.collect()
