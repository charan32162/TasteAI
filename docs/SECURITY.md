# Account boundaries

See [security policy](../SECURITY.md). Bearer credentials are scoped to the browser tab in session storage. Same-origin scripts can access them. Use HTTPS, review script dependencies and adopt a tested content security policy before hosting. Each new delete query scopes by authenticated user. The regression suite verifies that another account retains saved dishes and preferences. Never publish private menu uploads or real user histories.
