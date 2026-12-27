# Troubleshooting

- If readiness returns 503, check schema migrations and catalog seeding on the intended database.
- If approved search is empty, check reviewer authorization and document freshness. An empty evidence index is normal on first launch.
- For 429 responses, wait for the retry interval. For an httpx SOCKS transport error, install the optional socks transport if your environment requires it.
- After a profile reset, restrictions and history intentionally remain. Review each saved memory separately.
