import json
import random
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "server"))

from scheduling import ScheduleError, make_schedule, planner  # noqa: E402


def step(no, minutes, burner=False, tool=None, hands=False, prep=False, wait=1, deps=(), cont=None):
    return {"step_no": no, "description": f"{no}단계", "minutes": minutes, "minutes_estimated": True,
            "uses_burner": burner, "cookware": tool, "needs_hands": hands, "is_prep": prep,
            "wait_level": wait, "depends_on": list(deps), "continuous_from": cont}


# docs/SCHEDULING.md 변환 기준의 예시 2, 3
PASTA = [
    step(1, 2, hands=True, prep=True),
    step(2, 10, True, "냄비", wait=3),
    step(3, 8, True, "냄비", wait=3, deps=[2], cont=2),
    step(4, 5, True, "팬", hands=True, wait=2, deps=[1]),
    step(5, 2, True, "팬", hands=True, wait=3, deps=[3, 4]),
]
STEAK = [
    step(1, 6, True, "팬", hands=True, wait=3),
    step(2, 5, wait=3, deps=[1]),
]


def score(recipes, starts):
    """docs/SCHEDULING.md의 점수. starts: {(recipe_id, step_no): 시작 시각}, 손질 단계 제외."""
    ends = {(r, s["step_no"]): starts[r, s["step_no"]] + s["minutes"]
            for r, ss in recipes.items() for s in ss if not s["is_prep"]}
    total = max(ends.values())
    waited = 0
    for r, ss in recipes.items():
        for s in ss:
            if not s["is_prep"]:
                users = [starts[r, o["step_no"]] for o in ss if s["step_no"] in o["depends_on"]]
                until = max(users, default=total)
                waited += (until - ends[r, s["step_no"]]) * {1: 0, 2: 1, 3: 2, None: 1}[s["wait_level"]]
    return total + waited, total


def allowed(recipes, burners, starts):
    """일부 단계만 정해진 starts가 docs/SCHEDULING.md의 조건을 지키는지 1분 단위로 확인한다."""
    steps = {(r, s["step_no"]): s for r, ss in recipes.items() for s in ss}
    for (r, n), start in starts.items():
        for d in steps[r, n]["depends_on"]:
            if (r, d) in starts and starts[r, d] + steps[r, d]["minutes"] > start:
                return False
        before = steps[r, n]["continuous_from"]
        if (r, before) in starts and starts[r, before] + steps[r, before]["minutes"] != start:
            return False
    for t in range(max(starts[k] + steps[k]["minutes"] for k in starts)):
        now = [(k[0], steps[k]) for k in starts if starts[k] <= t < starts[k] + steps[k]["minutes"]]
        tools = [(r, s["cookware"]) for r, s in now if s["cookware"]]
        if (sum(s["needs_hands"] for _, s in now) > 1 or len(set(tools)) != len(tools)
                or sum(s["uses_burner"] for _, s in now) > burners):
            return False
    return True


def brute_force(recipes, burners, horizon):
    """모든 시작 시각을 시도한 최저 (점수, 총 시간). 없으면 None."""
    keys = [(r, s["step_no"], s["minutes"]) for r, ss in recipes.items() for s in ss if not s["is_prep"]]
    best = None

    def go(k, starts):
        nonlocal best
        if k == len(keys):
            if min(starts.values()) == 0:
                found = score(recipes, starts)
                best = found if best is None else min(best, found)
            return
        r, n, minutes = keys[k]
        # 점수는 총 시간보다 작을 수 없으므로 그보다 늦게 끝나는 경우는 볼 필요가 없다
        latest = horizon if best is None else min(horizon, best[0])
        for t in range(latest - minutes + 1):
            starts[r, n] = t
            if allowed(recipes, burners, starts):
                go(k + 1, starts)
            del starts[r, n]

    go(0, {})
    return best


def random_recipes(rng, size, max_minutes):
    recipes = {}
    for r in ("user_1", "user_2"):
        steps = []
        for n in range(1, size + 1):
            burner = rng.random() < 0.7
            tool = rng.choice(["냄비", "팬"]) if burner else None
            deps = [d for d in range(1, n) if rng.random() < 0.4]
            cont = next((d for d in deps if burner and steps[d - 1]["uses_burner"]
                         and steps[d - 1]["cookware"] == tool), None)
            steps.append(step(n, rng.randint(1, max_minutes), burner, tool, rng.random() < 0.5,
                              wait=rng.choice([1, 2, 3, None]), deps=deps,
                              cont=cont if rng.random() < 0.5 else None))
        recipes[r] = steps
    return recipes


