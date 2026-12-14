"""Local diagnostic only: replay user turns through the unmodified runtime.
Gold assistant turns/slots/FAQ targets never enter the runtime. No parameter tuning.
"""
import argparse
import importlib.util
import copy
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from faq.customer import Customer
from faq.demo import Demo

SLOT_NAMES = {'product': 'product_type', 'paid': 'payment_status', 'shipped': 'shipping_status',
              'charged': 'charged', 'title': 'invoice_title', 'resolution': 'desired_resolution',
              'stage': 'refund_stage'}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inspect_result(result, engine):
    state = engine.sessions[result['session']]
    answers = result.get('answers') or ([result['answer']] if result.get('answer') else [])
    return {
        'action': result['action'], 'route': result.get('route'),
        'faq_ids': [a['faq_id'] for a in answers],
        'response': result.get('message', '') + ''.join('\n'+a['answer'] for a in answers),
        'candidate_labels': [c['question'] for c in result.get('candidates', [])],
        'candidate_faq_ids': list(state['options'].values()) if state['pending'] == 'faq' else [],
        'pending_slot': SLOT_NAMES.get(state['pending'], state['pending']),
        'top_ids': result.get('top_ids', []), 'scores': result.get('scores', []),
    }


def diagnose(labels, predicted):
    expected = labels['action']
    action = predicted['action']
    flags = []
    target_match = None
    clarify_match = None
    if expected in ['answer', 'answer_multiple']:
        target_match = action in ['answer','answer_multiple'] and set(predicted['faq_ids']) == set(labels['business_targets'])
        if not target_match:
            flags.append('multiple_request_incomplete' if expected == 'answer_multiple' else 'answer_target_mismatch')
    elif expected == 'clarify':
        if action == 'answer':
            flags.append('answered_without_required_clarification')
        # Structural routing proxy; does not grade the actual wording or all slots.
        clarify_match = action == 'clarify' and (
            predicted['pending_slot'] in labels['missing_slots'] or
            (bool(labels['clarification_targets']) and set(labels['clarification_targets']) <= set(predicted['candidate_faq_ids']))
        )
        if not clarify_match:
            flags.append('clarification_route_mismatch')
    else:
        # A message/rejection is not enough to prove social or boundary semantics.
        if action == 'answer':
            flags.append('faq_answer_to_' + expected)
        elif action not in ['message', 'reject']:
            flags.append('unexpected_route_for_' + expected)
        flags.append('response_semantics_need_review')
    if labels['emotion'] in ['dissatisfied', 'angry'] and not re.search(r'抱歉|对不起|不好意思|歉意', predicted['response']):
        flags.append('apology_not_detected')
    return {'answer_target_match': target_match, 'clarification_route_match': clarify_match, 'flags': flags}


class CachedBase:
    """Memoize identical stateless text calls, preserving frozen decisions."""
    def __init__(self, base):
        self.base = base
        self.cache = {}
    def status(self):
        return self.base.status()
    def ask(self, text):
        if text not in self.cache:
            self.cache[text] = self.base.ask(text)
        return copy.deepcopy(self.cache[text])


