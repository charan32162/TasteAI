# Account boundaries

See [security policy](../SECURITY.md). Bearer credentials are scoped to the browser tab in session storage. Same-origin scripts can access them. Use HTTPS, review script dependencies and adopt a tested content security policy before hosting. Each new delete query scopes by authenticated user. The regression suite verifies that another account retains saved dishes and preferences. Never publish private menu uploads or real user histories.

## Session lifecycle

Apply Alembic migration 4cee407da920 before serving requests. A token issued before the migration corresponds to version zero. Password change, sign-out everywhere and account closure increment the version. Confirm that a stale token receives HTTP 401. The account row remains disabled after closure to prevent numeric ID reuse. Existing menu contributions, backups and files require separate operator retention procedures. The disposable account browser test runs on loopback only.
