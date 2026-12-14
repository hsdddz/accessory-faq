import argparse
import json
import platform
import sys
import time
from collections import defaultdict
from .core import ROOT,TfidfRetriever,rank_metrics
from .dataset import load_split,verify_freeze


def summarize(rows,kb):
    by_id={r["faq_id"]:r for r in kb}
    scored=[];by_category=defaultdict(list)
    for r in rows:
        if r["query_type"]!="answerable":continue
        metrics=rank_metrics(r["ranked_ids"],r["relevant_faq_ids"])
        scored.append(metrics)
        by_category[by_id[r["relevant_faq_ids"][0]]["category"]].append(metrics["top1"])
    return {"answerable_n":len(scored),"metrics":{k:sum(r[k] for r in scored)/len(scored) for k in scored[0]} if scored else {},"category_top1":{k:{"n":len(v),"accuracy":sum(v)/len(v)} for k,v in by_category.items()},"note":"Retrieval metrics exclude unanswerable and ambiguous questions; no decision policy evaluated"}


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--model",choices=["tfidf","bge"],required=True)
    p.add_argument("--split",choices=["train","val"],default="val",help="Final test deliberately unavailable at this stage")
    p.add_argument("--device",default="cpu")
    p.add_argument("--model-path")
    p.add_argument("--name")
    args=p.parse_args()
    kb,queries=load_split(args.split)
    t0=time.perf_counter()
    if args.model=="tfidf":
        engine=TfidfRetriever(kb);initialization=time.perf_counter()-t0
        t1=time.perf_counter();rows=[]
        for q in queries:
            results=engine.search(q["text"],len(kb))
            rows.append({**{k:q[k] for k in ("query_id","text","query_type","relevant_faq_ids","candidate_faq_ids")},"ranked_ids":[r["faq_id"] for r in results],"scores":[r["score"] for r in results]})
    else:
        from .neural import Encoder,ranked_predictions
        import torch,transformers
        torch.set_num_threads(4)
        engine=Encoder(args.model_path,args.device)
        engine.encode(["初始化预热"])
        initialization=time.perf_counter()-t0;t1=time.perf_counter()
        rows=ranked_predictions(kb,queries,engine)
    elapsed=time.perf_counter()-t1
    report={"model":args.model,"split":args.split,"data_freeze":verify_freeze(),"python":sys.version,"platform":platform.platform(),"device":args.device if args.model=="bge" else "cpu","initialization_seconds":initialization,"batch_evaluation_seconds_including_doc_encoding":elapsed,"not_online_latency":True,"synthetic_data_not_human_test":True,**summarize(rows,kb),"predictions":rows}
    if args.model=="bge":report.update(torch_version=torch.__version__,transformers_version=transformers.__version__,model_path=str(engine.path),pooling="CLS",normalized=True,query_prefix="",max_length=128)
    output=ROOT/"outputs"/(args.name or f"{args.model}_{args.split}.json")
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k not in {"predictions","data_freeze"}},ensure_ascii=False,indent=2))
    print(f"Saved {output}")


if __name__=="__main__":main()
