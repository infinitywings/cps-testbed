"""Static saved-stage camera QA only; not recorded execution evidence."""
import argparse
import os
from pathlib import Path
parser=argparse.ArgumentParser();parser.add_argument('--stage',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
os.environ.update(OMNI_KIT_ACCEPT_EULA='YES',KMP_DUPLICATE_LIB_OK='TRUE')
from isaacsim import SimulationApp
app=SimulationApp({'headless':True,'renderer':'RayTracedLighting','width':1280,'height':720,'enable_crashreporter':False})
import omni.usd
from isaacsim.core.rendering_manager import ViewportManager
from omni.kit.viewport.utility import capture_viewport_to_file,get_active_viewport
args.output.mkdir(parents=True,exist_ok=False)
try:
    omni.usd.get_context().open_stage(str(args.stage.resolve()))
    for _ in range(30):app.update()
    cameras={'front':([-2.7,-3.8,3.2],[1.7,0,.4]),
             'front_high':([-2.2,-3.5,3.6],[1.7,0,.4]),
             'robot_close':([-1.4,-2.1,1.9],[.65,-.1,.25])}
    for name,(eye,target) in cameras.items():
        ViewportManager.set_camera_view('/OmniverseKit_Persp',eye=eye,target=target)
        for _ in range(15):app.update()
        capture=capture_viewport_to_file(get_active_viewport(),str(args.output/(name+'.png')))
        app.run_coroutine(capture.wait_for_result(completion_frames=5))
finally:app.close()
