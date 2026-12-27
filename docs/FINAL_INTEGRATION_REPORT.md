# TasteAI v2 review

[PR #2](https://github.com/charan32162/TasteAI/pull/2) combines the changes on upgrade/tasteai-v2. Review [changed files](https://github.com/charan32162/TasteAI/pull/2/files) in the order below. Main is unchanged.

| Area | Original | Integration |
|---|---|---|
| Startup | Per-dish reads | Two dish batches, three venue reads and a readiness probe |
| Discovery | Protein and attribute rules | Common named dishes, meal types, list exclusions, stricter combined budgets, price gap explanation |
| Control | Save and feedback | Remove saved demo dishes, reset soft preferences and erase conversation memories |
| Experience | Search and profile | Refine, explain, compare up to three, sort alternatives, filter listed ingredients and check approved evidence |
| Retrieval | Token overlap and local feature hashing | BM25, aliases, optional semantic rank fusion, abstention on unverifiable restrictions |
| Evidence | Existing synthetic regression suite | Added ranking, preference, latency and Chromium checks |

[Architecture](ARCHITECTURE.md) · [Results](evaluation/RESULTS.md) · [Verification](progress/TEST_RESULTS.md) · [Setup](LOCAL_SETUP.md) · [Limits](LIMITATIONS.md) · [Demo](portfolio/DEMO_SCRIPT.md) · [Interview practice](portfolio/INTERVIEW_PREPARATION.md)

![Discovery](screenshots/desktop.jpg)

[Mobile comparison](screenshots/compare-mobile.jpg)

Decision: suitable for a supervised offline portfolio demo. Keep public deployment on hold until data rights, independent quality evaluation, operational controls and accessibility have been reviewed.
