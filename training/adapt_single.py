"""Adapt the selected encoder with replay and a validation retention constraint."""

import argparse
import hashlib
import json
import math
import platform
import random
import subprocess
import sys
import time
from pathlib import Path

from faq.core import ROOT
from faq.dataset import read_jsonl
from faq.evaluate import summarize
from faq.neural import Encoder, encode_grad, ranked_predictions
from training.train import candidate_loss, prepare_batch, seed_all, validate_pairs
import torch
import transformers
from transformers import get_linear_schedule_with_warmup


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(path, value):
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def should_select(current, best_mrr, retention_floor):
    return (
        current["new_validation"]["metrics"]["mrr"] > best_mrr + 1e-12
        and current["old_validation"]["metrics"]["top1"] + 1e-12 >= retention_floor
    )


def load_inputs(data_dir, model_path, cfg):
    manifest = json.loads((data_dir / "manifest.json").read_text(encoding="utf-8"))
    for name, expected in manifest["sha256"].items():
        if sha(data_dir / name) != expected:
            raise ValueError("Prepared data changed: " + name)
    if sha(model_path / "model.safetensors") != cfg["expected_initial_weights_sha256"]:
        raise ValueError("Initial weights are not the frozen random seed42 model")
    kb = json.loads((data_dir / "knowledge_base.json").read_text(encoding="utf-8"))
    train = read_jsonl(data_dir / "train.jsonl")
    pairs = read_jsonl(data_dir / "pairs.jsonl")
    val = read_jsonl(data_dir / "val_retrieval.jsonl")
    retention = read_jsonl(data_dir / "val_retention.jsonl")
    validate_pairs(pairs, train, kb, cfg["negative_count"])
    # Fail closed even if a caller has regenerated a manifest with leaked rows.
    from training.data_validation import check_disjoint

    check_disjoint(train, val + retention)
    if len(train) != 299 or len(val) != 35 or len(retention) != 104:
        raise ValueError("Unexpected adaptation split sizes")
    return manifest, kb, pairs, val, retention


def evaluate(encoder, kb, val, retention):
    predictions = {
        "new_validation": ranked_predictions(kb, val, encoder),
        "old_validation": ranked_predictions(kb, retention, encoder),
    }
    return {k: summarize(v, kb) for k, v in predictions.items()}, predictions


