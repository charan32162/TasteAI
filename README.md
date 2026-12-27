# TasteAI

Find dishes within a budget, refine a search, and see which ingredients and preferences influenced each result. TasteAI serves a browser interface and a FastAPI backend from one local process.

The default menu contains **1,000 fictional dishes**. A separate reference library contains **186 USDA foods**. Neither source confirms restaurant availability, nutrition for a prepared dish, or allergen safety. External services are off by default.

![TasteAI discovery screen](docs/screenshots/v3-desktop.jpg)

## Quick start

Install Python 3.12 or 3.13. [Download the source](https://github.com/charan32162/TasteAI/archive/refs/heads/main.zip) and extract it. On Windows, run **Start-TasteAI.cmd**. On Linux or macOS, run `python3 run_demo.py` from the extracted folder. The launcher installs dependencies on the first run and opens the local site. The demo needs no API keys.

Try **non-veg dinner between ₹100 and ₹1,000**, then refine with **no chicken or fish**. Compare two results and open **Why this pick** to inspect the ranking. Use **Food reference** for a separate USDA lookup.

[Walkthrough](docs/DEMO.md) · [Mobile view](docs/screenshots/v3-mobile.jpg) · [Setup](docs/LOCAL_SETUP.md) · [Architecture](docs/ARCHITECTURE.md) · [Tests](docs/TESTING.md) · [Limitations](docs/LIMITATIONS.md)

## How search works

```mermaid
flowchart TD
  Query[Search and refinements] --> Constraints[Diet, exclusions and budget]
  Constraints --> Menu[Check approved menu evidence]
  Menu -->|Verified match| Evidence[Source and price details]
  Menu -->|Demo fallback allowed| Catalog[Filter fictional dishes]
  Catalog --> Ranking[Rank with taste profile and feedback]
  Ranking --> Explain[Show matches and reasons]
  Evidence --> Explain
```

## Evaluation

| Experiment | Result | Scope |
|---|---|---|
| [Retrieval](docs/neural/README.md) | MRR@10 0.5451 for BM25 and 0.6624 for the optional cross-encoder | 119 synthetic queries with relevant labels |
| [No-match handling](docs/neural/README.md) | Raw cross-encoder abstained on 0 of 9 empty cases. Filtered variant abstained on 8 of 9 | Filtering also missed 24 of 119 answerable queries |
| [Feedback](docs/learning/README.md) | NDCG@10 rose from 0.0731 to 0.1819 | 12 simulated profiles. Cuisine diversity fell |
| [Performance](docs/performance/README.md) | Local SQLite measurements | Timings depend on the host and workload |

The [Ranking Lab](docs/LAB.md) compares methods on a simulated profile. Neural experiments require a separate model download and run outside normal discovery.

![Ranking Lab](docs/screenshots/v3-lab.jpg)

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
