"""Score-based answer/reject/clarify policy; no gold labels used at runtime."""

from collections import Counter


def decide(row, threshold, margin):
    ids = row["ranked_ids"]
    scores = row["scores"]
    if not ids or scores[0] < threshold:
        return {"action": "reject", "ids": []}
    if len(ids) > 1 and scores[0] - scores[1] < margin:
        candidates = [fid for fid, s in zip(ids[:3], scores[:3]) if s >= threshold]
        if len(candidates) >= 2:
            return {"action": "clarify", "ids": candidates}
        return {"action": "reject", "ids": []}
    return {"action": "answer", "ids": [ids[0]]}


def policy_metrics(rows, threshold, margin):
    counts = Counter()
    kind_counts = Counter(r["query_type"] for r in rows)
    for r in rows:
        result = decide(r, threshold, margin)
        action = result["action"]
        kind = r["query_type"]
        counts[action] += 1
        if action == "answer":
            correct = kind == "answerable" and result["ids"][0] in r["relevant_faq_ids"]
            counts["correct_answer"] += int(correct)
            counts["unknown_answer"] += int(kind == "unanswerable")
            counts["ambiguous_answer"] += int(kind == "ambiguous")
        if kind == "answerable":
            counts["known_reject"] += int(action == "reject")
            counts["known_clarify_hit"] += int(
                action == "clarify"
                and bool(set(result["ids"]) & set(r["relevant_faq_ids"]))
            )
        if kind == "unanswerable":
            counts["unknown_reject"] += int(action == "reject")
        if kind == "ambiguous":
            counts["ambiguous_clarify"] += int(action == "clarify")
            counts["ambiguous_candidate_complete"] += int(
                action == "clarify"
                and set(r["candidate_faq_ids"]).issubset(result["ids"])
            )
    ratio = lambda a, b: a / b if b else None
    return {
        "n": len(rows),
        "counts": dict(counts),
        "direct_coverage": ratio(counts["answer"], len(rows)),
        "answered_accuracy": ratio(counts["correct_answer"], counts["answer"]),
        "known_direct_correct_rate": ratio(
            counts["correct_answer"], kind_counts["answerable"]
        ),
        "unknown_false_answer_rate": ratio(
            counts["unknown_answer"], kind_counts["unanswerable"]
        ),
        "unknown_reject_rate": ratio(
            counts["unknown_reject"], kind_counts["unanswerable"]
        ),
        "known_reject_rate": ratio(counts["known_reject"], kind_counts["answerable"]),
        "ambiguous_candidate_complete_rate": ratio(
            counts["ambiguous_candidate_complete"], kind_counts["ambiguous"]
        ),
        "clarification_note": "Candidate coverage only, not measured human interaction success",
    }


def calibrate(rows):
    feasible = []
    all_scores = []
    for t in range(30, 96):
        for m in range(0, 21):
            threshold = t / 100
            margin = m / 100
            score = policy_metrics(rows, threshold, margin)
            record = {"threshold": threshold, "margin": margin, "metrics": score}
            all_scores.append(record)
            if (
                score["counts"].get("answer", 0) >= 8
                and score["answered_accuracy"] >= 0.9
                and score["unknown_false_answer_rate"] <= 0.125
            ):
                feasible.append(record)
    if not feasible:
        raise ValueError(
            "No nontrivial policy meets validation constraints; do not silently relax targets"
        )
    # Select most correct direct answers, then fewer bad direct answers, then
    # more valid clarifications. Remaining ties prefer simpler margin/smaller t.
    best = max(
        feasible,
        key=lambda r: (
            r["metrics"]["counts"].get("correct_answer", 0),
            r["metrics"]["answered_accuracy"],
            r["metrics"]["ambiguous_candidate_complete_rate"],
            -r["margin"],
            -r["threshold"],
        ),
    )
    return best, all_scores
