# Approved chunk retrieval

The RAG path inspects at most 5,000 chunks. It rechecks authorization, freshness, conflicts and price. It fits a small BM25 index on eligible candidates per request. Offline scoring allocates 70% to lexical evidence, 20% to evidence quality and 10% to freshness. Semantic candidates require a compatible model and dimension. Rank fusion can then promote items retrieved by both channels. See [experiment design](evaluation/METHODOLOGY.md).
