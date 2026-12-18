"""Evaluate conversations by replaying user turns through the application.
Gold assistant turns/slots/FAQ targets never enter the runtime. No parameter tuning.
"""

import argparse
import copy
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from faq.customer import Customer
from faq.evaluate import inspect_result, diagnose, summarize_dialogues
from faq.retrieval import VerifiedRetriever, load_protocol


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class CachedBase:
    """Memoize identical stateless text calls, preserving frozen decisions."""

    def __init__(self, base):
        self.base = base
        self.cache = {}

    def status(self):
        return self.base.status()

    def rank(self, text):
        return self.base.rank(text)

    def ask(self, text):
        if text not in self.cache:
            self.cache[text] = self.base.ask(text)
        return copy.deepcopy(self.cache[text])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", default="data/evaluation/main")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument(
        "--retrieval-protocol", default="configs/single_adapt_protocol.json"
    )
    args = parser.parse_args()
    runtime_path = ROOT / "faq/customer.py"
    data = ROOT / args.data_dir / "samples.jsonl"
    rows = [json.loads(x) for x in data.read_text(encoding="utf-8").splitlines()]
    manifest = json.loads((data.parent / "manifest.json").read_text(encoding="utf-8"))
    if sha(data) != manifest["derived_sha256"] or len(rows) != manifest["sample_count"]:
        raise ValueError("Released development data changed")
    # Historical source hashes document provenance; the released samples are
    # complete evaluation inputs, independent of archived review snapshots.
    binding = load_protocol(ROOT / args.retrieval_protocol)
    model = ROOT / binding["model_path"]
    out = ROOT / args.output_dir
    if (out / "summary.json").exists():
        raise SystemExit("Use a new output directory; preserve prior results")
    out.mkdir(parents=True, exist_ok=True)
    protocol = {
        "purpose": "development diagnosis, not independent test or model selection",
        "retrieval_protocol": args.retrieval_protocol,
        "retrieval_protocol_sha256": sha(ROOT / args.retrieval_protocol),
        "base_protocol_sha256": (
            sha(ROOT / binding["base_protocol"]) if "base_protocol" in binding else None
        ),
        "data_sha256": sha(data),
        "source_sha256": manifest["source_sha256"],
        "model_sha256": sha(model / "model.safetensors"),
        "runtime_sha256": sha(runtime_path),
        "runtime_path": runtime_path.relative_to(ROOT).as_posix(),
        "multi_sha256": (
            sha(ROOT / "faq/multi.py") if (ROOT / "faq/multi.py").exists() else None
        ),
        "retriever_implementation_sha256": sha(ROOT / "faq/retrieval.py"),
        "neural_implementation_sha256": sha(ROOT / "faq/neural.py"),
        "evaluation_sha256": sha(ROOT / "faq/evaluate.py"),
        "rules_sha256": sha(ROOT / "faq/customer_rules.py"),
        "script_sha256": sha(Path(__file__)),
        "context_protocol": "Replay all prior user turns with actual runtime responses; never inject gold assistant text, slots or target IDs. Reset each sample. Correlated rows are not independent.",
        "grading": "FAQ ID exact set match; clarification route proxy only; social/boundary wording requires review. No overall accuracy.",
        "split": "development_unsplit",
        "device": "cpu",
        "training": False,
    }
    (out / "protocol.json").write_text(
        json.dumps(protocol, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    base = CachedBase(VerifiedRetriever(ROOT / args.retrieval_protocol))
    engine = Customer(base)
    results = []
    for n, row in enumerate(rows, 1):
        engine.sessions.clear()
        session = None
        trace = []
        for turn in row["input"]["context"]:
            if turn["role"] == "user":
                response = engine.ask(turn["content"], session=session)
                session = response["session"]
                trace.append(
                    {
                        "user": turn["content"],
                        "actual_response": inspect_result(response, engine),
                    }
                )
        response = engine.ask(row["input"]["text"], session=session)
        predicted = inspect_result(response, engine)
        raw = None
        if not row["input"]["context"] and row["labels"]["action"] == "answer":
            raw = (
                base.rank(row["input"]["text"])["ranked_ids"][0]
                in row["labels"]["business_targets"]
            )
        results.append(
            {
                "sample_id": row["sample_id"],
                "source_dataset": row["source_dataset"],
                "source_human_reviewed": row["source_human_reviewed"],
                "split_group": row["split_group"],
                "scenario_group": row["original"].get(
                    "scenario_group", row["original"].get("focus", "unspecified")
                ),
                "has_context": bool(row["input"]["context"]),
                "text": row["input"]["text"],
                "expected_action": row["labels"]["action"],
                "expected_faq_ids": row["labels"]["business_targets"],
                "prediction": predicted,
                "prior_runtime_trace": trace,
                "raw_retrieval_top1_match": raw,
                **diagnose(row["labels"], predicted),
            }
        )
        if n % 50 == 0:
            print(f"Processed {n}/{len(rows)}", flush=True)
    summary = {
        "caveat": "Development diagnostics; human review does not make AI-authored development data an independent test set.",
        "review_counts": {
            "human_reviewed": sum(r["source_human_reviewed"] for r in results),
            "not_fully_human_reviewed": sum(
                not r["source_human_reviewed"] for r in results
            ),
        },
        "all": summarize_dialogues(results),
        "by_source": {
            s: summarize_dialogues([r for r in results if r["source_dataset"] == s])
            for s in manifest["source_sha256"]
        },
        "by_context": {
            str(v): summarize_dialogues([r for r in results if r["has_context"] == v])
            for v in [False, True]
        },
        "by_scenario": {
            s: summarize_dialogues([r for r in results if r["scenario_group"] == s])
            for s in sorted({r["scenario_group"] for r in results})
        },
    }
    (out / "predictions.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in results),
        encoding="utf-8",
    )
    (out / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    assert sha(data) == protocol["data_sha256"]
    assert sha(runtime_path) == protocol["runtime_sha256"]
    print(json.dumps(summary["all"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
