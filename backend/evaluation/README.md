# Evaluation

Measures whether search finds the right documents, whether the needed facts reach the AI, and whether answers are correct
and stay with what the documents say (faithfulness). The API does not import this package, so it cannot affect production.

Results and conclusions: [docs/engineering/RETRIEVAL_EVALUATION.md](../../docs/engineering/RETRIEVAL_EVALUATION.md).

## Quick start

Run from `backend/` with the project's virtual environment. The demo dataset needs no server and no API key, only the
models, which are downloaded on first use:

```bash
python -m evaluation run --dataset evaluation/golden/demo --split test --config evaluation/configs/demo.json
python -m evaluation answers --dataset evaluation/golden/demo --split test
```

It is made up (see [demo_data](../demo_data/README.md)). Use it to see that the tools work and to compare settings
roughly, not to predict quality on real data. For that, use public benchmarks or your own labelled questions:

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
| `metrics.py` | Precision, Recall, F1, NDCG, Hit Rate, context precision and aspect recall at K, and MRR. Supports graded relevance. |
| `dataset.py` | Golden dataset format and validation; public benchmark download |
| `retrievers.py` | BM25, dense, RRF and weighted fusion, cross-encoder, MMR, live production adapters |
| `answers.py` | Faithfulness: splits answers into claims and checks each one with a judge |
| `app_answers.py` | Runs the app's own answer code on golden questions, records context and answers, and scores them |
| `reports.py` | What a report was made with (code, dataset, packages, models), and score limits |
| `runner.py` | Runs systems, times them, compares them with a paired bootstrap |
| `configs/*.json` | System definitions. Add an experiment here; no code change is needed. |
| `golden/demo/` | Made-up golden dataset: 540 documents, 200 questions (100 for tuning, 100 for testing), 360 answers |
| `results/` | Saved reports (JSON and Markdown) |

## Metric definitions

- A document is relevant when its grade is 1 or more. NDCG uses the grade itself (linear gain, as in BEIR).
- Precision@K always divides by K. With one relevant document per query, Precision@3 cannot exceed 0.33.
- `recall@K` is the mean over questions (macro). `micro_recall@K` divides all found by all relevant documents, so
  questions with many relevant documents weigh more. The report also states the best recall@3 any search could reach.
- The `.json` result holds the ranked document ids of every question, so that scores can be checked by hand.
- Context precision@K is the average of Precision@i over the ranks that hold a relevant document. It rewards relevant
  documents near the top.
- Aspect recall@K is the share of different answers among the first K documents, for example 2 of 3 possible causes. It is
  averaged over the questions that have `aspects`. This is what MMR is meant to improve.
- MRR looks at the whole returned list: up to 100 documents, or 20 after reranking.
- Retrieval latency is the sum of the sources, run one after another. Reranking latency is timed
  one query at a time on 25 queries, because the quality scores are computed in batches.
- "Excludes 0" means the 95% bootstrap interval of the difference does not contain zero.
  Many comparisons are made at once, so treat a borderline "yes" with caution.

## MMR

MMR (maximal marginal relevance) moves near-copies of a document down so that something new moves up. Add it to a system
as the last step: `"mmr": {"lambda": 0.7, "depth": 20}`. Lambda 1 keeps the order; lower values prefer variety. The app
itself does not use MMR.

## Faithfulness

`answers` splits each answer into sentences and asks a judge whether the documents support them. The score is the share
of supported sentences. It does not tell whether the documents are right or the answer is useful.

| Judge | How | Needs |
|---|---|---|
| `lexical` | All numbers and enough words must occur in the documents | Nothing |
| `nli` | A small local model decides whether the text implies the sentence | 330 MB download |
| `llm` | Asks the model in `LLM_MODEL` | An OpenAI key. Sends the texts to OpenAI and costs money. |

To score your own answers, write one JSON object per line and pass the file with `--answers`:

```json
{"answer_id": "1", "contexts": ["KB0001:0"], "answer": "Update the VPN client to version 5.2."}
```

`contexts` are the documents the answer was based on, with their ids from `corpus.jsonl`. If an answer has labelled
`claims` instead of `answer`, as in the demo dataset, the report also shows how often the judge is right. Check a judge
this way before trusting its scores.

The `llm` judge has been tested with a fake model only.

## The app's own answers

`generate` sends golden questions through the app's answer code and records the exact context and the answer. Only Milvus
is replaced. `answers` then scores the file:

```bash
# Free, no key: does the needed information reach the context?
python -m evaluation generate --dataset evaluation/golden/demo --split test --context-only --out data/eval/context.jsonl
# Needs OPENAI_API_KEY, sends the questions and documents to OpenAI and costs money. Start with --limit 5.
python -m evaluation generate --dataset evaluation/golden/demo --split test --limit 5 --out data/eval/answers.jsonl

python -m evaluation answers --dataset evaluation/golden/demo --split test --answers data/eval/answers.jsonl
```

- **Context recall:** share of a question's `facts` that occur word for word in the context.
- **Correctness:** share of the `reference` answer's sentences that the answer supports, decided by the judge. Declining to
  answer counts as 0, because every golden question has an answer in the documents.
- **Faithfulness:** as above, against the recorded context. Answers that decline or were given without a search are only
  counted.
- The judges make mistakes. On the tuning questions, right answers in other words got a correctness of 0.87 with `nli`,
  answers with a wrong fix 0.38, and answers to another problem 0.02. Compare scores with these, not with 1.
- `--service rag_service` tests `POST /ask` instead of `POST /query`. Pages the app fetches later with its PDF tool are not
  recorded.
- `--context-only` searches with the question as it is. The app lets the LLM rewrite it first.

## Score limits

`run --limits FILE` ends with an error when a score is below its limit, or when a limit cannot be checked:

```bash
python -m evaluation run --dataset evaluation/golden/demo --split test --config evaluation/configs/demo.json \
    --limits evaluation/configs/demo_limits.json
```

Run it after changing search, models or packages. The limits are slightly below the scores of 2026-12-27. It is not run
automatically yet. The `.json` reports state the code version, dataset fingerprint, package versions and model revisions.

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
   | `aspects` | Optional. For questions with several separate answers: document ID to the name of the answer it gives |
   | `facts` | Optional. Texts the answer needs, word for word as in the documents |
   | `reference` | Optional. A correct answer |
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
