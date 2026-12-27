"""Batch OpenAI embeddings with a persistent, text/model-keyed cache."""
import hashlib
import json
import math
import sqlite3
import struct
from contextlib import closing

from .collect import request_bytes
from .config import DATA, DIMENSIONS, MODEL, required

BATCH_SIZE = 64


def text_hash(text):
    return hashlib.sha256(f"{MODEL}:{DIMENSIONS}:{text}".encode("utf-8")).hexdigest()


class Embeddings:
    def __init__(self, path=DATA / "embeddings.sqlite3"):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS vectors (hash TEXT PRIMARY KEY, embedding BLOB NOT NULL)")
            conn.commit()
        self.cache_hits = 0
        self.api_vectors = 0

    def _request(self, texts):
        payload = json.dumps({"model": MODEL, "dimensions": DIMENSIONS, "input": texts}, ensure_ascii=False).encode("utf-8")
        raw = request_bytes("https://api.openai.com/v1/embeddings", data=payload,
                            headers={"Authorization": "Bearer " + required("OPENAI_API_KEY"), "Content-Type": "application/json"})
        rows = sorted(json.loads(raw)["data"], key=lambda row: row["index"])
        if [row["index"] for row in rows] != list(range(len(texts))):
            raise RuntimeError("OpenAI embedding response indices do not match the request")
        vectors = [row["embedding"] for row in rows]
        if any(len(v) != DIMENSIONS or not all(math.isfinite(x) for x in v) for v in vectors):
            raise RuntimeError("OpenAI returned invalid embedding dimensions or values")
        return vectors

    def embed(self, texts, *, allow_api=True):
        if any(not isinstance(text, str) or not text.strip() for text in texts):
            raise ValueError("Embedding input must contain non-empty strings")
        keys = [text_hash(text) for text in texts]
        pending, results = {}, {}
        with closing(sqlite3.connect(self.path, timeout=30)) as conn:
            for key, text in zip(keys, texts):
                if key in results or key in pending:
                    continue
                cached = conn.execute("SELECT embedding FROM vectors WHERE hash=?", (key,)).fetchone()
                if cached is not None:
                    results[key] = list(struct.unpack(f"<{DIMENSIONS}f", cached[0]))
                    self.cache_hits += 1
                else:
                    pending[key] = text
            missing = list(pending)
            if missing and not allow_api:
                raise RuntimeError("Public document vectors are missing. Run python -m recipe_rag.index, then python -m recipe_rag.public_vectors")
            for offset in range(0, len(missing), BATCH_SIZE):
                batch = missing[offset:offset + BATCH_SIZE]
                vectors = self._request([pending[key] for key in batch])
                for key, vector in zip(batch, vectors):
                    results[key] = vector
                    conn.execute("INSERT OR REPLACE INTO vectors VALUES (?, ?)", (key, struct.pack(f"<{DIMENSIONS}f", *vector)))
                conn.commit()
                self.api_vectors += len(vectors)
        return [results[key] for key in keys]

