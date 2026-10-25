"""Wrong process/stage/output cannot unlock a prospective study."""
from pathlib import Path
import unittest
from unittest.mock import Mock,patch
from setup.drive_factory_domain_v5 import prerequisite_process

class PrerequisiteIdentityTests(unittest.TestCase):
    def test_exact_module_stage_and_output_are_required(self):
        root=Path.cwd();folder=root/'outputs'/'fixture'
        process=Mock();process.cwd.return_value=str(root);process.create_time.return_value=123.
        valid=['python.exe','-m','setup.run_factory_effect_gate','run',str(folder)]
        with patch('psutil.Process',return_value=process):
            process.cmdline.return_value=valid
            found,record=prerequisite_process(42,'setup.run_factory_effect_gate','run',folder)
            self.assertIs(found,process);self.assertEqual(record['created_unix_s'],123.)
            for argv in (['python.exe','-c','pass'],valid[:2]+['wrong.module']+valid[3:],
                         valid[:3]+['prepare']+valid[4:],valid[:-1]+[str(root/'outputs'/'other')]):
                process.cmdline.return_value=argv
                with self.subTest(argv=argv),self.assertRaises(ValueError):
                    prerequisite_process(42,'setup.run_factory_effect_gate','run',folder)

if __name__=='__main__':unittest.main()