def summarize(rows):
    answers = [r for r in rows if r['expected_action'] == 'answer']
    multi = [r for r in rows if r['expected_action'] == 'answer_multiple']
    clarify = [r for r in rows if r['expected_action'] == 'clarify']
    social = [r for r in rows if r['expected_action'] == 'social_reply']
    boundary = [r for r in rows if r['expected_action'] == 'boundary_reply']
    retrieval = [r for r in rows if r['raw_retrieval_top1_match'] is not None]
    def count(items, key):
        return {'matched': sum(r[key] is True for r in items), 'total': len(items)}
    return {
        'samples': len(rows), 'single_answer_target_match': count(answers, 'answer_target_match'),
        'multi_answer_complete_match': count(multi, 'answer_target_match'),
        'clarification_route_proxy': count(clarify, 'clarification_route_match'),
        'direct_answer_on_clarify': sum(r['prediction']['action'] == 'answer' for r in clarify),
        'social_raw_actions': dict(Counter(r['prediction']['action'] for r in social)),
        'boundary_raw_actions': dict(Counter(r['prediction']['action'] for r in boundary)),
        'stateless_answer_raw_retrieval_top1': count(retrieval, 'raw_retrieval_top1_match'),
        'flags': dict(Counter(f for r in rows for f in r['flags'])),
    }


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--data-dir',default='data/v033_development')
    parser.add_argument('--output-dir',required=True)
    parser.add_argument('--runtime-source')
    parser.add_argument('--retrieval-protocol')
    args=parser.parse_args()
    runtime_path=Path(args.runtime_source).resolve() if args.runtime_source else ROOT/'faq/customer.py'
    engine_class=Customer
    if args.runtime_source:
        spec=importlib.util.spec_from_file_location('faq._baseline_customer',runtime_path)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        engine_class=module.Customer
    data = ROOT / args.data_dir / 'samples.jsonl'
    rows = [json.loads(x) for x in data.read_text().splitlines()]
    manifest = json.loads((data.parent / 'manifest.json').read_text())
    assert sha(data) == manifest['derived_sha256']
    for source, digest in manifest['source_sha256'].items():
        assert sha(ROOT / 'data' / source / 'samples.jsonl') == digest
    binding=json.loads((ROOT/args.retrieval_protocol).read_text()) if args.retrieval_protocol else None
    model = ROOT / (binding['model_path'] if binding else 'models/faq-random-seed42')
    out = ROOT / args.output_dir
    if (out/'summary.json').exists():raise SystemExit('Use a new output directory; preserve prior results')
    out.mkdir(parents=True,exist_ok=True)
    protocol = {
        'purpose': 'development diagnosis, not independent test or model selection',
        'retrieval_protocol':args.retrieval_protocol,
        'retrieval_protocol_sha256':sha(ROOT/args.retrieval_protocol) if binding else None,
        'data_sha256': sha(data), 'source_sha256': manifest['source_sha256'],
        'model_sha256': sha(model / 'model.safetensors'),
        'runtime_sha256': sha(runtime_path), 'runtime_path':str(runtime_path),
        'multi_sha256':sha(ROOT/'faq/multi.py') if (ROOT/'faq/multi.py').exists() else None,
        'retriever_implementation_sha256':sha(ROOT/'faq/retrieval.py') if binding else None,
        'rules_sha256':sha(ROOT/'faq/customer_rules.py') if not args.runtime_source else None, 'script_sha256': sha(Path(__file__)),
        'context_protocol': 'Replay all prior user turns with actual runtime responses; never inject gold assistant text, slots or target IDs. Reset each sample. Correlated rows are not independent.',
        'grading': 'FAQ ID exact set match; clarification route proxy only; social/boundary wording requires review. No overall accuracy.',
        'split': 'development_unsplit', 'device': 'cpu', 'training': False,
    }
    (out / 'protocol.json').write_text(json.dumps(protocol, ensure_ascii=False, indent=2) + '\n')
    if binding:
        from faq.retrieval import VerifiedRetriever
        base=CachedBase(VerifiedRetriever(ROOT/args.retrieval_protocol))
    else:base = CachedBase(Demo('live', model))
    engine = engine_class(base)
    results = []
    for n, row in enumerate(rows, 1):
        engine.sessions.clear()
        session = None
        trace = []
        for turn in row['input']['context']:
            if turn['role'] == 'user':
                response = engine.ask(turn['content'], session=session)
                session = response['session']
                trace.append({'user': turn['content'], 'actual_response': inspect_result(response, engine)})
        response = engine.ask(row['input']['text'], session=session)
        predicted = inspect_result(response, engine)
        raw = None
        if not row['input']['context'] and row['labels']['action'] == 'answer':
            raw = base.ask(row['input']['text'])['top_ids'][0] in row['labels']['business_targets']
        results.append({
            'sample_id': row['sample_id'], 'source_dataset': row['source_dataset'],
            'source_human_reviewed': row['source_human_reviewed'], 'split_group': row['split_group'],
            'scenario_group': row['original'].get('scenario_group', row['original'].get('focus', 'unspecified')), 'has_context': bool(row['input']['context']),
            'text': row['input']['text'], 'expected_action': row['labels']['action'],
            'expected_faq_ids': row['labels']['business_targets'], 'prediction': predicted,
            'prior_runtime_trace': trace, 'raw_retrieval_top1_match': raw,
            **diagnose(row['labels'], predicted),
        })
        if n % 50 == 0:
            print(f'Processed {n}/{len(rows)}', flush=True)
    summary = {
        'caveat': 'Development diagnostics; human review does not make AI-authored development data an independent test set.',
        'review_counts': {'human_reviewed': sum(r['source_human_reviewed'] for r in results), 'not_fully_human_reviewed': sum(not r['source_human_reviewed'] for r in results)},
        'all': summarize(results),
        'by_source': {s: summarize([r for r in results if r['source_dataset'] == s]) for s in manifest['source_sha256']},
        'by_context': {str(v): summarize([r for r in results if r['has_context'] == v]) for v in [False, True]},
        'by_scenario': {s: summarize([r for r in results if r['scenario_group'] == s]) for s in sorted({r['scenario_group'] for r in results})},
    }
    (out / 'predictions.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in results))
    (out / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n')
    assert sha(data) == protocol['data_sha256']
    assert sha(runtime_path) == protocol['runtime_sha256']
    print(json.dumps(summary['all'], ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
