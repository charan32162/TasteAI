# TasteAI

TasteAI is a local-first FastAPI food-intelligence application for personalized, explainable recommendations. It combines deterministic intent parsing, hard dietary and budget constraints, Taste DNA personalization, approved menu evidence, bounded RAG retrieval, grounded explanations, and a typed read-only agent flow.

The default catalog is explicitly fictional and all external providers are disabled unless an operator opts in through private environment configuration. The project does not claim live restaurant menus, real OCR ingestion, or production-scale infrastructure by default.

## What changed in V3

[Mobile view](docs/screenshots/v3-mobile.jpg) · [Food reference](docs/screenshots/usda.jpg) · [60 interview questions](docs/portfolio/V3_INTERVIEW.md) · [Demo script](docs/portfolio/DEMO_SCRIPT.md)

Search 1,000 synthetic dishes or explore 186 [USDA reference foods](docs/DATA_SOURCES.md) separately. Try **Paneer vaddu, spicy ga undali** and refine with **only South Indian**. Open the food reference and look up **firni** to inspect the source.

| Experiment | Result | Qualification |
|---|---|---|
| [Retrieval](docs/neural/README.md) | MRR@10 0.5451 → 0.6624 | 128 held-out synthetic prompts. Optional cross-encoder missed all eight abstentions |
| [Feedback](docs/learning/README.md) | NDCG@10 0.0731 → 0.1819 | 12 simulated users. Cuisine diversity fell |
| [Latency](docs/performance/README.md) | Guest p95 750 → 338 ms | Four concurrent requests on local SQLite |

## Run on Windows

[Download the integration ZIP](https://github.com/charan32162/TasteAI/archive/refs/heads/main.zip), extract it and double-click **Start-TasteAI.cmd**. Install Python 3.12 or 3.13 first. The first run needs internet for packages. Later runs reuse the environment. The local demo opens in your browser. Run `python run_demo.py` on other systems. No model keys are required.

![TasteAI home](docs/screenshots/v3-desktop.jpg)

## Try the V3 demonstration

Search for **spicy chicken biryani under ₹300**. The fictional catalog starts at ₹320 for that dish. Increase the limit to ₹400 and compare two options. Then try **vegetarian dinner under ₹250**, followed by **less spicy** and **no paneer**.

[Integration report](docs/FINAL_INTEGRATION_REPORT.md) · [Architecture](docs/ARCHITECTURE.md) · [Benchmarks](docs/evaluation/RESULTS.md) · [Tests](docs/TESTING.md) · [Limitations](docs/LIMITATIONS.md)

![TasteAI desktop search](docs/screenshots/desktop.jpg)

Open **What can I cook?** and try rice, coconut and ginger. Compare the listed ingredients, view similar dishes and use Quick setup to create a local taste profile. **Ranking lab** compares five baseline methods and optional neural stages and shows stage timings. It uses a simulated profile.

[Lab methodology](docs/LAB.md) · [Concurrency and metrics](docs/OPERATIONS.md) · [Mobile comparison](docs/screenshots/compare-mobile.jpg)

![Ranking lab](docs/screenshots/v3-lab.jpg)

## What is implemented

- FastAPI JSON API under `/api/v1` with a browser client served from `tasteai/web`.
- Deterministic recommendation modes: automatic, My Usual, Something Different, and Surprise Me.
- Taste DNA with explicit-preference protection, bounded feedback learning, food memories, and history.
- Reviewer-gated restaurant identity and approved menu-evidence workflows with provenance, freshness, conflicts, canonical dish matching, and fail-closed constraints.
- Optional structured OpenAI LLM and embedding adapters, each separately gated, bounded, validated, and subordinate to deterministic authority.
- Approved-evidence-only RAG with lexical/vector fallback metadata, citations, prompt-injection handling, and grounded claim validation.
- Bounded internal agent orchestration with typed allowlisted tools, time/call/result limits, duplicate prevention, sanitized errors, and audit metadata.
- Request correlation, safe structured logging, process-local rate limiting, `429` responses, and abuse-size limits.

## Local development

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r tasteai\requirements-dev.txt
$env:TASTEAI_SECRET_KEY = (python -c "import secrets; print(secrets.token_urlsafe(48))")
python -m uvicorn tasteai.app:app --reload --port 8000
```

Open `http://127.0.0.1:8000`; OpenAPI documentation is available at `/docs`. SQLite is the zero-configuration local database. Use `tasteai/.env.example` as the configuration reference and never commit private environment files or credentials.

## PostgreSQL containers

The repository includes a maintained non-root `Dockerfile.tasteai` and a minimal app-plus-PostgreSQL `compose.yaml`. Compose keeps PostgreSQL on the internal service network, uses named volumes, disables external provider gates, and requires secrets from the shell or another private environment source. Apply reviewed migrations explicitly before starting the app:

```powershell
$env:TASTEAI_SECRET_KEY = (python -c "import secrets; print(secrets.token_urlsafe(48))")
$env:POSTGRES_PASSWORD = (python -c "import secrets; print(secrets.token_urlsafe(24))")
docker compose up -d db
docker compose run --rm app python -m alembic -c tasteai/alembic.ini upgrade head
# For a fresh, isolated demo database only, populate the fictional menu.
docker compose run --rm app python -c "from tasteai.app import SessionLocal, seed_catalog; db = SessionLocal(); seed_catalog(db); db.close()"
docker compose up -d app
```

See `DEPLOYMENT.md` for health checks, deterministic smoke requests, persistence, and operational limitations.

## Verification

```powershell
python -m unittest discover -s tasteai\tests -v
python -m tasteai.evaluation.run --strict
python -m compileall -q tasteai
node --check tasteai\web\app.js
python -m alembic -c tasteai\alembic.ini upgrade head
python -m alembic -c tasteai\alembic.ini check
git diff --check
```

GitHub Actions includes Windows launch verification, isolated browser journeys, the offline suite, strict evaluator, syntax checks, SQLite and PostgreSQL migration checks, Compose validation, and the Docker build. The workflow performs CI verification only; it is not a deployment pipeline.

## Evidence and provider boundaries

No source is approved by default. Provider candidates are not menu evidence, fictional catalog data is labeled, and unknown or stale prices, dietary suitability, availability, conflicts, and identity matches fail closed where required. OpenAI, Google Places, OpenStreetMap, OCR, and other paid or external calls remain disabled unless explicitly configured and authorized.

Read `tasteai/README.md`, `API.md`, `TASTEAI_ARCHITECTURE.md`, `TASTEAI_SPEC.md`, `DATA_SOURCES.md`, `SECURITY.md`, `EVALUATION.md`, `DEVELOPMENT.md`, `DEMO.md`, `RUNBOOK.md`, and `BLOCKERS.md` for detailed behavior, limitations, and operator procedures.
