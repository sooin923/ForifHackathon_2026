"""Verify the generated public recipe dataset against the complete source responses."""
from collections import Counter

from .collect import read_collected
from .config import DATA, read_jsonl, write_json
from .prepare import FoodDictionary, clean, group_rows, raw_text
from .schedule import validate_schedule

KEYS = {"id", "source", "title", "category", "servings", "servings_raw", "cooking_time", "cooking_time_raw", "difficulty",
        "ingredients_raw", "ingredients", "steps", "embed_text", "source_url", "image_url", "schedule_steps"}


def validate():
    foods = FoodDictionary()
    recipes = read_jsonl(DATA / "recipes.jsonl")
    if not recipes or len({r["id"] for r in recipes}) != len(recipes):
        raise ValueError("Missing or duplicate recipe IDs")
    mfds = {str(r["RCP_SEQ"]).strip(): r for r in read_collected("mfds")}
    basic, ingredients, steps = {}, {}, {}
    orphan = []
    if any(r["source"] == "mafra" for r in recipes):
        basic = {str(r["RECIPE_ID"]).strip(): r for r in read_collected("mafra_basic")}
        ingredients = group_rows(read_collected("mafra_ingredients"))
        steps = group_rows(read_collected("mafra_steps"))
        for id_ in sorted((set(ingredients) | set(steps)) - set(basic)):
            orphan.append({"recipe_id": id_, "ingredient_rows": len(ingredients.get(id_, [])), "step_rows": len(steps.get(id_, []))})
        write_json(DATA / "review" / "mafra_orphan_ids.json", orphan)
    expected = {"mfds_" + id_ for id_ in mfds} | {"mafra_" + id_ for id_ in basic}
    if {r["id"] for r in recipes} != expected:
        raise ValueError("Generated recipe IDs do not equal complete source master IDs")
    for r in recipes:
        id_ = r["id"]
        if set(r) != KEYS or not r["title"] or not r["embed_text"]:
            raise ValueError(f"{id_}: invalid public recipe schema")
        try:
            validate_schedule(r["schedule_steps"], require_minutes=True)
        except ValueError as exc:
            raise ValueError(f"{id_}: invalid schedule_steps: {exc}") from exc
        for field in ("servings", "cooking_time"):
            if r[field] is not None and (type(r[field]) is not int or r[field] < 0):
                raise ValueError(f"{id_}: invalid numeric {field}")
        for i in r["ingredients"]:
            if set(i) != {"name", "food_id", "amount"} or not isinstance(i["name"], str) or not i["name"]:
                raise ValueError(f"{id_}: invalid ingredient schema")
            if i["amount"] is not None and not isinstance(i["amount"], str):
                raise ValueError(f"{id_}: amount must be raw text/null")
            if i["food_id"] is not None and (type(i["food_id"]) is not int or i["food_id"] not in foods.names):
                raise ValueError(f"{id_}: invalid food_id reference")
        if len({s["order_no"] for s in r["steps"]}) != len(r["steps"]):
            raise ValueError(f"{id_}: duplicate output step number")
        _, number = id_.split("_", 1)
        if r["source"] == "mfds":
            raw = mfds[number]
            original = [raw[f"MANUAL{i:02d}"] for i in range(1, 21) if clean(raw.get(f"MANUAL{i:02d}"))]
            if r["ingredients_raw"] != (raw.get("RCP_PARTS_DTLS") if clean(raw.get("RCP_PARTS_DTLS")) else None):
                raise ValueError(f"{id_}: original ingredients text changed")
        elif r["source"] == "mafra":
            original = [s["COOKING_DC"] for s in sorted(steps[number], key=lambda x: (int(x.get("COOKING_NO") or 0), int(x.get("ROW_NUM") or 0))) if clean(s.get("COOKING_DC"))]
            raw_ingredients = [(str(i["IRDNT_NM"]), raw_text(i.get("IRDNT_CPCTY"))) for i in sorted(ingredients[number], key=lambda x: int(x.get("IRDNT_SN") or 0)) if clean(i.get("IRDNT_NM"))]
            if [(i["name"], i["amount"]) for i in r["ingredients"]] != raw_ingredients:
                raise ValueError(f"{id_}: ingredient names/amounts changed from source")
        else:
            raise ValueError(f"{id_}: invalid source")
        if [s["description"] for s in r["steps"]] != original:
            raise ValueError(f"{id_}: original step descriptions changed")
    report = {"valid": True, "recipe_count": len(recipes), "by_source": dict(Counter(r["source"] for r in recipes)),
              "food_count": len(foods.foods), "synonym_count": len(foods.synonyms), "original_steps_verified": len(recipes),
              "mafra_orphan_ids": len(orphan), "mafra_orphan_ingredient_rows": sum(r["ingredient_rows"] for r in orphan),
              "mafra_orphan_step_rows": sum(r["step_rows"] for r in orphan),
              "missing_ingredients": [r["id"] for r in recipes if not r["ingredients"]],
              "missing_steps": [r["id"] for r in recipes if not r["steps"]]}
    write_json(DATA / "review" / "integrity.json", report)
    print(f"Verified {len(recipes)} unique recipes, all raw step descriptions, and food_id references")
    print(f"MAFRA orphan IDs: {len(orphan)}; ingredient rows: {report['mafra_orphan_ingredient_rows']}; step rows: {report['mafra_orphan_step_rows']}")


if __name__ == "__main__":
    validate()
