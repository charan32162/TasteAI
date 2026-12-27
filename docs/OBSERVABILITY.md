# Operating signals

Probe GET /api/v1/health for process availability and /api/v1/ready for a readable catalog. Use X-Request-ID to correlate timing and status logs. Inspect generation.status, grounding_status and retrieval_provider for fallback behavior. Do not add raw queries, bearer tokens, dietary profiles or uploaded images to logs. Latency reports are snapshots. There is no hosted dashboard or distributed tracing installation.
