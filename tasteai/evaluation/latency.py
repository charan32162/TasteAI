"""Local HTTP stack probe with an isolated SQLite database and no live providers."""
import json
import math
import os
import tempfile
from pathlib import Path
from time import perf_counter

from fastapi.testclient import TestClient


def main():
    with tempfile.TemporaryDirectory() as temp:
        os.environ.update(TASTEAI_ENV="test", TASTEAI_AUTO_CREATE_SCHEMA="true",
                          TASTEAI_DATABASE_URL="sqlite:///" + (Path(temp) / "probe.db").as_posix(),
                          TASTEAI_ALLOW_EXTERNAL_EMBEDDINGS="false", TASTEAI_ALLOW_LLM="false",
                          TASTEAI_RESTAURANT_PROVIDER="demo")
        from tasteai.app import app
        from tasteai.database import engine
        queries = ["vegetarian dinner under 250", "chicken biryani under 400",
                   "surprise me", "peanut allergy", "no garlic under 180"]
        samples = []
        with TestClient(app) as client:
            for i, query in enumerate(queries * 11):
                start = perf_counter()
                response = client.post("/api/v1/food/search", json={"query": query})
                elapsed = (perf_counter() - start) * 1000
                response.raise_for_status()
                if i >= len(queries):
                    samples.append(elapsed)
        engine.dispose()
        samples.sort()
        print(json.dumps(dict(requests=len(samples), concurrency=1, warmup=len(queries),
                              queries=queries, **{f"p{p}_ms": round(samples[math.ceil(p*len(samples)/100)-1], 2)
                                                 for p in (50, 95, 99)}), indent=2))


if __name__ == "__main__":
    main()
