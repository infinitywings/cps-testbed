import json
from pathlib import Path
import tempfile
import unittest

out=Path(__file__).parent/'xml_tests_windows_v2'
out.mkdir(exist_ok=False);temporary=out/'temporary';temporary.mkdir();tempfile.tempdir=str(temporary.resolve())
with (out/'unittest.log').open('x') as stream:
    result=unittest.TextTestRunner(stream=stream,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromNames(
        ['tests.test_native_input_registry','tests.test_native_read_bindings']))
record={'passed':result.wasSuccessful(),'tests_run':result.testsRun,'errors':len(result.errors),
    'failures':len(result.failures),'scope':'XML registry/read binding tests only; no native physical execution'}
(out/'result.json').write_text(json.dumps(record,indent=2)+'\n');print(json.dumps(record));raise SystemExit(not result.wasSuccessful())
