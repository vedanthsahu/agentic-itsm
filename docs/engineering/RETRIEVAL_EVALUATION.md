# Retrieval evaluation

Measured on 2026-12-24 with `backend/evaluation`. Full reports: `backend/evaluation/results/`.

**These results come from public datasets, not from Agentic ITSM data.** No verified Agentic ITSM labels exist yet.
They show which options are worth testing. They do not show how well Agentic ITSM answers its own users.

## Conclusions

1. **Incident search:** ranking exact words above near-misses beat the current query on both datasets. It is built in
   as `ES_EXACT_MATCH_BOOST=2`, off by default.
2. **Document search:** combining keyword and meaning-based search (30/70), without a reranker, was better than the
   current setup on one dataset and equal on the other. It is not in production and needs a new index.
3. **Reranker:** it helped on one dataset and not on the other, and adds about 2 seconds per question on this machine's CPU.
   Decide with Agentic ITSM data.
4. **Standard rank fusion (RRF)** was not significantly different from the current setup on either dataset.

## Held-out comparison

NDCG@10 rates the order of the first 10 results. Recall@3 is the share of relevant documents among the first 3, which
is how many the answer model sees. Higher is better; 1.0 is perfect.

| System | Webmasters NDCG@10 | Webmasters Recall@3 | SciFact NDCG@10 | SciFact Recall@3 |
|---|---|---|---|---|
| Dense + reranker (**current, documents**) | 0.3914 | 0.3482 | 0.6914 | 0.6893 |
| BM25 (**current, incidents**, before the LLM filter) | 0.3005 | 0.3034 | 0.6247 | 0.6118 |
| BM25, exact-match boost 2 | 0.3418 | 0.3220 | 0.6669 | 0.6718 |
| Dense only | 0.3936 | 0.3631 | 0.6451 | 0.6603 |
| Hybrid, RRF | 0.3699 | 0.3492 | 0.6765 | 0.6939 |
| Hybrid, RRF + reranker | 0.3882 | 0.3552 | 0.7013 | 0.7003 |
| Hybrid, weighted 30/70 | **0.4316** | **0.3980** | 0.6957 | **0.7089** |
| Hybrid, weighted 30/70 + reranker | 0.3949 | 0.3519 | **0.7015** | 0.7020 |

Precision, F1, Hit Rate, MRR and other cut-offs are in the reports.

Differences whose 95% interval excludes zero (paired bootstrap, NDCG@10):

| Comparison | Webmasters | SciFact |
|---|---|---|
| Exact-match boost, compared with current BM25 | +0.041 [+0.025, +0.060] | +0.042 [+0.023, +0.063] |
| Hybrid 30/70, compared with dense + reranker | +0.040 [+0.015, +0.066] | No clear difference |
| Dense only, compared with dense + reranker | No clear difference | -0.046 [-0.072, -0.022] |

For Recall@3, the boost gained +0.060 on SciFact; the gain on Webmasters (+0.019) could be chance.

### Misspelt queries

One synthetic typo was added to every query, because typos are the reason for fuzzy matching (NDCG@10):

| Incident query | Webmasters | SciFact |
|---|---|---|
| Current (fuzzy) | 0.3020 | 0.6281 |
| No fuzziness | 0.2954 | 0.6262 |
| Exact-match boost 2 | 0.3186 | 0.6533 |

The boost's gain is clear on SciFact; on Webmasters it could be chance.

### Latency

Milliseconds per query on one Windows machine (CPU only, 6 threads), median / 95th percentile, for the Webmasters data (17,405 documents):

| Stage | Time |
|---|---|
| BM25, current query | 23 / 36 |
| Dense, embedding plus exact search | 13 / 15 |
| Hybrid, sources one after another | 37 / 53 |
| Reranking 20 documents | 1,934 / 2,545 |

The reranker was timed again with nothing else running (25 queries). The reports show slightly higher times because other
work was running. Compare stages with each other; do not read these as production times.

## Method

- **Data:** Webmasters (CQADupStack, 254 test queries, 17,405 forum posts; the task is finding duplicate questions) and
  SciFact (300 test queries, 5,183 abstracts). Both have human relevance judgements and come from the BEIR collection.
- **Tuning:** settings were chosen on separate queries: 252 from Webmasters and 300 from the SciFact training split.
  The test queries were used only for the comparison above.
