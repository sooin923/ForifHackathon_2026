"""Server interface: search(query, have, max_minutes=None, top_k=5), add_recipe(recipe)."""
import json
import threading

from .embeddings import Embeddings
from .index import build_index, index_record
from .intent import IntentMatcher
from .prepare import FoodDictionary, make_embed_text

CANDIDATES = 50
RRF_K = 60
# 양념·향신 재료: 있어도 없어도 순위에 조금만 반영한다. 나머지는 모두 주재료로 본다.
SEASONING_WEIGHT = 0.1
PANTRY = set("""
소금 굵은소금 꽃소금 천일염 함초소금 볶은소금 저염소금 버섯마늘소금 후추 흑후추 백후추 통후추
설탕 흑설탕 황설탕 올리고당 물엿 꿀 조청 알룰로스 스테비아
식초 현미식초 사과식초 발사믹식초 레몬즙 레몬주스 라임즙 라임주스 매실청 매실액
간장 진간장 국간장 양조간장 저염간장 저염국간장 맛간장 액젓 어간장 멸치액젓 까나리액젓 새우젓
된장 저염된장 미소된장 고추장 쌈장 춘장 두반장 고춧가루 고운고춧가루 굵은고춧가루 고추기름
참기름 들기름 식용유 올리브유 카놀라유 포도씨유 현미유 콩기름 식물성기름 마늘기름
참깨 통깨 깨소금 검은깨 깨 들깨가루
겨자 겨자가루 연겨자 와사비 고추냉이 머스터드 홀그레인머스터드 마요네즈 케첩 굴소스 우스터소스
칠리소스 핫소스 돈가스소스 데리야키소스 발사믹소스
미림 맛술 조미술 미향 청주 소주 정종 화이트와인 레드와인 와인 요리당
물 얼음 쌀뜨물 육수 멸치육수 다시마육수 채소육수 닭육수 사골육수 쇠고기육수 다시물
오레가노 건오레가노 바질 바질가루 로즈마리 타임 파슬리 파슬리가루 월계수잎 커민 정향 계피 통계피 계핏가루
전분 감자전분 옥수수전분 물전분 베이킹파우더 베이킹소다
마늘 다진마늘 마늘가루 생강 생강즙 생강가루 양파즙
파 대파 쪽파 실파 다진파 고추 풋고추 청양고추 홍고추 건고추 실고추
""".split())
CONDIMENT_LINE = "음식 유형: 양념장"  # make_embed_text가 만드는 줄
UNKNOWN_TIME_SCORE = 0.5  # 시간을 모르면 30분 요리와 같은 점수 (유리하지도 불리하지도 않게)


def reciprocal_rank_fusion(vector, lexical):
    scores = {}
    for ranked in (vector, lexical):
        for rank, id_ in enumerate(dict.fromkeys(ranked), 1):
            scores[id_] = scores.get(id_, 0.0) + 1.0 / (RRF_K + rank)
    return {id_: score / (2.0 / (RRF_K + 1)) for id_, score in scores.items()}


def ingredient_features(metadata, have, pantry_ids):
    ids = set(json.loads(metadata["food_ids"]))
    unknown = metadata["unknown_ingredients"]
    # 사전에 없는 재료(unknown)는 양념인지 알 수 없으므로 부족한 주재료로 센다.
    weight = lambda id_: SEASONING_WEIGHT if id_ in pantry_ids else 1.0
    total = sum(weight(id_) for id_ in ids) + unknown
    matched = sum(weight(id_) for id_ in ids & have)
    missing = sum(weight(id_) for id_ in ids - have) + unknown
    return (matched / total if total else 0.0), missing


def rerank(candidates, metadata, have, pantry_ids, max_minutes=None, has_query=True, intent_scores=None):
    ranked = []
    for id_, relevance in candidates.items():
        record = metadata[id_]
        minutes = record["cooking_time"]
        if max_minutes is not None and minutes >= 0 and minutes > max_minutes:
            continue
        coverage, missing = ingredient_features(record, have, pantry_ids)
        time_score = UNKNOWN_TIME_SCORE if minutes < 0 else 1 / (1 + minutes / 30)
        if has_query:
            if intent_scores is not None:
                value = 0.50 * relevance + 0.20 * coverage + 0.10 / (1 + missing) + 0.05 * time_score + 0.15 * intent_scores[id_]
            else:
                value = 0.60 * relevance + 0.23 * coverage + 0.12 / (1 + missing) + 0.05 * time_score
        else:
            value = 0.72 * coverage + 0.23 / (1 + missing) + 0.05 * time_score
        if max_minutes is not None:
            # 시간 제한을 걸었을 때만, 제한 안인지 확인할 수 없는 레시피를 확인된 것 뒤에 둔다.
            value = 0.5 + 0.5 * value if minutes >= 0 else 0.499999 * value
        ranked.append((id_, value))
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
        self.intent_matcher = IntentMatcher(self.foods, self.pantry_ids)
        self.kiwi = Kiwi()
        self.bm25_type = BM25Okapi
        # Build/refresh public documents automatically on every process startup.
        # The portable bundle supplies all document vectors in a normal checkout;
        # automatic startup must not issue thousands of paid embedding requests.
        self.collection = collection if collection is not None else build_index(allow_api=False, verbose=False)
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
        self.profiles = {id_: self.intent_matcher.profile(self.metadata[id_], docs[id_]) for id_ in self.ids}
        self.condiments = {id_ for id_, doc in docs.items() if CONDIMENT_LINE in (doc or "").splitlines()}
        self.tokens = [self.tokenize(docs[id_]) or ["__empty__"] for id_ in self.ids]
        self.bm25 = self.bm25_type(self.tokens) if self.tokens else None

    def search(self, query, have, max_minutes=None, top_k=5, mode="hybrid", optimize=True):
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
        intent = self.intent_matcher.parse(query) if query and optimize else None
        if intent and intent.max_minutes is not None:
            max_minutes = intent.max_minutes if max_minutes is None else min(max_minutes, intent.max_minutes)
        with self.lock:
            eligible = [id_ for id_ in self.ids if max_minutes is None or self.metadata[id_]["cooking_time"] <= max_minutes]
            intent_scores = None
            restricted = False
            if intent and intent.active:
                old_count = len(eligible)
                eligible = [id_ for id_ in eligible if self.intent_matcher.allows(self.profiles[id_], intent)]
                restricted = len(eligible) != old_count
                intent_scores = {id_: self.intent_matcher.score(self.profiles[id_], intent) for id_ in eligible}
            if not eligible:
                return []
            if not query:
                # 쌈장·된장 같은 양념장은 식사 추천에서 뺀다. 검색어로 찾으면 나온다.
                eligible = [id_ for id_ in eligible if id_ not in self.condiments]
                return rerank(dict.fromkeys(eligible, 0), self.metadata, have, self.pantry_ids, max_minutes, False)[:top_k]
            vector, lexical = [], []
            count = min(max(CANDIDATES, top_k * 2), len(eligible))
            # Unknown times use -1 in the vector store, so the same <= filter retains them.
            if mode != "bm25":
                kwargs = {"where": {"cooking_time": {"$lte": max_minutes}}} if max_minutes is not None else {}
                if restricted:
                    kwargs["ids"] = eligible
                result = self.collection.query(query_embeddings=self.embeddings.embed([query]), n_results=count, include=["distances"], **kwargs)
                allowed = set(eligible)
                vector = [id_ for id_ in result["ids"][0] if id_ in allowed]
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
            return rerank(candidates, self.metadata, have, self.pantry_ids, max_minutes, True, intent_scores)[:top_k]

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
