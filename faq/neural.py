import os
from pathlib import Path
from .core import ROOT
os.environ.setdefault("HF_HOME",str(ROOT/".cache/huggingface"))
os.environ.setdefault("TOKENIZERS_PARALLELISM","false")
# Text retrieval uses PyTorch only. Avoid importing an unrelated TensorFlow
# installation from the user's shared Conda environment (it segfaults here).
os.environ["USE_TF"]="0"
os.environ["USE_FLAX"]="0"
import torch
from transformers import AutoModel, AutoTokenizer


def encode_grad(model,tokenizer,texts,device,max_length=128):
    batch=tokenizer(texts,padding=True,truncation=True,max_length=max_length,return_tensors="pt").to(device)
    hidden=model(**batch).last_hidden_state[:,0]
    return torch.nn.functional.normalize(hidden,p=2,dim=1)


class Encoder:
    def __init__(self,path=None,device="cpu",max_length=128):
        self.path=Path(path) if path else ROOT/"models/bge-small-zh-v1.5"
        self.device=device;self.max_length=max_length
        self.tokenizer=AutoTokenizer.from_pretrained(self.path,local_files_only=True)
        self.model=AutoModel.from_pretrained(self.path,local_files_only=True).to(device).eval()

    def encode(self,texts,batch_size=16):
        results=[]
        self.model.eval()
        with torch.inference_mode():
            for start in range(0,len(texts),batch_size):
                results.append(encode_grad(self.model,self.tokenizer,texts[start:start+batch_size],self.device,self.max_length).cpu())
        return torch.cat(results) if results else torch.empty((0,self.model.config.hidden_size))


def ranked_predictions(kb,queries,encoder):
    docs=encoder.encode([r["question"] for r in kb])
    query_vectors=encoder.encode([r["text"] for r in queries])
    matrix=(query_vectors@docs.T).tolist()
    rows=[]
    for query,scores in zip(queries,matrix):
        order=sorted(range(len(kb)),key=lambda i:(-scores[i],kb[i]["faq_id"]))
        rows.append({"query_id":query["query_id"],"text":query["text"],"query_type":query["query_type"],"relevant_faq_ids":query["relevant_faq_ids"],"candidate_faq_ids":query["candidate_faq_ids"],"ranked_ids":[kb[i]["faq_id"] for i in order],"scores":[scores[i] for i in order]})
    return rows
