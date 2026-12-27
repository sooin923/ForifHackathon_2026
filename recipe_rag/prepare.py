"""Normalize completed raw downloads into the agreed recipes.jsonl schema."""
import argparse
import collections
import html
import json
import random
import re
import unicodedata

from .collect import read_collected, parse_page
from .config import DATA, RAW, write_json, write_jsonl


def clean(value):
    if value is None:
        return None
    value = str(value).strip()
    return value if value and value.lower() not in {"null", "none"} else None


def raw_text(value):
    return str(value) if clean(value) else None


def normalize_name(name):
    # Only typography, never culinary meaning. Alias decisions are explicit.
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", name or "").strip()).casefold()


class FoodDictionary:
    def __init__(self, data_dir=DATA):
        self.foods = json.loads((data_dir / "foods.json").read_text(encoding="utf-8"))
        self.synonyms = json.loads((data_dir / "synonyms.json").read_text(encoding="utf-8"))
        self.names = {item["id"]: item["name"] for item in self.foods}
        if len(self.names) != len(self.foods):
            raise ValueError("Duplicate food IDs")
        self.lookup = {}
        for item in self.foods:
            self._bind(item["name"], item["id"])
        for item in self.synonyms:
            self._bind(item["synonym"], item["food_id"])

    def _bind(self, name, food_id):
        if food_id not in self.names:
            raise ValueError(f"Unknown food ID: {food_id}")
        key = normalize_name(name)
        if key in self.lookup and self.lookup[key] != food_id:
            raise ValueError(f"Ambiguous alias: {name}")
        self.lookup[key] = food_id

    def resolve(self, name):
        return self.lookup.get(normalize_name(name))


def parse_servings(raw):
    if raw is None:
        return None
    match = re.fullmatch(r"\s*(\d+)\s*(?:인분|인|명)?\s*", str(raw))
    return int(match[1]) if match and int(match[1]) > 0 else None


def parse_minutes(raw):
    if raw is None:
        return None
    match = re.fullmatch(r"\s*(\d+)\s*(?:분|minutes?|min)?\s*", str(raw), re.I)
    if match:
        return int(match[1])
    match = re.fullmatch(r"\s*(\d+)\s*시간(?:\s*(\d+)\s*분)?\s*", str(raw))
    return int(match[1]) * 60 + int(match[2] or 0) if match else None


# Conservative split of MFDS prose. Unknown/ambiguous names remain unmapped.
NUM = r"(?:\d+\s+\d+[/⁄]\d+|\d+[/⁄]\d+|\d+(?:\.\d+)?|[½¼¾⅓⅔⅛])"
UNIT = r"(?:큰\s*술|작은\s*술|테이블스푼|티스푼|그램|킬로그램|밀리리터|리터|스푼|꼬집|주먹|스틱|줄기|뿌리|덩이|공기|봉지|마리|조각|토막|큰술|작은술|컵|kg|mg|ml|cc|tbsp|tsp|ts|cm|g|ℓ|㎖|㎏|㎎|l|T|t|개|장|모|통|쪽|톨|줌|단|팩|봉|알|병|캔|잔|포|대|잎|매|근)"
AMT = rf"(?:약\s*)?{NUM}(?:\s*[~～\-–]\s*{NUM})?\s*{UNIT}(?:\s*\([^)]*\))?(?:\s*(?:정도|가량))?"
WORDS = r"(?:약간|조금|적당량|적량|기호에\s*따라|소량|필요량|한\s*꼬집|한\s*줌)"
AMOUNT = re.compile(rf"^(.+?)\s*({AMT}|{WORDS})$", re.I)
PAREN_AMOUNT = re.compile(rf"^(.+?)\s*\(({AMT}|{WORDS})\)$", re.I)
SECTION = r"(?:필수\s*재료|주\s*재료|부\s*재료|기본\s*재료|재료\s*준비|반죽\s*재료|속\s*재료|소스\s*소개|재료|소스|양념장|양념|토핑|고명|육수|드레싱|반죽|밑간|곁들임(?:채소)?|[가-힣A-Za-z]{1,20}(?:소스|양념장|양념|드레싱|밑간|조림|시럽|육수))"
HEADING = re.compile(rf"^(?:{SECTION})\s*[:：]\s*")
HEADING_ONLY = re.compile(rf"^(?:{SECTION})$")
BRACKET_HEADING = re.compile(rf"[\[（(]\s*(?:{SECTION}|\d+\s*인분(?:\s*기준)?)\s*[\]）)]\s*[:：]?\s*")
SERVING_HEADER = re.compile(r"(?:^\s*|\[\s*)(\d+\s*인분)(?:\s*기준|\s*\])", re.M)
BARE_AMOUNT = re.compile(rf"^(.+?)\s+({NUM}(?:\s*\([^)]*\))?)$")
DIMENSION_AMOUNT = re.compile(rf"^(.+?)\s+((?:사방\s*)?{NUM}(?:\s*[xX×]\s*{NUM}){{1,2}}\s*cm)$", re.I)
PAREN_COMPLEX = re.compile(r"^(.+?)\s*\(([^()]+)\)$")
ORPHAN_AMOUNT = re.compile(rf"^(?:{AMT}|{NUM}|{WORDS})$", re.I)
LABEL_PREFIX = re.compile(r"^(?:필수\s*재료|주재료|부재료|재료|양념|고기\s*밑간|밥\s*밑간|볶음밥|육수)\s+")


