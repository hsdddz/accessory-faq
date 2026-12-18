import json
import math
import re
import unicodedata
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def normalize(text):
    # Preserve negation, numbers and conditions; only normalize presentation.
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text).lower())


def tokens(text):
    text = normalize(text)
    return [text[i : i + n] for n in (2, 3, 4) for i in range(len(text) - n + 1)]


def validate(kb, queries):
    errors = []
    ids, questions = set(), set()
    for row in kb:
        for field in (
            "faq_id",
            "category",
            "question",
            "answer",
            "conditions",
            "source",
            "version",
            "review_status",
        ):
            if not isinstance(row.get(field), str) or not row[field].strip():
                errors.append(f"FAQ {row.get('faq_id')}: invalid {field}")
        fid = row.get("faq_id")
        if fid in ids:
            errors.append(f"Duplicate FAQ ID: {fid}")
        ids.add(fid)
        q = normalize(row.get("question", ""))
        if q in questions:
            errors.append(f"Duplicate FAQ question: {fid}")
        questions.add(q)
    seen_ids, seen_text, group_splits = set(), {}, {}
    actions = {"answerable": "answer", "unanswerable": "reject", "ambiguous": "clarify"}
    for row in queries:
        qid = row.get("query_id")
        if not qid or qid in seen_ids:
            errors.append(f"Missing/duplicate query ID: {qid}")
        seen_ids.add(qid)
        for field in ("text", "source_group", "split", "review_status"):
            if not isinstance(row.get(field), str) or not row[field].strip():
                errors.append(f"Query {qid}: invalid {field}")
        split = row.get("split")
        if split not in {"draft", "train", "val", "test"}:
            errors.append(f"Query {qid}: invalid split")
        if split != "draft" and row.get("review_status") not in {
            "reviewed",
            "ai_reviewed",
            "human_reviewed",
        }:
            errors.append(f"Query {qid}: formal split requires review")
        group_splits.setdefault(row.get("source_group"), set()).add(split)
        normalized = normalize(row.get("text", ""))
        if normalized in seen_text:
            errors.append(f"Duplicate query text: {qid} / {seen_text[normalized]}")
        seen_text[normalized] = qid
        rel = row.get("relevant_faq_ids", [])
        candidates = row.get("candidate_faq_ids", [])
        if not isinstance(rel, list) or not isinstance(candidates, list):
            errors.append(f"Query {qid}: references must be lists")
            continue
        if any(not isinstance(fid, str) or fid not in ids for fid in rel + candidates):
            errors.append(f"Query {qid}: unknown FAQ reference")
        if len(set(rel)) != len(rel) or len(set(candidates)) != len(candidates):
            errors.append(f"Query {qid}: duplicate references")
        kind = row.get("query_type")
        if kind not in actions or row.get("expected_action") != actions.get(kind):
            errors.append(f"Query {qid}: invalid type/action")
        if kind == "answerable" and (not rel or candidates):
            errors.append(f"Query {qid}: answerable requires relevant IDs only")
        if kind == "unanswerable" and (rel or candidates):
            errors.append(f"Query {qid}: unanswerable must have no targets")
        if kind == "ambiguous" and (rel or len(candidates) < 2):
            errors.append(
                f"Query {qid}: ambiguous requires >=2 candidates and no unique answer"
            )
    for group, splits in group_splits.items():
        if len(splits - {"draft"}) > 1:
            errors.append(f"Source group crosses formal splits: {group}")
    return errors


class TfidfRetriever:
    """char 2-4 gram; sublinear TF, smooth IDF, L2 normalization.

    TF = 1 + log(count); IDF = log((1+N)/(1+df)) + 1.
    Vocabulary/IDF fit on canonical questions only, never query data.
    """

    def __init__(self, kb):
        self.kb = kb
        df = Counter()
        for row in kb:
            df.update(set(tokens(row["question"])))
        self.idf = {t: math.log((1 + len(kb)) / (1 + d)) + 1 for t, d in df.items()}
        self.vectors = [self.encode(row["question"]) for row in kb]

    def encode(self, text):
        weights = {
            t: (1 + math.log(c)) * self.idf[t]
            for t, c in Counter(tokens(text)).items()
            if t in self.idf
        }
        norm = math.sqrt(sum(w * w for w in weights.values()))
        return {t: w / norm for t, w in weights.items()} if norm else {}

    def search(self, text, top_k=5):
        if top_k < 1:
            raise ValueError("top_k must be positive")
        query = self.encode(text)
        if not query:
            return []
        scores = [
            (sum(w * doc.get(t, 0) for t, w in query.items()), row)
            for doc, row in zip(self.vectors, self.kb)
        ]
        scores.sort(key=lambda item: (-item[0], item[1]["faq_id"]))
        return [
            {
                "faq_id": row["faq_id"],
                "question": row["question"],
                "answer": row["answer"],
                "score": score,
            }
            for score, row in scores[:top_k]
        ]


def rank_metrics(ranked, relevant):
    relevant = set(relevant)
    if not relevant:
        raise ValueError("Retrieval metrics require at least one relevant FAQ")
    first = next((i for i, fid in enumerate(ranked, 1) if fid in relevant), None)
    result = {
        "top1": float(bool(ranked) and ranked[0] in relevant),
        "mrr": 1 / first if first else 0.0,
    }
    for k in (3, 5):
        count = len(set(ranked[:k]) & relevant)
        result[f"hit@{k}"] = float(count > 0)
        result[f"recall@{k}"] = count / len(relevant)
    return result
