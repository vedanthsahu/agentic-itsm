"""Runs declaratively configured retrieval systems over a golden dataset.

A system is a dict:
  sources       list of {"type": "bm25" | "dense" | "prod_es" | "prod_milvus", ...options}
  fusion        {"method": "rrf", "constant": 60, "weights": [..]} or
                {"method": "weighted", "weights": [..]}; required with several sources
  depth         candidates taken from each source (default 100)
  rerank_depth  candidates given to the cross-encoder; omit for no reranking
  mmr           {"lambda": 0.7, "depth": 20}: last step, reorders the first `depth` results so
                that near-copies move down; omit for no diversity step
"""
from __future__ import annotations

import json
import time
from typing import Callable, Dict, List, Sequence

import numpy as np

from evaluation.dataset import GoldenQuery
from evaluation.metrics import dedupe, evaluate_query, mean_metrics, pooled_recall_at_k
from evaluation.retrievers import mmr, rrf, weighted_sum


def fuse(lists, fusion: dict, k: int):
    if len(lists) == 1:
        return lists[0][:k]
    if not fusion:
        raise ValueError("a system with several sources needs a 'fusion' setting")
    if fusion["method"] == "rrf":
        return rrf(lists, k, fusion.get("constant", 60), fusion.get("weights"))
    if fusion["method"] == "weighted":
        return weighted_sum(lists, k, fusion["weights"])
    raise ValueError(f"unknown fusion method: {fusion['method']}")


def percentiles(ms: Sequence[float]) -> Dict[str, float]:
    a = np.asarray(ms)
    return {"mean": float(a.mean()), "p50": float(np.percentile(a, 50)),
            "p95": float(np.percentile(a, 95)), "n": len(a)}


def bootstrap_delta(new: Sequence[float], base: Sequence[float], samples=5000, seed=0) -> Dict[str, float]:
    """Paired bootstrap 95% interval for the mean per-query difference."""
    diff = np.asarray(new) - np.asarray(base)
    idx = np.random.default_rng(seed).integers(0, len(diff), (samples, len(diff)))
    low, high = np.percentile(diff[idx].mean(axis=1), [2.5, 97.5])
    return {"delta": float(diff.mean()), "ci_low": float(low), "ci_high": float(high),
            "significant": bool(low > 0 or high < 0)}


class Runner:
    """Source results and cross-encoder scores are reused between systems. Source latency
    is recorded once, on first execution; reranking latency is measured separately on an
    uncached query sample."""

    def __init__(self, queries: List[GoldenQuery], make_source: Callable[[dict], object],
                 reranker=None, ks=(1, 3, 5, 10, 20), latency_sample=25, log=lambda message: None,
                 vectors=None):
        self.queries, self.make_source, self.reranker = queries, make_source, reranker
        self.ks, self.latency_sample, self.log = tuple(ks), latency_sample, log
        self.vectors = vectors
        self._runs: Dict[str, tuple] = {}
        self._rerank_ms: Dict[int, dict] = {}

    def _source(self, spec: dict, depth: int):
        key = json.dumps([spec, depth], sort_keys=True)
        if key not in self._runs:
            retriever = self.make_source(spec)
            for q in self.queries[:3]:  # warm-up, not recorded
                retriever.search(q.query, depth)
            hits, ms = [], []
            for q in self.queries:
                start = time.perf_counter()
                hits.append(retriever.search(q.query, depth))
                ms.append((time.perf_counter() - start) * 1000)
            self._runs[key] = (hits, ms)
        return self._runs[key]

    def _rerank_latency(self, candidates, depth: int) -> dict:
        if depth not in self._rerank_ms:
            pairs = list(zip(self.queries, candidates))
            self.reranker.score(pairs[0][0].query, [d for d, _ in pairs[0][1]] or list(self.reranker.corpus)[:1])
            ms = []
            for q, hits in pairs[: self.latency_sample]:
                start = time.perf_counter()
                self.reranker.score(q.query, [d for d, _ in hits])
                ms.append((time.perf_counter() - start) * 1000)
            self._rerank_ms[depth] = percentiles(ms)
        return self._rerank_ms[depth]

    def run(self, name: str, system: dict) -> dict:
        started = time.perf_counter()
        depth = system.get("depth", 100)
        runs = [self._source(s, depth) for s in system["sources"]]
        fusion_ms, ranked = [], []
        for i in range(len(self.queries)):
            start = time.perf_counter()
            ranked.append(fuse([hits[i] for hits, _ in runs], system.get("fusion"), depth))
            fusion_ms.append((time.perf_counter() - start) * 1000)
        latency = {"retrieval_ms": percentiles([sum(ms[i] for _, ms in runs) + fusion_ms[i]
                                                for i in range(len(self.queries))])}
        if system.get("rerank_depth"):
            if self.reranker is None:
                raise ValueError(f"system '{name}' needs a reranker")
            n = system["rerank_depth"]
            candidates = [r[:n] for r in ranked]
            non_empty = [c for c in candidates if c]
            if not non_empty:
                raise ValueError(f"system '{name}': no candidates to rerank")
            latency["rerank_ms"] = self._rerank_latency(candidates, n)
            self.reranker.prime((q.query, d) for q, c in zip(self.queries, candidates) for d, _ in c)
            ranked = [self.reranker.rerank(q.query, c, n) if c else [] for q, c in zip(self.queries, candidates)]
        if system.get("mmr"):
            if self.vectors is None:
                raise ValueError(f"system '{name}' needs document vectors for MMR")
            n, balance, ms = system["mmr"].get("depth", 20), system["mmr"]["lambda"], []
            for i, hits in enumerate(ranked):
                start = time.perf_counter()
                ranked[i] = mmr(hits[:n], self.vectors, n, balance)
                ms.append((time.perf_counter() - start) * 1000)
            latency["mmr_ms"] = percentiles(ms)
        rows = [evaluate_query([d for d, _ in r], q.relevant, self.ks, aspects=q.aspects)
                for q, r in zip(self.queries, ranked)]
        pairs = [([d for d, _ in r], q.relevant) for q, r in zip(self.queries, ranked)]
        metrics = {**mean_metrics(rows), **{f"micro_recall@{k}": pooled_recall_at_k(pairs, k) for k in self.ks}}
        self.log(f"{name}: done in {time.perf_counter() - started:.1f}s")
        return {"config": system, "metrics": metrics, "latency": latency,
                "rankings": {q.query_id: dedupe(r)[: max(self.ks)] for q, (r, _) in zip(self.queries, pairs)},
                "empty_results": sum(not r for r in ranked),
                "per_query": {q.query_id: row for q, row in zip(self.queries, rows)}}


