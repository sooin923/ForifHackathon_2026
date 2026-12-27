import logging
from typing import List, Literal, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from db import get_db
from models import (Food, Recipe, RecipeIngredient, RecipeStep, ScheduleStep,
                    StepDependency, Ingredient)
from foods import find_food_id
from routers import search
from routers.schedules import scheduled_ids
from scheduling import check_steps

router = APIRouter()
log = logging.getLogger(__name__)


class IngIn(BaseModel):
    name: str
    food_id: Optional[int] = None
    amount: Optional[str] = None


class StepIn(BaseModel):
    order_no: int
    description: str


class SchedIn(BaseModel):
    step_no: int
    description: str
    minutes: Optional[int] = None
    minutes_estimated: Optional[bool] = None
    uses_burner: Optional[bool] = None
    cookware: Optional[str] = None
    needs_hands: Optional[bool] = None
    is_prep: Optional[bool] = None
    wait_level: Optional[Literal[1, 2, 3]] = None
    depends_on: List[int] = []
    continuous_from: Optional[int] = None


class RecipeIn(BaseModel):
    source: str = "user"
    title: str
    category: Optional[str] = None
    servings: Optional[int] = None
    servings_raw: Optional[str] = None
    cooking_time: Optional[int] = None
    cooking_time_raw: Optional[str] = None
    difficulty: Optional[str] = None
    ingredients_raw: Optional[str] = None
    ingredients: List[IngIn] = []
    steps: List[StepIn] = []
    embed_text: Optional[str] = None
    source_url: Optional[str] = None
    image_url: Optional[str] = None
    schedule_steps: List[SchedIn] = []


def _b(v):
    return None if v is None else bool(v)


def _i(v):
    return None if v is None else int(v)


def _recipe_json(db: Session, r: Recipe) -> dict:
    have = {i.food_id for i in db.query(Ingredient) if i.food_id is not None}
    ings = db.query(RecipeIngredient).filter_by(recipe_id=r.id).order_by(RecipeIngredient.id)
    steps = db.query(RecipeStep).filter_by(recipe_id=r.id).order_by(RecipeStep.order_no)
    sch = db.query(ScheduleStep).filter_by(recipe_id=r.id).order_by(ScheduleStep.step_no)
    deps = {}
    for d in db.query(StepDependency).filter_by(recipe_id=r.id):
        deps.setdefault(d.step_no, []).append(d.depends_on)
    return {
        "id": r.id, "source": r.source, "title": r.title, "category": r.category,
        "servings": r.servings, "servings_raw": r.servings_raw,
        "cooking_time": r.cooking_time, "cooking_time_raw": r.cooking_time_raw,
        "difficulty": r.difficulty, "ingredients_raw": r.ingredients_raw,
        "ingredients": [{"name": i.name, "food_id": i.food_id, "amount": i.amount,
                         "in_fridge": i.food_id is not None and i.food_id in have}
                        for i in ings],
        "steps": [{"order_no": s.order_no, "description": s.description} for s in steps],
        "embed_text": r.embed_text, "source_url": r.source_url, "image_url": r.image_url,
        "schedule_steps": [{"step_no": s.step_no, "description": s.description,
                            "minutes": s.minutes,
                            "minutes_estimated": _b(s.minutes_estimated),
                            "uses_burner": _b(s.uses_burner),
                            "cookware": s.cookware, "needs_hands": _b(s.needs_hands),
                            "is_prep": _b(s.is_prep), "wait_level": s.wait_level,
                            "depends_on": sorted(deps.get(s.step_no, [])),
                            "continuous_from": s.continuous_from} for s in sch],
    }


@router.get("/recipes")
def list_recipes(q: Optional[str] = None, db: Session = Depends(get_db)):
    query = db.query(Recipe)
    if q:
        query = query.filter(Recipe.title.contains(q))
    ready = scheduled_ids(db)
    return [{"id": r.id, "title": r.title, "image_url": r.image_url,
             "cooking_time": r.cooking_time, "category": r.category,
             "has_schedule": r.id in ready} for r in query.order_by(Recipe.created_at.desc())]


@router.get("/recipes/{recipe_id}")
def get_recipe(recipe_id: str, db: Session = Depends(get_db)):
    r = db.get(Recipe, recipe_id)
    if not r:
        raise HTTPException(404, "not found")
    return _recipe_json(db, r)


def _problems(db: Session, body: RecipeIn) -> List[str]:
    """저장할 수 없는 이유 목록. schedule_steps의 null은 허용한다(has_schedule이 false가 될 뿐)."""
    out = []
    if not body.title.strip():
        out.append("제목이 비어 있습니다")
    if body.cooking_time is not None and body.cooking_time < 0:
        out.append("cooking_time은 0 이상이어야 합니다")
    for n, i in enumerate(body.ingredients, 1):
        if not i.name.strip():
            out.append(f"재료 {n}: 이름이 비어 있습니다")
        if i.food_id is not None and not db.get(Food, i.food_id):
            out.append(f"재료 {n}: 사전에 없는 food_id입니다")
    if len({s.order_no for s in body.steps}) != len(body.steps):
        out.append("steps의 order_no가 겹칩니다")
    if body.schedule_steps:
        steps = [s.model_dump() for s in body.schedule_steps]
        for p in check_steps(None, steps, allow_missing=True):
            where = "schedule_steps" if p["step_no"] is None else f"schedule_steps {p['step_no']}단계"
            out.append(f"{where}: {p['reason']}")
    return out


@router.post("/recipes", status_code=201)
def save_recipe(body: RecipeIn, db: Session = Depends(get_db)):
    problems = _problems(db, body)
    if problems:
        raise HTTPException(422, "레시피를 저장할 수 없습니다\n" + "\n".join(problems))
    nums = [int(x[0][5:]) for x in db.query(Recipe.id).filter(Recipe.id.like("user\\_%", escape="\\"))
            if x[0][5:].isdigit()]
    rid = f"user_{max(nums, default=0) + 1}"
    r = Recipe(id=rid, **body.model_dump(include={
        "source", "title", "category", "servings", "servings_raw", "cooking_time",
        "cooking_time_raw", "difficulty", "ingredients_raw", "embed_text",
        "source_url", "image_url"}))
    r.source = "user"
    r.title = body.title.strip()
    db.add(r)
    for i in body.ingredients:
        db.add(RecipeIngredient(recipe_id=rid, name=i.name, amount=i.amount,
                                food_id=i.food_id if i.food_id is not None
                                else find_food_id(db, i.name)))
    for s in body.steps:
        db.add(RecipeStep(recipe_id=rid, order_no=s.order_no, description=s.description))
    sched = {}
    for s in body.schedule_steps:
        sched[s.step_no] = ScheduleStep(recipe_id=rid, step_no=s.step_no, description=s.description,
                            minutes=s.minutes, minutes_estimated=_i(s.minutes_estimated),
                            uses_burner=_i(s.uses_burner),
                            cookware=s.cookware, needs_hands=_i(s.needs_hands),
                            is_prep=_i(s.is_prep), wait_level=s.wait_level)
        db.add(sched[s.step_no])
    db.flush()
    # 앞 단계 행이 모두 생긴 뒤에 연결해야 FK가 통과한다
    for s in body.schedule_steps:
        sched[s.step_no].continuous_from = s.continuous_from
        for d in set(s.depends_on):
            db.add(StepDependency(recipe_id=rid, step_no=s.step_no, depends_on=d))
    db.commit()
    out = _recipe_json(db, r)
    try:
        search.add_recipe(out)
    except Exception as e:  # 색인 실패해도 저장 유지
        log.warning("add_recipe failed: %r", e)
    return out
