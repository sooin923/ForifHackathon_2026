from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from db import get_db
from models import Ingredient
from foods import find_food_id

router = APIRouter()


class IngredientIn(BaseModel):
    name: str
    amount: Optional[str] = None


class AmountIn(BaseModel):
    amount: Optional[str]  # 필수. null이나 빈 값이면 수량을 지운다


def _out(i: Ingredient):
    return {"id": i.id, "food_id": i.food_id, "name": i.name, "amount": i.amount}


@router.get("/ingredients")
def list_ingredients(db: Session = Depends(get_db)):
    return [_out(i) for i in db.query(Ingredient).order_by(Ingredient.id)]


@router.post("/ingredients", status_code=201)
def add_ingredient(body: IngredientIn, db: Session = Depends(get_db)):
    name = body.name.strip()
    if not name:
        raise HTTPException(422, "name is empty")
    i = Ingredient(name=name, amount=body.amount, food_id=find_food_id(db, name))
    db.add(i)
    db.commit()
    return _out(i)


@router.patch("/ingredients/{ing_id}")
def update_amount(ing_id: int, body: AmountIn, db: Session = Depends(get_db)):
    i = db.get(Ingredient, ing_id)
    if not i:
        raise HTTPException(404, "not found")
    i.amount = (body.amount or "").strip() or None
    db.commit()
    return _out(i)


@router.delete("/ingredients/{ing_id}", status_code=204)
def delete_ingredient(ing_id: int, db: Session = Depends(get_db)):
    i = db.get(Ingredient, ing_id)
    if not i:
        raise HTTPException(404, "not found")
    db.delete(i)
    db.commit()
