"""Validate and merge derived schedule_steps without modifying original recipe fields."""
import argparse
import hashlib
import json
from copy import deepcopy

from .config import DATA, read_jsonl, write_json, write_jsonl

FIELDS = {"step_no", "description", "minutes", "minutes_estimated", "uses_burner", "cookware", "needs_hands",
          "is_prep", "wait_level", "depends_on", "continuous_from"}
REQUIRED_FOR_SCHEDULE = ("minutes", "uses_burner", "needs_hands", "is_prep")


def steps_hash(steps):
    return hashlib.sha256(json.dumps(steps, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def normalize_generated_schedule(steps):
    """Repair only logically implied relationships in a new AI response.

    Never guess timing, activities, cookware, burner usage or hands availability.
    Ambiguous or conflicting continuity constraints must be regenerated, not dropped.
    Returns a separate copy and an audit trail; existing accepted data is untouched.
    """
    if not isinstance(steps, list):
        raise ValueError("schedule_steps must be a list")
    normalized = deepcopy(steps)
    seen, ancestors, used_continuous = {}, {}, set()
    notes = []
    for no, step in enumerate(normalized, 1):
        if not isinstance(step, dict) or set(step) != FIELDS or type(step["step_no"]) is not int or step["step_no"] != no:
            raise ValueError(f"step {no}: invalid fields or step_no")
        for field in ("uses_burner", "needs_hands", "is_prep"):
            if step[field] is not None and type(step[field]) is not bool:
                raise ValueError(f"step {no}: {field} must be bool or null")
        deps = step["depends_on"]
        if not isinstance(deps, list) or any(type(d) is not int or d not in seen for d in deps):
            raise ValueError(f"step {no}: dependencies must reference earlier step numbers")
        unique_deps = list(dict.fromkeys(deps))
        if unique_deps != deps:
            notes.append(f"자동 보정: {no}단계의 중복 선행 단계 번호 제거.")
        deps = unique_deps

        continuous = step["continuous_from"]
        if continuous is not None:
            if type(continuous) is not int or continuous not in seen or continuous in used_continuous:
                raise ValueError(f"step {no}: invalid continuous_from; must have one unique earlier predecessor")
            previous = seen[continuous]
            if (step["uses_burner"] is not True or previous["uses_burner"] is not True
                    or not step["cookware"] or step["cookware"] != previous["cookware"]):
                raise ValueError(f"step {no}: continuous_from requires same active cookware")
            # A predecessor with an intervening dependency cannot continue immediately.
            # Do not silently drop the continuous_from constraint or invent a replacement.
            if any(continuous in ancestors[d] for d in deps):
                raise ValueError(f"step {no}: continuous_from conflicts with an intervening dependency")
            if continuous not in deps:
                deps.append(continuous)
                notes.append(f"자동 보정: {no}단계의 continuous_from {continuous}을 직접 선행 관계에 추가.")
            used_continuous.add(continuous)

        # Transitive reduction retains exactly the same precedence reachability.
        redundant = {d for dep in deps for d in ancestors[dep] if d in deps}
        if redundant:
            deps = [d for d in deps if d not in redundant]
            notes.append(f"자동 보정: {no}단계의 간접 선행 관계 {sorted(redundant)} 제거(선후 관계 유지).")
        step["depends_on"] = deps
        anc = set(deps)
        for dep in deps:
            anc.update(ancestors[dep])

        if step["is_prep"] is True:
            known_nonprep = step["uses_burner"] is True or any(
                seen[d]["uses_burner"] is True or seen[d]["is_prep"] is False for d in anc)
            unknown = step["uses_burner"] is None or any(
                seen[d]["uses_burner"] is None or seen[d]["is_prep"] is None for d in anc)
            if known_nonprep:
                step["is_prep"] = False
                notes.append(f"자동 보정: {no}단계는 가열 또는 조리 후 단계에 의존하므로 is_prep=false.")
            elif unknown:
                step["is_prep"] = None
                notes.append(f"자동 보정: {no}단계의 선행 조리 상태가 불확실해 is_prep=null. 검수 필요.")
        seen[no], ancestors[no] = step, anc
    return normalized, notes


def validate_schedule(steps, require_minutes=False):
    if not isinstance(steps, list):
        raise ValueError("schedule_steps must be a list")
    seen, ancestors, used_continuous = {}, {}, set()
    missing = []
    for no, step in enumerate(steps, 1):
        if set(step) != FIELDS or type(step["step_no"]) is not int or step["step_no"] != no:
            raise ValueError(f"step {no}: invalid fields or step_no")
        if not isinstance(step["description"], str) or not step["description"].strip():
            raise ValueError(f"step {no}: description required")
        minutes = step["minutes"]
        estimated = step["minutes_estimated"]
        if minutes is None:
            if require_minutes:
                raise ValueError(f"step {no}: minutes is required for converted public recipes")
            if estimated is not None:
                raise ValueError(f"step {no}: minutes_estimated must be null when time is unknown")
        elif type(minutes) is not int or minutes < 1 or type(estimated) is not bool:
            raise ValueError(f"step {no}: invalid minutes/minutes_estimated")
        for field in ("uses_burner", "needs_hands", "is_prep"):
            if step[field] is not None and type(step[field]) is not bool:
                raise ValueError(f"step {no}: {field} must be bool or null")
        if step["cookware"] is not None and (not isinstance(step["cookware"], str) or not step["cookware"].strip()):
            raise ValueError(f"step {no}: invalid cookware")
        if step["wait_level"] is not None and (type(step["wait_level"]) is not int or step["wait_level"] not in (1, 2, 3)):
            raise ValueError(f"step {no}: invalid wait_level")
        deps = step["depends_on"]
        if not isinstance(deps, list) or any(type(d) is not int or d not in seen for d in deps) or len(set(deps)) != len(deps):
            raise ValueError(f"step {no}: dependencies must be unique earlier step numbers")
        anc = set(deps)
        for dep in deps:
            anc.update(ancestors[dep])
        if any(set(deps).intersection(ancestors[dep]) for dep in deps):
            raise ValueError(f"step {no}: redundant indirect dependency")
        if step["is_prep"] is True and (step["uses_burner"] is not False or any(seen[d]["uses_burner"] is not False or seen[d]["is_prep"] is not True for d in anc)):
            raise ValueError(f"step {no}: a prep task cannot depend on a heat or post-cooking task")
        continuous = step["continuous_from"]
        if continuous is not None:
            if type(continuous) is not int or continuous not in deps or continuous in used_continuous:
                raise ValueError(f"step {no}: invalid continuous_from")
            previous = seen[continuous]
            if step["uses_burner"] is not True or previous["uses_burner"] is not True or not step["cookware"] or step["cookware"] != previous["cookware"]:
                raise ValueError(f"step {no}: continuous_from requires same active cookware")
            used_continuous.add(continuous)
        missing_fields = [key for key in REQUIRED_FOR_SCHEDULE if step[key] is None]
        if missing_fields:
            missing.append({"step_no": no, "description": step["description"], "fields": missing_fields})
        seen[no], ancestors[no] = step, anc
    return {"has_schedule": bool(steps) and not missing, "step_count": len(steps), "missing": missing,
            "known_minutes_sum": sum(s["minutes"] or 0 for s in steps)}


def merge_demo(path=DATA / "schedule_steps_demo.jsonl"):
    recipes = read_jsonl(DATA / "recipes.jsonl")
    updates = read_jsonl(path)
    expected = json.loads((DATA / "demo_recipes.json").read_text(encoding="utf-8"))
    ids = {r["id"] for r in expected}
    if len(updates) != 5 or len(ids) != 5 or {r["id"] for r in updates} != ids:
        raise ValueError("Only the five selected demo recipes may be updated")
    by_id = {r["id"]: r for r in recipes}
    if len(by_id) != len(recipes):
        raise ValueError("Duplicate recipe IDs")
    audit = []
    for update in updates:
        id_ = update["id"]
        if id_ not in by_id or update["source_steps_sha256"] != steps_hash(by_id[id_]["steps"]):
            raise ValueError(f"{id_}: stale or unknown original steps")
        schedule = update["schedule_steps"]
        report = validate_schedule(schedule, require_minutes=True)
        # Check traceability to actual raw step numbers; water-boiling may be a derived exception.
        source_nos = {s["order_no"] for s in by_id[id_]["steps"]}
        provenance = update["source_order_nos"]
        if len(provenance) != len(schedule) or any(not p or not set(p).issubset(source_nos) for p in provenance):
            raise ValueError(f"{id_}: invalid source step references")
        audit.append({"id": id_, "title": by_id[id_]["title"], **report, "review_notes": update.get("review_notes", [])})
    # All five are validated before writing. No original fields or non-demo recipes are changed.
    for update in updates:
        by_id[update["id"]]["schedule_steps"] = update["schedule_steps"]
    write_jsonl(DATA / "recipes.jsonl", recipes)
    write_json(DATA / "demo_recipes.json", [{"id": r["id"], "title": r["title"], "steps": by_id[r["id"]]["steps"],
                                            "schedule_steps": by_id[r["id"]]["schedule_steps"]} for r in expected])
    write_json(DATA / "review" / "demo_schedule_validation.json", audit)
    for report in audit:
        print(f"{report['id']} {report['title']}: {report['step_count']} steps; has_schedule={report['has_schedule']}; {len(report['missing'])} incomplete steps")
    print(f"Merged {len(updates)} demo recipes; retained {len(recipes)-len(updates)} other recipes untouched.")


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    merge_demo()
