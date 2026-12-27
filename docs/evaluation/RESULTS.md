# Local results

| Method | MRR@10 | Recall@5 | Precision@5 | NDCG@5 | Warm p95 ms |
|---|---:|---:|---:|---:|---:|
| Baseline proxy | .96078 | .81483 | .33922 | .95789 | 2.569 |
| BM25 | .99510 | .84296 | .33725 | .98324 | 1.009 |
| BM25 + hash | .99020 | .84399 | .33922 | .98287 | 2.892 |
| Hash fusion | .98284 | .84486 | .34118 | .97819 | 3.686 |

All five absent queries returned empty with BM25. The baseline produced hits for all five. See [raw output](retrieval.json).

Across 12 synthetic profiles, mean absolute spice error went from 3.750 cold to 0.033 explicit. Mean distinct cuisines at five rose from 4.167 explicit to 5.000 in exploration. No vegetarian-label or budget violations in 180 returned slots. These simulations measure adherence to specified preferences. They cannot predict user satisfaction.

In-memory SQLite seeding went from 1,003 SELECTs to five, measured with a SQLAlchemy listener. Single-run empty/repeat times were 454/286 ms before and 88/38 ms after. Query counts are more reproducible than timings. In-process search took 42.77 ms p50, 153.92 ms p95 and 178.51 ms p99.

## Additional experiments

[Ranking lab](../LAB.md) compares four retrieval methods on an expanded set of fields. MRR@10 was 0.99510 for BM25, 0.86741 for local latent semantic analysis, 0.95212 for rank fusion and 0.98529 after reranking. Differences from the hash experiment above include the document fields. Do not interpret this as a neural embedding benchmark.

[Concurrent search](../OPERATIONS.md) completed 128 measured requests without HTTP failures. Guest p95 rose from 148 to 576 ms as concurrency went from one to four. Personalized p95 rose from 176 to 611 ms. These measurements are from an in-process SQLite probe during development. Deployment capacity is unknown.
