# scifact / test: 300 queries

Measured 2026-12-24T19:53:19+05:30. Relevance judged by: SciFact annotators (public BEIR benchmark).

| System | ndcg@10 | mrr | precision@3 | recall@3 | f1@3 | hit_rate@3 | recall@10 | recall@20 | retrieval p50/p95 ms | rerank p50/p95 ms |
|---|---|---|---|---|---|---|---|---|---|---|
| production_fuzzy_auto | 0.6247 | 0.5976 | 0.2178 | 0.6118 | 0.3164 | 0.6333 | 0.7480 | 0.8188 | 38 / 73 | - |
| no_fuzziness | 0.6537 | 0.6236 | 0.2344 | 0.6623 | 0.3416 | 0.6867 | 0.7843 | 0.8114 | 9 / 13 | - |
| exact_x2_plus_fuzzy | 0.6669 | 0.6396 | 0.2389 | 0.6718 | 0.3474 | 0.6967 | 0.7918 | 0.8366 | 36 / 68 | - |

Differences from `production_fuzzy_auto` (paired bootstrap, 95% interval):

| System | Metric | Delta | 95% interval | Excludes 0 |
|---|---|---|---|---|
| no_fuzziness | ndcg@10 | +0.0290 | [+0.0056, +0.0538] | yes |
| no_fuzziness | recall@3 | +0.0506 | [+0.0150, +0.0872] | yes |
| no_fuzziness | mrr | +0.0260 | [-0.0000, +0.0530] | no |
| exact_x2_plus_fuzzy | ndcg@10 | +0.0423 | [+0.0226, +0.0634] | yes |
| exact_x2_plus_fuzzy | recall@3 | +0.0600 | [+0.0267, +0.0934] | yes |
| exact_x2_plus_fuzzy | mrr | +0.0421 | [+0.0204, +0.0645] | yes |
