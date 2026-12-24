# cqadupstack-webmasters / test: 254 queries

Measured 2026-12-24T19:47:58+05:30. Relevance judged by: StackExchange duplicate links (public BEIR benchmark).

| System | ndcg@10 | mrr | precision@3 | recall@3 | f1@3 | hit_rate@3 | recall@10 | recall@20 | retrieval p50/p95 ms | rerank p50/p95 ms |
|---|---|---|---|---|---|---|---|---|---|---|
| dense_rerank | 0.3914 | 0.3920 | 0.1509 | 0.3482 | 0.1951 | 0.4055 | 0.4969 | 0.6108 | 13 / 15 | 2222 / 2779 |
| bm25 | 0.3005 | 0.3036 | 0.1273 | 0.3034 | 0.1673 | 0.3386 | 0.3630 | 0.4076 | 23 / 36 | - |
| bm25_optimized | 0.3418 | 0.3499 | 0.1365 | 0.3220 | 0.1773 | 0.3622 | 0.3984 | 0.4353 | 25 / 38 | - |
| dense | 0.3936 | 0.3854 | 0.1522 | 0.3631 | 0.2013 | 0.4213 | 0.5216 | 0.6108 | 13 / 15 | - |
| hybrid_rrf | 0.3699 | 0.3733 | 0.1509 | 0.3492 | 0.1946 | 0.4016 | 0.4630 | 0.5408 | 36 / 50 | - |
| hybrid_rrf_rerank | 0.3882 | 0.3793 | 0.1535 | 0.3552 | 0.1976 | 0.4055 | 0.4835 | 0.5408 | 36 / 50 | 2222 / 2779 |
| hybrid_optimized | 0.4316 | 0.4296 | 0.1654 | 0.3980 | 0.2196 | 0.4567 | 0.5381 | 0.6269 | 37 / 53 | - |
| hybrid_optimized_rerank | 0.3949 | 0.3935 | 0.1549 | 0.3519 | 0.1980 | 0.4094 | 0.4984 | 0.6269 | 37 / 53 | 2222 / 2779 |

Differences from `dense_rerank` (paired bootstrap, 95% interval):

| System | Metric | Delta | 95% interval | Excludes 0 |
|---|---|---|---|---|
| bm25 | ndcg@10 | -0.0909 | [-0.1237, -0.0590] | yes |
| bm25 | recall@3 | -0.0448 | [-0.0832, -0.0075] | yes |
| bm25 | mrr | -0.0883 | [-0.1236, -0.0540] | yes |
| bm25_optimized | ndcg@10 | -0.0496 | [-0.0822, -0.0176] | yes |
| bm25_optimized | recall@3 | -0.0263 | [-0.0635, +0.0103] | no |
| bm25_optimized | mrr | -0.0421 | [-0.0757, -0.0091] | yes |
| dense | ndcg@10 | +0.0022 | [-0.0295, +0.0332] | no |
| dense | recall@3 | +0.0148 | [-0.0294, +0.0591] | no |
| dense | mrr | -0.0066 | [-0.0458, +0.0305] | no |
| hybrid_rrf | ndcg@10 | -0.0215 | [-0.0459, +0.0024] | no |
| hybrid_rrf | recall@3 | +0.0010 | [-0.0316, +0.0338] | no |
| hybrid_rrf | mrr | -0.0187 | [-0.0463, +0.0074] | no |
| hybrid_rrf_rerank | ndcg@10 | -0.0032 | [-0.0232, +0.0185] | no |
| hybrid_rrf_rerank | recall@3 | +0.0070 | [-0.0172, +0.0323] | no |
| hybrid_rrf_rerank | mrr | -0.0127 | [-0.0302, +0.0061] | no |
| hybrid_optimized | ndcg@10 | +0.0402 | [+0.0150, +0.0660] | yes |
| hybrid_optimized | recall@3 | +0.0498 | [+0.0151, +0.0864] | yes |
| hybrid_optimized | mrr | +0.0376 | [+0.0073, +0.0681] | yes |
| hybrid_optimized_rerank | ndcg@10 | +0.0035 | [-0.0119, +0.0210] | no |
| hybrid_optimized_rerank | recall@3 | +0.0037 | [-0.0180, +0.0251] | no |
| hybrid_optimized_rerank | mrr | +0.0015 | [-0.0106, +0.0162] | no |
