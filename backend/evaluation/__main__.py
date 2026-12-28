"""CLI: python -m evaluation {fetch,validate,index,run,answers} ... (see evaluation/README.md)"""
from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import json
import logging
import platform
import sys
from pathlib import Path

from evaluation.dataset import PUBLIC, add_typo, fetch_public, load_dataset
from evaluation.metrics import recall_ceiling_at_k
from evaluation.runner import Runner, compare, to_markdown

HERE = Path(__file__).parent
DATA = HERE.parent / "data" / "eval"


def _dense(dataset, cache):
    if "dense" not in cache:
        from evaluation.retrievers import DenseFlat
        cache["dense"] = DenseFlat(dataset.corpus, DATA / "cache")
    return cache["dense"]


def _source_factory(dataset, args, dense_cache):
    def make(spec):
        from evaluation import retrievers as r
        options = {k: v for k, v in spec.items() if k != "type"}
        kind = spec["type"]
        if kind == "bm25" and args.es_url:
            suffix = options.pop("index_suffix", "")
            return r.ElasticsearchBM25(args.es_url, args.es_index + suffix, **options)
        if kind == "bm25":
            if options:
                raise SystemExit(f"bm25 options {options} need --es-url")
            return r.InMemoryBM25(dataset.corpus)
        if kind == "dense":
            return _dense(dataset, dense_cache)
        if kind == "app_documents":
            return r.AppDocumentSearch(dataset.corpus, _dense(dataset, dense_cache))
        if kind == "prod_es":
            return r.ProductionIncidentSearch()
        if kind == "prod_milvus":
            return r.ProductionMilvusSearch(args.milvus_filter)
        raise SystemExit(f"unknown source type: {kind}")
    return make


def cmd_run(args):
    systems = json.loads(Path(args.config).read_text(encoding="utf-8"))["systems"]
    if args.systems:
        unknown = set(args.systems) - set(systems)
        if unknown:
            raise SystemExit(f"unknown systems: {sorted(unknown)}")
        systems = {n: systems[n] for n in args.systems}
    baseline = args.baseline or next(iter(systems))
    if baseline not in systems:
        raise SystemExit(f"baseline '{baseline}' is not among the systems being run")

    kinds = {s["type"] for system in systems.values() for s in system["sources"]}
    local = bool(kinds & {"bm25", "dense", "app_documents"}) or any(
        s.get("rerank_depth") or s.get("mmr") for s in systems.values())
    dataset = load_dataset(args.dataset, args.split, require_corpus=local)
    queries = dataset.queries[: args.limit] if args.limit else dataset.queries
    if args.typos:
        queries = [dataclasses.replace(q, query=add_typo(q.query)) for q in queries]

    reranker = None
    if any(s.get("rerank_depth") for s in systems.values()):
        from evaluation.retrievers import CrossEncoderReranker
        reranker = CrossEncoderReranker(dataset.corpus)
    dense_cache = {}
    vectors = _dense(dataset, dense_cache).vectors if any(s.get("mmr") for s in systems.values()) else None
    runner = Runner(queries, _source_factory(dataset, args, dense_cache), reranker, args.k,
                    log=lambda m: print(m, file=sys.stderr, flush=True), vectors=vectors)
    results = {name: runner.run(name, system) for name, system in systems.items()}

    from config import config
    metrics = [m for m in ("ndcg@10", "recall@3", "mrr", "aspect_recall@3") if m in next(iter(results.values()))["metrics"]]
    report = {
        "meta": {
            "dataset": dataset.name, "split": (args.split or "all") + (" + SYNTHETIC TYPOS" if args.typos else ""), "queries": len(queries),
            "corpus_documents": len(dataset.corpus), "limited": bool(args.limit),
            "verified_by": sorted({q.verified_by for q in queries}),
            "timestamp": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
            "bm25_backend": "elasticsearch" if args.es_url else "in-memory (no fuzziness)",
            "embedding_model": config.EMBEDDING_MODEL, "reranker_model": config.RERANKER_MODEL,
            "machine": f"{platform.system()} {platform.processor()}", "baseline": baseline,
            "recall_ceiling@3": recall_ceiling_at_k([q.relevant for q in queries], 3),
        },
        "results": results,
        "comparison": compare(results, baseline, metrics),
    }
    text = to_markdown(report)
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        for res in results.values():  # keep only what paired comparisons need
            res["per_query"] = {q: {m: round(row[m], 4) for m in metrics if m in row} for q, row in res["per_query"].items()}
        out.with_suffix(".json").write_text(json.dumps(report), encoding="utf-8")
        out.with_suffix(".md").write_text(text, encoding="utf-8")
    print(text)