def compare(results: Dict[str, dict], baseline: str, metrics: Sequence[str]) -> Dict[str, dict]:
    base = results[baseline]["per_query"]
    return {name: {m: bootstrap_delta([res["per_query"][q][m] for q in base if m in base[q]],
                                      [base[q][m] for q in base if m in base[q]])
                   for m in metrics}
            for name, res in results.items() if name != baseline}


def to_markdown(report: dict) -> str:
    meta, results = report["meta"], report["results"]
    columns = ["ndcg@10", "mrr", "precision@3", "recall@3", "micro_recall@3", "f1@3", "hit_rate@3", "recall@10", "recall@20",
               "context_precision@3", "aspect_recall@3"]
    columns = [c for c in columns if c in next(iter(results.values()))["metrics"]]
    lines = [f"# {meta['dataset']} / {meta['split']}: {meta['queries']} queries", "",
             f"Measured {meta['timestamp']}. Relevance judged by: {', '.join(meta['verified_by'])}.", ""]
    if meta.get("recall_ceiling@3"):
        ceiling = meta["recall_ceiling@3"]
        lines += [f"A perfect search would reach recall@3 {ceiling['macro']:.4f} and micro_recall@3 "
                  f"{ceiling['micro']:.4f}, because questions can have more than 3 relevant documents.", ""]
    lines += [
        "| System | " + " | ".join(columns) + " | retrieval p50/p95 ms | rerank p50/p95 ms |",
        "|---" * (len(columns) + 3) + "|"]
    for name, res in results.items():
        cells = [f"{res['metrics'][c]:.4f}" for c in columns]
        for stage in ("retrieval_ms", "rerank_ms"):
            t = res["latency"].get(stage)
            cells.append(f"{t['p50']:.0f} / {t['p95']:.0f}" if t else "-")
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    if report.get("comparison"):
        lines += ["", f"Differences from `{meta['baseline']}` (paired bootstrap, 95% interval):", "",
                  "| System | Metric | Delta | 95% interval | Excludes 0 |", "|---|---|---|---|---|"]
        for name, by_metric in report["comparison"].items():
            for m, d in by_metric.items():
                lines.append(f"| {name} | {m} | {d['delta']:+.4f} | [{d['ci_low']:+.4f}, {d['ci_high']:+.4f}] "
                             f"| {'yes' if d['significant'] else 'no'} |")
    return "\n".join(lines) + "\n"
