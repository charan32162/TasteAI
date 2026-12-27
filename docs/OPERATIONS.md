# Local metrics and concurrent search

## Access and privacy

By default, no account may read operational metrics. To enable read access, set `TASTEAI_METRICS_USER_IDS` privately on the server to a comma-separated list of existing trusted numeric account IDs. Review the IDs whenever a database is restored or replaced. Leave it unset for a public demo. A malformed entry disables the entire list. This permission is independent of menu review access.

A signed-in operator can use the existing bearer session to GET `/api/v1/ops/metrics`. An anonymous request receives 401 and an authenticated account without access receives 403. The JSON response specifies private, no-store caching. Avoid entering credentials in URLs, storing them in scripts or exposing this endpoint at the public edge.

The snapshot groups requests by HTTP method and registered route template. It contains request counts, status families, mean elapsed milliseconds and non-cumulative latency buckets. A bucket key is its inclusive upper bound. Overflow means over five seconds. Dynamic path values, request IDs, account IDs, bodies, query strings and headers are excluded. Unmatched routes, static files and early rate limits may share the unmatched label. Requests to the metrics route do not increment its own counters. Server and reverse proxy access logs require independent privacy configuration.

Each worker keeps its own aggregate in memory and resets on restart. Treat these numbers as local diagnostics. For multi-worker production monitoring, collect separately per process, sum bucket counts and calculate request-weighted means. Look for rising 5xx counts, a shift to slower latency buckets or repeated 4xx responses before inspecting private logs. A 4xx total alone cannot distinguish input errors from rate limiting.

## Reproduce the checks

Run in the installed development environment from the repository root.

```powershell
python -m unittest tasteai.tests.test_operations -v
python -m tasteai.evaluation.load
```

The tests cover anonymous access, denied accounts, invalid configuration, successful scoped access, parameterized routes, unknown paths, exceptions and the absence of request-specific values. The load command requires a fresh Python process. It uses an isolated temporary SQLite database, randomized disposable credentials and in-process HTTPX ASGI transport. It prevents live AI and restaurant calls. It exits nonzero if any measured response is not HTTP 200.

## Observations

[Recorded run](evaluation/load.json) used Linux x86-64, Python 3.12.16 and nine visible CPU slots on an AMD EPYC 9V74 host. Application lifespan startup including migrations and seeding 1,000 synthetic dishes took 251.85 ms. The experiment excluded import time, a real network and TLS.

Each scenario used four sequential warm-ups with the same query mix, then 32 requests in a closed loop with one or four workers. Workers issued their next request when the previous response completed. All scenarios shared the warmed process. The personalized case used one authenticated synthetic profile with a spice preference and a cuisine preference. Every request asked for up to five dishes. No application response cache was added. Latency uses nearest-rank percentiles over all attempts. With only 32 samples, p99 is the maximum. Peak memory is the cumulative process high-water mark, including the client and earlier scenarios. It is unavailable on systems without the resource module.

| Search | Workers | p50 ms | p95 ms | p99 ms | Requests/s | Peak MiB | HTTP failures |
|---|---:|---:|---:|---:|---:|---:|---:|
| Guest | 1 | 50.01 | 147.77 | 148.81 | 16.52 | 94.96 | 0/32 |
| Guest | 4 | 412.03 | 576.38 | 582.31 | 9.68 | 105.09 | 0/32 |
| Personalized | 1 | 55.36 | 176.46 | 213.15 | 13.63 | 105.21 | 0/32 |
| Personalized | 4 | 424.99 | 610.73 | 672.82 | 9.20 | 106.96 | 0/32 |

All 128 measured requests succeeded. Throughput fell at concurrency four in both scenarios. Profile database reads and ranking CPU cost before setting capacity targets. Run longer tests with representative users, PostgreSQL, multiple workers and network clients before making production claims.
