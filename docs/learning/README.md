# Learning a taste model from sparse feedback

A user who rates a rice dish highly may like another rice dish without rating it first. The model estimates which shared features predict positive or negative responses. It fits separately for each account, on demand, without external services. It never stores a vector between requests. The existing ranker handles explicit preferences, dietary and budget filters, ratings for individual dishes, novelty and mode selection.

## Features and fitting

Each dish becomes a sparse unit vector. Cuisine has weight 1.2, listed ingredients 1 each, category 0.9, taste tags 0.7, meal type 0.6 and the spice bucket 1. Runtime omits the spice bucket when the profile already has spice provenance, including a mixed signal. Unit normalization makes the dot product between two dish vectors a cosine similarity. The fitted coefficient vector represents a single user's estimated preferences.

For labeled items, minimize the sum of squared residuals weighted by 2 raised to minus age in days divided by 60, plus the squared Euclidean norm of the coefficient vector. The deterministic implementation takes 24 full-batch gradient steps from zero with step size 1 / (1 + sum of observation weights) on the half-scaled objective. Regularization shrinks sparse and old signals. There is no fitted intercept. Training uses up to 128 distinct dishes with recent feedback and skips weights below 0.001.

| Action | Effect on the learned component |
|---|---|
| Five or four stars | Targets +1 or +0.5 |
| One or two stars | Targets −1 or −0.5 |
| Three stars | Clears the current signal for that dish |
| Save | New bookmarks do not train the model. Legacy saves without learning context retain their original +0.35 signal. |
| Reject | Negative target −1 |
| Tried without rating | No training label |
| Remove a feedback event | Refit from remaining events. An older label for that dish may become active again |
| Reset soft profile settings | Existing events stay visible and stop contributing to learning. |

Runtime uses event-time dish snapshots when available and the complete catalog as a fallback. Only eligible candidates can receive an adjustment. Dishes with a direct history score skip the additional model adjustment. The experiment below uses a fixed, disjoint test set.

The latest eligible label per dish wins. Unrated attempts do not overwrite it. The ranker receives a bounded adjustment of up to 12 points, with confidence ramping up over four examples. Higher exploration reduces the adjustment. Different and surprise modes halve it again before the existing cuisine-diversity pass. When data is absent, the base score is unchanged. The trace reports the base score, example count, model version and applied adjustment. Non-zero changes explain the strongest contributing feature on the candidate. Event notes and identifiers are excluded from training features and model output.

## Reproduction and limitations

Run these commands from the repository root.

```powershell
python -m unittest tasteai.tests.test_learning -v
python -m tasteai.evaluation.learning
```

The [recorded experiment](results.json) sorts 1,000 fictional dishes by SHA-256 of their IDs. The first 600 form the training pool and the other 400 form a disjoint evaluation set. Each of 12 synthetic profiles targets a cuisine or listed ingredient. Four positives and four negatives from the training pool receive five- and one-star ratings. The benchmark uses exactly the same held-out menu and base scores for both arms. It then adds the learned adjustment to one arm. No individual held-out dish has previous ratings. A relevant result has the target attribute. Precision counts relevant items in the first ten. NDCG uses binary gains, logarithmic discounts and the ideal ranking of the same held-out list. Results are macro means over all profiles.

| Metric | Static ranking | With learning |
|---|---:|---:|
| Precision@10 | 0.06667 | 0.14167 |
| NDCG@10 | 0.07306 | 0.18187 |
| Distinct cuisines@10 | 8.00 | 7.08 |

Synthetic relevance improved and cuisine coverage fell. Attribute-derived labels favor a model that can observe those attributes. These results do not establish real-world relevance, satisfaction or causal lift. There is no suitable population interaction log for collaborative filtering or supervised learning-to-rank. A future consented temporal split should compare against the existing hand-tuned and learned components with exposure bias documented. This model applies to catalog dishes, excluding approved-menu evidence records without a matching catalog ID.

## Diversity comparison

Running `python -m tasteai.evaluation.learning` also applies the existing three-point cuisine promotion rule to the learned ranking. Distinct cuisines at ten increased from 7.08 to 9.17. Precision@10 fell from 0.14167 to 0.11667 and NDCG@10 fell from 0.18187 to 0.16024. Discovery keeps promotion in the exploratory modes.
