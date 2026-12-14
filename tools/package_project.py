"""Create a portable source bundle; optionally include local model weights."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
INCLUDE = ('.github', 'third_party', 'faq', 'web', 'training', 'configs', 'data', 'data_tools', 'tests',
           'tools', 'docs', 'outputs', 'deliverables')
EXCLUDE = {'__pycache__', '.DS_Store', '.cache'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--include-models', action='store_true')
    args = parser.parse_args()
    folders = INCLUDE + (('models',) if args.include_models else ())
    files = [ROOT / 'README.md', ROOT / '.gitignore', ROOT / 'requirements-model.txt', ROOT / 'requirements-report.txt', ROOT / 'requirements.txt', ROOT / 'environment.yml', ROOT / '.python-version', ROOT / '.gitattributes']
    for folder in folders:
        files.extend(p for p in (ROOT / folder).rglob('*')
                     if p.is_file() and not EXCLUDE.intersection(p.parts)
                     and p.suffix != '.pyc')
    paths = sorted(set(files))
    manifest = {'includes_models': args.include_models,
                'sha256': {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                           for p in paths}}
    out = ROOT / 'dist'
    out.mkdir(exist_ok=True)
    name = 'faq-project-offline.zip' if args.include_models else 'faq-project-source.zip'
    with zipfile.ZipFile(out / name, 'w', compression=zipfile.ZIP_DEFLATED) as bundle:
        for path in paths:
            bundle.write(path, 'faq-project/' + str(path.relative_to(ROOT)))
        bundle.writestr('faq-project/source_manifest.json', json.dumps(manifest, indent=2))
    print(out / name)


if __name__ == '__main__':
    main()
