"""Real OS child lifetime checks, including an injected graceful-stop failure."""
import subprocess
import sys
import unittest
from sim.robotcell.process_lifecycle import stop_owned_controller

class OwnedChildLifecycleTests(unittest.TestCase):
    def run_case(self,fail):
        process=subprocess.Popen([sys.executable,'-c','import time; time.sleep(300)'])
        try:
            self.assertIsNone(process.poll())
            def graceful():
                if fail:raise RuntimeError('fixture: graceful ROS shutdown lost its clock')
            result=stop_owned_controller(process,graceful,timeout=5)
            self.assertTrue(result['completed_cleanup'])
            self.assertIsNotNone(process.poll())
            self.assertEqual('cleanup_error' in result,fail)
        finally:
            if process.poll() is None:process.kill();process.wait(timeout=5)
    def test_owned_child_exits_after_graceful_success(self):self.run_case(False)
    def test_owned_child_exits_even_when_graceful_callback_raises(self):self.run_case(True)

if __name__=='__main__':unittest.main()
