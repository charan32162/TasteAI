# Ranking lab

Open **Ranking lab** and compare “coconut rice”, “paneer” or “idly”. Set a maximum price, run again, then move the test spice setting from zero to ten. Only the test profile stage should change when changing spice. The lab never loads your account or remembers your inputs. It uses the bundled fictional catalog and cannot verify allergens.

## Request

POST `/api/v1/lab/compare` accepts JSON such as `{"query":"vegan rice","budget_max":250,"spice":7}`. The query is required and limited to 120 characters. Budget is optional and spice defaults to 5 on a 0–10 scale. Unknown fields are rejected. Responses include five top-five lists with IDs, title, price, spice, shared terms and score. Stage durations are incremental and total server time includes eligibility checks and any cold build.

## Ranking

Discovery rules first establish an eligible set using only the supplied query and budget. All five methods use this same set. A shared, per-process index covers the complete public catalog. Document fields include title twice, cuisine, ingredient and taste tags and category.

1. BM25 scores matching terms and promotes exact titles.
2. Latent semantic analysis learns a 48-dimensional space from normalized log TF–IDF rows. A seeded randomized SVD uses eight extra columns and two power iterations. Query and dish vectors share a projection. Cosines below 0.20 receive no credit. The related-dishes feature can also request continuous cosine scores without this threshold.
3. Reciprocal rank fusion combines positive ranks from each list. Missing items get zero contribution.
4. A rule-based reranker applies 60% fusion, 25% term coverage and 15% exact-title bonus.
5. The test profile mixes 80% reranked score with 20% spice proximity, only for existing hits. Scores express ranking signals, never probabilities.

## Reproduce

Run `python -m tasteai.evaluation.lab` from the repository root. See [recorded results](evaluation/lab.json). This isolates retrieval on the same 107 synthetic judgments as the [retrieval proxy](evaluation/METHODOLOGY.md), using structured tags instead of descriptions. No eligibility or simulated spice settings apply in this benchmark. The 102 positive cases contribute to ranking metrics. Five absent terms measure abstention separately. Seeded scores can vary slightly across linear algebra libraries. Timings vary by machine and cache state.

| Method | MRR@10 | Recall@10 | NDCG@5 |
|---|---:|---:|---:|
| BM25 | 0.99510 | 0.88310 | 0.98791 |
| Local LSA | 0.86741 | 0.87421 | 0.87805 |
| Fusion | 0.95212 | 0.88500 | 0.95295 |
| Reranked | 0.98529 | 0.88557 | 0.97796 |

BM25 achieved the strongest first-hit ranking. Reranking recovered some of the rank lost in fusion and gave slightly higher recall at ten. Exact-name queries dominate these labels. The latent model captures local co-occurrence and has no vocabulary outside the catalog. No outside embedding provider, language model or human satisfaction study was involved.
