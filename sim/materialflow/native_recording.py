"""Record the current native viewport while the physics clock is frozen.

Only camera/render operations are used. Every frame keeps its simulation time,
control context and SHA-256. No scene-state replay or generated frame is used.
"""
import hashlib
import json
from pathlib import Path


class NativeRecorder:
    def __init__(self,app,output,period_s,*,after_s=0.,before_s=None):
        if period_s<=0 or after_s<0 or before_s is not None and before_s<=after_s:raise ValueError('Bounded native recording period/window required')
        self.app=app;self.output=Path(output);self.period=period_s;self.after=after_s;self.before=before_s;self.next_due=after_s;self.frames=[]
        self.folder=self.output/'native_frames';self.folder.mkdir(exist_ok=False)
        from isaacsim.core.rendering_manager import ViewportManager
        ViewportManager.set_camera_view('/OmniverseKit_Persp',eye=[5.8,-6.8,5.0],target=[1.7,1.1,.9])

    def capture(self,sim_s,tick,context):
        if sim_s+1e-8<self.next_due or self.before is not None and sim_s>self.before:return
        from isaacsim.core.simulation_manager import SimulationManager
        from omni.kit.viewport.utility import capture_viewport_to_file,get_active_viewport
        view=get_active_viewport()
        if view is None:raise RuntimeError('Requested native recording has no active viewport')
        step=SimulationManager.get_num_physics_steps();time=SimulationManager.get_simulation_time()
        path=self.folder/f'{len(self.frames):06d}.png'
        self.app.run_coroutine(capture_viewport_to_file(view,str(path)).wait_for_result(completion_frames=2))
        if SimulationManager.get_num_physics_steps()!=step or abs(SimulationManager.get_simulation_time()-time)>1e-10:
            raise RuntimeError('Native recorder advanced physics during render')
        if not path.is_file():raise RuntimeError('Native frame was not saved')
        self.frames.append({'file':path.relative_to(self.output).as_posix(),'sim_s':sim_s,'tick':tick,'physics_step':step,
                            'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'control':context,'render_extra_physics_steps':0})
        self.next_due=sim_s+self.period

    def close(self):
        report={'scope':'Actual native viewport frames from the executing episode, not replay or generated illustration',
                'period_s':self.period,'after_s':self.after,'before_s':self.before,'frames':self.frames,
                'physics_clock_modified':False,'recording_alone_qualifies_testbed':False}
        (self.output/'native_recording.json').write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf-8')
