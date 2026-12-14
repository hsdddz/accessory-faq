import json
import shutil
import tempfile
import unittest
from pathlib import Path

from faq.core import ROOT
from data_tools.prepare_single_adaptation import check_disjoint, EXCLUDED_PAIRS
from training.adapt_single import load_inputs, should_select, sha


class AdaptationTests(unittest.TestCase):
    def test_selection_rejects_retention_regression_and_ties(self):
        def metrics(mrr, old):
            return {'new_validation': {'metrics': {'mrr': mrr}}, 'old_validation': {'metrics': {'top1': old}}}
        self.assertFalse(should_select(metrics(.9, .79), .8, .8))
        self.assertFalse(should_select(metrics(.8, .9), .8, .8))
        self.assertFalse(should_select(metrics(.7, .9), .8, .8))
        self.assertTrue(should_select(metrics(.9, .8), .8, .8))

    def test_text_and_group_leakage_are_rejected(self):
        train = [{'query_id': 't', 'text': '什么时候发货？', 'source_group': 'g1'}]
        for val in [{'query_id': 'v', 'text': '什么时候发货', 'source_group': 'g2'},
                    {'query_id': 'v', 'text': '另一种表达', 'source_group': 'g1'}]:
            with self.assertRaises(ValueError):
                check_disjoint(train, [val])

    def test_prepared_inputs_and_false_negative_exclusion(self):
        cfg = json.loads((ROOT / 'configs/adapt_single.json').read_text())
        _, kb, pairs, val, retention = load_inputs(ROOT / 'data/single_adaptation_v1', ROOT / 'models/faq-random-seed42', cfg)
        self.assertEqual((len(kb), len(pairs), len(val), len(retention)), (80, 299, 35, 104))
        for row in pairs:
            for excluded in EXCLUDED_PAIRS:
                if row['positive_id'] in excluded:
                    self.assertFalse(set(row['negative_ids']) & excluded)

    def test_modified_data_and_wrong_initial_model_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / 'data'
            model = root / 'model'
            model.mkdir()
            (model / 'model.safetensors').write_bytes(b'weight stub for integrity checks only')
            cfg = json.loads((ROOT / 'configs/adapt_single.json').read_text())
            shutil.copytree(ROOT / 'data/single_adaptation_v1', data)
            with self.assertRaisesRegex(ValueError, 'Initial weights'):
                load_inputs(data, model, cfg)
            cfg['expected_initial_weights_sha256'] = sha(model / 'model.safetensors')
            with (data / 'pairs.jsonl').open('a') as f:
                f.write('\n')
            with self.assertRaisesRegex(ValueError, 'Prepared data changed'):
                load_inputs(data, model, cfg)


if __name__ == '__main__':
    unittest.main()
