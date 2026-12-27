"""서버의 레시피 저장 검사와 재료 수량 수정. 메모리 DB를 쓰고 외부 API는 부르지 않는다."""
import importlib.util
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
HAS_SERVER = all(importlib.util.find_spec(m) for m in ("fastapi", "sqlalchemy", "dotenv"))


@unittest.skipUnless(HAS_SERVER, "server/requirements.txt 설치 필요")
class TestServerApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path[:0] = [str(ROOT / "server"), str(ROOT)]
        with mock.patch.dict(os.environ, {"DATABASE_URL": "sqlite://"}):
            import db
        from fastapi import HTTPException
        from routers import analyze, ingredients, recipes
        from fastapi import BackgroundTasks
        cls.analyze, cls.background = analyze, BackgroundTasks
        assert str(db.engine.url) == "sqlite://"
        cls.db, cls.error, cls.ingredients, cls.recipes = db, HTTPException, ingredients, recipes

    def setUp(self):
        import models
        self.models = models
        self.db.Base.metadata.drop_all(self.db.engine)
        self.db.Base.metadata.create_all(self.db.engine)
        self.session = self.db.SessionLocal()
        self.addCleanup(self.session.close)
        patcher = mock.patch.object(self.recipes.search, "add_recipe")
        self.add_recipe = patcher.start()
        self.addCleanup(patcher.stop)
        self.tasks = self.background()

    def step(self, no, **changes):
        return {"step_no": no, "description": "굽기", "minutes": 3, "minutes_estimated": True, "uses_burner": True,
                "cookware": "팬", "needs_hands": True, "is_prep": False, "wait_level": 2, "depends_on": [],
                "continuous_from": None, **changes}

    def save(self, **changes):
        body = {"title": "계란밥", "steps": [{"order_no": 1, "description": "굽는다"}],
                "schedule_steps": [self.step(1), self.step(2, depends_on=[1], continuous_from=1)], **changes}
        return self.recipes.save_recipe(self.recipes.RecipeIn(**body), self.tasks, self.session)

    def test_missing_schedule_is_made_after_saving(self):
        self.save()
        self.assertEqual(self.tasks.tasks, [])  # 이미 있으면 다시 만들지 않는다
        saved = self.save(schedule_steps=[])
        task, = self.tasks.tasks
        with mock.patch.object(self.recipes, "convert_recipe", return_value=[self.step(1), self.step(2, depends_on=[1])]) as convert, \
                mock.patch.object(self.recipes, "SessionLocal", self.db.SessionLocal):
            task.func(*task.args)
            task.func(*task.args)  # 두 번 불려도 한 번만 넣는다
        self.assertEqual(convert.call_args[0][0]["steps"], saved["steps"])
        self.session.expire_all()
        steps = self.recipes.get_recipe(saved["id"], self.session)["schedule_steps"]
        self.assertEqual([s["depends_on"] for s in steps], [[], [1]])
        other = self.save(title="실패", schedule_steps=[])
        with mock.patch.object(self.recipes, "convert_recipe", side_effect=RuntimeError("실패")):
            self.recipes.make_schedule_steps(other)
        self.assertEqual(self.recipes.get_recipe(other["id"], self.session)["schedule_steps"], [])

    def test_analyze_result_can_be_saved(self):
        found = {"title": " 계란밥 ", "servings": 1, "ingredients": [{"name": "계란", "amount": "2개"}, {"name": " ", "amount": None}],
                 "steps": [{"order_no": 5, "description": "비빈다"}, {"order_no": 2, "description": "굽는다"}]}
        run = lambda **body: self.analyze.analyze_recipe(self.analyze.AnalyzeIn(**body))
        with mock.patch.object(self.analyze, "parse_text", return_value=found), \
                mock.patch.object(self.analyze, "_from_video", return_value=found), \
                mock.patch.object(self.analyze, "convert_recipe", return_value=[self.step(1)]) as convert:
            draft = run(text="계란밥 만드는 법")
            self.assertEqual(run(url="https://youtu.be/abc")["source_url"], "https://youtu.be/abc")
            self.assertNotIn("id", draft)
            self.assertEqual([(s["order_no"], s["description"]) for s in draft["steps"]], [(1, "굽는다"), (2, "비빈다")])
            self.assertIsNotNone(draft["ingredients"][0]["food_id"])
            self.assertEqual(self.session.query(self.models.Recipe).count(), 0)
            for body, status in (({}, 422), ({"text": "a", "url": "https://youtu.be/a"}, 422),
                                 ({"url": "https://example.com/youtube.com"}, 422), ({"text": "a" * 20_001}, 422)):
                with self.subTest(body=str(body)[:40]), self.assertRaises(self.error) as e:
                    run(**body)
                self.assertEqual(e.exception.status_code, status)
            convert.side_effect = ValueError("규칙에 안 맞음")
            with self.assertRaises(self.error) as e:
                run(text="계란밥")
            self.assertEqual(e.exception.status_code, 502)
            found["steps"] = []
            with self.assertRaises(self.error) as e:
                run(text="안녕하세요")
            self.assertEqual(e.exception.status_code, 422)
        for i in draft["ingredients"]:
            self.session.add(self.models.Food(id=i["food_id"], name=i["name"]))
        self.session.commit()
        self.assertEqual(self.save(**draft)["title"], "계란밥")

    def test_valid_recipe_and_unknown_values_are_saved(self):
        saved = self.save(title=" 계란밥 ")
        self.assertEqual((saved["id"], saved["title"]), ("user_1", "계란밥"))
        self.assertEqual(saved["schedule_steps"][1]["depends_on"], [1])
        unknown = self.step(1, minutes=None, minutes_estimated=None, uses_burner=None, needs_hands=None, is_prep=None)
        self.save(schedule_steps=[unknown, self.step(2, depends_on=[1, 1])])
        self.save(schedule_steps=[])
        ready = {r["id"]: r["has_schedule"] for r in self.recipes.list_recipes(None, self.session)}
        self.assertEqual(ready, {"user_1": True, "user_2": False, "user_3": False})

    def test_invalid_recipes_are_rejected_with_reason(self):
        cases = {
            "제목": {"title": " "},
            "cooking_time": {"cooking_time": -1},
            "재료 1: 이름": {"ingredients": [{"name": " "}]},
            "food_id": {"ingredients": [{"name": "계란", "food_id": 999}]},
            "order_no": {"steps": [{"order_no": 1, "description": "a"}] * 2},
            "step_no가 겹칩니다": {"schedule_steps": [self.step(1), self.step(1)]},
            "1단계: depends_on": {"schedule_steps": [self.step(1, depends_on=[9])]},
            "맞물려": {"schedule_steps": [self.step(1, depends_on=[2]), self.step(2, depends_on=[1])]},
            "minutes": {"schedule_steps": [self.step(1, minutes=0)]},
            "continuous_from": {"schedule_steps": [self.step(1, continuous_from=7)]},
            "is_prep": {"schedule_steps": [self.step(1, is_prep=True)]},
        }
        for reason, changes in cases.items():
            with self.subTest(reason), self.assertRaises(self.error) as caught:
                self.save(**changes)
            self.assertEqual(caught.exception.status_code, 422)
            self.assertIn(reason, caught.exception.detail)
        self.assertEqual(self.session.query(self.models.Recipe).count(), 0)
        self.add_recipe.assert_not_called()

    def test_update_amount(self):
        api = self.ingredients
        id_ = api.add_ingredient(api.IngredientIn(name="외계과일", amount="10개"), self.session)["id"]
        update = lambda amount, i=id_: api.update_amount(i, api.AmountIn(amount=amount), self.session)["amount"]
        self.assertEqual(update(" 3개 "), "3개")
        self.assertEqual(api.list_ingredients(self.session)[0]["amount"], "3개")
        self.assertIsNone(update(""))
        with self.assertRaises(self.error) as caught:
            update("1개", 999)
        self.assertEqual(caught.exception.status_code, 404)
        with self.assertRaises(ValueError):
            api.AmountIn()


if __name__ == "__main__":
    unittest.main()
