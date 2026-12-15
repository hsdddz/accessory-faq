"""Verify the model files included in this repository; no downloads."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def verify(root=ROOT, checksums=None):
    root = Path(root)
    if checksums is None:
        checksums = json.loads((root / 'models/checksums.json').read_text())
    for relative, expected in checksums.items():
        path = root / relative
        if not path.is_file():
            raise ValueError('Model file missing: ' + relative)
        digest = hashlib.sha256()
        with path.open('rb') as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(chunk)
        if digest.hexdigest() != expected:
            raise ValueError('Model checksum mismatch: ' + relative)
    return len(checksums)


if __name__ == '__main__':
    print(f'Verified {verify()} repository model files.')
