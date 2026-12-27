Keep SQLite for offline use and PostgreSQL for deployment. Retain the existing static client and provider interfaces to avoid breaking installed clients.
Use BM25 offline. Hashed vectors lost reciprocal rank in synthetic comparisons. Keep real embeddings opt-in. Apply cuisine diversity only after hard filters in surprise and different modes.

V3 keeps the neural comparison optional because reranking adds latency and lacks reliable abstention. The local catalog is small enough for a full vector scan. Feedback is refit per request to keep account boundaries explicit and deletions effective.
