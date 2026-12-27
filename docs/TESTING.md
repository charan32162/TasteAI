# Reproduce

Run from the repository root in an isolated environment after [setup](LOCAL_SETUP.md).

```powershell
python -m unittest discover -s tasteai/tests -v
python -m tasteai.evaluation.run --strict
python -m compileall -q tasteai
node --check tasteai/web/app.js
```

For browser checks start an isolated demo server on port 8000, then install Playwright in the test environment with `python -m pip install playwright`, run `python -m playwright install chromium` and `python tasteai/e2e/smoke.py`. Set CHROMIUM_PATH for an existing executable. [Additional evaluations](evaluation/METHODOLOGY.md) run without network providers.
