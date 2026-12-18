import hashlib
import json
from collections import Counter
from .core import ROOT, validate, normalize


def read_jsonl(path):
    return [
        json.loads(s)
        for s in path.read_text(encoding="utf-8").splitlines()
        if s.strip()
    ]


def verify_freeze():
    spec = json.loads((ROOT / "data/baseline/freeze.json").read_text(encoding="utf-8"))
    for name, expected in spec["sha256"].items():
        got = hashlib.sha256((ROOT / "data/baseline" / name).read_bytes()).hexdigest()
        if got != expected:
            raise ValueError(
                f"Frozen file changed: {name}; create a documented data revision"
            )
    return spec


def load_split(split, allow_test=False):
    if split not in {"train", "val", "test"}:
        raise ValueError("Unknown split")
    if split == "test" and not allow_test:
        raise ValueError("Sealed test: only evaluate after final configuration freeze")
    verify_freeze()
    kb = json.loads(
        (ROOT / "data/baseline/knowledge_base.json").read_text(encoding="utf-8")
    )
    return kb, read_jsonl(ROOT / f"data/baseline/{split}.jsonl")


def audit():
    freeze = verify_freeze()
    kb = json.loads(
        (ROOT / "data/baseline/knowledge_base.json").read_text(encoding="utf-8")
    )
    splits = {
        s: read_jsonl(ROOT / f"data/baseline/{s}.jsonl")
        for s in ("train", "val", "test")
    }
    errors = validate(kb, [r for rows in splits.values() for r in rows])
    # Remove known train-only augmentation to catch cross-split copies.
    seen = {}
    for split, rows in splits.items():
        for r in rows:
            key = normalize(r["text"].removeprefix("客服你好，"))
            if key in seen and seen[key] != split:
                errors.append("Normalized query copied across splits")
            seen[key] = split
    return {
        "data_version": freeze["version"],
        "errors": errors,
        "faq_count": len(kb),
        "split_counts": {
            s: dict(Counter(r["query_type"] for r in rows))
            for s, rows in splits.items()
        },
        "test_access": "schema/hash checks only; no test retrieval run",
        "human_independence": False,
    }


if __name__ == "__main__":
    result = audit()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(bool(result["errors"]))
