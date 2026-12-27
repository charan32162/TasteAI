"""Per-process aggregate HTTP metrics. No per-request samples are retained."""
from collections import Counter
from dataclasses import dataclass, field
from os import getenv
from threading import Lock
from time import perf_counter

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from starlette.types import ASGIApp, Message, Receive, Scope, Send

METRICS_PATH = "/api/v1/ops/metrics"
LATENCY_LIMITS_MS = (10, 50, 100, 250, 500, 1000, 2500, 5000)


def route_template(scope: Scope) -> str:
    """Never fall back to a request path, including for 404s and early rejects."""
    route = scope.get("route")
    return route.path if isinstance(route, APIRoute) else "unmatched"


@dataclass
class Totals:
    status: Counter = field(default_factory=Counter)
    histogram: Counter = field(default_factory=Counter)
    elapsed_ms: float = 0.0


class RouteMetrics:
    def __init__(self):
        self._lock = Lock()
        self._totals = {}

    def record(self, scope: Scope, status: int, elapsed_ms: float) -> None:
        route = route_template(scope)
        if route == METRICS_PATH:
            return
        method = scope["method"]
        if method not in {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}:
            method = "OTHER"
        family = f"{status // 100}xx" if 100 <= status < 600 else "other"
        bucket = next((str(ms) for ms in LATENCY_LIMITS_MS if elapsed_ms <= ms), "overflow")
        with self._lock:
            total = self._totals.setdefault((method, route), Totals())
            total.status[family] += 1
            total.histogram[bucket] += 1
            total.elapsed_ms += elapsed_ms

    def snapshot(self) -> dict:
        with self._lock:
            routes = []
            for (method, path), total in sorted(self._totals.items()):
                count = sum(total.status.values())
                routes.append({
                    "method": method, "route": path, "requests": count,
                    "status_classes": dict(total.status),
                    "latency_buckets_ms": dict(total.histogram),
                    "mean_ms": round(total.elapsed_ms / count, 2),
                })
            return {"scope": "process", "routes": routes}


class MetricsMiddleware:
    def __init__(self, app: ASGIApp, metrics: RouteMetrics):
        self.app = app
        self.metrics = metrics

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        started = perf_counter()
        status = 500

        async def forward(message: Message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, forward)
        finally:
            self.metrics.record(scope, status, (perf_counter() - started) * 1000)


def install_metrics(app: FastAPI, current_user) -> None:
    metrics = RouteMetrics()
    app.add_middleware(MetricsMiddleware, metrics=metrics)

    @app.get(METRICS_PATH, include_in_schema=False)
    def read_metrics(user=Depends(current_user)):
        ids = [value.strip() for value in getenv("TASTEAI_METRICS_USER_IDS", "").split(",")]
        if not all(value.isascii() and value.isdecimal() and not value.startswith("0") for value in ids):
            raise HTTPException(403, "Metrics access is disabled.")
        if str(user.id) not in ids:
            raise HTTPException(403, "Metrics access is restricted.")
        return JSONResponse(metrics.snapshot(), headers={"Cache-Control": "private, no-store"})
