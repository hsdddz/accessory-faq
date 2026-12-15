import hashlib
from pathlib import Path
import tempfile
import unittest

from scripts.verify_models import verify


class ModelIntegrityTests(unittest.TestCase):
    def fixture(self, root):
        path = Path(root) / 'models/tiny/weights.bin'
        path.parent.mkdir(parents=True)
        path.write_bytes(b'test weights')
        return path, {'models/tiny/weights.bin': hashlib.sha256(path.read_bytes()).hexdigest()}

    def test_exact_files_pass(self):
        with tempfile.TemporaryDirectory() as root:
            _, checksums = self.fixture(root)
            self.assertEqual(verify(root, checksums), 1)

    def test_missing_file_fails(self):
        with tempfile.TemporaryDirectory() as root:
            path, checksums = self.fixture(root)
            path.unlink()
            with self.assertRaisesRegex(ValueError, 'missing'):
                verify(root, checksums)

    def test_changed_file_fails(self):
        with tempfile.TemporaryDirectory() as root:
            path, checksums = self.fixture(root)
            path.write_bytes(b'incomplete or different weights')
            with self.assertRaisesRegex(ValueError, 'mismatch'):
                verify(root, checksums)