def strip_sections(raw):
    text = html.unescape(raw)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"(?m)^\s*\d+\s*인분\s*기준\s*$", "", text)
    text = BRACKET_HEADING.sub("\n", text)
    # Inline section labels following a quantity are boundaries, not part of the preceding food name.
    text = re.sub(rf"(\d(?:\s*{UNIT})?)\s+(?={SECTION}\s*[:：])", r"\1\n", text, flags=re.I)
    return text


def split_list(raw):
    if not raw:
        return []
    pieces, token, depth = [], [], 0
    for char in raw:
        if char in "(（[【":
            depth += 1
        elif char in ")）]】":
            depth = max(0, depth - 1)
        if depth == 0 and char in ",，;；\n\r•●○■·":
            if token:
                pieces.append("".join(token))
            token = []
        else:
            token.append(char)
    if token:
        pieces.append("".join(token))
    return pieces


def parse_mfds_ingredients(raw, foods, title=None):
    items = []
    if not raw:
        return items
    for token in split_list(strip_sections(raw)):
        token = token.strip(" \t-•●○■")
        # Strip only explicit section labels; retain everything else in raw/name.
        token = HEADING.sub("", token).strip()
        if not token or (HEADING_ONLY.fullmatch(token) and foods.resolve(token) is None and not token.endswith("소스")) or ORPHAN_AMOUNT.fullmatch(token):
            continue
        if re.fullmatch(r"\d+\s*인분(?:\s*기준)?", token):
            continue
        if not items and title and token in title and not foods.resolve(token) and not re.search(r"\d", token):
            continue
        dimension = DIMENSION_AMOUNT.fullmatch(token)
        plain = dimension or AMOUNT.fullmatch(token)
        match = plain or PAREN_AMOUNT.fullmatch(token)
        if match:
            name, amount = match[1].strip(), match[2].strip()
            # Preserve measurement parentheses from the original field.
            if plain is None:
                amount = token[match.start(2) - 1:]
        else:
            bare = BARE_AMOUNT.fullmatch(token)
            complex_parenthesis = PAREN_COMPLEX.fullmatch(token)
            if bare:
                name, amount = bare[1].strip(), bare[2].strip()
            elif complex_parenthesis and re.search(AMT, complex_parenthesis[2], re.I):
                name, inside = complex_parenthesis[1].strip(), complex_parenthesis[2]
                # Explicit subtype and quantity in the same parentheses, e.g. 연어(훈제연어, 120g).
                subtype = re.fullmatch(rf"([^,]+),\s*({AMT}|{WORDS})", inside, re.I)
                if subtype:
                    name, amount = name + "(" + subtype[1].strip() + ")", subtype[2]
                else:
                    amount = token[complex_parenthesis.start(2)-1:]
            else:
                # Source prose sometimes contains a method note after a quantity. Retain the note in ingredients_raw.
                note = re.match(rf"^(.+?)\s*({AMT})\s+(.+[.]$)", token, re.I)
                if note and foods.resolve(note[1].strip()) is not None:
                    name, amount = note[1].strip(), note[2].strip()
                else:
                    name, amount = token, None
        prefix = LABEL_PREFIX.sub("", name).strip()
        if prefix != name:
            name = prefix
        # Named sauce groups without colon: split only when the following exact name is in the dictionary.
        named_group = re.match(r"^[가-힣A-Za-z]{1,20}(?:소스|양념|드레싱)\s+(.+)$", name)
        if named_group and foods.resolve(named_group[1]) is not None:
            name = named_group[1]
        if ORPHAN_AMOUNT.fullmatch(name):
            continue
        if name:
            items.append({"name": name, "food_id": foods.resolve(name), "amount": amount})
    return items


def make_embed_text(recipe, foods, method=None):
    names = list(dict.fromkeys(foods.names.get(i.get("food_id"), i["name"]) for i in recipe.get("ingredients", [])))
    parts = [f"메뉴명: {recipe['title']}"]
    if recipe.get("category"):
        parts.append(f"음식 유형: {recipe['category']}")
    if method:
        parts.append(f"조리법: {method}")
    if names:
        parts.append("주요 재료: " + ", ".join(names))
    if recipe.get("steps"):
        parts.append("조리 과정: " + " ".join(s["description"] for s in recipe["steps"]))
    return "\n".join(parts)