class PlannerTest(unittest.TestCase):
    def check(self, recipes, burners, prep_mode="before"):
        """결과가 조건을 지키는지 확인하고 (점수, 총 시간)을 돌려준다."""
        result = make_schedule(recipes, burners, prep_mode)
        if prep_mode == "during":  # 손질도 보통 단계처럼 시간표에 들어가야 한다
            self.assertEqual(result["prep"], [])
            prep = {(r, s["step_no"]) for r, ss in recipes.items() for s in ss if s["is_prep"]}
            self.assertEqual({(i["recipe_id"], i["step_no"]) for i in result["items"] if i["is_prep"]}, prep)
            recipes = {r: [{**s, "is_prep": False} for s in ss] for r, ss in recipes.items()}
        starts = {(i["recipe_id"], i["step_no"]): i["start"] for i in result["items"]}
        steps = {(r, s["step_no"]): s for r, ss in recipes.items() for s in ss}
        self.assertEqual(set(starts), {k for k, s in steps.items() if not s["is_prep"]})
        self.assertTrue(allowed(recipes, burners, starts))
        found = score(recipes, starts)
        self.assertEqual(found[1], result["total_minutes"])
        burner_of = {(i["recipe_id"], i["step_no"]): i["burner"] for i in result["items"]}
        for a in result["items"]:
            s = steps[a["recipe_id"], a["step_no"]]
            self.assertEqual(a["end"] - a["start"], s["minutes"])
            self.assertEqual(a["burner"] is not None, s["uses_burner"])
            self.assertEqual((a["cookware"], a["minutes_estimated"]), (s["cookware"], s["minutes_estimated"]))
            if s["continuous_from"]:
                self.assertEqual(a["burner"], burner_of[a["recipe_id"], s["continuous_from"]])
            if a["burner"]:
                self.assertIn(a["burner"], range(1, burners + 1))
                for b in result["items"]:
                    if a is not b and a["burner"] == b["burner"]:
                        self.assertFalse(a["start"] < b["end"] and b["start"] < a["end"])
        return found

    def test_matches_brute_force(self):
        rng = random.Random(1)
        for case in range(50):
            recipes = random_recipes(rng, 2, 3)
            burners = rng.randint(1, 3)
            with self.subTest(case=case, burners=burners, recipes=recipes):
                expected = brute_force(recipes, burners, 13)
                if expected is None:
                    with self.assertRaises(ScheduleError):
                        make_schedule(recipes, burners)
                else:
                    self.assertEqual(self.check(recipes, burners), expected)

    def test_pasta_alone(self):
        # 물 10 + 면 8 + 섞기 2. 소스는 면과 동시에 끝나 대기가 없다.
        self.assertEqual(self.check({"a": PASTA}, 2), (20, 20))
        result = make_schedule({"a": PASTA}, 2)
        self.assertEqual([p["step_no"] for p in result["prep"]], [1])

    def test_pasta_and_steak(self):
        for burners in (1, 2, 3):
            self.check({"a": PASTA, "b": STEAK}, burners)

    def test_beam_result_is_valid(self):
        rng = random.Random(3)
        with mock.patch.object(planner, "MAX_STATES", 0):
            self.assertEqual(self.check({"a": PASTA}, 2), (20, 20))
            solved = 0
            for _ in range(12):
                recipes = random_recipes(rng, 4, 10)
                try:
                    self.check(recipes, 2)
                    solved += 1
                except ScheduleError:  # 무작위라 조건을 만족할 수 없는 문제도 있다
                    pass
            self.assertGreater(solved, 3)

    def test_local_search_is_close_to_brute_force(self):
        rng = random.Random(1)
        found = expected = 0
        with mock.patch.object(planner, "MAX_STATES", 0):
            for _ in range(30):
                recipes, burners = random_recipes(rng, 2, 3), rng.randint(1, 3)
                best = brute_force(recipes, burners, 13)
                if best is not None:
                    mine = self.check(recipes, burners)
                    self.assertGreaterEqual(mine, best)
                    found, expected = found + mine[0], expected + best[0]
        self.assertGreater(expected, 0)
        self.assertLessEqual(found, expected * 1.05)

    def test_prep_during_cooking(self):
        # 물 끓이는 10분 안에 마늘을 썰 수 있으므로 손질을 끼워도 총 시간이 그대로다
        self.assertEqual(self.check({"a": PASTA}, 2, "during"), (20, 20))
        self.assertTrue(all(i["is_prep"] is False for i in make_schedule({"a": PASTA}, 2)["items"]))
        with self.assertRaises(ValueError):
            make_schedule({"a": PASTA}, 2, "later")

    def test_real_recipes_in_both_modes(self):
        path = Path(__file__).resolve().parent.parent / "data" / "schedule_steps_demo.jsonl"
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        recipes = {r["id"]: r["schedule_steps"] for r in rows}
        # 이 두 요리는 이어서 해야 하는 단계가 많아 예전에는 순서를 찾지 못했다
        pair = {r: recipes[r] for r in ("mfds_216", "mfds_372")}
        self.check(pair, 2, "before")
        self.check(pair, 2, "during")

    def test_very_long_step(self):
        # 며칠 걸리는 단계가 있어도 1분씩 세지 않는다
        long = [step(1, 5, hands=True, prep=True), step(2, 43_201, deps=[1]), step(3, 7, True, "팬", hands=True, deps=[2])]
        started = time.perf_counter()
        self.check({"a": long, "b": PASTA}, 1, "during")
        self.assertLess(time.perf_counter() - started, 20)

    def test_only_prep(self):
        result = make_schedule({"a": [step(1, 3, hands=True, prep=True)]}, 1)
        self.assertEqual((result["total_minutes"], result["items"], len(result["prep"])), (0, [], 1))

    def test_bad_input(self):
        cases = {
            "빈 단계": [],
            "null": [{**step(1, 1), "needs_hands": None}],
            "0분": [step(1, 0)],
            "없는 단계": [step(1, 1, deps=[9])],
            "순환": [step(1, 1, deps=[2]), step(2, 1, deps=[1])],
            "손질이 조리에 의존": [step(1, 1, True, "팬"), step(2, 1, prep=True, deps=[1])],
            "도구가 다른 연속": [step(1, 1, True, "팬"), step(2, 1, True, "냄비", deps=[1], cont=1)],
            "한 단계에 연속 둘": [step(1, 1, True, "팬"), step(2, 1, True, "팬", deps=[1], cont=1),
                          step(3, 1, True, "팬", deps=[1], cont=1)],
        }
        for name, steps in cases.items():
            with self.subTest(name), self.assertRaises(ScheduleError) as e:
                make_schedule({"a": steps}, 2)
            self.assertEqual(e.exception.problems[0]["recipe_id"], "a")
        # wait_level은 null이어도 된다
        make_schedule({"a": [step(1, 1, wait=None)]}, 1)


if __name__ == "__main__":
    unittest.main()
