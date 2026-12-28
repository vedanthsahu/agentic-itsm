"""CLI: python -m evaluation {fetch,validate,index,run,generate,answers} ... (see evaluation/README.md)"""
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
from evaluation.reports import below_limits, origin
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

    limits = json.loads(Path(args.limits).read_text(encoding="utf-8")) if args.limits else None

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
            "machine": f"{platform.system()} {platform.processor()}", "baseline": baseline, "config": Path(args.config).name,
            "origin": origin(args.dataset, [config.EMBEDDING_MODEL, config.RERANKER_MODEL]),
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
    if limits is not None:
        problems = below_limits(results, limits)
        if problems:
            raise SystemExit("LIMITS NOT MET\n" + "\n".join(problems))
        print("All limits met.")


def cmd_generate(args):
    from config import config
    from evaluation.app_answers import record_app_answers
    if not args.context_only and not config.OPENAI_API_KEY:
        raise SystemExit("Answers need OPENAI_API_KEY. Use --context-only to check the context without an LLM.")
    dataset = load_dataset(args.dataset, args.split)
    records = record_app_answers(dataset.queries[: args.limit] if args.limit else dataset.queries, dataset.corpus,
                                 _dense(dataset, {}), args.service, args.context_only,
                                 log=lambda m: print(m, file=sys.stderr, flush=True))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
    print(f"{len(records)} records in {out}. Score them: python -m evaluation answers --dataset {args.dataset} --answers {out}")


def cmd_answers(args):
    from evaluation.answers import JUDGES, NliJudge, answers_to_markdown, evaluate_answers, judge_quality, load_answers
    dataset = load_dataset(args.dataset)
    corpus = dataset.corpus
    answers = load_answers(args.answers or Path(args.dataset) / "answers.jsonl", corpus, args.split)
    recorded = ["context_text" in a for a in answers]
    if any(recorded) and not all(recorded):
        raise SystemExit("the file mixes answers recorded from the app with others")
    judges = [] if recorded[0] and all("answer" not in a for a in answers) else [
        JUDGES[name]() if args.threshold is None else JUDGES[name](args.threshold) for name in args.judge]
    meta = {"dataset": Path(args.dataset).name, "split": args.split or "all",
            "timestamp": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
            "origin": origin(args.dataset, [NliJudge.MODEL] if any(j.name == "nli" for j in judges) else [])}
    if recorded[0]:
        from evaluation.app_answers import app_answers_to_markdown, context_recall, evaluate_app_answers
        meta["records"], context = len(answers), context_recall(answers, dataset.queries)
        results = [evaluate_app_answers(answers, dataset.queries, judge) for judge in judges]
        report, text = {"meta": meta, "context": context, "results": results}, app_answers_to_markdown(meta, context, results)
    else:
        meta["answers"], results = len(answers), []
        for judge in judges:
            result = evaluate_answers(answers, corpus, judge)
            results.append({**result, "quality": judge_quality(result, answers)})
        report, text = {"meta": meta, "results": results}, answers_to_markdown(meta, results)
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.with_suffix(".json").write_text(json.dumps(report), encoding="utf-8")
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
    p.add_argument("--limits", help="JSON file {system: {metric: lowest allowed score}}; exit with an error below it")
    p.set_defaults(fn=cmd_run)

    p = sub.add_parser("generate", help="run the app's own answer code on the questions and record context and answers")
    p.add_argument("--dataset", required=True)
    p.add_argument("--split")
    p.add_argument("--out", required=True, help=".jsonl file for the records")
    p.add_argument("--context-only", action="store_true", help="stop before the LLM; free, and nothing leaves this computer")
    p.add_argument("--service", choices=["query_service", "rag_service"], default="query_service",
                   help="POST /query (default) or POST /ask")
    p.add_argument("--limit", type=int, help="use only the first N questions")
    p.set_defaults(fn=cmd_generate)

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
