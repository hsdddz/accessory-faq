"""Prepare, install or verify the three immutable model bundles (standard library only)."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import tarfile
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / 'configs/model_assets.json'
MODELS = ('bge-small-zh-v1.5', 'faq-random-seed42', 'faq-single-adapt-seed42')
REQUIRED = ('model.safetensors', 'config.json', 'tokenizer.json',
            'tokenizer_config.json', 'special_tokens_map.json', 'vocab.txt')


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def verify(root, spec):
    for name, digest in spec['files'].items():
        path = root / name
        if not path.is_file() or sha(path) != digest:
            raise ValueError('Model file missing or changed: ' + name)


def prepare(repo):
    if not repo or not re.fullmatch(r'[\w.-]+/[\w.-]+', repo):
        raise ValueError('--repo must be owner/repository')
    out = ROOT / 'dist/model-assets'
    out.mkdir(parents=True, exist_ok=True)
    result = {'repository': repo, 'release': 'models-v1', 'models': {}}
    expected = {
        'faq-random-seed42': json.loads((ROOT / 'configs/adapt_single.json').read_text())['expected_initial_weights_sha256'],
        'faq-single-adapt-seed42': json.loads((ROOT / 'configs/single_adapt_protocol.json').read_text())['sha256']['models/faq-single-adapt-seed42/model.safetensors'],
    }
    for model in MODELS:
        folder = ROOT / 'models' / model
        if not all((folder / f).is_file() for f in REQUIRED):
            raise ValueError('Incomplete model: ' + model)
        if model in expected and sha(folder / 'model.safetensors') != expected[model]:
            raise ValueError('Checkpoint differs from the frozen experiment: ' + model)
        shutil.copy2(ROOT / 'third_party/BGE_LICENSE', folder / 'LICENSE')
        files = sorted(p for p in folder.iterdir() if p.is_file())
        asset = model + '.tar.gz'
        # Stable paths, timestamps and ownership make repeat packaging deterministic.
        with (out / asset).open('wb') as raw, gzip.GzipFile(filename='', fileobj=raw, mode='wb', mtime=0) as gz:
            with tarfile.open(fileobj=gz, mode='w') as tar:
                for path in files:
                    info = tar.gettarinfo(str(path), str(path.relative_to(ROOT)))
                    info.mtime = 0; info.uid = info.gid = 0; info.uname = info.gname = ''
                    info.mode = 0o644
                    with path.open('rb') as f:
                        tar.addfile(info, f)
        result['models'][model] = {
            'asset': asset, 'bytes': (out / asset).stat().st_size, 'sha256': sha(out / asset),
            'files': {str(p.relative_to(ROOT)): sha(p) for p in files},
        }
    MANIFEST.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    (out / 'SHA256SUMS').write_text(''.join(f"{v['sha256']}  {v['asset']}\n" for v in result['models'].values()))
    print(out)


def install(root, manifest, names, from_dir=None):
    (root / 'models').mkdir(parents=True, exist_ok=True)
    for name in names:
        spec = manifest['models'][name]
        target = root / 'models' / name
        if target.exists():
            verify(root, spec)  # Never silently replace a checkpoint used by another experiment.
            print('Already verified:', name)
            continue
        with tempfile.TemporaryDirectory(prefix='.download-', dir=root / 'models') as tmp:
            stage = Path(tmp)
            archive = stage / spec['asset']
            if from_dir:
                shutil.copyfile(from_dir / spec['asset'], archive)
            else:
                repo = manifest['repository']
                if not re.fullmatch(r'[\w.-]+/[\w.-]+', repo):
                    raise ValueError('Invalid repository in model manifest')
                url = f"https://github.com/{repo}/releases/download/{manifest['release']}/{spec['asset']}"
                print('Downloading:', url, flush=True)
                request = urllib.request.Request(url, headers={'User-Agent': 'accessory-faq-model-installer'})
                with urllib.request.urlopen(request, timeout=120) as response, archive.open('wb') as f:
                    shutil.copyfileobj(response, f)
            if archive.stat().st_size != spec['bytes'] or sha(archive) != spec['sha256']:
                raise ValueError('Downloaded archive checksum mismatch: ' + name)
            with tarfile.open(archive, 'r:gz') as tar:
                members = tar.getmembers()
                expected = set(spec['files'])
                if len(members) != len(expected) or {m.name for m in members} != expected:
                    raise ValueError('Unexpected files in model archive')
                for member in members:
                    path = PurePosixPath(member.name)
                    if not member.isfile() or path.is_absolute() or '..' in path.parts:
                        raise ValueError('Unsafe archive member')
                    destination = stage.joinpath(*path.parts)
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    with tar.extractfile(member) as src, destination.open('wb') as dst:
                        shutil.copyfileobj(src, dst)
            verify(stage, spec)
            (stage / 'models' / name).rename(target)
            print('Installed and verified:', name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['prepare', 'install', 'verify'])
    parser.add_argument('--repo', help='Publication repository, used by prepare only')
    parser.add_argument('--model', choices=['all', *MODELS], default='all')
    parser.add_argument('--from-dir', type=Path, help='Install already-downloaded release archives offline')
    parser.add_argument('--root', type=Path, default=ROOT, help='Destination checkout (install/verify only)')
    args = parser.parse_args()
    if args.action == 'prepare':
        prepare(args.repo)
        return
    manifest = json.loads(MANIFEST.read_text())
    names = MODELS if args.model == 'all' else [args.model]
    if args.action == 'install':
        install(args.root.resolve(), manifest, names, args.from_dir)
    else:
        for name in names:
            verify(args.root, manifest['models'][name])
            print('Verified:', name)


if __name__ == '__main__':
    main()
