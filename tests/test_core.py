import copy
import unittest

from faq.core import TfidfRetriever, normalize, rank_metrics, validate
from faq.dataset import load_split


def load_data():
    return load_split('train')


class CoreTests(unittest.TestCase):
    def test_empty_query_has_no_arbitrary_answer(self):
        kb, _ = load_data()
        self.assertEqual(TfidfRetriever(kb).search("   "), [])

    def test_query_does_not_change_vocabulary(self):
        kb, _ = load_data()
        model = TfidfRetriever(kb)
        before = dict(model.idf)
        model.search("从未出现的测试表述abcdefg")
        self.assertEqual(model.idf, before)

    def test_exact_canonical_queries_retrieve_themselves(self):
        kb, _ = load_data()
        model = TfidfRetriever(kb)
        for row in kb:
            with self.subTest(faq_id=row["faq_id"]):
                self.assertEqual(model.search(row["question"], 1)[0]["faq_id"], row["faq_id"])

    def test_negation_is_preserved(self):
        self.assertNotEqual(normalize("已经发货"), normalize("还没发货"))
        self.assertIn("不", normalize("不需要退货"))

    def test_multi_positive_recall_is_not_hit_rate(self):
        result = rank_metrics(["wrong", "a", "other"], ["a", "b"])
        self.assertEqual(result["recall@3"], 0.5)
        self.assertEqual(result["hit@3"], 1)
        self.assertEqual(result["mrr"], 0.5)

    def test_bad_reference_rejected(self):
        kb, queries = load_data()
        bad = copy.deepcopy(queries[:1])
        bad[0]["relevant_faq_ids"] = ["missing"]
        self.assertTrue(any("unknown FAQ" in e for e in validate(kb, bad)))

    def test_same_source_cannot_cross_formal_splits(self):
        kb, queries = load_data()
        pair = copy.deepcopy(queries[:2])
        for row, split in zip(pair, ["train", "test"]):
            row.update(split=split, review_status="reviewed", source_group='shared_source')
        self.assertTrue(any("crosses formal splits" in e for e in validate(kb, pair)))

    def test_unreviewed_query_cannot_be_test(self):
        kb, queries = load_data()
        row = copy.deepcopy(queries[:1])
        row[0]["split"] = "test"
        row[0]["review_status"] = "pending"
        self.assertTrue(any("requires review" in e for e in validate(kb, row)))

    def test_duplicate_question_rejected(self):
        kb, queries = load_data()
        duplicate = copy.deepcopy(kb[0])
        duplicate["faq_id"] = "another"
        self.assertTrue(any("Duplicate FAQ question" in e for e in validate(kb+[duplicate], queries)))


if __name__ == "__main__":
    unittest.main()
