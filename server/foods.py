"""food 사전: synonyms.json -> foods / food_synonyms (시작 시 자동, 추가만 하고 기존 id는 안 바꿈)."""
import json
from pathlib import Path
from sqlalchemy.orm import Session
from models import Food, FoodSynonym

SYN_PATH = Path(__file__).parent / "synonyms.json"


def seed_foods(db: Session):
    if not SYN_PATH.exists():
        return
    data = json.loads(SYN_PATH.read_text(encoding="utf-8"))
    for canon, syns in data.items():
        food = db.query(Food).filter_by(name=canon).first()
        if not food:
            food = Food(name=canon)
            db.add(food)
            db.flush()
        for s in syns:
            if s != canon and not db.get(FoodSynonym, s):
                db.add(FoodSynonym(synonym=s, food_id=food.id))
    db.commit()


def find_food_id(db: Session, name: str):
    """사전에 없으면 None (추측 금지)."""
    name = (name or "").strip()
    f = db.query(Food).filter_by(name=name).first()
    if f:
        return f.id
    s = db.get(FoodSynonym, name)
    return s.food_id if s else None
