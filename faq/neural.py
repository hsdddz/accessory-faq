import os
from pathlib import Path
from .core import ROOT

os.environ.setdefault("HF_HOME", str(ROOT / ".cache/huggingface"))
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
# Text retrieval uses PyTorch only. Avoid importing an unrelated TensorFlow
# installation from the user's shared Conda environment (it segfaults here).
os.environ["USE_TF"] = "0"
os.environ["USE_FLAX"] = "0"
import torch
from transformers import AutoModel, AutoTokenizer


def encode_grad(model, tokenizer, texts, device, max_length=128):
    batch = tokenizer(
        texts, padding=True, truncation=True, max_length=max_length, return_tensors="pt"
    ).to(device)
    hidden = model(**batch).last_hidden_state[:, 0]
    return torch.nn.functional.normalize(hidden, p=2, dim=1)


class Encoder:
    def __init__(self, path=None, device="cpu", max_length=128):
        self.path = Path(path) if path else ROOT / "models/base"
        self.device = device
        self.max_length = max_length
        self.tokenizer = AutoTokenizer.from_pretrained(self.path, local_files_only=True)
        self.model = (
            AutoModel.from_pretrained(self.path, local_files_only=True)
            .to(device)
            .eval()
        )

    def encode(self, texts, batch_size=16):
        results = []
        self.model.eval()
        with torch.inference_mode():
            for start in range(0, len(texts), batch_size):
                results.append(
                    encode_grad(
                        self.model,
                        self.tokenizer,
                        texts[start : start + batch_size],
                        self.device,
                        self.max_length,
                    ).cpu()
                )
        return (
            torch.cat(results)
            if results
            else torch.empty((0, self.model.config.hidden_size))
        )


def ranked_predictions(kb, queries, encoder):
    docs = encoder.encode([r["question"] for r in kb])
    query_vectors = encoder.encode([r["text"] for r in queries])
    matrix = (query_vectors @ docs.T).tolist()
    rows = []
    for query, scores in zip(queries, matrix):
        order = sorted(range(len(kb)), key=lambda i: (-scores[i], kb[i]["faq_id"]))
        rows.append(
            {
                "query_id": query["query_id"],
                "text": query["text"],
                "query_type": query["query_type"],
                "relevant_faq_ids": query["relevant_faq_ids"],
                "candidate_faq_ids": query["candidate_faq_ids"],
                "ranked_ids": [kb[i]["faq_id"] for i in order],
                "scores": [scores[i] for i in order],
            }
        )
    return rows


class Reranker:
    """CPU cross-encoder scoring; no weight updates or remote inference."""

    def __init__(self, path, max_length=256):
        from transformers import AutoModelForSequenceClassification

        self.tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True)
        self.model = AutoModelForSequenceClassification.from_pretrained(
            path, local_files_only=True
        ).eval()
        self.max_length = max_length

    def score(self, query, candidates):
        texts = [
            f"问题：{r['question']}\n适用条件：{r['conditions']}\n答案：{r['answer']}"
            for r in candidates
        ]
        batch = self.tokenizer(
            [query] * len(texts),
            texts,
            padding=True,
            truncation=True,
            max_length=self.max_length,
            return_tensors="pt",
        )
        with torch.inference_mode():
            return self.model(**batch).logits.reshape(-1).sigmoid().tolist()


def download_reranker(source="modelscope"):
    """Install the pinned optional model; verify every file before accepting it."""
    import hashlib
    import json
    import shutil
    import urllib.parse
    import urllib.request

    cfg = json.loads((ROOT / "configs/rerank.json").read_text())
    origin = cfg["model_source"]
    revision = origin[source + "_revision"]
    for relative, expected in cfg["sha256"].items():
        target = ROOT / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            with target.open("rb") as stream:
                complete = hashlib.file_digest(stream, "sha256").hexdigest() == expected
            if complete:
                print(f"Verified {relative}", flush=True)
                continue
        filename = target.name
        if source == "huggingface":
            url = f"https://huggingface.co/{origin['repo_id']}/resolve/{revision}/{filename}"
        else:
            query = urllib.parse.urlencode({"Revision": revision, "FilePath": filename})
            url = (
                f"https://modelscope.cn/api/v1/models/{origin['repo_id']}/repo?{query}"
            )
        partial = target.with_suffix(target.suffix + ".partial")
        offset = partial.stat().st_size if partial.exists() else 0
        request = urllib.request.Request(
            url, headers={"Range": f"bytes={offset}-"} if offset else {}
        )
        print(f"Downloading {relative}", flush=True)
        with urllib.request.urlopen(request, timeout=60) as response:
            resume = offset and response.status == 206
            if resume and not response.headers.get("Content-Range", "").startswith(
                f"bytes {offset}-"
            ):
                raise ValueError("Unexpected model download range")
            with partial.open("ab" if resume else "wb") as output:
                shutil.copyfileobj(response, output, length=1024 * 1024)
        with partial.open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if actual != expected:
            partial.unlink()
            raise ValueError(f"Model checksum mismatch: {relative}; retry installation")
        partial.replace(target)
    shutil.copy2(
        ROOT / "third_party/BGE_LICENSE",
        ROOT / cfg["reranker"]["model_path"] / "LICENSE",
    )
    print(
        "Optional reranker ready. Start with: python -m faq.customer --rerank",
        flush=True,
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Install the optional pretrained reranker."
    )
    parser.add_argument("--download-reranker", action="store_true", required=True)
    parser.add_argument(
        "--source", choices=["modelscope", "huggingface"], default="modelscope"
    )
    download_reranker(parser.parse_args().source)
