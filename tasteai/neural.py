"""Optional, pinned CPU-only models. Application requests never download assets."""
import hashlib
import os
from pathlib import Path
from functools import lru_cache
import sqlite3
from contextlib import closing
from threading import Lock
from time import perf_counter
from typing import Protocol
import urllib.request

import numpy as np

from .rag import reciprocal_rank_fusion

MODELS = {
    "dense": ("sentence-transformers/all-MiniLM-L6-v2", "1110a243fdf4706b3f48f1d95db1a4f5529b4d41",
              "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21",
              "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037"),
    "cross": ("cross-encoder/ms-marco-MiniLM-L6-v2", "233902d25c440f23af6f7d6e94d2946bac0bee0a",
              "c80a8b34256ea453093d612e3ac48d3d965a0c0a48c7906709af8b8e28461bf9",
              "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66"),
}
LOCK = Lock()


class BatchEncoder(Protocol):
    revision: str
    def encode(self, texts: list[str]) -> np.ndarray: ...


def assets(root, role, download=False):
    name, rev, model_digest, tok_digest = MODELS[role]
    files = []
    for remote, digest in (("onnx/model_quint8_avx2.onnx", model_digest), ("tokenizer.json", tok_digest)):
        path = Path(root) / role / Path(remote).name
        if download and not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            with urllib.request.urlopen(f"https://huggingface.co/{name}/resolve/{rev}/{remote}", timeout=90) as response:
                data = response.read(32000000)
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError("Unexpected model artifact")
            path.write_bytes(data)
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError("Model checksum mismatch")
        files.append(str(path))
    return files


class MiniLM:
    def __init__(self, root, role):
        import onnxruntime as ort
        ort.disable_telemetry_events()
        from tokenizers import Tokenizer
        model, tok = assets(root, role)
        self.revision = MODELS[role][1] + "-mean128-v1"
        self.tokenizer = Tokenizer.from_file(tok)
        self.tokenizer.enable_truncation(max_length=128)
        self.tokenizer.enable_padding()
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 1
        opts.inter_op_num_threads = 1
        self.session = ort.InferenceSession(model, sess_options=opts, providers=["CPUExecutionProvider"])

    def encode(self, texts):
        tokens = self.tokenizer.encode_batch(texts)
        masks = np.asarray([item.attention_mask for item in tokens], dtype=np.int64)
        result = self.session.run(None, {
            "input_ids": np.asarray([item.ids for item in tokens], dtype=np.int64),
            "attention_mask": masks,
            "token_type_ids": np.asarray([item.type_ids for item in tokens], dtype=np.int64),
        })[0]
        if not np.isfinite(result).all():
            raise ValueError("Invalid inference output")
        if result.ndim == 2:
            return result[:, 0]
        pooled = (result * masks[:, :, None].astype(np.float32)).sum(axis=1)
        return pooled / np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-8)


