import json
import tempfile
import unittest
from pathlib import Path
from faq.core import ROOT, TfidfRetriever, normalize
from faq.dataset import load_split
from faq.retrieval import VerifiedRetriever


def load_data():
    return load_split("train")


class RetrievalTests(unittest.TestCase):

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
                self.assertEqual(
                    model.search(row["question"], 1)[0]["faq_id"], row["faq_id"]
                )

    def test_negation_is_preserved(self):
        self.assertNotEqual(normalize("已经发货"), normalize("还没发货"))
        self.assertIn("不", normalize("不需要退货"))


class ModelBindingTests(unittest.TestCase):

    def test_missing_model_fingerprint_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "protocol.json"
            p.write_text(
                json.dumps(
                    {
                        "model_path": "models/example",
                        "knowledge_base": "data/example.json",
                        "sha256": {},
                    }
                )
            )
            with self.assertRaisesRegex(ValueError, "bind all"):
                VerifiedRetriever(p)

    def test_changed_model_rejected_before_loading(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "protocol.json"
            protocol = json.loads(
                (ROOT / "configs/single_adapt_protocol.json").read_text()
            )
            protocol["sha256"][protocol["model_path"] + "/model.safetensors"] = "0" * 64
            p.write_text(json.dumps(protocol))
            with self.assertRaisesRegex(ValueError, "fingerprint mismatch"):
                VerifiedRetriever(p)
