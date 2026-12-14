"""CPU reproduction checks. No training and no new evaluation on the final test set."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def run(*args):
    print('+', ' '.join(args), flush=True)
    subprocess.run([sys.executable, *args], cwd=ROOT, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--development', action='store_true', help='Also rerun the 400+40 development cases')
    parser.add_argument('--output-dir', type=Path, default=ROOT / 'outputs/reproduced')
    args = parser.parse_args()
    run('tools/model_assets.py', 'verify')
    run('-m', 'faq.dataset')
    run('-m', 'unittest', 'discover', '-s', 'tests', '-q')
    run('tools/verify_results.py')
    if args.development:
        for name, data, expected in [('400', 'data/v033_development', 'outputs/v037_release_400/summary.json'),
                                     ('40', 'data/single_supplement_20261211_development', 'outputs/v037_release_40/summary.json')]:
            dest = args.output_dir.resolve() / name
            run('tools/evaluate_v03_development.py', '--data-dir', data,
                '--retrieval-protocol', 'configs/single_adapt_protocol.json', '--output-dir', str(dest))
            actual = json.loads((dest / 'summary.json').read_text())['all']
            baseline = json.loads((ROOT / expected).read_text())['all']
            if actual != baseline:
                raise SystemExit('Development metrics differ: ' + name + '; inspect predictions and environment.')
    print('Reproduction checks passed. GPU retraining was not run.')


if __name__ == '__main__':
    main()
