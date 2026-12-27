"""Catalog retrieval ablation. Synthetic judgments use metadata, independent of rankings."""
from collections import defaultdict
from statistics import mean
from pathlib import Path
from time import perf_counter
import json
import platform
import os

import numpy as np

from tasteai.evaluation.retrieval import metrics
from tasteai.engine import parse_intent
from tasteai.lab import catalog_index, eligible_ids, supported_hits
from tasteai.neural import NeuralIndex, MODELS


# Concept-disjoint splits. Keep the final 12 ingredients out of development.
CONCEPTS = [
    ("rice","chawal","annam","ricee"), ("milk","doodh","paalu","mlik"),
    ("tomato","tamatar","tamata","tomoto"), ("onion","pyaaz","ullipaya","onoin"),
    ("potato","aloo","bangaladumpa","potatoe"), ("ghee","desi ghee","neyyi","gheee"),
    ("coconut","nariyal","kobbari","cocunut"), ("fish","machhli","chepa","fisjh"),
    ("sugar","chini","chakkera","suger"), ("chicken","murgh","kodi","chiken"),
    ("yogurt","dahi","perugu","yoghurt"), ("lentils","dal","pappu","lentls"),
    ("prawns","jhinga","royyalu","prawnz"), ("tamarind","imli","chintapandu","tamarindd"),
    ("egg","anda","guddu","eggg"), ("jaggery","gur","bellam","jagery"),
    ("garlic","lahsun","vellulli","garlick"), ("peanuts","moongphali","pallilu","peenuts"),
    ("gram flour","besan","senagapindi","gram flur"), ("paneer","paneer","paneer","paner"),
    ("lemon","nimbu","nimmakaya","lemonn"), ("chickpeas","chana","senagalu","chick peas"),
    ("semolina","suji","ravva","semolena"), ("chilli","mirch","mirapakaya","chili"),
    ("brinjal","baingan","vankaya","brinjol"),
]


def cases(items):
    for pos, (tag, hi, te, typo) in enumerate(CONCEPTS):
        split = "development" if pos < 7 else "validation" if pos < 13 else "test"
        scenarios = [
            ("request", f"Which dishes use {tag}?", lambda d: True),
            ("informal", f"got any {tag} stuff", lambda d: True),
            ("hindi", f"kuch {hi} wala dikhao please", lambda d: True),
            ("telugu", f"{te} tho emaina kavali", lambda d: True),
            ("typo", f"craving {typo} now", lambda d: True),
            ("budget", f"Any {tag} option within ₹180?", lambda d: d.price_inr <= 180),
            ("vegetarian", f"veg only with {tag}", lambda d: d.vegetarian),
            ("substitution", f"replace wheat flour with {tag}", lambda d: "wheat flour" not in d.ingredients),
            ("refinement", f"I like {tag}, no butter, under 250", lambda d: "butter" not in d.ingredients and d.price_inr <= 250),
            ("preference", f"now I want mild {tag} dishes", lambda d: d.attributes["spice"] <= 2),
        ]
        for kind, query, rule in scenarios:
            yield split, kind, query, {i for i,d in enumerate(items) if tag in d.ingredients and rule(d)}
    for query in ("quinoa with truffles", "dragonfruit salad", "lobster thermidor", "unicorn pudding",
                  "vegan chicken", "vegetarian mutton", "chicken under ₹1", "paneer without paneer"):
        yield "test", "absent_or_conflicting", query, set()


def summarize(records):
    output = {}
    for method in records[0]["methods"]:
        report = {}
        rows = [r["methods"][method] for r in records]
        for field in sorted(set().union(*rows)):
            values = [r[field] for r in rows if field in r]
            if field == "ids":
                report["unique_dishes"] = len(set().union(*values))
            elif field == "ms":
                report["stage_ms"] = {f"p{q}": round(float(np.percentile(values, q)),3) for q in (50,95,99)}
            else:
                report[field] = round(mean(values), 5)
        output[method] = report
    return output


def evaluate():
    index = catalog_index()
    start = perf_counter()
    net = NeuralIndex(index, os.getenv("TASTEAI_MODEL_DIR", ".neural"))
    data = dict(models={name:v[:2] for name,v in MODELS.items()}, python=platform.python_version(),
                setup_ms=round((perf_counter()-start)*1000,2), updated=net.updated, catalog=len(index.items))
    records = []
    for split, kind, query, expected in cases(index.items):
        pool = set(range(len(index.items)))
        rows, timings = index.compare(query, pool, 2 if kind == "preference" else 5)
        diag = net.compare(index, query, pool, rows, timings, k=12, timeout_ms=5000)
        assert diag["status"] == "ok"
        # Audit the raw top ten without refilling removed candidates.
        gate_start = perf_counter()
        eligible = eligible_ids(index, parse_intent(query), [index.items[i] for i, _ in rows["cross"]])
        rows["supported"] = supported_hits(index, query, rows["cross"], eligible)
        timings["supported"] = round(1000 * (perf_counter() - gate_start), 3)
        by_method = {}
        for method, hits in rows.items():
            ids = [i for i, _ in hits]
            quality = metrics(ids, expected)
            if expected:
                quality["coverage"] = int(bool(ids))
                quality["false_abstention"] = int(not ids)
            else:
                quality["false_positive"] = int(bool(ids))
            by_method[method] = dict(quality, ids=ids, ms=timings[method],
                                     cuisines=len({index.items[i].cuisine for i in ids}))
        records.append(dict(split=split, kind=kind, methods=by_method, positives=len(expected)))
    data["splits"] = {}
    for split in ("development", "validation", "test", "all"):
        part = [r for r in records if split == "all" or r["split"] == split]
        data["splits"][split] = dict(queries=len(part), empty=sum(not r["positives"] for r in part),
                                     scores=summarize(part))
    data["slice_mrr"] = {}
    for kind in sorted({r["kind"] for r in records}):
        part = [r for r in records if r["kind"] == kind]
        data["slice_mrr"][kind] = {m:s.get("mrr") for m,s in summarize(part).items()}
    try:
        import resource
        data["max_rss_platform_units"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    except ImportError:
        pass
    return data


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
