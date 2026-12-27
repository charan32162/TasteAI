# Accessibility checks

Run the local demo using an isolated test database with the demo restaurant provider and external providers off. From the repository root in an activated Python environment, install the test dependencies and run the audit.

```powershell
python -m pip install playwright
python -m playwright install chromium
npm install --no-save --package-lock=false axe-core@4.14.1
$env:DEMO_URL = "http://127.0.0.1:8000"
python tasteai/e2e/accessibility.py
```

Set AXE_PATH to use an existing axe.min.js and CHROMIUM_PATH to use an existing browser executable. The script loads axe from disk in the test browser only. It runs the default axe rule set, checks viewport overflow and verifies that an open dialog contains the focused element. It returns a failure on any violation and prints incomplete rules separately.

## Coverage

The audit uses a guest session, reduced motion, light mode at 1366 × 900 and dark mode at 390 × 900. Each configuration exercises the discovery results, two-dish comparison, pantry filters, quick setup, sign-in dialog ranking lab results and USDA lookup. These checks cover visible states only.

Manual follow-up should include screen-reader announcements and heading navigation, keyboard focus after dialogs close, 200% text zoom, touch operation on physical devices and authenticated profile and history flows. Check the hero text against its illustrated background. Automated checks cannot establish WCAG conformance.

## Observed results

The local FastAPI demo with an isolated SQLite database passed all 14 scans in Chromium 158 with axe-core 4.14.1 after contrast and heading fixes. No automated violations remained. Twelve scans still reported at least one rule requiring manual review. The incomplete rules were `aria-prohibited-attr`, `color-contrast` and `label-content-name-mismatch`. The six open-dialog focus checks and all viewport width checks passed.
