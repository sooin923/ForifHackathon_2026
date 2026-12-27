"""공공 레시피(data/recipes.jsonl)와 순서표 단계를 DB에 넣는다. 없는 것만 추가.

순서표 단계는 검토한 시연용 파일이 먼저이고, 나머지는 recipes.jsonl의 값을 쓴다.
"""
import json

from sqlalchemy.orm import Session

from models import (Recipe, RecipeIngredient, RecipeStep, ScheduleStep,
                    StepDependency)
from scheduling import check_steps
from recipe_rag.config import DATA, read_jsonl

FIELDS = ("id", "source", "title", "category", "servings", "servings_raw", "cooking_time",
          "cooking_time_raw", "difficulty", "ingredients_raw", "embed_text",
          "source_url", "image_url")


# 절임·발효처럼 아주 긴 레시피는 순서 계산이 몇 분씩 걸려 앱의 요청 시간을 넘긴다
MAX_COOK_MINUTES = 180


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

    demo = DATA / "schedule_steps_demo.jsonl"
    done = {i for (i,) in db.query(ScheduleStep.recipe_id).distinct()}
    sources = list(read_jsonl(demo)) if demo.exists() else []
    sources += read_jsonl(DATA / "recipes.jsonl")
    for r in sources:
        rid = r["id"]
        steps = r.get("schedule_steps")
        # 값이 빠졌거나 연결이 잘못된 레시피는 순서표를 만들 수 없으므로 넣지 않는다
        if not steps or rid in done or check_steps(rid, steps) or not db.get(Recipe, rid):
            continue
        if sum(s["minutes"] for s in steps if not s["is_prep"]) > MAX_COOK_MINUTES:
            continue
        done.add(rid)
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
