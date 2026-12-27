"""Offline ASGI load probe. Run in a fresh process using python -m tasteai.evaluation.load_v3."""
import asyncio
import json
import math
import os
import platform
import secrets
import sys
import tempfile
from collections import Counter
from pathlib import Path
from time import perf_counter, process_time

import httpx

QUERIES = ("vegetarian dinner under 250", "chicken biryani under 400",
           "surprise me", "no garlic under 180")
REQUESTS = 32


def peak_memory_mib():
    try:
        import resource
    except ImportError:
        return None
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(rss / (1024 ** 2 if sys.platform == "darwin" else 1024), 2)


async def measure(client, headers, concurrency):
    async def search(i):
        started = perf_counter()
        response = await client.post("/api/v1/food/search", headers=headers,
                                     json={"query": QUERIES[i % len(QUERIES)], "limit": 5})
        return response.status_code, 1000 * (perf_counter() - started)

    for i in range(len(QUERIES)):
        status, _ = await search(i)
        if status != 200:
            raise RuntimeError(f"Warm-up returned HTTP {status}")

    queue = iter(range(REQUESTS))

    async def worker():
        return [await search(i) for i in queue]

    started = perf_counter()
    cpu = process_time()
    results = await asyncio.gather(*(worker() for _ in range(concurrency)))
    duration = perf_counter() - started
    rows = [row for worker_rows in results for row in worker_rows]
    statuses = Counter(status for status, elapsed in rows)
    times = sorted(elapsed for status, elapsed in rows)
    return {
        "cpu_seconds": round(process_time()-cpu,3), "mode": "personalized" if headers else "guest",
        "concurrency": concurrency, "requests": len(rows),
        "status_counts": dict(statuses), "failure_rate": round(1 - statuses[200] / len(rows), 5),
        "throughput_rps": round(len(rows) / duration, 2),
        "process_peak_mib": peak_memory_mib(),
        **{f"p{p}_ms": round(times[math.ceil(p * len(times) / 100) - 1], 2) for p in (50, 95, 99)},
    }


async def benchmark():
    if "tasteai.database" in sys.modules:
        raise RuntimeError("Start the probe in a fresh process to isolate the database.")
    with tempfile.TemporaryDirectory() as folder:
        os.environ.update(
            PYTHON_DOTENV_DISABLED="1", TASTEAI_ENV="test", TASTEAI_AUTO_CREATE_SCHEMA="true",
            TASTEAI_SECRET_KEY=secrets.token_urlsafe(48),
            TASTEAI_DATABASE_URL="sqlite:///" + (Path(folder) / "test.db").as_posix(),
            TASTEAI_ALLOW_EXTERNAL_EMBEDDINGS="false", TASTEAI_ALLOW_LLM="false",
            TASTEAI_ALLOW_EXTERNAL_OCR="false", TASTEAI_ALLOW_PAID_PLACES_LOOKUPS="false",
            TASTEAI_RESTAURANT_PROVIDER="demo", LOG_LEVEL="WARNING",
        )
        from tasteai.app import app
        from tasteai.database import engine
        from tasteai.providers import FictionalDemoProvider

        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        scenarios = []
        started = perf_counter()
        try:
            async with app.router.lifespan_context(app):
                startup_ms = 1000 * (perf_counter() - started)
                async with httpx.AsyncClient(transport=transport, base_url="http://demo.local", trust_env=False) as client:
                    registered = await client.post("/api/v1/auth/register", json={
                        "name": "Benchmark", "email": "benchmark@example.test",
                        "password": secrets.token_urlsafe(24),
                    })
                    registered.raise_for_status()
                    headers = {"Authorization": "Bearer " + registered.json()["access_token"]}
                    configured = await client.patch("/api/v1/users/me/taste-profile", headers=headers,
                                                    json={"features": {"spice": 7}, "preferred_cuisines": ["Andhra"]})
                    configured.raise_for_status()
                    for auth in ({}, headers):
                        transport.client = ("127.0.0.2" if auth else "127.0.0.3", 80)
                        for concurrency in (1, 4, 8, 16, 32):
                            scenarios.append(await measure(client, auth, concurrency))
        finally:
            engine.dispose()
        return {
            "platform": platform.system(), "machine": platform.machine(), "python": platform.python_version(),
            "cpu_count_visible": len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count(),
            "backend": "temporary SQLite, ASGITransport", "catalog_size": len(FictionalDemoProvider().dishes()),
            "startup_ms": round(startup_ms, 2), "warmup_per_scenario": len(QUERIES), "queries": QUERIES,
            "scenarios": scenarios,
        }


if __name__ == "__main__":
    report = asyncio.run(benchmark())
    print(json.dumps(report, indent=2))
    if any(case["failure_rate"] for case in report["scenarios"]):
        raise SystemExit(1)
