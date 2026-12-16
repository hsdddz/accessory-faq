"""Verified FAQ retrieval, optional reranking, and answer selection."""

import hashlib
import json
import time
from pathlib import Path
from .core import ROOT
from .policy import decide


def load_protocol(path):
    cfg = json.loads(Path(path).read_text())
    if "base_protocol" in cfg:
        base = json.loads((ROOT / cfg["base_protocol"]).read_text())
        cfg = {**base, **cfg, "sha256": {**base["sha256"], **cfg["sha256"]}}
    return cfg


class VerifiedRetriever:
    def __init__(self, protocol_path):
        cfg = load_protocol(protocol_path)
        self.protocol = cfg
        required = [
            cfg["model_path"] + "/" + name
            for name in [
                "model.safetensors",
                "config.json",
                "tokenizer.json",
                "tokenizer_config.json",
                "special_tokens_map.json",
                "vocab.txt",
            ]
        ]
        required.append(cfg["knowledge_base"])
        rerank = cfg.get("reranker")
        if rerank:
            required.extend(
                rerank["model_path"] + "/" + name
                for name in [
                    "model.safetensors",
                    "config.json",
                    "tokenizer.json",
                    "tokenizer_config.json",
                    "special_tokens_map.json",
                ]
            )
            if (
                not 0 < rerank["weight"] <= 1
                or rerank["top_k"] < 2
                or rerank["template"] != "question_conditions_answer"
                or not rerank["preserve_baseline_answers"]
            ):
                raise ValueError("Invalid reranking configuration")
        if not all(name in cfg["sha256"] for name in required):
            raise ValueError(
                "Protocol must bind all model, tokenizer and knowledge files"
            )
        for policy in [cfg["policy"]] + ([rerank["policy"]] if rerank else []):
            if any(not 0 <= policy[key] <= 1 for key in ["threshold", "margin"]):
                raise ValueError("Invalid retrieval policy")
        for name, digest in cfg["sha256"].items():
            path = ROOT / name
            if not path.exists():
                raise ValueError(
                    f"Missing model file: {name}. For the optional model, run python -m faq.neural --download-reranker"
                )
            with path.open("rb") as stream:
                actual = hashlib.file_digest(stream, "sha256").hexdigest()
            if actual != digest:
                raise ValueError("Retriever protocol fingerprint mismatch: " + name)
        self.mode = "live"
        self.kb = json.loads((ROOT / cfg["knowledge_base"]).read_text())
        self.by_id = {r["faq_id"]: r for r in self.kb}
        from .neural import Encoder, Reranker
        import torch

        torch.set_num_threads(4)
        self.encoder = Encoder(ROOT / cfg["model_path"], "cpu")
        self.docs = self.encoder.encode([r["question"] for r in self.kb])
        self.reranker = (
            Reranker(ROOT / rerank["model_path"], rerank["max_length"])
            if rerank
            else None
        )

    def status(self):
        return {
            "mode": self.mode,
            "model": self.protocol["name"],
            **self.protocol["policy"],
            "faq_count": len(self.kb),
            "reranking": self.reranker is not None,
            "trained_on_v03": True,
            "independent_test": False,
        }

    def examples(self):
        return []

    def encoder_rank(self, text):
        scores = (self.encoder.encode([text]) @ self.docs.T)[0].tolist()
        order = sorted(
            range(len(self.kb)), key=lambda i: (-scores[i], self.kb[i]["faq_id"])
        )
        return {
            "ranked_ids": [self.kb[i]["faq_id"] for i in order],
            "scores": [scores[i] for i in order],
        }

    def rerank(self, text, row):
        cfg = self.protocol["reranker"]
        ids = row["ranked_ids"][: cfg["top_k"]]
        neural = self.reranker.score(text, [self.by_id[fid] for fid in ids])
        scores = [
            (1 - cfg["weight"]) * old + cfg["weight"] * new
            for old, new in zip(row["scores"], neural)
        ]
        order = sorted(range(len(ids)), key=lambda i: (-scores[i], ids[i]))
        return {
            "ranked_ids": [ids[i] for i in order],
            "scores": [scores[i] for i in order],
        }

    def rank(self, text):
        """Ranking before the response policy; reranked results contain top-k only."""
        row = self.encoder_rank(text)
        return self.rerank(text, row) if self.reranker else row

    def ask(self, text, choice=None):
        if not isinstance(text, str) or not text.strip() or len(text) > 500:
            raise ValueError("请输入1至500字的问题。")
        text = text.strip()
        start = time.perf_counter()
        row = self.encoder_rank(text)
        policy = self.protocol["policy"]
        decision = decide(row, policy["threshold"], policy["margin"])
        method = "encoder"
        # Preserve every original direct answer, regardless of reranker preference.
        if self.reranker and decision["action"] != "answer":
            row = self.rerank(text, row)
            policy = self.protocol["reranker"]["policy"]
            decision = decide(row, policy["threshold"], policy["margin"])
            method = "reranked"
        action = decision["action"]
        result = {
            "action": action,
            "mode": self.mode,
            "candidates": [],
            "answer": None,
            "scores": row["scores"][:3],
            "top_ids": row["ranked_ids"][:3],
            "retrieval_method": method,
            "elapsed_ms": round((time.perf_counter() - start) * 1000, 2),
        }
        if choice is not None:
            if action != "clarify" or choice not in decision["ids"]:
                raise ValueError("只能选择本次澄清提供的候选问题。")
            result.update(action="chosen", answer=self.by_id[choice])
        elif action == "answer":
            result["answer"] = self.by_id[decision["ids"][0]]
        elif action == "clarify":
            result["candidates"] = [
                {"faq_id": f, "question": self.by_id[f]["question"]}
                for f in decision["ids"]
            ]
        return result
