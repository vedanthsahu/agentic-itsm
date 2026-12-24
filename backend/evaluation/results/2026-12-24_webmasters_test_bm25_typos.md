# cqadupstack-webmasters / test + SYNTHETIC TYPOS: 254 queries

Measured 2026-12-24T19:53:10+05:30. Relevance judged by: StackExchange duplicate links (public BEIR benchmark).

| System | ndcg@10 | mrr | precision@3 | recall@3 | f1@3 | hit_rate@3 | recall@10 | recall@20 | retrieval p50/p95 ms | rerank p50/p95 ms |
|---|---|---|---|---|---|---|---|---|---|---|
| production_fuzzy_auto | 0.3020 | 0.3078 | 0.1273 | 0.2995 | 0.1655 | 0.3386 | 0.3618 | 0.4098 | 29 / 48 | - |
| no_fuzziness | 0.2954 | 0.2977 | 0.1168 | 0.2829 | 0.1557 | 0.3071 | 0.3540 | 0.3947 | 10 / 16 | - |
| exact_x2_plus_fuzzy | 0.3186 | 0.3237 | 0.1247 | 0.2993 | 0.1656 | 0.3307 | 0.3823 | 0.4150 | 30 / 52 | - |

Differences from `production_fuzzy_auto` (paired bootstrap, 95% interval):

| System | Metric | Delta | 95% interval | Excludes 0 |
|---|---|---|---|---|
| no_fuzziness | ndcg@10 | -0.0066 | [-0.0341, +0.0213] | no |
| no_fuzziness | recall@3 | -0.0167 | [-0.0517, +0.0195] | no |
| no_fuzziness | mrr | -0.0102 | [-0.0409, +0.0202] | no |
| exact_x2_plus_fuzzy | ndcg@10 | +0.0167 | [-0.0058, +0.0392] | no |
| exact_x2_plus_fuzzy | recall@3 | -0.0003 | [-0.0258, +0.0254] | no |
| exact_x2_plus_fuzzy | mrr | +0.0158 | [-0.0094, +0.0412] | no |
