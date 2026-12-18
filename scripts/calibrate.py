"""Calibrate only the preassigned 69 development rows, through actual Customer rules."""

import argparse, hashlib, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from faq.customer import Customer
from faq.dataset import read_jsonl
from faq.neural import Encoder
from faq.retrieval import ENCODER_FILES
from faq.policy import decide
from faq.evaluate import inspect_result, diagnose
import torch


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


class ScoredBase:
    def __init__(self):
        torch.set_num_threads(4)
        self.kb = json.loads(
            (ROOT / "data/adaptation/knowledge_base.json").read_text(encoding="utf-8")
        )
        self.by_id = {r["faq_id"]: r for r in self.kb}
        self.encoder = Encoder(ROOT / "models/adapted", "cpu")
        self.docs = self.encoder.encode([r["question"] for r in self.kb])
        self.cache = {}
        self.threshold = 0.53
        self.margin = 0.07

    def status(self):
        return {"model": "single_adapt_seed42", "trained_on_v03": True}

    def ask(self, text):
        if text not in self.cache:
            scores = (self.encoder.encode([text]) @ self.docs.T)[0].tolist()
            order = sorted(
                range(len(scores)), key=lambda i: (-scores[i], self.kb[i]["faq_id"])
            )
            self.cache[text] = {
                "ranked_ids": [self.kb[i]["faq_id"] for i in order],
                "scores": [scores[i] for i in order],
            }
        row = self.cache[text]
        decision = decide(row, self.threshold, self.margin)
        act = decision["action"]
        return {
            "mode": "live",
            "action": act,
            "answer": self.by_id[decision["ids"][0]] if act == "answer" else None,
            "candidates": (
                [
                    {"faq_id": fid, "question": self.by_id[fid]["question"]}
                    for fid in decision["ids"]
                ]
                if act == "clarify"
                else []
            ),
            "scores": row["scores"][:3],
            "top_ids": row["ranked_ids"][:3],
        }


def evaluate(base, rows):
    app = Customer(base)
    results = []
    for r in rows:
        assert not r["input"]["context"]
        result = app.ask(r["input"]["text"])
        prediction = inspect_result(result, app)
        d = diagnose(r["labels"], prediction)
        results.append(
            {
                "sample_id": r["sample_id"],
                "text": r["input"]["text"],
                "expected": r["labels"]["action"],
                "prediction": prediction,
                **d,
            }
        )
    correct = sum(r["answer_target_match"] is True for r in results)
    incorrect = sum(
        bool(r["prediction"]["faq_ids"]) and r["answer_target_match"] is not True
        for r in results
    )
    return {
        "correct_answers": correct,
        "incorrect_or_unwarranted_answers": incorrect,
        "clarification_proxy_matches": sum(
            r["clarification_route_match"] is True for r in results
        ),
    }, results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        required=True,
        help="New directory for calibration results and candidate protocol",
    )
    args = parser.parse_args()
    out = ROOT / args.output_dir
    out.mkdir(parents=True, exist_ok=False)
    path = ROOT / "data/adaptation/val_policy.jsonl"
    rows = read_jsonl(path)
    assert len(rows) == 69
    plan = {
        "data": path.relative_to(ROOT).as_posix(),
        "sha256": sha(path),
        "objective": "maximize correct direct answers with zero incorrect or unwarranted direct FAQ answers; ties prefer clarification proxy then closest original thresholds",
        "thresholds": sorted(set([0.53] + [i / 100 for i in range(40, 81, 2)])),
        "margins": [i / 100 for i in range(0, 17)],
        "independent_test": False,
        "supplement_used": False,
        "final_test_used": False,
    }
    (out / "plan.json").write_text(
        json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    base = ScoredBase()
    grid = []
    selected = None
    baseline, initial = evaluate(base, rows)
    for threshold in plan["thresholds"]:
        for margin in plan["margins"]:
            base.threshold = threshold
            base.margin = margin
            metrics, preds = evaluate(base, rows)
            item = {"threshold": threshold, "margin": margin, **metrics}
            grid.append(item)
            if metrics["incorrect_or_unwarranted_answers"]:
                continue
            key = (
                metrics["correct_answers"],
                metrics["clarification_proxy_matches"],
                -abs(threshold - 0.53) - abs(margin - 0.07),
                -margin,
                -threshold,
            )
            if selected is None or key > selected[0]:
                selected = (key, item, preds)
    if selected is None:
        raise ValueError(
            "No safe development candidate; review errors before changing thresholds"
        )
    model = ROOT / "models/adapted"
    kb = ROOT / "data/adaptation/knowledge_base.json"
    inputs = [model / name for name in ENCODER_FILES] + [kb]
    protocol = {
        "name": "single_adapt_seed42_epoch2",
        "model_path": model.relative_to(ROOT).as_posix(),
        "knowledge_base": kb.relative_to(ROOT).as_posix(),
        "sha256": {p.relative_to(ROOT).as_posix(): sha(p) for p in inputs},
        "policy": {k: selected[1][k] for k in ["threshold", "margin"]},
        "calibration_plan": plan,
        "independent_test": False,
        "status": "candidate_local_validation",
    }
    (out / "protocol.json").write_text(
        json.dumps(protocol, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    for name, value in [
        ("grid.json", grid),
        ("selected_predictions.json", selected[2]),
        (
            "summary.json",
            {
                "baseline_policy": {"threshold": 0.53, "margin": 0.07, **baseline},
                "selected": selected[1],
                "rows": 69,
                "independent_test": False,
            },
        ),
    ]:
        (out / name).write_text(
            json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    print((out / "summary.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
