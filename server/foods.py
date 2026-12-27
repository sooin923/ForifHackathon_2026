"""food 사전: data/foods.json, data/synonyms.json -> foods / food_synonyms (시작 시 자동, 추가만 함).

food_id는 RAG 데이터(data/recipes.jsonl)와 같아야 하므로 파일의 id를 그대로 쓴다.
"""
import json
from functools import lru_cache

from sqlalchemy.orm import Session

from models import Food, FoodSynonym
from recipe_rag.config import DATA
from recipe_rag.prepare import FoodDictionary


def seed_foods(db: Session):
    have = {i for (i,) in db.query(Food.id)}
    for f in json.loads((DATA / "foods.json").read_text(encoding="utf-8")):
        if f["id"] not in have:
            db.add(Food(id=f["id"], name=f["name"]))
    db.flush()
    known = {s for (s,) in db.query(FoodSynonym.synonym)}
    for s in json.loads((DATA / "synonyms.json").read_text(encoding="utf-8")):
        if s["synonym"] not in known:
            db.add(FoodSynonym(synonym=s["synonym"], food_id=s["food_id"]))
    db.commit()


@lru_cache
def _dictionary():
    return FoodDictionary()


def find_food_id(db: Session, name: str):
    """사전에 없으면 None (추측 금지). RAG와 같은 규칙으로 찾는다."""
    return _dictionary().resolve(name)
