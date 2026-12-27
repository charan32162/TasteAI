Audited main c13cd86. Integration branch upgrade/tasteai-v2.
Added scoped deletion endpoints, batched seeding, dietary and named-dish gates, BM25 and optional semantic fusion. See docs/evaluation for synthetic results.
Application milestone 8ea8faf on upgrade/tasteai-v2. PR #2 open against main. Browser, API and evaluation results recorded in TEST_RESULTS.md. The final documentation commit includes the HTTP timing probe. See FINAL_INTEGRATION_REPORT.md for the review order.
Added optional setup, insights, restricted metrics, latency probes, pantry and cuisine search, local SVD similarity, five-method ranking lab and explicit Docker catalog packaging. Ran 224 tests with one skipped plus browser checks at 390 and 1440 px.
Added migration 4cee407da920 for session revocation. Account closure removes login details, saved food data, preferences and memories, while retaining the disabled numeric ID for attribution. Chromium test uses only a random disposable local user.

Application milestone 2a1cad3. Installed five CI jobs, including two new jobs for Windows and Chromium. Expanded exact name retrieval, updated all screenshots, rechecked 226 tests and ran the local demo against a dedicated SQLite database. Review PR #2 before any merge.
