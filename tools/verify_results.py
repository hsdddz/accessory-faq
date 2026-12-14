"""Recompute recorded retrieval metrics without training or evaluating a new model."""
import json
import math
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from faq.dataset import load_split, verify_freeze
from faq.evaluate import summarize
from faq.policy import policy_metrics


def same_metrics(actual, expected, prefix='metrics'):
    for key, value in expected.items():
        if isinstance(value, dict):
            same_metrics(actual[key], value, prefix + '.' + key)
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            if not math.isclose(actual[key], value, rel_tol=0, abs_tol=1e-10):
                raise ValueError(prefix + '.' + key + ' differs')
        elif actual.get(key) != value:
            raise ValueError(prefix + '.' + key + ' differs')


def main():
    verify_freeze()
    kb, queries = load_split('test', allow_test=True)
    gold = {r['query_id']: r for r in queries}
    report = json.loads((ROOT / 'outputs/final_test_report_user_supplied.json').read_text())
    for name in ['tfidf', 'base', 'random_seed42', 'hard_seed42']:
        rows = json.loads((ROOT / f'outputs/imported_final_predictions/final_test_predictions_{name}.json').read_text())
        if len(rows) != len(gold) or {r['query_id'] for r in rows} != set(gold):
            raise ValueError('Prediction coverage differs')
        for row in rows:
            for field in ['text', 'query_type', 'relevant_faq_ids', 'candidate_faq_ids']:
                if row[field] != gold[row['query_id']][field]:
                    raise ValueError('Saved prediction labels differ')
        actual = summarize(rows, kb)
        same_metrics(actual, report['results'][name])
        if name == 'random_seed42':
            p = report['protocol']['policy']
            same_metrics(policy_metrics(rows, p['threshold'], p['margin']), report['selected_policy'])
        print(f"{name}: Top-1={actual['metrics']['top1']:.4f}, MRR={actual['metrics']['mrr']:.4f} (saved predictions verified)")
    folder = ROOT / 'outputs/single_adapt_received_20261213/runs/single_adapt_seed42'
    kb = json.loads((ROOT / 'data/single_adaptation_v1/knowledge_base.json').read_text())
    for checkpoint in ['baseline', 'best']:
        predictions = json.loads((folder / f'{checkpoint}_predictions.json').read_text())
        metrics = json.loads((folder / f'{checkpoint}_metrics.json').read_text())
        for group, rows in predictions.items():
            same_metrics(summarize(rows, kb), metrics[group])
    print('Adaptation baseline and selected checkpoint metrics verified.')


if __name__ == '__main__':
    main()
