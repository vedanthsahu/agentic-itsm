# Architecture decisions

Append new decisions at the end. Do not rewrite old ones; mark them "Superseded by AD-n" instead.

## Decisions found in the existing code

The reasons for these were not recorded anywhere. Where a reason is given, it is an inference.

| Decision | Evidence | Likely reason |
|---|---|---|
| Milvus replaced FAISS | `milvus_service.py` docstring | Scalability (stated in the docstring) |
| Separate retrieval per source: Elasticsearch for incidents, Milvus for files | `rag_snow_service_live.py`, `rag_service.py` | Unknown |
| Cross-encoder for reranking, LLM for filtering incidents | `reranker_service.py`, `llm_filter_incidents` | Unknown |
| One multi-agent graph over ServiceNow, Confluence, documents and logs | `orchestration_service.py` | Unknown |
| Conversation state in hidden HTML comments | `STATE_START` in `rag_snow_service_live.py` | Survives stateless calls (stated in a code comment) |

## AD-1: Evaluation is a separate offline package (2026-12-24, accepted)

`evaluation/` reuses the production embedding model, reranker and query shape, but the API never imports it.
Experiments therefore cannot change production behaviour, and new configurations are JSON, not code.
The cost is that a few query definitions exist twice. The `prod_es` adapter exists to check that they match.

## AD-2: Relevance labels must name who verified them (2026-12-24, accepted)

The loader rejects any query without `verified_by`. This prevents generated or guessed labels from
being reported as measurements. Until Agentic ITSM labels exist, only public human-judged benchmarks are used.

## AD-3: The evaluator bypasses `rerank_documents` (2026-12-24, accepted)

`rerank_documents` hides failures by returning the original order. That is reasonable in production, but an
evaluation would silently score "no reranking" as "reranking". The evaluator calls the same model directly.

## AD-4: Known bugs are recorded as strict expected failures (2026-12-24, accepted)

Bugs whose fix changes production behaviour get a test marked `xfail(strict=True)`. The suite stays green,
the bug stays reproducible, and fixing it forces the marker to be removed.

## AD-5: Documentation lives at the repository root (2026-12-24, accepted)

It covers both the backend and the frontend, so `docs/` and `CLAUDE.md` sit above them.

## AD-6: The GitHub repository is the only source of truth (2026-12-24, accepted)

The local folders from the downloaded zip files were an older snapshot without the multi-agent chat, Confluence and
CloudWatch code. The GitHub version was kept. Only work that existed nowhere else was carried over: the
evaluation framework, tests, documentation, `.env.example`, the setup guide, and one URL fix in the client.

## AD-7: Deployment workflows stay inside `backend/` and `frontend/` (2026-12-24, accepted)

They are inactive there. At the repository root, a push to `master` would try to deploy to production, and their
paths expect separate repositories. Activating them is the owner's decision.

## AD-8: Search improvements ship switched off (2026-12-24, accepted)

A ranking change proven only on public data goes behind a setting whose default keeps the current behaviour.
`ES_EXACT_MATCH_BOOST` is the first case. The owner turns it on after a check on Agentic ITSM data.

## AD-9: Outages are reported, not hidden (2026-12-25, accepted)

When document search is down, the API answers with HTTP 503 instead of "nothing found". A failed Milvus connection is not
tried again for 10 seconds, so that requests do not queue up. `/query` continues with the sources that work.

## AD-10: Repeated log messages are claimed in MongoDB (2026-12-25, accepted)

Before creating a ticket, the API stores a fingerprint of the message, without times and IDs, in `incident_log_claims`.
A second message with the same fingerprint within 24 hours is skipped. If ticket creation fails, the claim is released.
