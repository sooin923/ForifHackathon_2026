from typing import List, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from db import get_db
from models import Recipe, ScheduleStep, StepDependency
from scheduling import MAX_BURNERS, MAX_RECIPES, ScheduleError, make_schedule

router = APIRouter()


def scheduled_ids(db: Session, recipe_ids=None) -> set:
    """순서표를 만들 수 있는(has_schedule) 레시피 id. 단계가 있고 필수 값에 null이 없어야 한다."""
    query = db.query(ScheduleStep)
    if recipe_ids is not None:
        query = query.filter(ScheduleStep.recipe_id.in_(recipe_ids))
    ok = {}
    for s in query:
        ok[s.recipe_id] = ok.get(s.recipe_id, True) and None not in (
            s.minutes, s.uses_burner, s.needs_hands, s.is_prep)
    return {recipe_id for recipe_id, ready in ok.items() if ready}


class ScheduleIn(BaseModel):
    recipe_ids: List[str] = Field(min_length=1, max_length=MAX_RECIPES)
    burners: int = Field(ge=1, le=MAX_BURNERS)
    prep_mode: Literal["before", "during"] = "before"  # 손질을 먼저 끝낼지, 조리 중에 끼울지


def _load_steps(db: Session, recipe_id: str) -> list:
    depends_on = {}
    for d in db.query(StepDependency).filter_by(recipe_id=recipe_id):
        depends_on.setdefault(d.step_no, []).append(d.depends_on)
    return [{"step_no": s.step_no, "description": s.description, "minutes": s.minutes,
             "minutes_estimated": None if s.minutes_estimated is None else bool(s.minutes_estimated),
             "uses_burner": s.uses_burner, "cookware": s.cookware, "is_prep": s.is_prep,
             "needs_hands": None if s.needs_hands is None else bool(s.needs_hands),
             "wait_level": s.wait_level, "continuous_from": s.continuous_from,
             "depends_on": depends_on.get(s.step_no, [])}
            for s in db.query(ScheduleStep).filter_by(recipe_id=recipe_id)]


@router.post("/schedules")
def create_schedule(body: ScheduleIn, db: Session = Depends(get_db)):
    if len(set(body.recipe_ids)) != len(body.recipe_ids):
        raise HTTPException(422, "같은 레시피를 두 번 고를 수 없습니다")
    titles = {}
    for recipe_id in body.recipe_ids:
        recipe = db.get(Recipe, recipe_id)
        if not recipe:
            raise HTTPException(404, f"레시피가 없습니다: {recipe_id}")
        titles[recipe_id] = recipe.title
    try:
        result = make_schedule({r: _load_steps(db, r) for r in body.recipe_ids},
                               body.burners, body.prep_mode)
    except ScheduleError as e:
        raise HTTPException(422, {"message": "순서표를 만들 수 없습니다", "problems": e.problems})
    for step in result["prep"] + result["items"]:
        step["title"] = titles[step["recipe_id"]]
    return result
