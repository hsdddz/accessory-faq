import argparse
import json
import platform
import re
import sys
import time
from collections import Counter, defaultdict
from .core import ROOT, TfidfRetriever, rank_metrics
from .dataset import load_split, verify_freeze


def summarize(rows, kb):
    by_id = {r["faq_id"]: r for r in kb}
    scored = []
    by_category = defaultdict(list)
    for r in rows:
        if r["query_type"] != "answerable":
            continue
        metrics = rank_metrics(r["ranked_ids"], r["relevant_faq_ids"])
        scored.append(metrics)
        by_category[by_id[r["relevant_faq_ids"][0]]["category"]].append(metrics["top1"])
    return {
        "answerable_n": len(scored),
        "metrics": (
            {k: sum(r[k] for r in scored) / len(scored) for k in scored[0]}
            if scored
            else {}
        ),
        "category_top1": {
            k: {"n": len(v), "accuracy": sum(v) / len(v)}
            for k, v in by_category.items()
        },
        "note": "Retrieval metrics exclude unanswerable and ambiguous questions; no decision policy evaluated",
    }


SLOT_NAMES = {
    "product": "product_type",
    "paid": "payment_status",
    "shipped": "shipping_status",
    "charged": "charged",
    "title": "invoice_title",
    "resolution": "desired_resolution",
    "stage": "refund_stage",
}


def inspect_result(result, engine):
    state = engine.sessions[result["session"]]
    answers = result.get("answers") or (
        [result["answer"]] if result.get("answer") else []
    )
    return {
        "action": result["action"],
        "route": result.get("route"),
        "faq_ids": [a["faq_id"] for a in answers],
        "response": result.get("message", "")
        + "".join("\n" + a["answer"] for a in answers),
        "candidate_labels": [c["question"] for c in result.get("candidates", [])],
        "candidate_faq_ids": (
            list(state["options"].values()) if state["pending"] == "faq" else []
        ),
        "pending_slot": SLOT_NAMES.get(state["pending"], state["pending"]),
        "top_ids": result.get("top_ids", []),
        "scores": result.get("scores", []),
    }


def diagnose(labels, predicted):
    expected = labels["action"]
    action = predicted["action"]
    flags = []
    target_match = None
    clarify_match = None
    if expected in ["answer", "answer_multiple"]:
        target_match = action in ["answer", "answer_multiple"] and set(
            predicted["faq_ids"]
        ) == set(labels["business_targets"])
        if not target_match:
            flags.append(
                "multiple_request_incomplete"
                if expected == "answer_multiple"
                else "answer_target_mismatch"
            )
    elif expected == "clarify":
        if action == "answer":
            flags.append("answered_without_required_clarification")
        # Structural routing proxy; does not grade the actual wording or all slots.
        clarify_match = action == "clarify" and (
            predicted["pending_slot"] in labels["missing_slots"]
            or (
                bool(labels["clarification_targets"])
                and set(labels["clarification_targets"])
                <= set(predicted["candidate_faq_ids"])
            )
        )
        if not clarify_match:
            flags.append("clarification_route_mismatch")
    else:
        # A message/rejection is not enough to prove social or boundary semantics.
        if action == "answer":
            flags.append("faq_answer_to_" + expected)
        elif action not in ["message", "reject"]:
            flags.append("unexpected_route_for_" + expected)
        flags.append("response_semantics_need_review")
    if labels["emotion"] in ["dissatisfied", "angry"] and not re.search(
        r"抱歉|对不起|不好意思|歉意", predicted["response"]
    ):
        flags.append("apology_not_detected")
    return {
        "answer_target_match": target_match,
        "clarification_route_match": clarify_match,
        "flags": flags,
    }


def summarize_dialogues(rows):
    answers = [r for r in rows if r["expected_action"] == "answer"]
    multi = [r for r in rows if r["expected_action"] == "answer_multiple"]
    clarify = [r for r in rows if r["expected_action"] == "clarify"]
    social = [r for r in rows if r["expected_action"] == "social_reply"]
    boundary = [r for r in rows if r["expected_action"] == "boundary_reply"]
    retrieval = [r for r in rows if r["raw_retrieval_top1_match"] is not None]

    def count(items, key):
        return {"matched": sum(r[key] is True for r in items), "total": len(items)}

    return {
        "samples": len(rows),
        "single_answer_target_match": count(answers, "answer_target_match"),
        "multi_answer_complete_match": count(multi, "answer_target_match"),
        "clarification_route_proxy": count(clarify, "clarification_route_match"),
        "direct_answer_on_clarify": sum(
            r["prediction"]["action"] == "answer" for r in clarify
        ),
        "social_raw_actions": dict(Counter(r["prediction"]["action"] for r in social)),
        "boundary_raw_actions": dict(
            Counter(r["prediction"]["action"] for r in boundary)
        ),
        "stateless_answer_raw_retrieval_top1": count(
            retrieval, "raw_retrieval_top1_match"
        ),
        "flags": dict(Counter(f for r in rows for f in r["flags"])),
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model", choices=["tfidf", "bge"], required=True)
    p.add_argument(
        "--split",
        choices=["train", "val"],
        default="val",
        help="Final test deliberately unavailable at this stage",
    )
    p.add_argument("--device", default="cpu")
    p.add_argument("--model-path")
    p.add_argument("--name")
    args = p.parse_args()
    kb, queries = load_split(args.split)
    t0 = time.perf_counter()
    if args.model == "tfidf":
        engine = TfidfRetriever(kb)
        initialization = time.perf_counter() - t0
        t1 = time.perf_counter()
        rows = []
        for q in queries:
            results = engine.search(q["text"], len(kb))
            rows.append(
                {
                    **{
                        k: q[k]
                        for k in (
                            "query_id",
                            "text",
                            "query_type",
                            "relevant_faq_ids",
                            "candidate_faq_ids",
                        )
                    },
                    "ranked_ids": [r["faq_id"] for r in results],
                    "scores": [r["score"] for r in results],
                }
            )
    else:
        from .neural import Encoder, ranked_predictions
        import torch, transformers

        torch.set_num_threads(4)
        engine = Encoder(args.model_path, args.device)
        engine.encode(["初始化预热"])
        initialization = time.perf_counter() - t0
        t1 = time.perf_counter()
        rows = ranked_predictions(kb, queries, engine)
    elapsed = time.perf_counter() - t1
    report = {
        "model": args.model,
        "split": args.split,
        "data_freeze": verify_freeze(),
        "python": sys.version,
        "platform": platform.platform(),
        "device": args.device if args.model == "bge" else "cpu",
        "initialization_seconds": initialization,
        "batch_evaluation_seconds_including_doc_encoding": elapsed,
        "not_online_latency": True,
        "synthetic_data_not_human_test": True,
        **summarize(rows, kb),
        "predictions": rows,
    }
    if args.model == "bge":
        report.update(
            torch_version=torch.__version__,
            transformers_version=transformers.__version__,
            model_path=str(engine.path),
            pooling="CLS",
            normalized=True,
            query_prefix="",
            max_length=128,
        )
    output = ROOT / "runs" / (args.name or f"{args.model}_{args.split}.json")
    output.parent.mkdir(exist_ok=True)
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                k: v
                for k, v in report.items()
                if k not in {"predictions", "data_freeze"}
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    print(f"Saved {output}")


if __name__ == "__main__":
    main()
