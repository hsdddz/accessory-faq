import copy
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from faq.core import ROOT, validate
from faq.dataset import audit, load_split
from training.data_validation import check_disjoint, EXCLUDED_PAIRS
from training.adapt_single import load_inputs, sha


def load_data():
    return load_split("train")


class DatasetTests(unittest.TestCase):

    def test_frozen_data_integrity(self):
        self.assertEqual(audit()["errors"], [])

    def test_sealed_test_not_accessible_by_default(self):
        with self.assertRaises(ValueError):
            load_split("test")

    def test_train_has_only_answerable_queries(self):
        _, rows = load_split("train")
        self.assertEqual({r["query_type"] for r in rows}, {"answerable"})
        self.assertTrue(all((r["human_reviewed"] is True for r in rows)))

    def test_training_variants_align(self):
        self.assertTrue((ROOT / "data/baseline/training_manifest.json").is_file())
        from faq.dataset import read_jsonl

        a = read_jsonl(ROOT / "data/baseline/training_random.jsonl")
        b = read_jsonl(ROOT / "data/baseline/training_hard.jsonl")
        self.assertEqual(len(a), len(b))
        for x, y in zip(a, b):
            self.assertEqual(
                (x["query_id"], x["query"], x["positive_id"]),
                (y["query_id"], y["query"], y["positive_id"]),
            )
            for r in (x, y):
                self.assertEqual(len(set(r["negative_ids"])), 3)
                self.assertNotIn(r["positive_id"], r["negative_ids"])


class DataValidationTests(unittest.TestCase):

    def test_bad_reference_rejected(self):
        kb, queries = load_data()
        bad = copy.deepcopy(queries[:1])
        bad[0]["relevant_faq_ids"] = ["missing"]
        self.assertTrue(any(("unknown FAQ" in e for e in validate(kb, bad))))

    def test_same_source_cannot_cross_formal_splits(self):
        kb, queries = load_data()
        pair = copy.deepcopy(queries[:2])
        for row, split in zip(pair, ["train", "test"]):
            row.update(
                split=split, review_status="reviewed", source_group="shared_source"
            )
        self.assertTrue(any(("crosses formal splits" in e for e in validate(kb, pair))))

    def test_unreviewed_query_cannot_be_test(self):
        kb, queries = load_data()
        row = copy.deepcopy(queries[:1])
        row[0]["split"] = "test"
        row[0]["review_status"] = "pending"
        self.assertTrue(any(("requires review" in e for e in validate(kb, row))))

    def test_duplicate_question_rejected(self):
        kb, queries = load_data()
        duplicate = copy.deepcopy(kb[0])
        duplicate["faq_id"] = "another"
        self.assertTrue(
            any(
                (
                    "Duplicate FAQ question" in e
                    for e in validate(kb + [duplicate], queries)
                )
            )
        )


class TrainingInputTests(unittest.TestCase):

    def test_text_and_group_leakage_are_rejected(self):
        train = [{"query_id": "t", "text": "什么时候发货？", "source_group": "g1"}]
        for val in [
            {"query_id": "v", "text": "什么时候发货", "source_group": "g2"},
            {"query_id": "v", "text": "另一种表达", "source_group": "g1"},
        ]:
            with self.assertRaises(ValueError):
                check_disjoint(train, [val])

    def test_prepared_inputs_and_false_negative_exclusion(self):
        cfg = json.loads(
            (ROOT / "configs/adapt_single.json").read_text(encoding="utf-8")
        )
        _, kb, pairs, val, retention = load_inputs(
            ROOT / "data/adaptation", ROOT / "models/baseline", cfg
        )
        self.assertEqual(
            (len(kb), len(pairs), len(val), len(retention)), (80, 299, 35, 104)
        )
        for row in pairs:
            for excluded in EXCLUDED_PAIRS:
                if row["positive_id"] in excluded:
                    self.assertFalse(set(row["negative_ids"]) & excluded)

    def test_modified_data_and_wrong_initial_model_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / "data"
            model = root / "model"
            model.mkdir()
            (model / "model.safetensors").write_bytes(
                b"weight stub for integrity checks only"
            )
            cfg = json.loads(
                (ROOT / "configs/adapt_single.json").read_text(encoding="utf-8")
            )
            shutil.copytree(ROOT / "data/adaptation", data)
            with self.assertRaisesRegex(ValueError, "Initial weights"):
                load_inputs(data, model, cfg)
            cfg["expected_initial_weights_sha256"] = sha(model / "model.safetensors")
            with (data / "pairs.jsonl").open("a", encoding="utf-8") as f:
                f.write("\n")
            with self.assertRaisesRegex(ValueError, "Prepared data changed"):
                load_inputs(data, model, cfg)
