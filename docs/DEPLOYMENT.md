# Deployment recommendation

Use the [PowerShell and Compose instructions](../README.md) in a private staging environment. Set POSTGRES_PASSWORD and TASTEAI_SECRET_KEY privately. Keep the database off public ports and run migrations before starting the web process. Back up PostgreSQL and the private photo volume. Verify readiness and rehearse restore before accepting traffic. The container build and migration tests do not establish production capacity. See [operations](../DEPLOYMENT.md).

## Small demo options

Prefer the local launcher for local demonstrations. A disposable [Render free service](https://render.com/docs/free) sleeps after 15 idle minutes and has ephemeral storage. Allow for cold starts and avoid relying on its filesystem for accounts, photos or model indexes. Use the repository container with persistent PostgreSQL and private storage when retaining data. Probe /api/v1/ready after migration. Start with neural mode off. The neural benchmark used about 205 MiB peak RSS with cached vectors and 46 MiB of model assets. Measure complete worker memory and rebuild time before choosing capacity. No hosted deployment was tested.
