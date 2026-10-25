import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from setup.prepare_factory_domain_gate import bind_historical_sources


class HistoricalSourceBindingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root/'sim').mkdir()
        (self.root/'sim/master.py').write_bytes(b'changed runtime')
        self.original = b'original runtime'
        self.expected = {'sim/master.py': hashlib.sha256(self.original).hexdigest()}
        self.archive = self.root/'archive'
        self.archive.mkdir()
        self.bundle = self.archive/'part.zip'
        with zipfile.ZipFile(self.bundle, 'w') as z:
            z.writestr('sim/master.py', self.original)
        m = {'bundles': [{'path': 'archive/part.zip', 'members': self.expected,
                          'sha256': hashlib.sha256(self.bundle.read_bytes()).hexdigest()}]}
        (self.archive/'manifest.json').write_text(json.dumps(m))

    def test_changed_current_source_requires_verified_old_bytes(self):
        with patch('setup.prepare_factory_domain_gate.ROOT', self.root):
            result = bind_historical_sources(self.expected, self.archive)
        self.assertEqual(result['sim/master.py']['origin'], 'verified_archived_bytes')

    def test_tampered_bundle_rejected(self):
        with self.bundle.open('ab') as stream:
            stream.write(b'tampered')
        with patch('setup.prepare_factory_domain_gate.ROOT', self.root), self.assertRaises(ValueError):
            bind_historical_sources(self.expected, self.archive)

    def test_missing_old_version_rejected(self):
        with patch('setup.prepare_factory_domain_gate.ROOT', self.root), self.assertRaises(ValueError):
            bind_historical_sources({'sim/master.py': '0'*64}, self.archive)


if __name__ == '__main__':
    unittest.main()
