## Local development

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r tasteai\requirements-dev.txt
$env:TASTEAI_SECRET_KEY = (python -c "import secrets; print(secrets.token_urlsafe(48))")
python -m uvicorn tasteai.app:app --reload --port 8000
```

Open `http://127.0.0.1:8000`; OpenAPI documentation is available at `/docs`. SQLite is the zero-configuration local database. Use `tasteai/.env.example` as the configuration reference and never commit private environment files or credentials.

Start in the repository root on upgrade/tasteai-v2. External providers are optional and disabled by default. Use a private key for persistent sessions. Set TASTEAI_DATABASE_URL only to override the local SQLite database. No paid API is needed for this demonstration. Local software and provider spend is ₹0 on existing hardware, excluding electricity and connectivity.
The default development SQLite file migrates and seeds automatically. For a custom disposable SQLite database explicitly set TASTEAI_AUTO_CREATE_SCHEMA=true. Production and custom URLs default to manual migration.
