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
from faq.dataset import load_split, read_jsonl, verify_freeze
from faq.evaluate import summarize
from faq.neural import Encoder, encode_grad, ranked_predictions
import numpy as np
import torch
import torch.nn.functional as F
import transformers
from transformers import get_linear_schedule_with_warmup


def candidate_loss(query_vectors, document_vectors, temperature):
    """Each query has one positive at column 0 and K explicit negatives.

    Other queries are never negatives, preventing same-FAQ false negatives.
    """
    logits = torch.einsum("bd,bkd->bk", query_vectors, document_vectors) / temperature
    targets = torch.zeros(len(query_vectors), dtype=torch.long, device=logits.device)
    return F.cross_entropy(logits, targets)


def prepare_batch(rows, by_id):
    queries = [r["query"] for r in rows]
    docs = []
    for row in rows:
        docs.extend(
            by_id[fid]["question"] for fid in [row["positive_id"]] + row["negative_ids"]
        )
    return queries, docs


def seed_all(seed):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
    torch.backends.cudnn.deterministic = True
    torch.backends.cudnn.benchmark = False


def validate_pairs(rows, train, kb, negative_count):
    source = {r["query_id"]: r for r in train}
    known = {r["faq_id"] for r in kb}
    if len(rows) != len(train) or len({r["query_id"] for r in rows}) != len(rows):
        raise ValueError("Training pair coverage/uniqueness mismatch")
    for r in rows:
        q = source.get(r["query_id"])
        if q is None or r["query"] != q["text"]:
            raise ValueError("Pair does not match frozen training query")
        if r["positive_id"] not in q["relevant_faq_ids"]:
            raise ValueError("Incorrect positive")
        neg = r["negative_ids"]
        if len(neg) != negative_count or len(set(neg)) != len(neg):
            raise ValueError("Incorrect negative count")
        if any(n not in known or n in q["relevant_faq_ids"] for n in neg):
            raise ValueError("False/unknown negative")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--variant", choices=["random", "hard"], required=True)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--device", default="cuda")
    parser.add_argument("--model-path", default=str(ROOT / "models/base"))
    parser.add_argument("--config", default=str(ROOT / "configs/train.json"))
    parser.add_argument(
        "--preflight",
        action="store_true",
        help="Validate inputs, load weights and run forward only; no optimizer or weights saved",
    )
    args = parser.parse_args()
    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    if args.device.startswith("cuda") and not torch.cuda.is_available():
        raise SystemExit(
            "CUDA unavailable. Use --preflight --device cpu for a forward pass."
        )
    if not args.preflight and not args.device.startswith("cuda"):
        raise SystemExit(
            "Fine-tuning requires CUDA. Use --preflight --device cpu for a forward pass."
        )
    seed_all(args.seed)
    freeze = verify_freeze()
    kb, train = load_split("train")
    _, val = load_split("val")
    by_id = {r["faq_id"]: r for r in kb}
    pair_path = ROOT / f"data/baseline/training_{args.variant}.jsonl"
    manifest = json.loads(
        (ROOT / "data/baseline/training_manifest.json").read_text(encoding="utf-8")
    )
    for name, expected in manifest["sha256"].items():
        if (
            hashlib.sha256((ROOT / "data/baseline" / name).read_bytes()).hexdigest()
            != expected
        ):
            raise ValueError("Training artifacts changed: " + name)
    if manifest["data_freeze"] != freeze:
        raise ValueError("Negative data belongs to another dataset version")
    rows = read_jsonl(pair_path)
    validate_pairs(rows, train, kb, cfg["negative_count"])
    encoder = Encoder(args.model_path, args.device, cfg["max_length"])
    provenance = json.loads(
        (Path(args.model_path) / "provenance.json").read_text(encoding="utf-8")
    )
    if provenance["revision"] != manifest["mining_model_revision"]:
        raise ValueError("Pretraining checkpoint revision differs from mining baseline")
    if args.preflight:
        encoder.model.eval()
        queries, docs = prepare_batch(rows[:2], by_id)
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
            ).reshape(len(queries), 1 + cfg["negative_count"], -1)
            loss = candidate_loss(q, d, cfg["temperature"])
        if not torch.isfinite(loss):
            raise ValueError("Non-finite forward loss")
        print(
            json.dumps(
                {
                    "preflight": "passed",
                    "variant": args.variant,
                    "rows": len(rows),
                    "device": args.device,
                    "forward_loss_diagnostic": float(loss),
                    "optimizer_steps": 0,
                    "weights_saved": False,
                }
            )
        )
        return
    out = ROOT / f"runs/{args.variant}_seed{args.seed}"
    out.mkdir(parents=True, exist_ok=False)
    metadata = {
        "variant": args.variant,
        "seed": args.seed,
        "config": cfg,
        "data_freeze": freeze,
        "training_manifest": manifest,
        "model_provenance": provenance,
        "torch": torch.__version__,
        "transformers": transformers.__version__,
        "cuda": torch.version.cuda,
        "gpu": torch.cuda.get_device_name(args.device),
        "python": sys.version,
        "platform": platform.platform(),
        "synthetic_pilot_not_human_test": True,
    }
    (out / "run_config.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (out / "pip_freeze.txt").write_text(
        subprocess.check_output([sys.executable, "-m", "pip", "freeze"], text=True),
        encoding="utf-8",
    )
    # Record the unchanged model before training for environment comparison.
    base = ranked_predictions(kb, val, encoder)
    (out / "baseline_val.json").write_text(
        json.dumps(summarize(base, kb), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    optimizer = torch.optim.AdamW(
        encoder.model.parameters(),
        lr=cfg["learning_rate"],
        weight_decay=cfg["weight_decay"],
    )
    total_steps = math.ceil(len(rows) / cfg["batch_size"]) * cfg["epochs"]
    scheduler = get_linear_schedule_with_warmup(
        optimizer, int(total_steps * cfg["warmup_ratio"]), total_steps
    )
    best = -1
    best_epoch = 0
    global_step = 0
    started = time.perf_counter()
    for epoch in range(1, cfg["epochs"] + 1):
        order = list(range(len(rows)))
        random.Random(args.seed + epoch).shuffle(order)
        encoder.model.train()
        total_loss = 0
        for start in range(0, len(order), cfg["batch_size"]):
            batch = [rows[i] for i in order[start : start + cfg["batch_size"]]]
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
            ).reshape(len(batch), 1 + cfg["negative_count"], -1)
            loss = candidate_loss(q, d, cfg["temperature"])
            if not torch.isfinite(loss):
                raise ValueError("Non-finite loss; inspect data and optimizer settings")
            loss.backward()
            torch.nn.utils.clip_grad_norm_(
                encoder.model.parameters(), cfg["max_grad_norm"]
            )
            optimizer.step()
            scheduler.step()
            global_step += 1
            total_loss += float(loss.detach()) * len(batch)
        predictions = ranked_predictions(kb, val, encoder)
        evaluation = summarize(predictions, kb)
        score = evaluation["metrics"][cfg["selection_metric"]]
        record = {
            "epoch": epoch,
            "step": global_step,
            "train_loss": total_loss / len(rows),
            "val": evaluation,
            "elapsed_seconds": time.perf_counter() - started,
        }
        with (out / "history.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        print(json.dumps(record, ensure_ascii=False), flush=True)
        if score > best:
            best = score
            best_epoch = epoch
            encoder.model.save_pretrained(out / "best_model", safe_serialization=True)
            encoder.tokenizer.save_pretrained(out / "best_model")
            (out / "best_val_predictions.json").write_text(
                json.dumps(predictions, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
    result = {
        "status": "complete",
        "variant": args.variant,
        "seed": args.seed,
        "best_epoch": best_epoch,
        "best_val_mrr": best,
        "optimizer_steps": global_step,
        "expected_steps": total_steps,
        "elapsed_seconds": time.perf_counter() - started,
        "cuda_peak_memory_bytes": torch.cuda.max_memory_allocated(args.device),
        "test_evaluated": False,
    }
    (out / "summary.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
