# scifact / test + SYNTHETIC TYPOS: 300 queries

Measured 2026-12-24T19:53:19+05:30. Relevance judged by: SciFact annotators (public BEIR benchmark).

| System | ndcg@10 | mrr | precision@3 | recall@3 | f1@3 | hit_rate@3 | recall@10 | recall@20 | retrieval p50/p95 ms | rerank p50/p95 ms |
|---|---|---|---|---|---|---|---|---|---|---|
| production_fuzzy_auto | 0.6281 | 0.6009 | 0.2233 | 0.6301 | 0.3251 | 0.6533 | 0.7513 | 0.8164 | 37 / 69 | - |
| no_fuzziness | 0.6262 | 0.6039 | 0.2222 | 0.6257 | 0.3233 | 0.6500 | 0.7398 | 0.7827 | 9 / 13 | - |
| exact_x2_plus_fuzzy | 0.6533 | 0.6283 | 0.2333 | 0.6551 | 0.3391 | 0.6800 | 0.7751 | 0.8244 | 36 / 70 | - |

Differences from `production_fuzzy_auto` (paired bootstrap, 95% interval):

| System | Metric | Delta | 95% interval | Excludes 0 |
|---|---|---|---|---|
| no_fuzziness | ndcg@10 | -0.0019 | [-0.0299, +0.0268] | no |
| no_fuzziness | recall@3 | -0.0044 | [-0.0439, +0.0339] | no |
| no_fuzziness | mrr | +0.0029 | [-0.0264, +0.0328] | no |
| exact_x2_plus_fuzzy | ndcg@10 | +0.0252 | [+0.0056, +0.0463] | yes |
| exact_x2_plus_fuzzy | recall@3 | +0.0250 | [-0.0067, +0.0567] | no |
| exact_x2_plus_fuzzy | mrr | +0.0274 | [+0.0051, +0.0500] | yes |
