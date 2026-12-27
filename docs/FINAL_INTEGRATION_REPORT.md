# TasteAI V3 integration

[PR #3 and final merge SHA](https://github.com/charan32162/TasteAI/pull/3) · [Main ZIP](https://github.com/charan32162/TasteAI/archive/refs/heads/main.zip) · [Interview guide](portfolio/V3_INTERVIEW.md)

PR #2 merged at cee2ed055ca90f586626a199823519c223110f22. Fresh checks before and after integration reproduced the earlier retrieval scores. The final PR record identifies the immutable V3 merge and subsequent verification. Use git rev-parse HEAD in a clone to identify its revision.

V3 adds a [reference library](DATA_SOURCES.md), [optional neural ranking](neural/README.md), [per-account learning](learning/README.md), constrained follow-ups, auth error redaction and account-scoped history deletion. Two Telugu exclusions initially failed on 16 of 80 returned slots. After correction, 12 curated prompts yielded zero measured violations. A separate regression covers South Indian refinements.

Local checks ran 241 tests with 239 passes and two opt-in skips. All five optional neural module tests passed separately with network access denied. Paid Places remained off. See [accessibility](accessibility.md), [latency](performance/README.md) and [architecture](ARCHITECTURE.md). This build targets a supervised portfolio demo. No public deployment or release was made.

# TasteAI v2 review

[PR #2](https://github.com/charan32162/TasteAI/pull/2) combines the changes on upgrade/tasteai-v2. Review [changed files](https://github.com/charan32162/TasteAI/pull/2/files) in the order below. This section records the earlier review.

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

## Latest release candidate

The application commit [2a1cad3](https://github.com/charan32162/TasteAI/commit/2a1cad39ace8726850cde62268278e6e3a85330c) adds a Windows launcher, a verified local setup path, and exact-title search. The integration now includes optional onboarding, account insights, session revocation, pantry matching, a [five-method ranking lab](LAB.md), similar dishes, [local metrics and a load probe](OPERATIONS.md), and automated browser checks. See [GitHub Actions](https://github.com/charan32162/TasteAI/actions/runs/52103689665).

Fresh application checkout results: 225 passing tests and one opt-in live test skipped. Four independent Chromium scripts passed. The SQLite migration round trip and model parity check passed. The local demo uses its own database. Existing installs must migrate to 4cee407da920 before serving authenticated requests.

![Ranking lab](screenshots/ranking-lab.jpg)
