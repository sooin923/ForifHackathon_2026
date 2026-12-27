from typing import List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from db import get_db
from models import Recipe, ScheduleStep, StepDependency
from scheduling import MAX_BURNERS, MAX_RECIPES, ScheduleError, make_schedule

router = APIRouter()


class ScheduleIn(BaseModel):
    recipe_ids: List[str] = Field(min_length=1, max_length=MAX_RECIPES)
    burners: int = Field(ge=1, le=MAX_BURNERS)


def _load_steps(db: Session, recipe_id: str) -> list:
    depends_on = {}
    for d in db.query(StepDependency).filter_by(recipe_id=recipe_id):
        depends_on.setdefault(d.step_no, []).append(d.depends_on)
    return [{"step_no": s.step_no, "description": s.description, "minutes": s.minutes,
             "uses_burner": s.uses_burner, "cookware": s.cookware, "is_prep": s.is_prep,
             "needs_hands": None if s.needs_hands is None else bool(s.needs_hands),
             "wait_level": s.wait_level, "continuous_from": s.continuous_from,
             "depends_on": depends_on.get(s.step_no, [])}
            for s in db.query(ScheduleStep).filter_by(recipe_id=recipe_id)]


@router.post("/schedules")
def create_schedule(body: ScheduleIn, db: Session = Depends(get_db)):
    if len(set(body.recipe_ids)) != len(body.recipe_ids):
        raise HTTPException(422, "같은 레시피를 두 번 고를 수 없습니다")
    for recipe_id in body.recipe_ids:
        if not db.get(Recipe, recipe_id):
            raise HTTPException(404, f"레시피가 없습니다: {recipe_id}")
    try:
        return make_schedule({r: _load_steps(db, r) for r in body.recipe_ids}, body.burners)
    except ScheduleError as e:
        raise HTTPException(422, {"message": "순서표를 만들 수 없습니다", "problems": e.problems})
