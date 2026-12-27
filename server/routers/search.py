"""RAG 검색 (recipe_rag 모듈 연결)."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from db import get_db
from models import Ingredient, Recipe, RecipeIngredient
from recipe_rag import search as rag
from routers.schedules import scheduled_ids

router = APIRouter()


def add_recipe(recipe: dict):
    rag.add_recipe(recipe)


class SearchIn(BaseModel):
    query: str = ""
    max_minutes: Optional[int] = Field(None, ge=0)
    top_k: int = Field(5, ge=1, le=100)


@router.post("/recipes/search")
def search_recipes(body: SearchIn, db: Session = Depends(get_db)):
    have = {i for (i,) in db.query(Ingredient.food_id) if i is not None}
    try:
        hits = rag.search(body.query, list(have), body.max_minutes, body.top_k)
    except RuntimeError as e:  # 키·색인·패키지 없음, API 호출 실패
        raise HTTPException(503, f"검색을 사용할 수 없습니다: {e}")
    ready = scheduled_ids(db, [hit["id"] for hit in hits])
    out = []
    for hit in hits:
        r = db.get(Recipe, hit["id"])
        if not r:  # 색인에는 있지만 DB에 없는 레시피
            continue
        ings = db.query(RecipeIngredient).filter_by(recipe_id=r.id).order_by(RecipeIngredient.id)
        out.append({"id": r.id, "title": r.title, "image_url": r.image_url,
                    "cooking_time": r.cooking_time, "score": hit["score"],
                    "has_schedule": r.id in ready,
                    "ingredients": [{"name": i.name, "food_id": i.food_id, "amount": i.amount,
                                     "in_fridge": i.food_id in have} for i in ings]})
    return out
