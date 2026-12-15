"""Three-seed validation summary, then calibration. Test is a separate frozen step."""

import argparse, json, hashlib, statistics, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from faq.dataset import load_split, verify_freeze
from faq.evaluate import summarize
from faq.policy import calibrate, policy_metrics


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def validation():
    kb, _ = load_split("val")
    result = {}
    reference = None
    for variant in ["random", "hard"]:
        rows = []
        for seed in [42, 43, 44]:
            folder = ROOT / f"runs/{variant}_seed{seed}"
            config = json.loads((folder / "run_config.json").read_text())
            check = {
                k: config[k] for k in ["config", "data_freeze", "model_provenance"]
            }
            if reference is None:
                reference = check
            assert check == reference, "Experiment inputs differ"
            summary = json.loads((folder / "summary.json").read_text())
            assert (
                summary["status"] == "complete"
                and summary["optimizer_steps"] == summary["expected_steps"]
                and not summary["test_evaluated"]
            )
            pred = json.loads((folder / "best_val_predictions.json").read_text())
            rows.append(
                {
                    "seed": seed,
                    "best_epoch": summary["best_epoch"],
                    **summarize(pred, kb)["metrics"],
                }
            )
        result[variant] = {
            "runs": rows,
            "mean": {
                k: statistics.mean(r[k] for r in rows)
                for k in ["top1", "mrr", "recall@3", "recall@5"]
            },
            "sample_std": {
                k: statistics.stdev(r[k] for r in rows)
                for k in ["top1", "mrr", "recall@3", "recall@5"]
            },
        }
    write(ROOT / "runs/three_seed_summary.json", result)
    print("THREE_SEED", json.dumps(result), flush=True)
    assert (
        result["random"]["mean"]["mrr"] > result["hard"]["mean"]["mrr"]
    ), "Reconsider fixed family choice on validation before freezing"
    predictions = json.loads(
        (ROOT / "runs/random_seed42/best_val_predictions.json").read_text()
    )
    policy, grid = calibrate(predictions)
    write(ROOT / "runs/policy_grid_val.json", grid)
    model = ROOT / "runs/random_seed42/best_model/model.safetensors"
    protocol = {
        "model_path": "runs/random_seed42/best_model",
        "model_sha256": hashlib.sha256(model.read_bytes()).hexdigest(),
        "data_freeze": verify_freeze(),
        "policy": policy,
        "selection": "Family chosen by 3-seed mean validation MRR; fixed seed42 representative, not best seed",
        "calibration_constraints": {
            "minimum_direct_answers": 8,
            "minimum_answered_accuracy": 0.9,
            "maximum_unknown_false_answer_rate": 0.125,
        },
        "test_evaluated": False,
        "evaluation_models": ["tfidf", "base", "random_seed42", "hard_seed42"],
        "synthetic_only": True,
    }
    path = ROOT / "configs/final_protocol.json"
    if path.exists():
        raise ValueError("Protocol already frozen; do not overwrite after test access")
    write(path, protocol)
    print("FROZEN_POLICY", json.dumps(policy), flush=True)


def final_test():
    output = ROOT / "runs/final_test_report.json"
    if output.exists():
        raise ValueError("Test already evaluated; do not overwrite")
    protocol = json.loads((ROOT / "configs/final_protocol.json").read_text())
    assert protocol["data_freeze"] == verify_freeze()
    model = ROOT / protocol["model_path"] / "model.safetensors"
    assert hashlib.sha256(model.read_bytes()).hexdigest() == protocol["model_sha256"]
    from faq.neural import Encoder, ranked_predictions
    from faq.core import TfidfRetriever
    import torch

    torch.set_num_threads(4)
    kb, queries = load_split("test", allow_test=True)
    report = {
        "test_evaluated": True,
        "protocol_sha256": hashlib.sha256(
            (ROOT / "configs/final_protocol.json").read_bytes()
        ).hexdigest(),
        "protocol": protocol,
        "synthetic_only": True,
        "results": {},
    }
    for name, path in [
        ("tfidf", None),
        ("base", "models/base"),
        ("random_seed42", "runs/random_seed42/best_model"),
        ("hard_seed42", "runs/hard_seed42/best_model"),
    ]:
        if name == "tfidf":
            engine = TfidfRetriever(kb)
            pred = []
            for q in queries:
                ranked = engine.search(q["text"], len(kb))
                pred.append(
                    {
                        **q,
                        "ranked_ids": [r["faq_id"] for r in ranked],
                        "scores": [r["score"] for r in ranked],
                    }
                )
        else:
            encoder = Encoder(ROOT / path, "cpu")
            pred = ranked_predictions(kb, queries, encoder)
            del encoder
        report["results"][name] = summarize(pred, kb)
        write(ROOT / f"runs/final_test_predictions_{name}.json", pred)
        if name == "random_seed42":
            p = protocol["policy"]
            report["selected_policy"] = policy_metrics(
                pred, p["threshold"], p["margin"]
            )
            report["always_answer"] = policy_metrics(pred, -1, 0)
    write(output, report)
    print(
        "FINAL_TEST",
        json.dumps({k: v for k, v in report.items() if k != "protocol"}),
        flush=True,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("stage", choices=["validation", "test"])
    a = p.parse_args()
    validation() if a.stage == "validation" else final_test()
