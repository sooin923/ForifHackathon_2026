"""Build/update the persistent cosine Chroma collection from recipes.jsonl."""
import argparse
import json

from .config import DATA, INDEX, read_jsonl
from .embeddings import BATCH_SIZE, Embeddings, text_hash
from .prepare import FoodDictionary, make_embed_text, normalize_name
from .public_vectors import BUNDLE, CACHE, PublicVectors

COLLECTION = "recipes_openai_large_3072_cosine_v1"


def get_collection(create=False, index_path=INDEX):
    try:
        import chromadb
    except ImportError:
        raise RuntimeError("Install dependencies with python -m pip install -r requirements.txt") from None
    if not create and not index_path.exists():
        raise RuntimeError("Recipe index not built. Run python -m recipe_rag.index first")
    client = chromadb.PersistentClient(path=str(index_path))
    if create:
        return client.get_or_create_collection(COLLECTION, embedding_function=None,
                                               configuration={"hnsw": {"space": "cosine"}})
    return client.get_collection(COLLECTION, embedding_function=None)


def index_record(recipe, foods):
    text = recipe.get("embed_text") or make_embed_text(recipe, foods)
    ids = set()
    unknown = set()
    for ingredient in recipe.get("ingredients", []):
        food_id = ingredient.get("food_id")
        if type(food_id) is int and food_id in foods.names:
            ids.add(food_id)
        else:
            unknown.add(normalize_name(ingredient["name"]))
    minutes = recipe.get("cooking_time")
    if minutes is not None and (type(minutes) is not int or minutes < 0):
        raise ValueError("cooking_time must be a non-negative integer or null")
    return text, {"title": recipe["title"], "source": recipe["source"],
                  "food_ids": json.dumps(sorted(ids)), "unknown_ingredients": len(unknown),
                  "cooking_time": minutes if minutes is not None else -1, "text_hash": text_hash(text)}


def public_recipes(path=DATA / "recipes.jsonl"):
    if not path.exists():
        raise RuntimeError("recipes.jsonl does not exist. Collect and prepare real public data first")
    recipes = read_jsonl(path)
    if not recipes or len({r["id"] for r in recipes}) != len(recipes):
        raise ValueError("Expected nonempty recipes.jsonl with unique IDs")
    if any(r["source"] not in ("mfds", "mafra") or not r["id"].startswith(r["source"] + "_") for r in recipes):
        raise ValueError("Public build only accepts MFDS/MAFRA recipes; use add_recipe for user recipes")
    return recipes


def build_index(path=DATA / "recipes.jsonl", *, index_path=INDEX, bundle_path=BUNDLE,
                cache_path=CACHE, allow_api=True, verbose=True):
    recipes = public_recipes(path)
    foods = FoodDictionary()
    collection = get_collection(create=True, index_path=index_path)
    embeddings = Embeddings(cache_path)
    existing = collection.get(include=["metadatas"])
    current = dict(zip(existing["ids"], existing["metadatas"]))
    updated = bundled = 0
    with PublicVectors(bundle_path) as bundle:
        for start in range(0, len(recipes), BATCH_SIZE):
            work = []
            for recipe in recipes[start:start + BATCH_SIZE]:
                text, metadata = index_record(recipe, foods)
                if current.get(recipe["id"]) != metadata:
                    work.append((recipe["id"], text, metadata))
            if work:
                ids, documents, metadata = map(list, zip(*work))
                vectors = [bundle.vector(rid, meta["text_hash"]) for rid, meta in zip(ids, metadata)]
                missing = [i for i, vector in enumerate(vectors) if vector is None]
                bundled += len(vectors) - len(missing)
                if missing:
                    generated = embeddings.embed([documents[i] for i in missing], allow_api=allow_api)
                    for i, vector in zip(missing, generated):
                        vectors[i] = vector
                collection.upsert(ids=ids, documents=documents, metadatas=metadata, embeddings=vectors)
                updated += len(work)
            if verbose:
                print(f"Indexed {min(start+BATCH_SIZE, len(recipes))}/{len(recipes)} (updated {updated})", flush=True)
    # Delete stale PUBLIC entries only once all upserts succeed. User recipes remain untouched.
    valid = {r["id"] for r in recipes}
    stale = [id_ for id_, meta in current.items() if meta["source"] in ("mfds", "mafra") and id_ not in valid]
    for start in range(0, len(stale), BATCH_SIZE):
        collection.delete(ids=stale[start:start+BATCH_SIZE])
    print(f"Chroma count: {collection.count()}; updated: {updated}; bundled vectors: {bundled}; cached vectors: {embeddings.cache_hits}; new vectors: {embeddings.api_vectors}", flush=True)
    return collection


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Use only the public bundle and local cache")
    args = parser.parse_args()
    build_index(allow_api=not args.offline)


if __name__ == "__main__":
    main()

