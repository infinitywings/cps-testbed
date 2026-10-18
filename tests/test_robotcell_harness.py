"""Failure injection for report integrity, not a substitute for real ROS2/physics tests."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from setup import run_robotcell


class HarnessFailureTests(unittest.TestCase):
    def test_cleanup_exception_cannot_retain_successful_client_verdict(self):
        workspace=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory(dir=workspace/'outputs') as temp:
            assert Path(temp).resolve().is_relative_to(workspace/'outputs')
            root=Path(temp);out=root/'run';runtime=root/'runtime'
            configs=runtime/'.pixi/envs/default/Library/share/rmw_zenoh_cpp/config'
            configs.mkdir(parents=True)
            (configs/'DEFAULT_RMW_ZENOH_ROUTER_CONFIG.json5').write_text('tcp/[::]:7447')
            (configs/'DEFAULT_RMW_ZENOH_SESSION_CONFIG.json5').write_text('tcp/localhost:7447')
            class Process:
                pid=12345
                def __init__(self,command,**kwargs):
                    self.sim=any(str(x).endswith('isaac_server.py') for x in command)
                    self.returncode=None
                    if self.sim:
                        (out/'server').mkdir();(out/'server/ready.json').write_text('{}')
                    if any(str(x).endswith('ros_client.py') for x in command):
                        (out/'client').mkdir();(out/'client/result.json').write_text(json.dumps({'passed':True}))
                        self.returncode=0
                def poll(self):return self.returncode
                def wait(self,timeout):
                    if self.sim and timeout==60:raise RuntimeError('injected simulator cleanup failure')
                    self.returncode=0
                    return 0
            argv=['run_robotcell','--runtime',str(runtime),'--output',str(out)]
            with patch.object(run_robotcell.sys,'argv',argv),patch.object(run_robotcell.subprocess,'Popen',Process),patch.object(run_robotcell.time,'sleep'),patch.object(run_robotcell.socket,'socket'),contextlib.redirect_stdout(io.StringIO()):
                code=run_robotcell.main()
            result=json.loads((out/'result.json').read_text())
            self.assertEqual(code,1)
            self.assertFalse(result['passed'])
            self.assertEqual(result['client_exit'],0)
            self.assertIn('injected simulator cleanup failure',result['error'])


if __name__=='__main__':unittest.main()
