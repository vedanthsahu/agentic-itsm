# Retrieval evaluation

Measures and compares retrieval configurations against human-verified relevance labels.
The API does not import this package, so it cannot affect production.

Results and conclusions: [docs/engineering/RETRIEVAL_EVALUATION.md](../../docs/engineering/RETRIEVAL_EVALUATION.md).

## Quick start

Run from `backend/` with the project's virtual environment.

```bash
python -m pytest tests -q                      # no services needed
python -m evaluation fetch scifact             # public benchmark, saved in data/eval/ (gitignored)
python -m evaluation validate --dataset data/eval/scifact
python -m evaluation run --dataset data/eval/scifact --split test --limit 50
```

Without `--es-url`, BM25 runs in memory, with no fuzziness. This is enough for a smoke test
but does not match production. For production-equivalent BM25, use Elasticsearch 8.12:

```bash
python -m evaluation index --dataset DIR --es-url http://localhost:9200 --es-index itsm_eval
python -m evaluation run   --dataset DIR --es-url http://localhost:9200 --es-index itsm_eval \
    --config evaluation/configs/final.json --split test --out evaluation/results/NAME
```

`index` only creates new indices and refuses to touch an existing one. Set `HF_HUB_OFFLINE=1`
once the models are cached; it avoids a slow network check at start-up.

## Files

| File | Contents |
|---|---|
| `metrics.py` | Precision, Recall, F1, NDCG, Hit Rate at K, and MRR. Supports graded relevance. |
| `dataset.py` | Golden dataset format and validation; public benchmark download |
| `retrievers.py` | BM25, dense, RRF and weighted fusion, cross-encoder, live production adapters |
| `runner.py` | Runs systems, times them, compares them with a paired bootstrap |
| `configs/*.json` | System definitions. Add an experiment here; no code change is needed. |
| `results/` | Saved reports (JSON and Markdown) |

## Metric definitions

- A document is relevant when its grade is 1 or more. NDCG uses the grade itself (linear gain, as in BEIR).
- Precision@K always divides by K. With one relevant document per query, Precision@3 cannot exceed 0.33.
- MRR looks at the whole returned list: up to 100 documents, or 20 after reranking.
- Retrieval latency is the sum of the sources, run one after another. Reranking latency is timed
  one query at a time on 25 queries, because the quality scores are computed in batches.
- "Excludes 0" means the 95% bootstrap interval of the difference does not contain zero.
  Many comparisons are made at once, so treat a borderline "yes" with caution.

## Building the Agentic ITSM golden dataset

No verified Agentic ITSM labels exist yet, so nothing here measures Agentic ITSM's own data.

1. Create a directory such as `data/eval/agentic_itsm/`. It is gitignored, so real incident text stays private.
2. Add `queries.jsonl`, one object per line, starting from `golden/queries.template.jsonl`:

   | Field | Meaning |
   |---|---|
   | `query_id` | Unique and stable |
   | `query` | A real user question, typos included |
   | `relevant` | Document ID to grade: 2 = answers the question, 1 = useful, 0 = checked and not relevant |
   | `verified_by` | Who checked the labels. **Required**: records without it are rejected. |
   | `split` | `dev` for tuning, `test` for the final comparison only |
   | `verified_at`, `notes` | Optional |

3. Document IDs:
   - Incidents: the ServiceNow number, for example `INC0012345`.
   - Uploaded documents: `<file_id>:<chunk_index>`, as stored in Milvus. Re-uploading a file changes its `file_id`.
4. Add `corpus.jsonl` (`doc_id`, `title`, `text`) to test offline. For incidents, `title` is the
   Short Description and `text` is the Description. It is not needed with `configs/live.json`.
5. Label the pooled top results of several systems (BM25, dense, hybrid), not just one.
   Otherwise the labels favour the system they came from.
6. Aim for at least 100 queries, about half `dev` and half `test`.

## Evaluating live services

`configs/live.json` calls the production search functions. Configure `ES_HOST`, `ES_INDEX` and
`MILVUS_*` as for the API.

- `prod_es` was checked on 2026-12-24 against a local Elasticsearch 8.12 (254 queries). It scored the same as the
  evaluator's own copy of the query, with and without `ES_EXACT_MATCH_BOOST`. It returns at most 10 results, as in production.
- `prod_milvus` has not been run against a real Milvus.
- Connecting to Milvus creates the collection if it does not exist, as the API does.
- Pass the user's access filter with `--milvus-filter`.
- The LLM steps (query rewriting, keyword extraction, incident filter) are not included; they need an OpenAI key.