- **Same components as production:** the same embedding model, reranker and Elasticsearch query (version 8.12). The real
  `search_incidents` function was also run on all 254 Webmasters queries and gave the same scores, with the boost on and off.

### Tuning results (NDCG@10)

| Incident query | Webmasters | with typos | SciFact | with typos |
|---|---|---|---|---|
| Current (fuzzy) | 0.2645 | 0.2691 | 0.6449 | 0.6406 |
| No fuzziness | 0.3038 | 0.2549 | 0.6349 | 0.6146 |
| Exact-match boost 2 | 0.3040 | 0.2872 | 0.6631 | 0.6449 |

Boost 2 was the only variant at least as good as the current query in all four columns.

| Document search | Webmasters | SciFact |
|---|---|---|
| Dense only | 0.4158 | 0.6426 |
| Hybrid 30/70 | 0.4359 | 0.6967 |
| Hybrid 50/50 | - | 0.7120 |

30/70 was chosen because it was the only mix significantly better than dense only on both datasets.

## Demo data: MMR and faithfulness

Measured on 2026-12-27 with the made-up dataset in `backend/evaluation/golden/demo` (100 test questions, 540 documents).
**The data is synthetic.** It shows that the tools work and how the options relate, not how good the app is.

| System | NDCG@10 | Precision@3 | Recall@3 | Aspect recall@3 |
|---|---|---|---|---|
| Dense + reranker (**current, documents**) | 0.8374 | 0.8967 | 0.5042 | 0.5583 |
| BM25 | 0.6613 | 0.6533 | 0.3917 | 0.3000 |
| Dense only | 0.8151 | 0.8467 | 0.4617 | 0.6333 |
| Hybrid, weighted 30/70 | 0.8411 | 0.9067 | 0.4983 | 0.6250 |
| Dense + reranker + MMR 0.7 | 0.8183 | 0.8800 | 0.4933 | 0.6417 |

- Recall@3 cannot exceed 0.55 here, because every question has 4 or 12 relevant documents.
- **MMR is a trade-off.** It covers more of the possible causes (+0.083, 95% interval +0.042 to +0.133) but loses a little
  Recall@3 (-0.011) and NDCG@10 (-0.019). Try it on real questions before adding it to the app.
- **The reranker** puts more relevant documents in the first 3 (Recall@3 +0.043 over dense only). Its gain in NDCG@10 (+0.022)
  could be chance, and it takes about 0.32 s per question on the test computer.
- Hybrid search without a reranker was not measurably different from the current search, and much faster.
- The app's own document search, run with a stand-in for Milvus, had the same Precision@3 and Recall@3 as the evaluator's
  copy of it.
- A first run on 2026-12-26 had 50 test questions, which are part of these 100. There, MMR's gain could still be chance and the
  reranker's gain in NDCG@10 could not. The settings were not changed in between.

How well the faithfulness judges find unsupported statements (180 answers, 420 labelled statements):

| Judge | Found, of all unsupported | Right, when it reports one | Right on contradictions |
|---|---|---|---|
| Word matching | 70% | 83% | 40% |
| Local model (NLI) | 99% | 72% | 98% |

Use the local model. It is strict: about 1 in 6 correct statements is reported as unsupported, so its scores are too low
rather than too high. The answers were written for this test. Answers of the app itself have not been scored.

### Does the needed information reach the AI?

The app's own search and context code, run on the same 100 questions without the LLM steps:

| Questions | Needed facts found in the context |
|---|---|
| About one cause (60) | 98% |
| About a problem with three possible causes (40) | 56% of the three solutions |

For a broad question the AI usually sees one or two of the three possible solutions, because only 3 documents are passed on
and several often describe the same cause. An answer can then sound complete without being so.

## Limits

- Public forum posts and scientific abstracts differ from incidents and company documents.
- Except in the demo data section, only the public datasets were used.
- The LLM steps were not included: question rewriting, keyword extraction, the incident filter and the final answer.
- Dense search was exact. Milvus uses an approximate index, so its results may differ slightly.
- Access filters, chunking, Confluence and CloudWatch search were not evaluated.
- Library versions on the test machine differ from the pinned ones (sentence-transformers 5.1 instead of 4.1).

## Next step

Label about 100 Agentic ITSM questions, then run the same comparison. Instructions: `backend/evaluation/README.md`.