def cmd_answers(args):
    from evaluation.answers import JUDGES, answers_to_markdown, evaluate_answers, judge_quality, load_answers
    corpus = load_dataset(args.dataset).corpus
    answers = load_answers(args.answers or Path(args.dataset) / "answers.jsonl", corpus, args.split)
    results = []
    for name in args.judge:
        judge = JUDGES[name]() if args.threshold is None else JUDGES[name](args.threshold)
        result = evaluate_answers(answers, corpus, judge)
        results.append({**result, "quality": judge_quality(result, answers)})
    meta = {"dataset": Path(args.dataset).name, "split": args.split or "all", "answers": len(answers),
            "timestamp": dt.datetime.now().astimezone().isoformat(timespec="seconds")}
    text = answers_to_markdown(meta, results)
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.with_suffix(".json").write_text(json.dumps({"meta": meta, "results": results}), encoding="utf-8")
        out.with_suffix(".md").write_text(text, encoding="utf-8")
    print(text)


def cmd_validate(args):
    ds = load_dataset(args.dataset, require_corpus=False)
    splits = {}
    for q in ds.queries:
        splits[q.split] = splits.get(q.split, 0) + 1
    judged = sum(len(q.relevant) for q in ds.queries)
    print(f"OK: {len(ds.queries)} queries {splits}, {judged} judgements, {len(ds.corpus)} corpus documents")


def cmd_index(args):
    from evaluation.retrievers import ElasticsearchBM25
    ds = load_dataset(args.dataset)
    ElasticsearchBM25(args.es_url, args.es_index).build(ds.corpus, args.analyzer)
    print(f"Indexed {len(ds.corpus)} documents into {args.es_index}")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m evaluation")
    sub = parser.add_subparsers(required=True)

    p = sub.add_parser("fetch", help="download a public human-judged benchmark")
    p.add_argument("name", choices=sorted(PUBLIC))
    p.set_defaults(fn=lambda a: print(fetch_public(a.name, DATA)))

    p = sub.add_parser("validate", help="check a golden dataset")
    p.add_argument("--dataset", required=True)
    p.set_defaults(fn=cmd_validate)

    p = sub.add_parser("index", help="load a corpus into a NEW Elasticsearch index")
    p.add_argument("--dataset", required=True)
    p.add_argument("--es-url", required=True)
    p.add_argument("--es-index", required=True)
    p.add_argument("--analyzer", help="built-in analyzer, for example 'english' (default: standard)")
    p.set_defaults(fn=cmd_index)

    p = sub.add_parser("run", help="evaluate and compare systems")
    p.add_argument("--dataset", required=True)
    p.add_argument("--split", help="for example dev or test (default: all)")
    p.add_argument("--config", default=str(HERE / "configs" / "baseline.json"))
    p.add_argument("--systems", nargs="+")
    p.add_argument("--baseline", help="system to compare against (default: the first)")
    p.add_argument("--k", nargs="+", type=int, default=[1, 3, 5, 10, 20])
    p.add_argument("--limit", type=int, help="use only the first N queries")
    p.add_argument("--typos", action="store_true", help="add one synthetic typo to every query (robustness test)")
    p.add_argument("--es-url", help="use this Elasticsearch for bm25 (default: in-memory BM25)")
    p.add_argument("--es-index", default="itsm_eval")
    p.add_argument("--milvus-filter", default="")
    p.add_argument("--out", help="output path without extension; writes .json and .md")
    p.set_defaults(fn=cmd_run)

    p = sub.add_parser("answers", help="check whether answers are supported by their documents")
    p.add_argument("--dataset", required=True)
    p.add_argument("--answers", help="answers file (default: answers.jsonl in the dataset)")
    p.add_argument("--split")
    p.add_argument("--judge", nargs="+", choices=["lexical", "nli", "llm"], default=["lexical", "nli"],
                   help="llm sends the texts to the configured AI provider")
    p.add_argument("--threshold", type=float, help="for lexical and nli: how sure the judge must be (default: 0.3 and 0.5)")
    p.add_argument("--out", help="output path without extension; writes .json and .md")
    p.set_defaults(fn=cmd_answers)

    args = parser.parse_args(argv)
    if getattr(args, "threshold", None) is not None and "llm" in args.judge:
        parser.error("--threshold does not apply to the llm judge")
    from logger import enhanced_logger
    enhanced_logger.logger.setLevel(logging.WARNING)
    args.fn(args)


if __name__ == "__main__":
    main()
