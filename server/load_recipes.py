"""공공 레시피(data/recipes.jsonl)와 시연용 순서표 단계를 DB에 넣는다. 없는 것만 추가."""
import json

from sqlalchemy.orm import Session

from models import (Recipe, RecipeIngredient, RecipeStep, ScheduleStep,
                    StepDependency)
from recipe_rag.config import DATA, read_jsonl

FIELDS = ("id", "source", "title", "category", "servings", "servings_raw", "cooking_time",
          "cooking_time_raw", "difficulty", "ingredients_raw", "embed_text",
          "source_url", "image_url")


def _int(v):
    return None if v is None else int(v)


def load_recipes(db: Session):
    have = {i for (i,) in db.query(Recipe.id)}
    for r in read_jsonl(DATA / "recipes.jsonl"):
        if r["id"] in have:
            continue
        db.add(Recipe(**{k: r[k] for k in FIELDS}))
        db.flush()
        db.add_all(RecipeIngredient(recipe_id=r["id"], name=i["name"], food_id=i["food_id"],
                                    amount=i["amount"]) for i in r["ingredients"])
        db.add_all(RecipeStep(recipe_id=r["id"], **s) for s in r["steps"])
    db.flush()

    path = DATA / "schedule_steps_demo.jsonl"
    done = {i for (i,) in db.query(ScheduleStep.recipe_id).distinct()}
    for r in read_jsonl(path) if path.exists() else []:
        rid = r["id"]
        if rid in done or not db.get(Recipe, rid):
            continue
        rows = {}
        for s in r["schedule_steps"]:
            rows[s["step_no"]] = ScheduleStep(
                recipe_id=rid, step_no=s["step_no"], description=s["description"],
                minutes=s["minutes"], minutes_estimated=_int(s["minutes_estimated"]),
                uses_burner=_int(s["uses_burner"]), cookware=s["cookware"],
                needs_hands=_int(s["needs_hands"]), is_prep=_int(s["is_prep"]),
                wait_level=s["wait_level"])
        db.add_all(rows.values())
        db.flush()
        # 앞 단계 행이 모두 생긴 뒤에 연결해야 FK가 통과한다
        for s in r["schedule_steps"]:
            rows[s["step_no"]].continuous_from = s["continuous_from"]
            db.add_all(StepDependency(recipe_id=rid, step_no=s["step_no"], depends_on=d)
                       for d in s["depends_on"])
    db.commit()
