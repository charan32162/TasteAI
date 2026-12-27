"""A public, offline retrieval experiment on the fictional catalog only."""
from collections import Counter
from functools import lru_cache
from threading import Lock
from time import perf_counter
from types import SimpleNamespace

from fastapi import APIRouter
import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from .engine import parse_intent, rank_dishes
from .providers import FictionalDemoProvider
from .rag import MenuBM25, _terms, reciprocal_rank_fusion

router = APIRouter()
DIM = 48
_build_lock = Lock()


class Experiment(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    query: str = Field(min_length=1, max_length=120)
    budget_max: int | None = Field(None, ge=1, le=100000, strict=True)
    spice: int = Field(5, ge=0, le=10, strict=True)


def _unit(rows):
    norms = np.sqrt(np.sum(rows * rows, axis=-1, keepdims=True))
    return rows / np.maximum(1e-12, norms)


def _product(a, b):
    # Avoid spawning a large BLAS thread pool for each small projection.
    return np.einsum("ij,jk->ik", a, b)


class CatalogIndex:
    def __init__(self):
        self.items = FictionalDemoProvider().dishes()
        self.lookup = {d.id: i for i, d in enumerate(self.items)}
        fields = []
        for item in self.items:
            meta = item.attributes["dataset_metadata"]
            fields.append((item.name, " ".join([item.cuisine, *item.ingredients,
                                                 *meta["taste_tags"], meta["category"]])))
        self.lexical = MenuBM25(fields)
        self.vocab = {term: i for i, term in enumerate(sorted(self.lexical.idf))}
        self.idf = np.array([self.lexical.idf[t] for t in self.vocab])
        matrix = np.zeros((len(fields), len(self.vocab)))
        for i, counts in enumerate(self.lexical.counts):
            for token, count in counts.items():
                matrix[i, self.vocab[token]] = 1 + np.log(count)
        matrix = _unit(matrix * self.idf)

        # Seeded randomized truncated SVD via a small projected Gram matrix.
        # Eight oversampling columns and two subspace iterations.
        omega = np.random.default_rng(17).standard_normal((matrix.shape[1], DIM + 8))
        sketch = _product(matrix, omega)
        for _ in range(2):
            sketch = _product(matrix, _product(matrix.T, sketch))
        basis, _ = np.linalg.qr(sketch, mode="reduced")
        projected = _product(basis.T, matrix)
        _, axes = np.linalg.eigh(_product(projected, projected.T))
        self.projection = _unit(_product(axes[:, -DIM:].T, projected)).T
        self.documents = _unit(_product(matrix, self.projection))

    def semantic(self, query):
        vector = np.zeros(len(self.vocab))
        for token, count in Counter(_terms(query)).items():
            if token in self.vocab:
                vector[self.vocab[token]] = 1 + np.log(count)
        projected = _unit(np.einsum("i,ij->j", vector * self.idf, self.projection))
        similarities = np.einsum("ij,j->i", self.documents, projected)
        return np.where(similarities >= .2, np.minimum(1, similarities), 0).tolist()

    def compare(self, query, eligible, spice):
        rows, timings = {}, {}

        def record(label, scores, start):
            ids = sorted((i for i in eligible if scores[i] > 0), key=lambda i: (-scores[i], i))[:10]
            rows[label] = [(i, scores[i]) for i in ids]
            timings[label] = round(1000 * (perf_counter() - start), 3)

        start = perf_counter()
        lex = self.lexical.score(query)
        record("lexical", lex, start)
        start = perf_counter()
        sem = self.semantic(query)
        record("semantic", sem, start)
        start = perf_counter()
        fused = reciprocal_rank_fusion(
            [s if i in eligible else 0 for i, s in enumerate(lex)],
            [s if i in eligible else 0 for i, s in enumerate(sem)],
        )
        record("hybrid", fused, start)
        start = perf_counter()
        terms = tuple(_terms(query))
        unique = set(terms)
        scored = [0.] * len(lex)
        for i in eligible:
            if fused[i]:
                coverage = len(unique.intersection(self.lexical.counts[i])) / max(1, len(unique))
                exact = self.lexical.titles[i] == terms
                scored[i] = .6 * fused[i] + .25 * coverage + .15 * exact
        record("reranked", scored, start)
        start = perf_counter()
        personalized = [.8 * score + .2 * (1 - abs(spice - item.attributes["spice"]) / 10)
                        if score else 0 for item, score in zip(self.items, scored)]
        record("personalized", personalized, start)
        return rows, timings


@lru_cache(maxsize=1)
def _build():
    return CatalogIndex()


def catalog_index():
    # lru_cache alone permits duplicate builds during concurrent cold starts.
    with _build_lock:
        return _build()


def similar_scores(dish_id: str) -> dict[str, float]:
    index = catalog_index()
    if dish_id not in index.lookup:
        return {}
    vector = index.documents[index.lookup[dish_id]]
    scores = np.einsum("ij,j->i", index.documents, vector).clip(-1, 1)
    return {item.id: float(score) for item, score in zip(index.items, scores)}


def eligible_ids(index, intent, items):
    """Apply discovery constraints before showing any experimental results."""
    # Reuse the real discovery gates without loading an account, DB session or history.
    profile = SimpleNamespace(features={}, feature_provenance={}, preferred_cuisines=[],
                              liked_ingredients=[], disliked_ingredients=[], dietary_restrictions=[])
    demo = SimpleNamespace(name="Demo Kitchen 01")
    candidates = [SimpleNamespace(**vars(item), restaurant=demo, source_label="fictional demo")
                  for item in items]
    qualified = rank_dishes(candidates, profile, [], [], intent, limit=len(candidates))
    return {index.lookup[row["dish_id"]] for row in qualified}


def supported_hits(index, query, hits, eligible):
    """Require a shared food term. Never treat a model score as proof of a match."""
    terms = set(_terms(query)) - {"and", "or", "in", "with", "of", "the", "a", "for", "no", "without"}
    return [(i, score) for i, score in hits
            if i in eligible and not terms.isdisjoint(index.lexical.counts[i])]


@router.post("/api/v1/lab/compare")
def compare(request: Experiment):
    start = perf_counter()
    index = catalog_index()
    intent = parse_intent(request.query, request.budget_max)
    eligible = eligible_ids(index, intent, index.items)
    rows, timings = index.compare(request.query, eligible, request.spice)
    from .neural import optional_compare
    neural = optional_compare(index, request.query, eligible, rows, timings)
    if "cross" in rows:
        gate_start = perf_counter()
        rows["supported"] = supported_hits(index, request.query, rows["cross"], eligible)
        timings["supported"] = round(1000 * (perf_counter() - gate_start), 3)
    columns = {}
    for method, ranked in rows.items():
        columns[method] = []
        for i, score in ranked[:5]:
            item = index.items[i]
            columns[method].append(dict(id=item.id, name=item.name, price=item.price_inr,
                                        spice=item.attributes["spice"], score=round(score, 4),
                                        terms=sorted(set(_terms(request.query)) & index.lexical.counts[i].keys())))
    return dict(neural=neural, source="fictional_demo", dimensions=DIM, catalog=len(index.items),
                eligible=len(eligible), methods=columns, stage_ms=timings,
                total_ms=round(1000 * (perf_counter() - start), 2))
