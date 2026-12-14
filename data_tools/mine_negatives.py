"""Mine training queries only, constrained to a reviewed distinct-intent pool."""
import csv
import hashlib
import json
import random
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from faq.dataset import load_split,verify_freeze


def main():
    kb,train=load_split("train")
    report=json.loads((ROOT/"outputs/bge_train.json").read_text(encoding="utf-8"))
    if report["split"]!="train" or report["data_freeze"]!=verify_freeze():raise ValueError("Mining report must use frozen train only")
    predictions={r["query_id"]:r for r in report["predictions"]}
    by_id={r["faq_id"]:r for r in kb}
    ids=sorted(by_id)
    # The general split-shipment answer and the mixed stock/preorder answer can
    # overlap: never use them as mutual negatives. Other same-category entries
    # were written as distinct condition/action intents in the synthetic catalog.
    overlaps={frozenset(("shipping_004","shipping_010"))}
    random_rows=[];hard_rows=[];audit_rows=[]
    for q in train:
        positives=set(q["relevant_faq_ids"])
        positive=q["relevant_faq_ids"][0]
        pool=[fid for fid in ids if fid not in positives and frozenset((positive,fid)) not in overlaps]
        rng=random.Random("faq-v02:"+q["source_group"])
        rand=rng.sample(pool,3)
        approved={fid for fid in pool if by_id[fid]["category"]==by_id[positive]["category"]}
        pred=predictions[q["query_id"]]
        if pred["text"]!=q["text"]:raise ValueError("Query text mismatch")
        hard=[fid for fid in pred["ranked_ids"] if fid in approved][:3]
        if len(hard)!=3:raise ValueError("Not enough distinct approved negatives")
        common=dict(query_id=q["query_id"],query=q["text"],positive_id=positive,source_group=q["source_group"],review_status="AI reviewed catalog intent boundaries; not human audited")
        random_rows.append({**common,"negative_ids":rand,"strategy":"uniform_random_valid_ids"})
        hard_rows.append({**common,"negative_ids":hard,"strategy":"original_bge_top3_within_distinct_same_category_pool"})
        if not q["augmented"]:
            for fid in hard:
                audit_rows.append([q["query_id"],q["text"],positive,by_id[positive]["question"],fid,by_id[fid]["question"],"AI-reviewed intent separation; optional human audit pending"])
    for name,rows in (("random",random_rows),("hard",hard_rows)):
        (ROOT/f"data/training_{name}.jsonl").write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows),encoding="utf-8")
    with (ROOT/"data/hard_negative_review.csv").open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.writer(f);w.writerow(["query_id","query","positive_id","positive","negative_id","negative","review"]);w.writerows(audit_rows)
    names=["training_random.jsonl","training_hard.jsonl"]
    provenance=json.loads((ROOT/"models/bge-small-zh-v1.5/provenance.json").read_text())
    manifest={"data_freeze":verify_freeze(),"mining_model_revision":provenance["revision"],"negative_count":3,"train_rows":len(train),"unique_train_roots":len({q["source_group"] for q in train}),"source":"train only; no val/test mining","hard_strategy":"BGE ranked within same category, explicit potentially overlapping FAQ pair excluded","review":"AI audit of catalog conditions; not independent human audit","sha256":{name:hashlib.sha256((ROOT/"data"/name).read_bytes()).hexdigest() for name in names}}
    (ROOT/"data/training_manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"random_rows":len(random_rows),"hard_rows":len(hard_rows),"negatives_per_row":3,"audit_pairs_unique_roots":len(audit_rows)},ensure_ascii=False))

if __name__=="__main__":main()