def base_recipe(id_, source, title, category=None, servings_raw=None, cooking_time_raw=None, difficulty=None,
                ingredients_raw=None, image_url=None, source_url=None):
    if not title or not id_:
        raise ValueError("Recipe id/title is required")
    return {"id": id_, "source": source, "title": title, "category": category,
            "servings": parse_servings(servings_raw), "servings_raw": servings_raw,
            "cooking_time": parse_minutes(cooking_time_raw), "cooking_time_raw": cooking_time_raw,
            "difficulty": difficulty, "ingredients_raw": ingredients_raw, "ingredients": [], "steps": [],
            "embed_text": None, "source_url": source_url, "image_url": image_url, "schedule_steps": []}


def mfds_recipe(row, foods):
    number = clean(row.get("RCP_SEQ"))
    if not number or not number.isdecimal():
        raise ValueError("MFDS recipe has invalid RCP_SEQ")
    raw = row.get("RCP_PARTS_DTLS")
    serving_matches = SERVING_HEADER.findall(raw or "")
    servings_raw = serving_matches[0] if serving_matches and len({parse_servings(s) for s in serving_matches}) == 1 else None
    recipe = base_recipe("mfds_" + number, "mfds", clean(row.get("RCP_NM")),
                         category=clean(row.get("RCP_PAT2")), servings_raw=servings_raw, ingredients_raw=raw if clean(raw) else None,
                         image_url=clean(row.get("ATT_FILE_NO_MK")) or clean(row.get("ATT_FILE_NO_MAIN")))
    # INFO_WGT is serving weight, not a number of servings. Time/difficulty are absent from this API.
    recipe["ingredients"] = parse_mfds_ingredients(recipe["ingredients_raw"], foods, recipe["title"])
    for order in range(1, 21):
        description = row.get(f"MANUAL{order:02d}")
        if clean(description):
            recipe["steps"].append({"order_no": order, "description": description})
    recipe["embed_text"] = make_embed_text(recipe, foods, clean(row.get("RCP_WAY2")))
    return recipe


def group_rows(rows):
    grouped = collections.defaultdict(list)
    for row in rows:
        number = clean(row.get("RECIPE_ID"))
        if not number:
            raise ValueError("MAFRA row has no RECIPE_ID")
        grouped[number].append(row)
    return grouped


def mafra_recipe(row, ingredients, steps, foods):
    number = clean(row.get("RECIPE_ID"))
    if not number or not number.isdecimal():
        raise ValueError("MAFRA recipe has invalid RECIPE_ID")
    recipe = base_recipe("mafra_" + number, "mafra", clean(row.get("RECIPE_NM_KO")),
                         category=clean(row.get("TY_NM")), servings_raw=raw_text(row.get("QNT")),
                         cooking_time_raw=raw_text(row.get("COOKING_TIME")), difficulty=clean(row.get("LEVEL_NM")))
    for ingredient in sorted(ingredients, key=lambda x: int(x.get("IRDNT_SN") or 0)):
        name = ingredient.get("IRDNT_NM")
        if clean(name):
            amount = ingredient.get("IRDNT_CPCTY")
            recipe["ingredients"].append({"name": str(name), "food_id": foods.resolve(str(name)), "amount": raw_text(amount)})
    ordered_steps = sorted((step for step in steps if clean(step.get("COOKING_DC"))),
                           key=lambda x: (int(x.get("COOKING_NO") or 0), int(x.get("ROW_NUM") or 0)))
    original_orders = [int(step["COOKING_NO"]) for step in ordered_steps]
    # A few actual MAFRA records have duplicate COOKING_NO values. Keep every original description,
    # sort by the supplied order and then source row number, and re-index only collision recipes.
    has_collision = len(set(original_orders)) != len(original_orders)
    for position, step in enumerate(ordered_steps, 1):
        order = position if has_collision else int(step["COOKING_NO"])
        recipe["steps"].append({"order_no": order, "description": step["COOKING_DC"]})
    # No single ingredients_raw string, image or source URL field is documented for these rows.
    recipe["embed_text"] = make_embed_text(recipe, foods)
    return recipe


