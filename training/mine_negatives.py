"""Mine training queries only, constrained to a reviewed distinct-intent pool."""

import hashlib
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from faq.dataset import load_split, read_jsonl, verify_freeze
from training.data_validation import EXCLUDED_PAIRS


def main():
    kb, train = load_split("train")
    report = json.loads(
        (ROOT / "results/baseline/bge_train.json").read_text(encoding="utf-8")
    )
    freeze = verify_freeze()
    compatible = [freeze]
    revision = freeze.get("review_revision", {})
    if revision.get("previous_freeze"):
        compatible.append(revision["previous_freeze"])
    if report["split"] != "train" or report["data_freeze"] not in compatible:
        raise ValueError("Mining report must use the frozen training content")
    existing = {}
    for variant in ("random", "hard"):
        path = ROOT / f"data/baseline/training_{variant}.jsonl"
        existing[variant] = (
            {row["query_id"]: row for row in read_jsonl(path)} if path.exists() else {}
        )

    def retain_review(variant, row):
        previous = existing[variant].get(row["query_id"], {})
        fields = (
            "query_id",
            "query",
            "positive_id",
            "source_group",
            "negative_ids",
            "strategy",
        )
        if all(previous.get(key) == row[key] for key in fields) and previous.get(
            "human_reviewed"
        ):
            return previous
        return {**row, "review_status": "pending_human_review", "human_reviewed": False}

    predictions = {r["query_id"]: r for r in report["predictions"]}
    by_id = {r["faq_id"]: r for r in kb}
    ids = sorted(by_id)
    # The general split-shipment answer and the mixed stock/preorder answer can
    # overlap: never use them as mutual negatives. Other same-category entries
    # were written as distinct condition/action intents in the synthetic catalog.
    overlaps = {frozenset(pair) for pair in EXCLUDED_PAIRS}
    random_rows = []
    hard_rows = []
    for q in train:
        positives = set(q["relevant_faq_ids"])
        positive = q["relevant_faq_ids"][0]
        pool = [
            fid
            for fid in ids
            if fid not in positives and frozenset((positive, fid)) not in overlaps
        ]
        rng = random.Random("faq-v02:" + q["source_group"])
        rand = rng.sample(pool, 3)
        approved = {
            fid for fid in pool if by_id[fid]["category"] == by_id[positive]["category"]
        }
        pred = predictions[q["query_id"]]
        if pred["text"] != q["text"]:
            raise ValueError("Query text mismatch")
        hard = [fid for fid in pred["ranked_ids"] if fid in approved][:3]
        if len(hard) != 3:
            raise ValueError("Not enough distinct approved negatives")
        common = dict(
            query_id=q["query_id"],
            query=q["text"],
            positive_id=positive,
            source_group=q["source_group"],
        )
        random_rows.append(
            retain_review(
                "random",
                {
                    **common,
                    "negative_ids": rand,
                    "strategy": "uniform_random_valid_ids",
                },
            )
        )
        hard_rows.append(
            retain_review(
                "hard",
                {
                    **common,
                    "negative_ids": hard,
                    "strategy": "original_bge_top3_within_distinct_same_category_pool",
                },
            )
        )
    for name, rows in (("random", random_rows), ("hard", hard_rows)):
        (ROOT / f"data/baseline/training_{name}.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
            encoding="utf-8",
            newline="\n",
        )
    names = ["training_random.jsonl", "training_hard.jsonl"]
    provenance = json.loads(
        (ROOT / "models/base/provenance.json").read_text(encoding="utf-8")
    )
    pairs = random_rows + hard_rows
    reviewed = all(row["human_reviewed"] for row in pairs)
    manifest = {
        "data_freeze": verify_freeze(),
        "mining_model_revision": provenance["revision"],
        "negative_count": 3,
        "train_rows": len(train),
        "unique_train_roots": len({q["source_group"] for q in train}),
        "source": "train only; no val/test mining",
        "hard_strategy": "BGE ranked within same category, explicit potentially overlapping FAQ pair excluded",
        "review": (
            "Human review completed for published query and candidate pairs"
            if reviewed
            else "New or changed pairs require human review"
        ),
        "sha256": {
            name: hashlib.sha256(
                (ROOT / "data/baseline" / name).read_bytes()
            ).hexdigest()
            for name in names
        },
    }
    manifest["human_reviewed"] = reviewed
    if reviewed:
        for key in ("human_reviewer", "review_confirmation_date"):
            values = {row.get(key) for row in pairs}
            if len(values) == 1 and None not in values:
                manifest[key] = values.pop()
    (ROOT / "data/baseline/training_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(
        json.dumps(
            {
                "random_rows": len(random_rows),
                "hard_rows": len(hard_rows),
                "negatives_per_row": 3,
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
