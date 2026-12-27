# V3 measured examples

- Evaluated BM25, MiniLM and cross-encoder reranking on 128 held-out synthetic queries, raising MRR@10 from 0.545 to 0.662 with an additional 103 ms median reranking cost.
- Reduced local FastAPI guest search p95 from 750 to 338 ms at concurrency four using projected catalog reads and content-keyed caching.
- Built a per-account ridge model with time-decayed feedback and evaluated ranking quality and diversity across 12 simulated profiles.

# Select by role

- AI engineer — Implemented evidence-gated BM25 retrieval and optional semantic rank fusion, improving MRR@10 from 0.961 to 0.995 against a synthetic baseline proxy on a 107-query suite.
- AI backend engineer — Batched SQLAlchemy catalog lookups for 1,000 dishes, reducing seeding SELECTs from 1,003 to five, and added user-scoped preference, memory and favorite controls.
- ML engineer — Built reproducible retrieval and personalization evaluations covering 12 simulated preference scenarios and 180 recommendation slots, measuring spice error, cuisine diversity and constraint violations.

## Additional implementation examples

- Implemented local semantic retrieval over 1,000 synthetic dishes using 48-dimensional latent semantic analysis, cosine similarity, reciprocal rank fusion and a five-stage comparison interface.
- Built a reproducible load probe across 128 guest and authenticated requests and instrumented route-level status counts and latency histograms without retaining raw queries.
- Automated Chromium checks for constrained discovery, account onboarding, saved dishes, password rotation and session revocation using isolated SQLite databases.