def verify_bundle():
    manifest = ROOT / "bundle_manifest.json"
    if not manifest.exists():
        return None  # Optional integrity check for a standalone training bundle.
    content = json.loads(manifest.read_text(encoding="utf-8"))
    for name, expected in content["sha256"].items():
        if sha(ROOT / name) != expected:
            raise ValueError("Bundle file changed: " + name)
    return sha(manifest)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--device", default="cuda")
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not args.preflight and not args.device.startswith("cuda"):
        raise SystemExit(
            "Fine-tuning requires CUDA. Use --preflight --device cpu for a forward pass."
        )
    if args.device.startswith("cuda") and not torch.cuda.is_available():
        raise SystemExit(
            "CUDA unavailable. Use --preflight --device cpu for a forward pass."
        )
    bundle_hash = verify_bundle()
    cfg = json.loads((ROOT / "configs/adapt_single.json").read_text(encoding="utf-8"))
    seed_all(cfg["seed"])
    torch.set_num_threads(4)
    data_dir = ROOT / "data/adaptation"
    model_path = ROOT / "models/baseline"
    manifest, kb, pairs, val, retention = load_inputs(data_dir, model_path, cfg)
    out = args.output or ROOT / (
        "runs/preflight" if args.preflight else "runs/single_adapt_seed42"
    )
    out.mkdir(parents=True, exist_ok=False)
    metadata = {
        "config": cfg,
        "data_manifest": manifest,
        "bundle_manifest_sha256": bundle_hash,
        "torch": torch.__version__,
        "transformers": transformers.__version__,
        "python": sys.version,
        "platform": platform.platform(),
        "device": args.device,
        "cuda": torch.version.cuda,
        "gpu": (
            torch.cuda.get_device_name(args.device)
            if args.device.startswith("cuda")
            else None
        ),
        "source_sha256": {
            p: sha(ROOT / p)
            for p in [
                "training/adapt_single.py",
                "training/train.py",
                "faq/neural.py",
                "faq/evaluate.py",
                "configs/adapt_single.json",
            ]
        },
        "initial_model_sha256": {
            p.name: sha(p) for p in sorted(model_path.iterdir()) if p.is_file()
        },
        "independent_test": False,
        "test_evaluated": False,
    }
    dump(out / "run_config.json", metadata)
    encoder = Encoder(model_path, args.device, cfg["max_length"])
    by_id = {r["faq_id"]: r for r in kb}
    baseline, baseline_predictions = evaluate(encoder, kb, val, retention)
    dump(out / "baseline_metrics.json", baseline)
    dump(out / "baseline_predictions.json", baseline_predictions)
    if args.preflight:
        queries, docs = prepare_batch(pairs[:2], by_id)
        encoder.model.eval()
        with torch.no_grad():
            q = encode_grad(
                encoder.model,
                encoder.tokenizer,
                queries,
                args.device,
                cfg["max_length"],
            )
            d = encode_grad(
                encoder.model, encoder.tokenizer, docs, args.device, cfg["max_length"]
            ).reshape(len(queries), 4, -1)
            loss = candidate_loss(q, d, cfg["temperature"])
        if not torch.isfinite(loss):
            raise ValueError("Non-finite preflight loss")
        result = {
            "status": "preflight_passed",
            "rows": len(pairs),
            "device": args.device,
            "forward_loss": float(loss),
            "optimizer_steps": 0,
            "weights_saved": False,
            "test_evaluated": False,
            "baseline": baseline,
        }
        dump(out / "summary.json", result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    (out / "pip_freeze.txt").write_text(
        subprocess.check_output([sys.executable, "-m", "pip", "freeze"], text=True),
        encoding="utf-8",
    )
    optimizer = torch.optim.AdamW(
        encoder.model.parameters(),
        lr=cfg["learning_rate"],
        weight_decay=cfg["weight_decay"],
    )
    total_steps = math.ceil(len(pairs) / cfg["batch_size"]) * cfg["epochs"]
    scheduler = get_linear_schedule_with_warmup(
        optimizer, int(total_steps * cfg["warmup_ratio"]), total_steps
    )
    best_mrr = baseline["new_validation"]["metrics"]["mrr"]
    floor = baseline["old_validation"]["metrics"]["top1"]
    best_epoch = 0
    # Epoch 0 is a real candidate: no forced adoption of a worse fine-tuned model.
    encoder.model.save_pretrained(out / "best_model", safe_serialization=True)
    encoder.tokenizer.save_pretrained(out / "best_model")
    dump(out / "best_predictions.json", baseline_predictions)
    dump(out / "best_metrics.json", baseline)
    step = 0
    started = time.perf_counter()
    for epoch in range(1, cfg["epochs"] + 1):
        order = list(range(len(pairs)))
        random.Random(cfg["seed"] + epoch).shuffle(order)
        encoder.model.train()
        total_loss = 0
        for start in range(0, len(order), cfg["batch_size"]):
            batch = [pairs[i] for i in order[start : start + cfg["batch_size"]]]
            queries, docs = prepare_batch(batch, by_id)
            optimizer.zero_grad(set_to_none=True)
            q = encode_grad(
                encoder.model,
                encoder.tokenizer,
                queries,
                args.device,
                cfg["max_length"],
            )
            d = encode_grad(
                encoder.model, encoder.tokenizer, docs, args.device, cfg["max_length"]
            ).reshape(len(batch), 4, -1)
            loss = candidate_loss(q, d, cfg["temperature"])
            if not torch.isfinite(loss):
                raise ValueError("Non-finite loss; no model should be deployed")
            loss.backward()
            grad_norm = torch.nn.utils.clip_grad_norm_(
                encoder.model.parameters(), cfg["max_grad_norm"]
            )
            if not torch.isfinite(grad_norm):
                raise ValueError("Non-finite gradient; no model should be deployed")
            optimizer.step()
            scheduler.step()
            step += 1
            total_loss += float(loss.detach()) * len(batch)
        metrics, predictions = evaluate(encoder, kb, val, retention)
        selected = should_select(metrics, best_mrr, floor)
        record = {
            "epoch": epoch,
            "optimizer_steps": step,
            "train_loss": total_loss / len(pairs),
            "metrics": metrics,
            "selected": selected,
            "elapsed_seconds": time.perf_counter() - started,
        }
        with (out / "history.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        dump(out / f"epoch_{epoch}_predictions.json", predictions)
        print(json.dumps(record, ensure_ascii=False), flush=True)
        if selected:
            best_mrr = metrics["new_validation"]["metrics"]["mrr"]
            best_epoch = epoch
            encoder.model.save_pretrained(out / "best_model", safe_serialization=True)
            encoder.tokenizer.save_pretrained(out / "best_model")
            dump(out / "best_predictions.json", predictions)
            dump(out / "best_metrics.json", metrics)
    result = {
        "status": "complete",
        "best_epoch": best_epoch,
        "best_new_val_mrr": best_mrr,
        "retention_top1_floor": floor,
        "optimizer_steps": step,
        "expected_steps": total_steps,
        "elapsed_seconds": time.perf_counter() - started,
        "cuda_peak_memory_bytes": torch.cuda.max_memory_allocated(args.device),
        "test_evaluated": False,
        "deployed": False,
        "policy_recalibrated": False,
        "best_model_sha256": {
            p.name: sha(p)
            for p in sorted((out / "best_model").iterdir())
            if p.is_file()
        },
    }
    dump(out / "summary.json", result)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
