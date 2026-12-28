"""Runs the app's own answer code on golden questions, records what it did, and scores it.

Only Milvus is replaced (by `demo_data.milvus`). The search, the reranking, the building of the
context, the prompts and the LLM are the app's. Pages that the app fetches afterwards with its
PDF tool are not recorded.
"""
from __future__ import annotations

import asyncio
import importlib
import time
from types import SimpleNamespace
from typing import Dict, List, Sequence

from evaluation.answers import split_claims
from evaluation.dataset import GoldenQuery
from evaluation.retrievers import use_demo_milvus

SERVICES = ("query_service", "rag_service")  # POST /query and the orchestrator; POST /ask
DECLINED = "have enough information in the documents"  # from the app's prompts
MAX_FAILURES = 3


def record_app_answers(queries: Sequence[GoldenQuery], corpus: Dict[str, dict], dense, service="query_service",
                       context_only=False, log=lambda message: None) -> List[dict]:
    """One record per question. `context_only` stops before the LLM: it searches with the question
    as it is, while the app lets the LLM rewrite it first."""
    app = importlib.import_module(f"services.{service}")
    use_demo_milvus(corpus, dense)
    retrieve, build = app.retrieve_documents, app.build_context_with_images
    seen: dict = {}

    async def recording_retrieve(question, filter_expression):
        seen["documents"] = documents = await retrieve(question, filter_expression)
        return documents

    async def recording_build(documents):
        seen["context"] = context = await build(documents)
        return context

    async def run() -> List[dict]:
        records, failures = [], 0
        for q in queries:
            seen.clear()
            record = {"answer_id": q.query_id, "query_id": q.query_id, "split": q.split, "query": q.query}
            started = time.perf_counter()
            try:
                if context_only:
                    await app.build_context_with_images(await app.retrieve_documents(q.query, ""))
                else:
                    result = await app.generate_answer_from_question(q.query, SimpleNamespace(messages=[]), "")
                    record.update(answer=result["answer"], search_query=result["vector_search_query"])
                failures = 0
            except Exception as e:
                if context_only:
                    raise
                record["error"], failures = str(e), failures + 1
            record["seconds"] = round(time.perf_counter() - started, 3)
            # The app hides both problems and goes on, which would look like a bad score.
            if seen.get("documents") == []:
                raise RuntimeError("the search returned nothing; see the log")
            if any("rerank_score" not in d for d in seen.get("documents", [])):
                raise RuntimeError("reranking failed; see the log")
            record["contexts"] = [d["file_id"] for d in seen.get("documents", [])]
            record["context_text"] = seen.get("context", "")
            records.append(record)
            if failures == MAX_FAILURES:
                raise RuntimeError(f"{MAX_FAILURES} answers in a row failed, the last with: {record['error']}")
            log(f"{len(records)}/{len(queries)} {q.query_id}")
        return records

    app.retrieve_documents, app.build_context_with_images = recording_retrieve, recording_build
    try:
        return asyncio.run(run())
    finally:
        app.retrieve_documents, app.build_context_with_images = retrieve, build


def _plain(text: str) -> str:
    return " ".join(text.split()).casefold()


def fact_share(facts: Sequence[str], text: str) -> float:
    """Share of the facts that occur word for word, apart from case and line breaks."""
    text = _plain(text)
    return sum(_plain(f) in text for f in facts) / len(facts)


def _mean(values):
    return sum(values) / len(values) if values else None


def context_recall(records: Sequence[dict], queries: Sequence[GoldenQuery]) -> dict:
    """Whether the needed facts reached the context, over the questions that have `facts`."""
    facts = {q.query_id: q.facts for q in queries if q.facts}
    scored = [(len(facts[r["query_id"]]), fact_share(facts[r["query_id"]], r["context_text"]))
              for r in records if r["query_id"] in facts and "error" not in r]
    return {"questions": len(scored), "context_recall": _mean([s for _, s in scored]),
            "one_fact": _mean([s for n, s in scored if n == 1]),
            "several_facts": _mean([s for n, s in scored if n > 1]),
            "nothing_found": sum(s == 0 for _, s in scored)}


def evaluate_app_answers(records: Sequence[dict], queries: Sequence[GoldenQuery], judge) -> dict:
    """Faithfulness: share of an answer's sentences that its context supports. Answers that decline, or
    that were given without a search, claim nothing from documents and are only counted.
    Correctness: share of the reference answer's sentences that the answer supports. Declining counts
    as 0, because every golden question has an answer in the documents."""
    reference = {q.query_id: split_claims(q.reference) for q in queries if q.reference}
    answered = [r for r in records if "error" not in r]
    declined = [r for r in answered if DECLINED in _plain(r["answer"])]
    faithful, correct, unsupported = [], [], []
    for r in answered:
        claims = split_claims(r["answer"])
        if claims and r["contexts"] and r not in declined:
            verdicts = judge.supported_claims(claims, _blocks(r["context_text"]))
            faithful.append(sum(verdicts) / len(verdicts))
            if not all(verdicts):
                unsupported.append({"answer_id": r["answer_id"], "claims": [c for c, ok in zip(claims, verdicts) if not ok]})
        if r["query_id"] in reference:
            wanted = reference[r["query_id"]]
            verdicts = judge.supported_claims(wanted, [" ".join(claims)] if claims and r not in declined else [])
            correct.append(sum(verdicts) / len(wanted))
    return {"judge": judge.name, "answers": len(answered), "faithfulness": _mean(faithful), "correctness": _mean(correct),
            "declined": len(declined), "no_search": sum(not r["contexts"] for r in answered),
            "failed": len(records) - len(answered), "unsupported": unsupported}


def _blocks(context: str) -> List[str]:
    """The context in paragraphs, because a small judge model reads only a few hundred words at once."""
    return [b.strip() for b in context.split("\n\n") if b.strip()]


def app_answers_to_markdown(meta: dict, context: dict, results: Sequence[dict]) -> str:
    def cell(value):
        return "-" if value is None else f"{value:.3f}"

    lines = [f"# {meta['dataset']} / {meta['split']}: {meta['records']} questions through the app", "",
             f"Measured {meta['timestamp']}.", "", "Did the needed facts reach the context?", "",
             "| questions | context recall | questions with one fact | with several facts | nothing found |", "|---|---|---|---|---|",
             f"| {context['questions']} | {cell(context['context_recall'])} | {cell(context['one_fact'])} "
             f"| {cell(context['several_facts'])} | {context['nothing_found']} |"]
    if results:
        lines += ["", "| Judge | answers | faithfulness | correctness | declined | answered without a search | failed |",
                  "|---|---|---|---|---|---|---|"]
        lines += [f"| {r['judge']} | {r['answers']} | {cell(r['faithfulness'])} | {cell(r['correctness'])} "
                  f"| {r['declined']} | {r['no_search']} | {r['failed']} |" for r in results]
    return "\n".join(lines) + "\n"
