# Local discovery latency

Run `python -m tasteai.evaluation.load_v3`. For V2, copy the same probe into its evaluation directory. [Before](before.json) and [after](after.json) each cover 320 measured ASGI requests with temporary SQLite, 32 per scenario at concurrency 1, 4, 8, 16 and 32. Both runs had zero failures.

| p95 ms | V2 | V3 |
|---|---:|---:|
| Guest, 4 | 750 | 338 |
| Profile, 4 | 735 | 583 |
| Guest, 32 | 5621 | 4069 |
| Profile, 32 | 5086 | 4415 |

Four profiled baseline searches took 659 ms, including 379 ms ranking and 178 ms ORM loading. V3 projects public fields, reuses parsed snapshots keyed by content and caches tokenization. Queries and account scores remain request-specific. These single runs include host contention and exclude network latency. Multi-second tails at high concurrency remain a scaling constraint.
