# cqadupstack-webmasters / test: 254 queries

Measured 2026-12-24T19:53:10+05:30. Relevance judged by: StackExchange duplicate links (public BEIR benchmark).

| System | ndcg@10 | mrr | precision@3 | recall@3 | f1@3 | hit_rate@3 | recall@10 | recall@20 | retrieval p50/p95 ms | rerank p50/p95 ms |
|---|---|---|---|---|---|---|---|---|---|---|
| production_fuzzy_auto | 0.3005 | 0.3036 | 0.1273 | 0.3034 | 0.1673 | 0.3386 | 0.3630 | 0.4076 | 30 / 50 | - |
| no_fuzziness | 0.3369 | 0.3432 | 0.1352 | 0.3143 | 0.1737 | 0.3543 | 0.3993 | 0.4252 | 10 / 16 | - |
| exact_x2_plus_fuzzy | 0.3418 | 0.3499 | 0.1365 | 0.3220 | 0.1773 | 0.3622 | 0.3984 | 0.4353 | 31 / 53 | - |

Differences from `production_fuzzy_auto` (paired bootstrap, 95% interval):

| System | Metric | Delta | 95% interval | Excludes 0 |
|---|---|---|---|---|
| no_fuzziness | ndcg@10 | +0.0364 | [+0.0163, +0.0578] | yes |
| no_fuzziness | recall@3 | +0.0108 | [-0.0180, +0.0404] | no |
| no_fuzziness | mrr | +0.0396 | [+0.0163, +0.0648] | yes |
| exact_x2_plus_fuzzy | ndcg@10 | +0.0413 | [+0.0248, +0.0598] | yes |
| exact_x2_plus_fuzzy | recall@3 | +0.0185 | [-0.0032, +0.0414] | no |
| exact_x2_plus_fuzzy | mrr | +0.0463 | [+0.0262, +0.0689] | yes |