def index_vectors(path, model: BatchEncoder, docs, rebuild=False):
    """Persist only catalog vectors, reuse identical texts, remove obsolete keys."""
    keys = [hashlib.sha256((model.revision + "\0" + doc).encode()).hexdigest() for doc in docs]
    by_key = dict(zip(keys, docs))
    with closing(sqlite3.connect(path, timeout=2)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS vectors (key TEXT PRIMARY KEY, value BLOB NOT NULL)")
        cached = {k: np.frombuffer(v, dtype="<f4") for k, v in db.execute("SELECT key, value FROM vectors")}
        stale = [k for k in cached if rebuild or k not in by_key or not np.isfinite(cached[k]).all()]
        db.executemany("DELETE FROM vectors WHERE key=?", [(k,) for k in stale])
        for key in stale:
            del cached[key]
        missing = [k for k in by_key if k not in cached]
        for offset in range(0, len(missing), 24):
            batch = missing[offset:offset+24]
            values = model.encode([by_key[k] for k in batch])
            for k, value in zip(batch, values, strict=True):
                cached[k] = value.astype("<f4")
                db.execute("INSERT INTO vectors VALUES (?,?)", (k, cached[k].tobytes()))
        return np.stack([cached[k] for k in keys]), len(missing)


class NeuralIndex:
    def __init__(self, index, root, cross=True, rebuild=False):
        self.docs = [f"{d.name}. {d.cuisine}. {', '.join(d.ingredients)}. " +
                     ", ".join(d.attributes["dataset_metadata"]["taste_tags"]) for d in index.items]
        self.model = MiniLM(root, "dense")
        self.vectors, self.updated = index_vectors(Path(root)/"catalog.sqlite", self.model, self.docs, rebuild)
        self.cross = MiniLM(root, "cross") if cross else None

    def compare(self, index, query, eligible, rows, timings, k=12, timeout_ms=500, source="fusion"):
        start = perf_counter()

        def add(key, scores, since):
            order = sorted((i for i in eligible if scores[i] > 0), key=lambda i: (-scores[i], i))
            rows[key] = [(i, float(scores[i])) for i in order[:10]]
            timings[key] = round(1000*(perf_counter()-since), 3)
            return order

        vector = self.model.encode([query])[0]
        scores = np.einsum("ij,j->i", self.vectors, vector)
        dense = [float(x) if i in eligible and x >= .30 else 0. for i, x in enumerate(scores)]
        order = {"dense": add("dense", dense, start)}
        t = perf_counter()
        lex = [s if i in eligible else 0 for i, s in enumerate(index.lexical.score(query))]
        order["blend"] = add("blend", [.5*x+.5*y for x,y in zip(lex, dense)], t)
        t = perf_counter()
        order["fusion"] = add("fusion", reciprocal_rank_fusion(lex, dense), t)
        if self.cross is None:
            return {"status":"dense_only"}
        ids = order[source][:max(1, min(40, k))]
        t = perf_counter()
        converted = [0.] * len(lex)
        for off in range(0, len(ids), 8):
            if (perf_counter()-start)*1000 > timeout_ms:
                return {"status":"timeout", "fallback":source}
            batch = ids[off:off+8]
            logits = self.cross.encode([(query, self.docs[i]) for i in batch])
            for i, logit in zip(batch, logits, strict=True):
                converted[i] = 1 / (1 + np.exp(-float(np.clip(logit, -50, 50))))
        if (perf_counter()-start)*1000 > timeout_ms:
            return {"status":"timeout", "fallback":source}
        add("cross", converted, t)
        return {"status":"ok", "candidates":len(ids), "source":source}


@lru_cache(maxsize=1)
def _load(index, root, mode):
    return NeuralIndex(index, root, cross=mode == "cross")


def optional_compare(index, query, eligible, rows, timings):
    mode = os.getenv("TASTEAI_NEURAL", "off")
    if mode not in ("dense", "cross"):
        return {"status":"disabled"}
    if not LOCK.acquire(blocking=False):
        return {"status":"busy", "fallback":"lexical"}
    try:
        model = _load(index, os.getenv("TASTEAI_MODEL_DIR", ".neural"), mode)
        return model.compare(index, query, eligible, rows, timings,
                             int(os.getenv("TASTEAI_NEURAL_K","12")),
                             int(os.getenv("TASTEAI_NEURAL_TIMEOUT_MS","500")),
                             os.getenv("TASTEAI_NEURAL_SOURCE", "fusion"))
    except Exception:
        # ORT and tokenizers have provider-specific failures. Never return paths or query text.
        return {"status":"unavailable", "fallback":"lexical"}
    finally:
        LOCK.release()


if __name__ == "__main__":
    import argparse
    from .lab import catalog_index
    parser = argparse.ArgumentParser(description="Prepare a local CPU ranking lab")
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--rebuild", action="store_true")
    args = parser.parse_args()
    root = os.getenv("TASTEAI_MODEL_DIR", ".neural")
    for role in MODELS:
        assets(root, role, args.download)
    print("Catalog vectors updated", NeuralIndex(catalog_index(), root, rebuild=args.rebuild).updated)
