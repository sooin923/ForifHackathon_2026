"""Portable, read-only document vectors. Never export user recipes or query caches."""
import argparse
import math
import sqlite3
import struct
from contextlib import closing
from pathlib import Path

from .config import DATA, DIMENSIONS, MODEL

BUNDLE = DATA / "public_embeddings.sqlite3"
CACHE = DATA / "embeddings.sqlite3"
FORMAT = {"format": "1", "model": MODEL, "dimensions": str(DIMENSIONS)}


def _readonly(path):
    return sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)


def _decode(blob):
    if len(blob) != DIMENSIONS * 4:
        raise RuntimeError("Invalid document vector size in public embedding bundle")
    vector = struct.unpack(f"<{DIMENSIONS}f", blob)
    if not all(math.isfinite(x) for x in vector) or not any(vector):
        raise RuntimeError("Invalid document vector in public embedding bundle")
    return vector


class PublicVectors:
    def __init__(self, path=BUNDLE):
        self.path = Path(path)
        self.conn = None

    def __enter__(self):
        if not self.path.is_file():
            return self
        self.conn = _readonly(self.path)
        try:
            meta = dict(self.conn.execute("SELECT key, value FROM manifest"))
            if meta != FORMAT:
                raise RuntimeError("Public embeddings use a different model, dimension or format")
        except (sqlite3.Error, RuntimeError):
            self.conn.close()
            self.conn = None
            raise
        return self

    def __exit__(self, *exc):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def blob(self, recipe_id, digest):
        if self.conn is None:
            return None
        row = self.conn.execute("SELECT embedding FROM documents WHERE recipe_id=? AND hash=?",
                                (recipe_id, digest)).fetchone()
        return row[0] if row else None

    def vector(self, recipe_id, digest):
        blob = self.blob(recipe_id, digest)
        return list(_decode(blob)) if blob is not None else None


def export_public_vectors(path=DATA / "recipes.jsonl", bundle=BUNDLE, cache=CACHE):
    from .index import index_record, public_recipes
    from .prepare import FoodDictionary

    recipes = public_recipes(path)
    foods = FoodDictionary()
    bundle, cache = Path(bundle), Path(cache)
    bundle.parent.mkdir(parents=True, exist_ok=True)
    temp = bundle.with_suffix(bundle.suffix + ".tmp")
    if temp.exists():
        temp.unlink()
    try:
        with PublicVectors(bundle) as old, closing(_readonly(cache) if cache.is_file() else sqlite3.connect(":memory:")) as source, closing(sqlite3.connect(temp)) as output:
            output.execute("CREATE TABLE manifest (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            output.executemany("INSERT INTO manifest VALUES (?, ?)", FORMAT.items())
            output.execute("CREATE TABLE documents (recipe_id TEXT PRIMARY KEY, hash TEXT NOT NULL, embedding BLOB NOT NULL)")
            has_cache = source.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='vectors'").fetchone()
            missing = []
            for recipe in sorted(recipes, key=lambda r: r["id"]):
                rid = recipe["id"]
                digest = index_record(recipe, foods)[1]["text_hash"]
                blob = old.blob(rid, digest)
                if blob is None and has_cache:
                    row = source.execute("SELECT embedding FROM vectors WHERE hash=?", (digest,)).fetchone()
                    blob = row[0] if row else None
                if blob is None:
                    missing.append(rid)
                    continue
                _decode(blob)
                output.execute("INSERT INTO documents VALUES (?, ?, ?)", (rid, digest, blob))
            if missing:
                raise RuntimeError(f"Missing {len(missing)} public document vectors. Run python -m recipe_rag.index first")
            output.commit()
        temp.replace(bundle)
    finally:
        if temp.exists():
            temp.unlink()
    print(f"Exported {len(recipes)} public recipe vectors to {bundle.name} ({bundle.stat().st_size:,} bytes)")


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    export_public_vectors()


if __name__ == "__main__":
    main()
