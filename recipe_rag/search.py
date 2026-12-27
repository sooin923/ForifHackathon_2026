"""Server interface: search(query, have, max_minutes=None, top_k=5), add_recipe(recipe)."""
import json
import threading

from .embeddings import Embeddings
from .index import get_collection, index_record
from .prepare import FoodDictionary, make_embed_text

CANDIDATES = 50
RRF_K = 60
PANTRY = {"소금", "후추", "식용유", "물", "설탕"}


def reciprocal_rank_fusion(vector, lexical):
    scores = {}
    for ranked in (vector, lexical):
        for rank, id_ in enumerate(dict.fromkeys(ranked), 1):
            scores[id_] = scores.get(id_, 0.0) + 1.0 / (RRF_K + rank)
    return {id_: score / (2.0 / (RRF_K + 1)) for id_, score in scores.items()}


def ingredient_features(metadata, have, pantry_ids):
    ids = set(json.loads(metadata["food_ids"]))
    unknown = metadata["unknown_ingredients"]
    # Basic pantry ingredients remain real ingredients; reduce their ranking penalty only.
    weight = lambda id_: 0.35 if id_ in pantry_ids else 1.0
    total = sum(weight(id_) for id_ in ids) + unknown
    matched = sum(weight(id_) for id_ in ids & have)
    missing = sum(weight(id_) for id_ in ids - have) + unknown
    return (matched / total if total else 0.0), missing


def rerank(candidates, metadata, have, pantry_ids, max_minutes=None, has_query=True):
    ranked = []
    for id_, relevance in candidates.items():
        record = metadata[id_]
        minutes = record["cooking_time"]
        if max_minutes is not None and minutes >= 0 and minutes > max_minutes:
            continue
        coverage, missing = ingredient_features(record, have, pantry_ids)
        time_score = 0.0 if minutes < 0 else 1 / (1 + minutes / 30)
        if has_query:
            value = 0.60 * relevance + 0.23 * coverage + 0.12 / (1 + missing) + 0.05 * time_score
        else:
            value = 0.72 * coverage + 0.23 / (1 + missing) + 0.05 * time_score
        # Unknown times are retained, with scores below known-time recipes.
        # This is a deterministic ranking score, not a probability.
        score = 0.5 + 0.5 * value if minutes >= 0 else 0.499999 * value
        ranked.append((id_, score))
    return [{"id": id_, "score": round(score, 6)} for id_, score in sorted(ranked, key=lambda pair: (-pair[1], pair[0]))]


class RecipeSearch:
    def __init__(self, collection=None, embeddings=None):
        try:
            from kiwipiepy import Kiwi
            from rank_bm25 import BM25Okapi
        except ImportError:
            raise RuntimeError("Install dependencies with python -m pip install -r requirements.txt") from None
        self.foods = FoodDictionary()
        self.pantry_ids = {self.foods.resolve(name) for name in PANTRY}
        self.kiwi = Kiwi()
        self.bm25_type = BM25Okapi
        self.collection = collection if collection is not None else get_collection()
        self.embeddings = embeddings if embeddings is not None else Embeddings()
        self.lock = threading.RLock()
        self._reload()

    def tokenize(self, text):
        return [token.form.casefold() for token in self.kiwi.tokenize(text)
                if token.tag not in {"SF", "SP", "SS", "SSO", "SSC", "SE", "SO", "SW", "SB"}
                and not token.tag.startswith(("J", "E"))]

    def _reload(self):
        records = self.collection.get(include=["documents", "metadatas"])
        self.ids = sorted(records["ids"])
        self.metadata = dict(zip(records["ids"], records["metadatas"]))
        docs = dict(zip(records["ids"], records["documents"]))
        self.tokens = [self.tokenize(docs[id_]) or ["__empty__"] for id_ in self.ids]
        self.bm25 = self.bm25_type(self.tokens) if self.tokens else None

    def search(self, query, have, max_minutes=None, top_k=5, mode="hybrid"):
        if not isinstance(query, str):
            raise TypeError("query must be a string (empty string for ingredient-only search)")
        if not isinstance(have, (list, tuple, set)) or any(type(id_) is not int for id_ in have):
            raise TypeError("have must be a list of integer food_id values")
        if max_minutes is not None and (type(max_minutes) is not int or max_minutes < 0):
            raise ValueError("max_minutes must be a non-negative integer or None")
        if type(top_k) is not int or not 1 <= top_k <= 100:
            raise ValueError("top_k must be an integer between 1 and 100")
        if mode not in ("vector", "bm25", "hybrid"):
            raise ValueError("Unknown retrieval mode")
        have = set(have)
        query = query.strip()
        with self.lock:
            eligible = [id_ for id_ in self.ids if max_minutes is None or self.metadata[id_]["cooking_time"] <= max_minutes]
            if not eligible:
                return []
            if not query:
                return rerank(dict.fromkeys(eligible, 0), self.metadata, have, self.pantry_ids, max_minutes, False)[:top_k]
            vector, lexical = [], []
            count = min(max(CANDIDATES, top_k * 2), len(eligible))
            # Unknown times use -1 in the vector store, so the same <= filter retains them.
            if mode != "bm25":
                kwargs = {"where": {"cooking_time": {"$lte": max_minutes}}} if max_minutes is not None else {}
                result = self.collection.query(query_embeddings=self.embeddings.embed([query]), n_results=count, include=["distances"], **kwargs)
                vector = result["ids"][0]
            if mode != "vector" and self.bm25:
                terms = self.tokenize(query)
                if terms:
                    scores = self.bm25.get_scores(terms)
                    allowed = set(eligible)
                    term_set = set(terms)
                    ranks = [i for i, id_ in enumerate(self.ids) if id_ in allowed and term_set.intersection(self.tokens[i])]
                    lexical = [self.ids[i] for i in sorted(ranks, key=lambda i: (-float(scores[i]), self.ids[i]))[:count]]
            if mode == "hybrid":
                candidates = reciprocal_rank_fusion(vector, lexical)
            else:
                ranked = vector if mode == "vector" else lexical
                candidates = {id_: (RRF_K + 1) / (RRF_K + rank) for rank, id_ in enumerate(ranked, 1)}
            return rerank(candidates, self.metadata, have, self.pantry_ids, max_minutes, True)[:top_k]

    def add_recipe(self, recipe):
        if not isinstance(recipe.get("id"), str) or not recipe["id"].startswith("user_") or recipe.get("source") != "user":
            raise ValueError("add_recipe expects an already-saved recipe with a user_ ID and source=user")
        if not recipe.get("title"):
            raise ValueError("Recipe title is required")
        # Server owns persistence; this function updates retrieval only and does not change SQLite recipes.
        recipe = dict(recipe)
        recipe["embed_text"] = make_embed_text(recipe, self.foods)
        text, metadata = index_record(recipe, self.foods)
        with self.lock:
            vectors = self.embeddings.embed([text])
            self.collection.upsert(ids=[recipe["id"]], documents=[text], metadatas=[metadata], embeddings=vectors)
            self._reload()  # refresh BM25 from persisted Chroma documents as well


_instance = None
_instance_lock = threading.Lock()


def get_searcher():
    global _instance
    with _instance_lock:
        if _instance is None:
            _instance = RecipeSearch()
        return _instance


def search(query, have, max_minutes=None, top_k=5):
    return get_searcher().search(query, have, max_minutes, top_k)


def add_recipe(recipe):
    return get_searcher().add_recipe(recipe)
