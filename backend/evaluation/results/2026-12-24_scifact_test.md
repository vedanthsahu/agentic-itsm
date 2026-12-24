# scifact / test: 300 queries

Measured 2026-12-24T20:08:59+05:30. Relevance judged by: SciFact annotators (public BEIR benchmark).

| System | ndcg@10 | mrr | precision@3 | recall@3 | f1@3 | hit_rate@3 | recall@10 | recall@20 | retrieval p50/p95 ms | rerank p50/p95 ms |
|---|---|---|---|---|---|---|---|---|---|---|
| dense_rerank | 0.6914 | 0.6643 | 0.2533 | 0.6893 | 0.3624 | 0.7133 | 0.8096 | 0.8373 | 13 / 18 | 2543 / 2717 |
| bm25 | 0.6247 | 0.5976 | 0.2178 | 0.6118 | 0.3164 | 0.6333 | 0.7480 | 0.8188 | 29 / 52 | - |
| bm25_optimized | 0.6669 | 0.6396 | 0.2389 | 0.6718 | 0.3474 | 0.6967 | 0.7918 | 0.8366 | 30 / 54 | - |
| dense | 0.6451 | 0.6110 | 0.2378 | 0.6603 | 0.3432 | 0.6833 | 0.7833 | 0.8373 | 13 / 18 | - |
| hybrid_rrf | 0.6765 | 0.6480 | 0.2489 | 0.6939 | 0.3600 | 0.7200 | 0.8027 | 0.8901 | 43 / 67 | - |
| hybrid_rrf_rerank | 0.7013 | 0.6692 | 0.2556 | 0.7003 | 0.3669 | 0.7233 | 0.8359 | 0.8901 | 43 / 67 | 2543 / 2717 |
| hybrid_optimized | 0.6957 | 0.6653 | 0.2567 | 0.7089 | 0.3696 | 0.7267 | 0.8150 | 0.8713 | 44 / 69 | - |
| hybrid_optimized_rerank | 0.7015 | 0.6706 | 0.2567 | 0.7020 | 0.3682 | 0.7267 | 0.8286 | 0.8713 | 44 / 69 | 2543 / 2717 |

Differences from `dense_rerank` (paired bootstrap, 95% interval):

| System | Metric | Delta | 95% interval | Excludes 0 |
|---|---|---|---|---|
| bm25 | ndcg@10 | -0.0668 | [-0.1013, -0.0323] | yes |
| bm25 | recall@3 | -0.0776 | [-0.1220, -0.0328] | yes |
| bm25 | mrr | -0.0667 | [-0.1038, -0.0293] | yes |
| bm25_optimized | ndcg@10 | -0.0245 | [-0.0564, +0.0070] | no |
| bm25_optimized | recall@3 | -0.0176 | [-0.0586, +0.0236] | no |
| bm25_optimized | mrr | -0.0247 | [-0.0587, +0.0089] | no |
| dense | ndcg@10 | -0.0463 | [-0.0720, -0.0216] | yes |
| dense | recall@3 | -0.0290 | [-0.0633, +0.0052] | no |
| dense | mrr | -0.0533 | [-0.0853, -0.0216] | yes |
| hybrid_rrf | ndcg@10 | -0.0149 | [-0.0404, +0.0102] | no |
| hybrid_rrf | recall@3 | +0.0046 | [-0.0312, +0.0396] | no |
| hybrid_rrf | mrr | -0.0162 | [-0.0474, +0.0137] | no |
| hybrid_rrf_rerank | ndcg@10 | +0.0099 | [-0.0081, +0.0289] | no |
| hybrid_rrf_rerank | recall@3 | +0.0110 | [-0.0130, +0.0367] | no |
| hybrid_rrf_rerank | mrr | +0.0050 | [-0.0131, +0.0232] | no |
| hybrid_optimized | ndcg@10 | +0.0043 | [-0.0168, +0.0253] | no |
| hybrid_optimized | recall@3 | +0.0196 | [-0.0119, +0.0516] | no |
| hybrid_optimized | mrr | +0.0010 | [-0.0266, +0.0283] | no |
| hybrid_optimized_rerank | ndcg@10 | +0.0101 | [-0.0049, +0.0264] | no |
| hybrid_optimized_rerank | recall@3 | +0.0127 | [-0.0073, +0.0333] | no |
| hybrid_optimized_rerank | mrr | +0.0064 | [-0.0076, +0.0218] | no |
