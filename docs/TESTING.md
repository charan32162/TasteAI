# Reproduce

Run from the repository root in an isolated environment after [setup](LOCAL_SETUP.md).

```powershell
python -m unittest discover -s tasteai/tests -v
python -m tasteai.evaluation.run --strict
python -m compileall -q tasteai
node --check tasteai/web/app.js
```

For browser checks start an isolated demo server on port 8000, then install Playwright in the test environment with `python -m pip install playwright`, run `python -m playwright install chromium` and `python tasteai/e2e/smoke.py`. Set CHROMIUM_PATH for an existing executable. [Additional evaluations](evaluation/METHODOLOGY.md) run without network providers.

For a full browser check run `python -m tasteai.e2e.run` after installing Playwright and Chromium. It starts its own temporary local server and SQLite database, exercises guest discovery, setup, similarity, the lab, favorites, password rotation, session revocation and closure of a newly registered disposable account, then shuts down. Run `python -m tasteai.evaluation.lab` for the SVD comparison and `python -m tasteai.evaluation.load` for concurrent requests.

## Historical verification

See docs/audit/BASELINE_RESULTS.md for initial checks.

Fresh checkout of application changes on Python 3.12.16: 213 tests, 212 passed, one opt-in live test skipped. Strict evaluator passed 110 requests, 165 parser checks, 181 hard constraints and 515 explanation checks. SQLite upgrade, one revision down, re-upgrade and model parity passed. Python compilation and node --check passed. Chromium at 1440 and 390 px passed comparison, empty budget, two refinements, grounded explanation and abstention. GitHub [run 17](https://github.com/charan32162/TasteAI/actions/runs/52101362862) passed offline checks, PostgreSQL migrations and container validation on 8ea8faf. See docs/evaluation for experiment scopes.
A separate Chromium test with a disposable local account verified signup, saving and removing a dish, profile reset with dietary restrictions retained, conversation cleanup and sign-out. A custom uninitialized database initially lacked tables. Default local development now auto-initializes only the bundled SQLite path. Explicit false remains authoritative.

### Application commit 2a1cad3

Python 3.12.16 fresh checkout: 226 tests in 11.863 seconds with 225 passing and one live integration skipped. The strict evaluator passed 110 cases. SQLite upgrade, downgrade, upgrade and parity passed. Node syntax checks and Python compilation passed. Isolated Chromium passed smoke, setup, discovery and disposable account journeys. A local launcher check reached readiness and returned chicken biryani under ₹400. The Windows runner exercised the actual command file. See [CI](https://github.com/charan32162/TasteAI/actions/runs/52103689665) and [remaining scope](LIMITATIONS.md).

PR #2 passed five GitHub jobs, local pre-merge and post-merge fresh checkouts both ran 226 tests with one live test skipped. Local evaluator reproduced all four published MRR values. V3 initial review found Telugu negation and contrast issues. See docs/neural and docs/performance.

V3 evidence includes 239 standard passes, two opt-in skips, five separate neural passes, 14 axe scans, browser journeys and reversible SQLite migrations. See [integration report](FINAL_INTEGRATION_REPORT.md).
