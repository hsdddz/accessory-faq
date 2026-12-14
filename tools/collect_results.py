"""Build a return archive after server training; do not send it automatically."""
import argparse
import hashlib
import json
import tarfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def main():
    p=argparse.ArgumentParser();p.add_argument("--seeds",type=int,nargs="+",default=[42]);args=p.parse_args()
    folders=[]
    for variant in ("random","hard"):
        for seed in args.seeds:
            folder=ROOT/f"runs/{variant}_seed{seed}"
            for name in ("run_config.json","history.jsonl","summary.json","best_val_predictions.json","pip_freeze.txt","best_model/config.json","best_model/model.safetensors","best_model/tokenizer_config.json"):
                if not (folder/name).exists():raise SystemExit(f"Incomplete run: {folder/name}")
            result=json.loads((folder/"summary.json").read_text())
            if result["status"]!="complete" or result["test_evaluated"]:raise SystemExit("Unexpected run status")
            folders.append(folder)
    out=ROOT/"dist";out.mkdir(exist_ok=True)
    archive=out/"faq_gpu_results.tar.gz"
    with tarfile.open(archive,"w:gz") as tar:
        for folder in folders:tar.add(folder,arcname=str(folder.relative_to(ROOT)))
        for rel in ("data/freeze.json","data/training_manifest.json","configs/train.json"):
            tar.add(ROOT/rel,arcname=rel)
    print(json.dumps({"return_file":str(archive),"sha256":hashlib.sha256(archive.read_bytes()).hexdigest(),"bytes":archive.stat().st_size},ensure_ascii=False,indent=2))

if __name__=="__main__":main()
