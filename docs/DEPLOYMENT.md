# Deployment recommendation

Use the [PowerShell and Compose instructions](../README.md) in a private staging environment. Set POSTGRES_PASSWORD and TASTEAI_SECRET_KEY privately. Keep the database off public ports and run migrations before starting the web process. Back up PostgreSQL and the private photo volume. Verify readiness and rehearse restore before accepting traffic. The container build and migration tests do not establish production capacity. See [operations](../DEPLOYMENT.md).
