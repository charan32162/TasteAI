"""Compare catalog-only retrieval stages without personalization or eligibility gates."""
import hashlib
import json
import statistics
from time import perf_counter

import numpy as np

from tasteai.evaluation.retrieval import CATALOG, judgments, metrics
from tasteai.lab import DIM, catalog_index


def evaluate():
    raw = CATALOG.read_bytes()
    dishes = json.loads(raw)["dishes"]
    cases = list(judgments(dishes))
    start = perf_counter()
    index = catalog_index()
    results = dict(source="fictional_demo", sha256=hashlib.sha256(raw).hexdigest(),
                   queries=len(cases), dimensions=DIM, numpy=np.__version__,
                   index_ms=round((perf_counter()-start)*1000, 3), methods={})
    scores, stages = {}, {}
    for kind, query, expected in cases:
        rows, timings = index.compare(query, set(range(len(dishes))), spice=5)
        for method in ("lexical", "semantic", "hybrid", "reranked"):
            measured = metrics([i for i, _ in rows[method]], expected)
            for label, value in measured.items():
                scores.setdefault(method, {}).setdefault(label, []).append(value)
            stages.setdefault(method, []).append(timings[method])
    for method, values in scores.items():
        summary = {k: round(statistics.mean(v), 5) for k, v in values.items()}
        summary["incremental_stage_p50_ms"] = round(statistics.median(stages[method]), 4)
        results["methods"][method] = summary
    return results


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
