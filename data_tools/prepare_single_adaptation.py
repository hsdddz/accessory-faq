"""Prepare a separate, reproducible development-only adaptation experiment."""
import hashlib
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from faq.dataset import read_jsonl, verify_freeze

OUT = ROOT / 'data/single_adaptation_v1'
EXCLUDED_PAIRS = [{'shipping_004', 'shipping_010'}]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def rows_out(path, rows):
    path.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows), encoding='utf-8')


def convert(row):
    assert row['source_human_reviewed'] and not row['input']['context']
    assert row['labels']['action'] == 'answer' and len(row['labels']['business_targets']) == 1
    return {'query_id': row['sample_id'], 'text': row['input']['text'],
            'query_type': 'answerable', 'relevant_faq_ids': row['labels']['business_targets'],
            'candidate_faq_ids': [], 'source_group': row['split_group'],
            'human_reviewed': True, 'source': 'v033_reviewed',
            'authorship': 'AI-generated synthetic', 'eligible_for_independent_test': False}


def normalized(text):
    return re.sub(r'[\W_]', '', text)


def check_disjoint(train, held_out):
    for field, transform in [('text', normalized), ('source_group', str), ('query_id', str)]:
        left = {transform(r[field]) for r in train}
        right = {transform(r[field]) for r in held_out}
        if left & right:
            raise ValueError(f'Training/validation overlap in {field}: {sorted(left & right)}')


def main():
    if OUT.exists():
        raise SystemExit('Refusing to overwrite prepared data; create a versioned revision.')
    freeze = verify_freeze()
    source = ROOT / 'data/v033_reviewed/single_question_splits'
    new_train = [convert(r) for r in read_jsonl(source / 'train_query_candidates.jsonl')]
    policy = read_jsonl(source / 'validation_candidates.jsonl')
    val = [convert(r) for r in policy if r['labels']['action'] == 'answer']
    replay = [r for r in read_jsonl(ROOT / 'data/train.jsonl') if not r.get('augmented')]
    replay = [{**r, 'query_id': 'replay_' + r['query_id'], 'source': 'v02_train_root',
               'eligible_for_independent_test': False} for r in replay]
    train = new_train + replay
    retention = read_jsonl(ROOT / 'data/val.jsonl')
    check_disjoint(train, val + retention)
    check_disjoint(new_train, [{'query_id': r['sample_id'], 'text': r['input']['text'],
                               'source_group': r['split_group']} for r in policy])
    kb = json.loads((ROOT / 'data/v033_reviewed/knowledge_base.json').read_text())
    ids = sorted(r['faq_id'] for r in kb)
    assert len(new_train) == 139 and len(replay) == 160 and len(val) == 35
    assert {r['relevant_faq_ids'][0] for r in new_train} == set(ids)
    rng = random.Random(42)
    pairs = []
    for r in train:
        positive = r['relevant_faq_ids'][0]
        exclude = set(r['relevant_faq_ids'])
        for pair in EXCLUDED_PAIRS:
            if positive in pair:
                exclude |= pair
        negative = rng.sample([i for i in ids if i not in exclude], 3)
        pairs.append({'query_id': r['query_id'], 'query': r['text'], 'positive_id': positive,
                      'negative_ids': negative, 'negative_review': 'generated_random_with_known_overlap_exclusion',
                      'negative_human_reviewed': False})
    OUT.mkdir()
    dump(OUT / 'knowledge_base.json', kb)
    for name, rows in [('train', train), ('pairs', pairs), ('val_retrieval', val),
                       ('val_retention', retention), ('val_policy', policy)]:
        rows_out(OUT / (name + '.jsonl'), rows)
    sources = [source / 'train_query_candidates.jsonl', source / 'validation_candidates.jsonl',
               ROOT / 'data/train.jsonl', ROOT / 'data/val.jsonl', ROOT / 'data/v033_reviewed/knowledge_base.json']
    manifest = {
        'version': 'single-adaptation-v1', 'purpose': 'development pilot; not independent evaluation',
        'counts': {'new_reviewed_train': 139, 'old_ai_reviewed_replay': 160, 'train': 299,
                   'retrieval_val': 35, 'retention_val': 104, 'mixed_policy_val': 69, 'faq': 80},
        'negative_sampling': {'seed': 42, 'count': 3, 'method': 'random, no in-batch negatives',
                              'excluded_pairs': [sorted(p) for p in EXCLUDED_PAIRS],
                              'human_reviewed': False},
        'source_sha256': {str(p.relative_to(ROOT)): sha(p) for p in sources},
        'source_v02_freeze': freeze,
        'sha256': {p.name: sha(p) for p in sorted(OUT.iterdir())},
        'independent_test': False, 'test_included': False,
        'supplement_40_included': False,
        'known_group_and_normalized_text_overlap': False,
        'limitations': ['All data are AI authored and have been exposed in development.',
                       'Old replay rows keep their AI-only review status.',
                       'Known grouping does not prove source or semantic independence.',
                       '35 answerable development rows select the checkpoint; old validation guards retention.',
                       'Neither old final test nor new 40 supplemental queries participates in training/selection.']}
    dump(OUT / 'manifest.json', manifest)
    print(json.dumps(manifest['counts']))


if __name__ == '__main__':
    main()
