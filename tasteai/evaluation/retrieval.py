"""Offline catalog proxy for menu ranking. Run python -m tasteai.evaluation.retrieval."""
import csv
import hashlib
import json
import math
import platform
from pathlib import Path
from statistics import mean
from time import perf_counter

from tasteai.ai_providers import HashEmbeddingProvider
from tasteai.rag import MenuBM25, _tokens, reciprocal_rank_fusion

CATALOG = Path(__file__).resolve().parents[1] / "data/indian_demo_dishes.json"


def judgments(dishes):
    # v1 labels come from exact catalog fields, independently of retrieval.
    for d in dishes[::13]:
        yield "name", d["name"], {i for i, x in enumerate(dishes) if x["name"] == d["name"]}
    for tag in ("lentils", "rice flour", "chicken", "yogurt", "coconut milk", "onion", "fish",
                "prawns", "mustard oil", "tomato", "chilli", "peanuts", "saffron", "chickpeas",
                "paneer", "soy sauce", "butter", "mutton", "garlic", "gram flour"):
        yield "ingredient", tag, {i for i, x in enumerate(dishes) if tag in x["ingredient_tags"]}
    for query, name in [("idly", "Idli"), ("masala dosai", "Masala Dosa"),
                        ("sambhar idly", "Sambar Idli"), ("hyderabadi egg biriyani", "Hyderabadi Egg Biryani"),
                        ("andhra murgh curry", "Andhra Chicken Curry")]:
        yield "variant", query, {i for i, x in enumerate(dishes) if x["name"] == name}
    for query in ("quasar", "xyzzy", "antimatter", "unobtainium", "tachyon"):
        yield "absent", query, set()


def metrics(hits, expected):
    if not expected:
        return {"empty_accuracy": int(not hits)}
    ranks = [i for i, item in enumerate(hits, 1) if item in expected]
    result = {"mrr": 1 / ranks[0] if ranks else 0, "hit": int(bool(ranks))}
    for k in (5, 10):
        found = [i for i in ranks if i <= k]
        result[f"precision@{k}"] = len(found) / k
        result[f"recall@{k}"] = len(found) / len(expected)
        dcg = sum(1 / math.log2(i + 1) for i in found)
        ideal = sum(1 / math.log2(i + 1) for i in range(1, min(k, len(expected)) + 1))
        result[f"ndcg@{k}"] = dcg / ideal
    return result


def evaluate():
    raw = CATALOG.read_bytes()
    dishes = json.loads(raw)["dishes"]
    cases = list(judgments(dishes))
    assert all(labels or kind == "absent" for kind, _, labels in cases)
    start = perf_counter()
    fields = [(d["name"], d["description"]) for d in dishes]
    docs = [" ".join(field) for field in fields]
    terms = [set(_tokens(doc)) for doc in docs]
    index = MenuBM25(fields)
    hasher = HashEmbeddingProvider()
    vectors = [hasher.embed_text(doc) for doc in docs]
    report = dict(dataset_sha256=hashlib.sha256(raw).hexdigest(), cases=len(cases), dishes=len(dishes),
                  python=platform.python_version(), platform=platform.platform(), model=hasher.model,
                  combined_index_ms=round(1000 * (perf_counter() - start), 2), labels="synthetic-v1",
                  unexecuted=["semantic embeddings", "cross-encoder"], results={}, misses_at_10={})
    for method in ("baseline", "bm25", "bm25_hash", "rrf_hash"):
        rows, times, misses = [], [], []
        for kind, query, expected in cases:
            start = perf_counter()
            if method == "baseline":
                tokens = set(_tokens(query))
                lex = [len(tokens & t) / math.sqrt(len(tokens) * len(t)) for t in terms]
            else:
                lex = index.score(query)
            scores = lex
            if method != "bm25":
                sparse = [(i, v) for i, v in enumerate(hasher.embed_text(query)) if v]
                vec = [max(0, sum(v * doc[i] for i, v in sparse)) for doc in vectors]
                scores = [.4 * l + .3 * v if l or (method == "baseline" and v >= .2) else 0
                          for l, v in zip(lex, vec)]
                if method == "rrf_hash":
                    fused = reciprocal_rank_fusion(lex, [v if l else 0 for v, l in zip(vec, lex)])
                    scores = [.7 * score + .3 * f for score, f in zip(scores, fused)]
            hits = sorted((i for i, score in enumerate(scores) if score), key=lambda i: (-scores[i], i))[:10]
            times.append(1000 * (perf_counter() - start))
            rows.append(metrics(hits, expected))
            if not expected.intersection(hits) and (expected or hits):
                misses.append(query)
        times.sort()
        summary = {key: round(mean(row[key] for row in rows if key in row), 5)
                   for key in sorted(set().union(*rows))}
        summary.update(p50_ms=round(times[len(times)//2], 3), p95_ms=round(times[math.ceil(.95*len(times))-1], 3))
        report["results"][method] = summary
        report["misses_at_10"][method] = misses
    return report


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="Optional output directory for JSON and CSV")
    out = parser.parse_args().out
    result = evaluate()
    data = json.dumps(result, indent=2)
    print(data)
    if out:
        out.mkdir(parents=True, exist_ok=True)
        (out / "retrieval.json").write_text(data + "\n", encoding="utf-8")
        with (out / "retrieval.csv").open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, lineterminator="\n", fieldnames=["method", *result["results"]["baseline"]])
            writer.writeheader()
            for method, row in result["results"].items():
                writer.writerow(dict(method=method, **row))
