import json
import tempfile
import unittest
from unittest.mock import Mock, patch
import hashlib
import io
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
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "bind all"):
                VerifiedRetriever(p)

    def test_changed_model_rejected_before_loading(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "protocol.json"
            protocol = json.loads(
                (ROOT / "configs/single_adapt_protocol.json").read_text(
                    encoding="utf-8"
                )
            )
            protocol["sha256"][protocol["model_path"] + "/model.safetensors"] = "0" * 64
            p.write_text(json.dumps(protocol), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "fingerprint mismatch"):
                VerifiedRetriever(p)


class RerankingPolicyTests(unittest.TestCase):
    def engine(self, scores, reranking=True):
        engine = VerifiedRetriever.__new__(VerifiedRetriever)
        engine.mode = "live"
        engine.kb = [{"faq_id": "a", "question": "A"}, {"faq_id": "b", "question": "B"}]
        engine.by_id = {row["faq_id"]: row for row in engine.kb}
        engine.encoder_rank = Mock(
            return_value={"ranked_ids": ["a", "b"], "scores": scores}
        )
        engine.protocol = {
            "policy": {"threshold": 0.5, "margin": 0.03},
            "reranker": {
                "weight": 0.5,
                "top_k": 10,
                "policy": {"threshold": 0.4, "margin": 0.03},
            },
        }
        engine.reranker = Mock() if reranking else None
        if reranking:
            engine.reranker.score.return_value = [0.1, 0.95]
        return engine

    def test_default_does_not_require_reranker(self):
        result = self.engine([0.48, 0.46], False).ask("问题")
        self.assertEqual(result["action"], "reject")
        self.assertEqual(result["retrieval_method"], "encoder")

    def test_original_answer_is_preserved_without_reranker_call(self):
        engine = self.engine([0.8, 0.4])
        result = engine.ask("问题")
        self.assertEqual(result["answer"]["faq_id"], "a")
        engine.reranker.score.assert_not_called()
        # Raw ranking can differ from the guarded answer decision.
        self.assertEqual(engine.rank("问题")["ranked_ids"][0], "b")

    def test_uncertain_query_can_be_reranked(self):
        result = self.engine([0.48, 0.46]).ask("问题")
        self.assertEqual(result["answer"]["faq_id"], "b")
        self.assertEqual(result["retrieval_method"], "reranked")

    def test_close_reranked_candidates_still_require_clarification(self):
        engine = self.engine([0.52, 0.51])
        engine.reranker.score.return_value = [0.6, 0.6]
        result = engine.ask("问题")
        self.assertEqual(result["action"], "clarify")
        self.assertIsNone(result["answer"])
        self.assertEqual([r["faq_id"] for r in result["candidates"]], ["a", "b"])

    def test_empty_query_does_not_invoke_models(self):
        engine = self.engine([0.8, 0.4])
        with self.assertRaises(ValueError):
            engine.ask(" ")
        engine.encoder_rank.assert_not_called()

    def test_missing_optional_model_binding_is_rejected(self):
        cfg = json.loads((ROOT / "configs/rerank.json").read_text(encoding="utf-8"))
        cfg["sha256"].pop("models/reranker/model.safetensors")
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / "protocol.json"
            p.write_text(json.dumps(cfg), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "bind all"):
                VerifiedRetriever(p)


class OptionalModelDownloadTests(unittest.TestCase):
    def prepare(self, directory, expected):
        root = Path(directory)
        (root / "configs").mkdir()
        (root / "models/reranker").mkdir(parents=True)
        (root / "third_party").mkdir()
        (root / "third_party/BGE_LICENSE").write_text("MIT", encoding="utf-8")
        cfg = {
            "model_source": {
                "repo_id": "BAAI/bge-reranker-base",
                "modelscope_revision": "fixed",
            },
            "reranker": {"model_path": "models/reranker"},
            "sha256": {
                "models/reranker/model.safetensors": hashlib.sha256(
                    expected
                ).hexdigest()
            },
        }
        (root / "configs/rerank.json").write_text(json.dumps(cfg), encoding="utf-8")
        return root, root / "models/reranker/model.safetensors"

    def test_resumed_download_must_match_full_checksum(self):
        from faq import neural

        with tempfile.TemporaryDirectory() as directory:
            root, target = self.prepare(directory, b"abcdef")
            partial = target.with_suffix(".safetensors.partial")
            partial.write_bytes(b"abc")
            response = io.BytesIO(b"def")
            response.status = 206
            response.headers = {"Content-Range": "bytes 3-5/6"}
            with (
                patch.object(neural, "ROOT", root),
                patch("urllib.request.urlopen", return_value=response) as request,
                patch("builtins.print"),
            ):
                neural.download_reranker()
            self.assertEqual(request.call_args.args[0].get_header("Range"), "bytes=3-")
            self.assertEqual(target.read_bytes(), b"abcdef")
            self.assertFalse(partial.exists())

    def test_corrupt_download_does_not_replace_existing_file(self):
        from faq import neural

        with tempfile.TemporaryDirectory() as directory:
            root, target = self.prepare(directory, b"expected")
            target.write_bytes(b"previous")
            response = io.BytesIO(b"corrupt")
            response.status = 200
            response.headers = {}
            with (
                patch.object(neural, "ROOT", root),
                patch("urllib.request.urlopen", return_value=response),
                patch("builtins.print"),
            ):
                with self.assertRaisesRegex(ValueError, "checksum mismatch"):
                    neural.download_reranker()
            self.assertEqual(target.read_bytes(), b"previous")
