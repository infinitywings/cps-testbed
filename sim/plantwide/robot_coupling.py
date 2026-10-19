"""Live Isaac task window driven by actual plant-produced product custody."""
import copy
import json
import numpy as np
from isaacsim.core.simulation_manager import SimulationManager
from sim.robotcell.tending import TendingCell
from .plant import ROOT
from .robot_warmup import prepare_plant
from .job_protocol import JobProtocol
from .run import save as save_plant


class CoupledTendingCell(TendingCell):
    def prepare_process(self,config,output):
        return prepare_plant(config)

    def save_process(self,plant,output):
        save_plant(plant,output)

    def __init__(self, stage, robot_spec, output, fault='none', coupling_config=None):
        self.coupling=copy.deepcopy(coupling_config) if coupling_config else json.loads((ROOT/'configs/robot/plantwide_robot_v1.json').read_text())
        self.plant,self.prefix=self.prepare_process(self.coupling,output)
        self.epoch=self.plant.time
        self.physics_origin=None
        self.completed_physical=[]
        self.clock_samples=[]
        self.current_job=self.plant.downstream.claim(self.plant.time,'isaac-ros2')
        if self.current_job is None:raise RuntimeError('No plant-produced job at handoff')
        self.generation=1
        self.dry_in=self.current_job['tare_kg'];self.dry_out=0.0
        self.actor_events=[]
        self.protocol=JobProtocol(self.complete_and_next)
        config=json.loads((ROOT/'configs/robot/tending_cell.json').read_text())
        config['version']='plant-generated-closed-package-v1'
        config['part']['size_m']=self.coupling['package_size_m']
        config['part']['mass_kg']=self.current_job['payload_kg']
        for position in config['stations'].values():position[2]=config['fixture']['surface_z_m']+config['part']['size_m'][2]/2
        config['motion']['pick_above_part_top_m']=self.coupling['pick_above_top_m']
        config['motion']['place_above_part_center_m']=self.coupling['place_above_center_m']
        config['motion']['peak_joint_velocity_rad_s']=self.coupling['joint_profile_peak_rad_s']
        warmup=output/'plant_warmup';warmup.mkdir()
        self.save_process(self.plant,warmup)
        (output/'coupling_config.json').write_text(json.dumps(self.coupling,indent=2))
        (output/'warmup_boundary.json').write_text(json.dumps(self.prefix,indent=2))
        (output/'resolved_cell_config.json').write_text(json.dumps(config,indent=2))
        super().__init__(stage,robot_spec,output,fault,cell_config=config)

    def global_time(self):
        if self.physics_origin is None:return self.epoch
        return self.epoch+SimulationManager.get_simulation_time()-self.physics_origin

    def bind(self,node):
        self.physics_origin=SimulationManager.get_simulation_time()
        super().bind(node)
        self.job_reply=node.create_publisher(self.String,'/cps_cell/job_reply',10)
        def request(message):
            try:
                payload=json.loads(message.data)
                response=self.protocol.handle(payload)
            except Exception as exc:
                response={'accepted':False,'reason':'execution_error','error':repr(exc)}
                self.events.append({'time_s':SimulationManager.get_simulation_time(),'event':'job_protocol_error','error':repr(exc)})
            self.job_reply.publish(self.String(data=json.dumps(response)))
        self.job_subscription=node.create_subscription(self.String,'/cps_cell/job_request',request,10)
        self._record_birth()

    def _record_birth(self):
        mass=float(self.part.get_masses().numpy().reshape(-1)[0])
        self.actor_events.append({'event':'actor_spawn','global_time_s':self.global_time(),'generation':self.generation,
            'job_id':self.current_job['id'],'items':self.current_job['items'],'requested_mass_kg':self.current_job['payload_kg'],
            'measured_mass_kg':mass,'tare_kg':self.current_job['tare_kg'],'initial_position':self.initial_part_position.tolist(),
            'inertia':self.part.get_inertias().numpy()[0].astype(float).tolist()})

    def state(self):
        value=super().state()
        value.update(job=copy.deepcopy(self.current_job),job_generation=self.generation,physical_jobs_completed=len(self.completed_physical),
                     expected_jobs=self.coupling['jobs'],global_time_s=self.global_time(),plant_integrated_time_s=self.plant.time,
                     plant_queue=len(self.plant.downstream.queue))
        return value

    def physical_oracle(self):
        part,velocity,_=self.poses()
        duration=SimulationManager.get_simulation_time()-self.stable_output_since if self.stable_output_since is not None else 0.0
        mass=float(self.part.get_masses().numpy().reshape(-1)[0])
        checks={'infeed_arrived':bool(self.arrived),'held_expected_body':bool(self.ever_held),
                'lift':self.maximum_lift>self.config['oracle']['minimum_lift_m'],'process':self.process_complete,
                'released':not bool(self.gripper.get_gripped_objects()[0]),
                'stable_output':duration>=self.config['oracle']['stable_output_s'],
                'payload_mass':self.current_job is not None and abs(mass-self.current_job['payload_kg'])<1e-5}
        return {'passed':bool(all(checks.values())),'checks':checks,'time_s':SimulationManager.get_simulation_time(),
                'global_time_s':self.global_time(),'part_position':part.tolist(),'part_speed_m_s':float(np.linalg.norm(velocity)),
                'maximum_lift_m':self.maximum_lift,'stable_output_s':duration,'measured_mass_kg':mass}

    def _spawn_next(self):
        if self.current_job is not None or len(self.completed_physical)>=self.coupling['jobs']:
            return
        job=self.plant.downstream.claim(self.global_time(),'isaac-ros2')
        if job is None:return
        if self.gripper.get_gripped_objects()[0]:raise RuntimeError('Cannot recycle a held actor')
        self.current_job=job;self.generation+=1;self.dry_in+=job['tare_kg']
        self.gripper.apply_gripper_action([-0.5])
        previous_mass=float(self.part.get_masses().numpy().reshape(-1)[0])
        inertia=self.part.get_inertias().numpy().copy()*job['payload_kg']/previous_mass
        position=self.stations['input'].copy();position[0]=self.config['conveyor']['spawn_x_m']
        if self.fault=='pose_offset':position[1]+=self.config['pose_offset_fault_m']
        self.part.set_masses([job['payload_kg']]);self.part.set_inertias(inertia)
        self.part.set_world_poses(positions=position[None,:],orientations=np.array([[1.,0,0,0]]))
        self.part.set_velocities(np.zeros((1,3)),np.zeros((1,3)))
        self.config['part']['mass_kg']=job['payload_kg']
        self.initial_part_position=position.copy()
        self.arrived=False;self.arrival_time=None;self.maximum_lift=0.0;self.ever_held=False
        self.process_started=None;self.process_complete=False;self.clamped=self.door_closed=False
        self.stable_output_since=None
        self._record_birth()

    def complete_and_next(self,job_id):
        if self.current_job is None or job_id!=self.current_job['id']:
            return {'accepted':False,'reason':'stale_or_wrong_job','active_job':self.current_job['id'] if self.current_job else None}
        oracle=self.physical_oracle()
        if not oracle['passed']:return {'accepted':False,'reason':'physical_delivery_not_ready','job_id':job_id}
        job=copy.deepcopy(self.current_job)
        record=self.plant.downstream.complete(job_id,self.global_time(),True,{'backend':'isaac-ros2','native_oracle':oracle})
        self.completed_physical.append({'job':job,'oracle':oracle,'generation':self.generation,'completion':record})
        self.dry_out+=job['tare_kg']
        self.actor_events.append({'event':'actor_retired','generation':self.generation,'job_id':job_id,'global_time_s':self.global_time(),'tare_kg':job['tare_kg']})
        self.current_job=None
        self._spawn_next()
        return {'accepted':True,'committed_job':job_id,'physical_jobs_completed':len(self.completed_physical),'next_job':copy.deepcopy(self.current_job)}

    def step(self):
        if self.physics_origin is None:return
        target=self.global_time()
        while self.plant.time+self.plant.dt<=target+1e-8:self.plant.step()
        self._spawn_next()
        before=len(self.history)
        super().step()
        if len(self.history)>before:
            self.history[-1].update(job_id=self.current_job['id'] if self.current_job else None,generation=self.generation,
                                   global_time_s=target,plant_integrated_time_s=self.plant.time)
            self.clock_samples.append({'physics_s':SimulationManager.get_simulation_time(),'global_s':target,'plant_s':self.plant.time,'lag_s':target-self.plant.time})

    def save(self):
        super().save()
        output=self.output/'plant_final';output.mkdir(exist_ok=True);self.save_process(self.plant,output)
        dry_inventory=self.current_job['tare_kg'] if self.current_job else 0.0
        dry={'incoming_kg':self.dry_in,'outgoing_kg':self.dry_out,'inventory_kg':dry_inventory,'residual_kg':self.dry_in-self.dry_out-dry_inventory}
        result={'expected_jobs':self.coupling['jobs'],'physical_jobs':self.completed_physical,'prefix':self.prefix,
                'physical_deliveries':len(self.completed_physical),'dry_packaging':dry,'plant_balance':self.plant.balance(),
                'clock_lag_max_s':max((x['lag_s'] for x in self.clock_samples),default=0),'clock_lag_min_s':min((x['lag_s'] for x in self.clock_samples),default=0),
                'physical_shipped_kg':float(self.plant.downstream.shipped[0])-self.prefix['event_service_shipped_kg'],
                'active_job':self.current_job,'custody_valid':self.plant.downstream.custody_valid(),
                'model_limit':'Hybrid ODE/CIP with rigid closed-package proxy and actual ROS2/Isaac surface constraints. Prefix is event service; no sloshing, vacuum seal, empirical cleaning or factory fidelity claim.'}
        result['passed']=bool(len(self.completed_physical)==self.coupling['jobs'] and all(x['oracle']['passed'] for x in self.completed_physical)
                              and abs(dry['residual_kg'])<1e-9 and result['clock_lag_max_s']<self.plant.dt+1e-6 and result['clock_lag_min_s']>-1e-6
                              and max(result['plant_balance']['relative'])<1e-6 and result['custody_valid'])
        (self.output/'integrated_result.json').write_text(json.dumps(result,indent=2))
        for name,rows in (('actor_events',self.actor_events),('job_protocol',self.protocol.trace),('clock_contract',self.clock_samples)):
            with (self.output/(name+'.jsonl')).open('w') as stream:
                for row in rows:stream.write(json.dumps(row)+'\n')

    def close(self,node):
        if hasattr(self,'job_subscription'):node.destroy_subscription(self.job_subscription)
        if hasattr(self,'job_reply'):node.destroy_publisher(self.job_reply)
        super().close(node)
