"""Rank metrics with graded relevance.

`ranked` is a best-first list of document ids; `grades` maps document id -> grade
(int >= 0). A document counts as relevant for the binary metrics when its grade is
>= `min_grade`. Repeated ids are counted once, at their best rank, because Milvus can
return duplicate chunks.
"""
from __future__ import annotations

import math
from typing import Dict, Iterable, List, Mapping, Sequence


def dedupe(ranked: Iterable[str]) -> List[str]:
    return list(dict.fromkeys(ranked))


def _relevant(grades: Mapping[str, int], min_grade: int) -> set:
    return {d for d, g in grades.items() if g >= min_grade}


def _hits(ranked: Sequence[str], grades: Mapping[str, int], k: int, min_grade: int) -> int:
    if k < 1:
        raise ValueError("k must be >= 1")
    relevant = _relevant(grades, min_grade)
    return sum(d in relevant for d in dedupe(ranked)[:k])


def precision_at_k(ranked, grades, k, min_grade=1) -> float:
    """Divides by k even when fewer than k documents were returned."""
    return _hits(ranked, grades, k, min_grade) / k


def recall_at_k(ranked, grades, k, min_grade=1) -> float:
    total = len(_relevant(grades, min_grade))
    return _hits(ranked, grades, k, min_grade) / total if total else 0.0


def pooled_recall_at_k(pairs, k, min_grade=1) -> float:
    """Micro recall over (ranked, grades) pairs: all found / all relevant documents. A question with
    many relevant documents weighs more here than in the mean of `recall_at_k` (macro recall)."""
    total = sum(len(_relevant(grades, min_grade)) for _, grades in pairs)
    return sum(_hits(ranked, grades, k, min_grade) for ranked, grades in pairs) / total if total else 0.0


def recall_ceiling_at_k(all_grades, k, min_grade=1) -> Dict[str, float]:
    """Recall of a perfect search. Below 1 when questions have more than k relevant documents."""
    pairs = [(sorted(_relevant(g, min_grade)), g) for g in all_grades]
    return {"macro": sum(recall_at_k(r, g, k, min_grade) for r, g in pairs) / len(pairs),
            "micro": pooled_recall_at_k(pairs, k, min_grade)}


def f1_at_k(ranked, grades, k, min_grade=1) -> float:
    p = precision_at_k(ranked, grades, k, min_grade)
    r = recall_at_k(ranked, grades, k, min_grade)
    return 2 * p * r / (p + r) if p + r else 0.0


def hit_rate_at_k(ranked, grades, k, min_grade=1) -> float:
    return float(_hits(ranked, grades, k, min_grade) > 0)


def reciprocal_rank(ranked, grades, min_grade=1) -> float:
    """1/rank of the first relevant document in the whole returned list."""
    relevant = _relevant(grades, min_grade)
    for rank, doc in enumerate(dedupe(ranked), 1):
        if doc in relevant:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(ranked, grades, k, gain="linear") -> float:
    """`linear` gain matches trec_eval/BEIR; `exponential` is 2^grade - 1."""
    if k < 1:
        raise ValueError("k must be >= 1")
    if gain not in ("linear", "exponential"):
        raise ValueError(f"unknown gain: {gain}")
    fn = (lambda g: float(g)) if gain == "linear" else (lambda g: 2.0**g - 1.0)

    def dcg(values):
        return sum(fn(g) / math.log2(i + 2) for i, g in enumerate(values))

    ideal = dcg(sorted((g for g in grades.values() if g > 0), reverse=True)[:k])
    return dcg([grades.get(d, 0) for d in dedupe(ranked)[:k]]) / ideal if ideal else 0.0


def context_precision_at_k(ranked, grades, k, min_grade=1) -> float:
    """Mean of Precision@i over the ranks i <= k that hold a relevant document. Unlike
    Precision@K it rewards relevant documents near the top."""
    _hits(ranked, grades, k, min_grade)  # checks k
    relevant, found, total = _relevant(grades, min_grade), 0, 0.0
    for rank, doc in enumerate(dedupe(ranked)[:k], 1):
        if doc in relevant:
            found += 1
            total += found / rank
    return total / found if found else 0.0


def aspect_recall_at_k(ranked, aspects: Mapping[str, str], k) -> float:
    """Share of the different aspects that the first k documents cover."""
    if k < 1:
        raise ValueError("k must be >= 1")
    return len({aspects[d] for d in dedupe(ranked)[:k] if d in aspects}) / len(set(aspects.values()))


def evaluate_query(ranked, grades, ks: Sequence[int], min_grade=1, aspects=None) -> Dict[str, float]:
    out = {"mrr": reciprocal_rank(ranked, grades, min_grade)}
    for k in ks:
        out[f"precision@{k}"] = precision_at_k(ranked, grades, k, min_grade)
        out[f"recall@{k}"] = recall_at_k(ranked, grades, k, min_grade)
        out[f"f1@{k}"] = f1_at_k(ranked, grades, k, min_grade)
        out[f"ndcg@{k}"] = ndcg_at_k(ranked, grades, k)
        out[f"hit_rate@{k}"] = hit_rate_at_k(ranked, grades, k, min_grade)
        out[f"context_precision@{k}"] = context_precision_at_k(ranked, grades, k, min_grade)
        if aspects:
            out[f"aspect_recall@{k}"] = aspect_recall_at_k(ranked, aspects, k)
    return out


def mean_metrics(rows: Sequence[Mapping[str, float]]) -> Dict[str, float]:
    """Mean per metric, over the queries that have it (aspect recall needs aspects)."""
    if not rows:
        raise ValueError("no queries were evaluated")
    values = {key: [r[key] for r in rows if key in r] for key in dict.fromkeys(k for r in rows for k in r)}
    return {key: sum(v) / len(v) for key, v in values.items()}