def demo_recipes(recipes):
    candidates = [recipe for recipe in recipes if len(recipe["steps"]) >= 2]
    # Actual MFDS recipes chosen for heat-scheduling demonstrations after inspecting their source steps.
    preferred = ["mfds_373", "mfds_372", "mfds_216", "mfds_295", "mfds_2958"]
    available = {r["id"]: r for r in candidates}
    selected = [available[id_] for id_ in preferred if id_ in available]
    # Prioritize variety, but never invent a recipe.
    categories = {r["category"] for r in selected}
    for recipe in candidates:
        if len(selected) >= 5:
            break
        if recipe["id"] in {r["id"] for r in selected}:
            continue
        if recipe["category"] not in categories:
            selected.append(recipe)
            categories.add(recipe["category"])
        if len(selected) == 5:
            break
    if len(selected) < 5:
        selected_ids = {x["id"] for x in selected}
        selected.extend(x for x in candidates if x["id"] not in selected_ids)
    selected = selected[:5]
    if len(selected) < 5:
        raise ValueError(f"Only {len(selected)} real recipes have two or more steps; collect more data")
    write_json(DATA / "demo_recipes.json", [{k: x[k] for k in ("id", "title", "steps")} for x in selected])
    print("Demo recipes:", ", ".join(f"{x['id']} {x['title']}" for x in selected))


def prepare(include_mafra=False):
    foods = FoodDictionary()
    records = []
    raw_examples = {}
    for row in read_collected("mfds"):
        recipe = mfds_recipe(row, foods)
        records.append(recipe)
        raw_examples[recipe["id"]] = row
    demo_recipes(records)
    if include_mafra:
        basics = read_collected("mafra_basic")
        ingredients = group_rows(read_collected("mafra_ingredients"))
        steps = group_rows(read_collected("mafra_steps"))
        conflict_audit = []
        for row in basics:
            number = str(row["RECIPE_ID"]).strip()
            recipe = mafra_recipe(row, ingredients[number], steps[number], foods)
            records.append(recipe)
            raw_examples[recipe["id"]] = {"basic": row, "ingredients": ingredients[number], "steps": steps[number]}
            original_orders = [int(s["COOKING_NO"]) for s in steps[number] if clean(s.get("COOKING_DC"))]
            if len(set(original_orders)) != len(original_orders):
                conflict_audit.append({"id": recipe["id"], "original_steps": steps[number], "parsed_steps": recipe["steps"],
                                       "rule": "sort by COOKING_NO then ROW_NUM, reindex only duplicated-order recipes; descriptions unchanged"})
        write_json(DATA / "review" / "mafra_step_order_conflicts.json", conflict_audit)
        print(f"MAFRA source step-order collisions: {len(conflict_audit)} recipes (descriptions preserved; audited)")
        orphan_ids = (set(ingredients) | set(steps)) - {str(r["RECIPE_ID"]).strip() for r in basics}
        if orphan_ids:
            print(f"WARNING: {len(orphan_ids)} MAFRA child recipe IDs have no basic record")
    if len({r["id"] for r in records}) != len(records):
        raise ValueError("Duplicate recipe IDs in collected data; refusing to overwrite recipes.jsonl")
    write_jsonl(DATA / "recipes.jsonl", records)
    unknown = collections.Counter(i["name"] for r in records for i in r["ingredients"] if i["food_id"] is None)
    total = sum(len(r["ingredients"]) for r in records)
    write_json(DATA / "review" / "unmapped_foods.json", [{"name": k, "count": v} for k, v in unknown.most_common()])
    sample = random.Random(2026).sample(records, min(30, len(records)))
    write_json(DATA / "review" / "parsing_review_30.json", [{"id": r["id"], "raw": raw_examples[r["id"]], "parsed": r, "review_status": "pending"} for r in sample])
    write_json(DATA / "review" / "summary.json", {"recipes": len(records), "by_source": dict(collections.Counter(r["source"] for r in records)),
               "ingredient_rows": total, "mapped": total - sum(unknown.values()), "unmapped": sum(unknown.values()),
               "no_steps": sum(not r["steps"] for r in records), "review_pending": len(sample)})
    print(f"Prepared {len(records)} recipes, {total - sum(unknown.values())}/{total} ingredient rows mapped; {len(sample)} awaiting human review")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--include-mafra", action="store_true")
    parser.add_argument("--demo-only", action="store_true", help="Extract five recipes from a completed MFDS download or first successful raw page")
    args = parser.parse_args()
    if args.demo_only:
        if (RAW / "mfds" / "manifest.json").exists():
            rows = read_collected("mfds")
        else:
            pages = sorted((RAW / "mfds").glob("*.json")) or sorted((RAW / "check" / "mfds").glob("*.json"))
            if not pages:
                parser.error("No real MFDS response found; run collect first")
            rows = parse_page("mfds", pages[0].read_bytes())[0]
        foods = FoodDictionary()
        demo_recipes([mfds_recipe(row, foods) for row in rows])
    else:
        prepare(args.include_mafra)


if __name__ == "__main__":
    main()
