import hashlib
import io
from pathlib import Path
import tarfile
import tempfile
import unittest

from tools.model_assets import install


class ModelAssetsTests(unittest.TestCase):
    def fixture(self, root, member='models/tiny/weights.bin'):
        assets = root / 'assets'; assets.mkdir()
        archive = assets / 'tiny.tar.gz'
        payload = b'frozen model fixture'
        with tarfile.open(archive, 'w:gz') as tar:
            entry = tarfile.TarInfo(member); entry.size = len(payload)
            tar.addfile(entry, io.BytesIO(payload))
        spec = {'asset': archive.name, 'bytes': archive.stat().st_size,
                'sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
                'files': {member: hashlib.sha256(payload).hexdigest()}}
        return assets, {'models': {'tiny': spec}}

    def test_offline_install_checks_every_file_and_preserves_existing_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); assets, manifest = self.fixture(root)
            install(root, manifest, ['tiny'], assets)
            weight = root / 'models/tiny/weights.bin'
            self.assertEqual(weight.read_bytes(), b'frozen model fixture')
            weight.write_bytes(b'changed by another experiment')
            with self.assertRaisesRegex(ValueError, 'missing or changed'):
                install(root, manifest, ['tiny'], assets)
            self.assertEqual(weight.read_bytes(), b'changed by another experiment')

    def test_corrupt_archive_is_rejected_before_install(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); assets, manifest = self.fixture(root)
            (assets / 'tiny.tar.gz').write_bytes(b'corrupt')
            with self.assertRaisesRegex(ValueError, 'checksum mismatch'):
                install(root, manifest, ['tiny'], assets)
            self.assertFalse((root / 'models/tiny').exists())

    def test_archive_path_traversal_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); assets, manifest = self.fixture(root, '../escaped.bin')
            with self.assertRaisesRegex(ValueError, 'Unsafe archive'):
                install(root, manifest, ['tiny'], assets)
            self.assertFalse((root / 'escaped.bin').exists())
