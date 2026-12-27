# Evaluating without production data

Use Python 3.12 from the repository root. Each command runs independently.

- `python -m tasteai.evaluation.run --strict` uses 110 authored requests, a separate seven-dish fixture and additional grounding and multi-restaurant checks. Counts depend on which dishes qualify.
- `python -m tasteai.evaluation.retrieval --out results` compares scoring functions with shared candidates. The 107 labels cover every 13th name, 20 ingredient tags, five spelling variants and five absent terms. Relevance comes from exact catalog fields. Evaluate 102 positive queries separately from the five empty queries. Report macro averages with fixed denominators for precision, binary gains for NDCG and zero reciprocal rank for misses. The baseline approximates prior lexical and hash scoring under uniform evidence quality. This proxy excludes SQL, network and provider calls.
- `python -m tasteai.evaluation.personalization` crosses four target spice scores with three budgets. Compare five vegetarian results per scenario. Cold profiles have no spice provenance. Explicit profiles expose the target. Exploration also changes the mode, so the diversity result is a combined effect.
- `python -m tasteai.evaluation.latency` exercises the ASGI stack in-process with SQLite, five warmups then 50 requests. Use a fresh process. No network transit or concurrent load is included.
