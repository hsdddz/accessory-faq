import argparse
import hashlib
import json
import platform
import sys
from collections import Counter
from datetime import datetime, timezone

from .core import ROOT, TfidfRetriever, load_data, rank_metrics, validate


def main():
    parser = argparse.ArgumentParser(description="FAQ draft-stage experiment tools")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("validate")
    sub.add_parser("smoke")
    search = sub.add_parser("search")
    search.add_argument("text")
    search.add_argument("--top-k", type=int, default=3)
    args = parser.parse_args()
    kb, queries = load_data()
    errors = validate(kb, queries)
    if errors:
        print(json.dumps({"errors": errors}, ensure_ascii=False, indent=2))
        raise SystemExit(1)
    if args.command == "search":
        if args.top_k < 1:
            parser.error("--top-k must be positive")
        print(json.dumps({"mode": "candidates_only_no_decision_policy", "results": TfidfRetriever(kb).search(args.text, args.top_k)}, ensure_ascii=False, indent=2))
        return
    hashes = {name: hashlib.sha256((ROOT / "data" / name).read_bytes()).hexdigest() for name in ("knowledge_base.json", "queries_draft.jsonl")}
    report = {"stage": "draft_smoke_not_independent_evaluation", "created_at_utc": datetime.now(timezone.utc).isoformat(), "python": sys.version, "platform": platform.platform(), "data_sha256": hashes, "faq_count": len(kb), "categories": dict(Counter(row["category"] for row in kb)), "query_types": dict(Counter(row["query_type"] for row in queries)), "errors": errors, "limitations": ["AI-authored unreviewed draft; no formal train/val/test split", "No neural model training", "No semantic duplicate or factual policy verification", "No rejection/clarification classifier implemented"]}
    if args.command == "smoke":
        model = TfidfRetriever(kb)
        rows = []
        for query in queries:
            candidates = model.search(query["text"], max(5, len(kb)))
            row = {"query_id": query["query_id"], "text": query["text"], "query_type": query["query_type"], "relevant_faq_ids": query["relevant_faq_ids"], "top5": candidates[:5]}
            if query["query_type"] == "answerable":
                row["metrics"] = rank_metrics([r["faq_id"] for r in candidates], query["relevant_faq_ids"])
            rows.append(row)
        scored = [row for row in rows if "metrics" in row]
        report["draft_diagnostics_only"] = {key: sum(row["metrics"][key] for row in scored)/len(scored) for key in scored[0]["metrics"]} if scored else {}
        report["failure_ids"] = [r["query_id"] for r in scored if not r["metrics"]["top1"]]
        report["predictions"] = rows
    out = ROOT / "outputs"
    out.mkdir(exist_ok=True)
    path = out / (args.command + "_report.json")
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "predictions"}, ensure_ascii=False, indent=2))
    print(f"Saved: {path}")


if __name__ == "__main__":
    main()

