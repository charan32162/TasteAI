"""Restricted public portfolio demo. Run with uvicorn tasteai.public_demo:app.

This entry point deliberately exposes only guest and read-only demo features.
The original application and its normal deployment entry point are unchanged.
"""
import os
import secrets
import tempfile
import traceback
from pathlib import Path

# A disposable fictional catalog; no real users or external provider calls.
os.environ.update({
    "TASTEAI_ENV": "production",
    "TASTEAI_AUTO_CREATE_SCHEMA": "false",
    "TASTEAI_DATABASE_URL": "sqlite:///" + str(Path(tempfile.mkdtemp(prefix="tasteai-demo-")) / "catalog.db"),
    "TASTEAI_RESTAURANT_PROVIDER": "demo",
    "TASTEAI_ALLOW_LLM": "false",
    "TASTEAI_ALLOW_EXTERNAL_EMBEDDINGS": "false",
    "TASTEAI_ALLOW_EXTERNAL_OCR": "false",
    "TASTEAI_ALLOW_PAID_PLACES_LOOKUPS": "false",
    "TASTEAI_MENU_PHOTO_REVIEWER_USER_IDS": "",
})
# Authentication is disabled; this transient key only satisfies the base app's
# startup validation. Never ship a fixed secret or accept credentials.
os.environ["TASTEAI_SECRET_KEY"] = secrets.token_urlsafe(48)

from starlette.responses import HTMLResponse, JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from .app import app as full_app, WEB_DIR, seed_catalog
from .database import Base, engine, SessionLocal

GET_PATHS = frozenset({
    "/", "/terms", "/privacy", "/assets/styles.css", "/assets/app.js",
    "/api/v1/health", "/api/v1/providers/status", "/api/v1/ai/status",
    "/api/v1/food/catalog",
})
POST_PATHS = frozenset({
    "/api/v1/food/search", "/api/v1/food/recommend",
    "/api/v1/food/evidence-search", "/api/v1/rag/query",
    "/api/v1/agent/chat",
})
MAX_BODY = 16_384

def demo_home():
    html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
    html = html.replace("</head>", """<style>
      .account-row, .sidebar-note, #location-form, .location-privacy,
      #location-message, #location-results, [data-mode="usual"] {display:none!important}
      .public-demo-note {margin: 12px 0 18px; padding:12px 16px;
        background:#eef3e9; color:#263e2a; border-radius:12px; font-size:14px;}
    </style></head>""")
    html = html.replace('<section class="view-panel active" id="view-discover">',
        '<div class="public-demo-note"><strong>Public portfolio demo.</strong> '
        'Try fictional food recommendations. Sign-in, saved history, location lookup, '
        'uploads and external AI providers are disabled. No real menu evidence is loaded. '
        'Do not enter personal information.</div>'
        '<section class="view-panel active" id="view-discover">', 1)
    html = html.replace("Find a restaurant and check dish evidence", "Explore the evidence retrieval boundary")
    # The original client initializes auth state from localStorage. Clear stale
    # demo-origin credentials before it loads so guest mode stays predictable.
    html = html.replace('<script src="/assets/app.js" defer></script>',
        '<script>localStorage.removeItem("tasteai.token");localStorage.removeItem("tasteai.user");</script>'
        '<script src="/assets/app.js" defer></script>', 1)
    return HTMLResponse(html, headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})

async def restricted_app(scope, receive, send):
    if scope["type"] == "lifespan":
        # This database is brand-new and disposable. Build the current model
        # schema directly; never run this path on an existing database.
        try:
            Base.metadata.create_all(engine)
            with SessionLocal() as db:
                seed_catalog(db)
        except Exception:
            traceback.print_exc()
            await receive()
            await send({"type": "lifespan.startup.failed", "message": "Fictional catalog initialization failed"})
            return
        await full_app(scope, receive, send)
        return
    if scope["type"] != "http":
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
        return
    path, method = scope["path"], scope["method"]
    async def reject(code, detail):
        await JSONResponse({"detail": detail}, status_code=code)(scope, receive, send)
    if not ((method in {"GET", "HEAD"} and path in GET_PATHS) or
            (method == "POST" and path in POST_PATHS)):
        await reject(403, "This feature is disabled in the public demo.")
        return
    if len(scope.get("query_string", b"")) > 2048:
        await reject(414, "Query too long.")
        return
    headers = scope.get("headers", [])
    if any(name.lower() == b"authorization" for name, _ in headers):
        await reject(403, "The public demo supports guest access only.")
        return
    if path == "/" and method in {"GET", "HEAD"}:
        await demo_home()(scope, receive, send)
        return
    if method == "POST":
        content_types = [value.lower().split(b";", 1)[0].strip()
                         for name, value in headers if name.lower() == b"content-type"]
        if content_types != [b"application/json"]:
            await reject(415, "Only JSON requests are accepted.")
            return
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            if len(body) + len(chunk) > MAX_BODY:
                await reject(413, "Request is too large.")
                return
            body.extend(chunk)
            if not message.get("more_body", False):
                break
        delivered = False
        async def replay():
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()
        await full_app(scope, replay, send)
    else:
        await full_app(scope, receive, send)

hostname = os.getenv("RENDER_EXTERNAL_HOSTNAME", "")
app = TrustedHostMiddleware(
    restricted_app,
    allowed_hosts=[hostname, "localhost", "127.0.0.1"] if hostname else ["localhost", "127.0.0.1", "testserver"],
)
