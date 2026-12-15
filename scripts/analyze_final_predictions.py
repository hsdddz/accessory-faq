"""Audit user-supplied final predictions without rerunning models or tuning."""
import argparse
import hashlib
import json
import math
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from faq.dataset import load_split
from faq.evaluate import summarize
from faq.policy import decide, policy_metrics


def main(source):
    kb, queries = load_split('test', allow_test=True)
    by_faq = {r['faq_id']: r for r in kb}
    gold = {r['query_id']: r for r in queries}
    report = json.loads((ROOT/'results/baseline/test_report.json').read_text())
    assert report['test_evaluated']
    models = ['tfidf', 'base', 'random_seed42', 'hard_seed42']
    predictions = {}
    hashes = {}
    archive = ROOT/'results/baseline/test_predictions'
    archive.mkdir(exist_ok=True)
    for model in models:
        path = source/f'final_test_predictions_{model}.json'
        raw = path.read_bytes()
        rows = json.loads(raw)
        index = {r['query_id']: r for r in rows}
        assert len(rows) == len(index) == 104 and index.keys() == gold.keys()
        for qid, r in index.items():
            for field in ['text', 'query_type', 'relevant_faq_ids', 'candidate_faq_ids']:
                assert r[field] == gold[qid][field], (model, qid, field)
            ids, scores = r['ranked_ids'], r['scores']
            assert len(ids) == len(set(ids)) == len(scores)
            assert set(ids) <= by_faq.keys()
            assert len(ids) == 80 or (model == 'tfidf' and not ids)
            assert all(math.isfinite(s) for s in scores)
            assert all(a >= b for a, b in zip(scores, scores[1:]))
        computed = summarize(rows, kb)
        expected = report['results'][model]
        assert computed['category_top1'] == expected['category_top1']
        assert computed['answerable_n'] == expected['answerable_n']
        assert computed['metrics'].keys() == expected['metrics'].keys()
        assert all(math.isclose(v, expected['metrics'][k], rel_tol=0, abs_tol=1e-12)
                   for k, v in computed['metrics'].items()), model
        dest = archive/path.name
        if dest.exists():
            assert dest.read_bytes() == raw, 'Refuse to replace different imported evidence'
        else:
            dest.write_bytes(raw)
        hashes[model] = hashlib.sha256(raw).hexdigest()
        predictions[model] = index
    threshold = report['protocol']['policy']['threshold']
    margin = report['protocol']['policy']['margin']
    selected = list(predictions['random_seed42'].values())
    assert policy_metrics(selected, threshold, margin) == report['selected_policy']
    assert policy_metrics(selected, -1, 0) == report['always_answer']
    paired = {}
    for before, after in [('base', 'random_seed42'), ('base', 'hard_seed42'), ('random_seed42', 'hard_seed42')]:
        groups = {k: [] for k in ['fixed', 'regressed', 'both_correct', 'both_wrong']}
        for q in queries:
            if q['query_type'] != 'answerable':
                continue
            a = predictions[before][q['query_id']]['ranked_ids'][0] in q['relevant_faq_ids']
            b = predictions[after][q['query_id']]['ranked_ids'][0] in q['relevant_faq_ids']
            key = ('both_correct' if a else 'fixed') if b else ('regressed' if a else 'both_wrong')
            groups[key].append(q['query_id'])
        paired[f'{before}_to_{after}'] = groups
    details = []
    rejection_reasons = Counter()
    for q in queries:
        r = predictions['random_seed42'][q['query_id']]
        decision = decide(r, threshold, margin)
        reason = 'direct'
        if decision['action'] == 'reject':
            reason = 'top1_below_threshold' if r['scores'][0] < threshold else 'small_gap_but_fewer_than_two_candidates_above_threshold'
            rejection_reasons[q['query_type']+':'+reason] += 1
        elif decision['action'] == 'clarify':
            reason = 'small_gap_with_multiple_eligible_candidates'
        details.append({**q, 'decision': decision, 'reason': reason,
                        'top1_score': r['scores'][0], 'gap': r['scores'][0]-r['scores'][1],
                        'gold_questions': [by_faq[f]['question'] for f in q['relevant_faq_ids']+q['candidate_faq_ids']],
                        'models': {m: {'top3': [{'faq_id': f, 'question': by_faq[f]['question'], 'score': s} for f, s in zip(predictions[m][q['query_id']]['ranked_ids'][:3], predictions[m][q['query_id']]['scores'][:3])], 'gold_ranks': {f: predictions[m][q['query_id']]['ranked_ids'].index(f)+1 if f in predictions[m][q['query_id']]['ranked_ids'] else None for f in q['relevant_faq_ids']+q['candidate_faq_ids']}} for m in models}})
    result = {'source': str(source.resolve()), 'source_sha256': hashes, 'audit_passed': True,
              'no_new_inference_or_tuning': True, 'paired_changes': paired,
              'rejection_reasons': dict(rejection_reasons), 'details': details}
    (ROOT/'runs').mkdir(exist_ok=True)
    (ROOT/'runs/final_prediction_audit.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n')
    lines = ['# 最终测试逐条案例附录', '', '固定模型 random_seed42；阈值0.53、分差0.07。原始测试标签保持不变。', '']
    for pair, groups in paired.items():
        lines += [f'## {pair}', '', '；'.join(f'{k}: {len(v)}' for k, v in groups.items()), '']
        for key in ['fixed', 'regressed']:
            for qid in groups[key]:
                d = next(d for d in details if d['query_id'] == qid)
                a, b = pair.split('_to_')
                lines += [f'- {key} / {qid}：{d["text"]}；正确：{" / ".join(d["gold_questions"])}；原首位：{d["models"][a]["top3"][0]["question"]}；新首位：{d["models"][b]["top3"][0]["question"]}。']
        lines += ['']
    lines += ['## 固定系统全部104条决策', '']
    for d in details:
        lines += [f'### {d["query_id"]} / {d["query_type"]} / {d["decision"]["action"]}', '', d['text'], '', f'标签：{" / ".join(d["gold_questions"]) or "知识库无答案"}；触发原因：{d["reason"]}；首位分数={d["top1_score"]:.6f}；分差={d["gap"]:.6f}。', '', f'返回候选：{d["decision"]["ids"]}', '']
        lines += [f'- {r["faq_id"]} / {r["score"]:.6f}：{r["question"]}' for r in d['models']['random_seed42']['top3']]
        lines += ['']
    (ROOT/'docs/final_prediction_cases.md').write_text('\n'.join(lines)+'\n')
    print(json.dumps({'audit_passed': True, 'paired_counts': {p: {k: len(v) for k, v in g.items()} for p, g in paired.items()}, 'rejection_reasons': rejection_reasons}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    main(parser.parse_args().source)
