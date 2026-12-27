"""붙여 넣은 글 변환. 실제 OpenAI는 부르지 않는다."""
import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
HAS_SERVER = all(importlib.util.find_spec(m) for m in ("fastapi", "sqlalchemy", "dotenv"))


@unittest.skipUnless(HAS_SERVER, "server/requirements.txt 설치 필요")
class TestRecipeParse(unittest.TestCase):
    def test_steps_are_numbered_and_fresh_salmon_is_linked(self):
        sys.path[:0] = [str(ROOT / "server"), str(ROOT)]
        # db를 처음 불러오는 테스트라면 다른 테스트도 메모리 DB를 쓰게 된다
        with mock.patch.dict(os.environ, {"DATABASE_URL": "sqlite://"}):
            from foods import find_food_id
        from recipe_parse import parse_text
        found = {"title": "연어장", "ingredients": [{"name": "생연어", "amount": "300g"}], "steps": ["끓인다", "식힌다"]}
        recipe = parse_text("글", requester=lambda text: found)
        self.assertEqual(recipe["steps"], [{"order_no": 1, "description": "끓인다"}, {"order_no": 2, "description": "식힌다"}])
        self.assertEqual(find_food_id(None, "생연어"), find_food_id(None, "연어"))

    def test_app_synonyms_match_server(self):
        read = lambda p: json.loads((ROOT / p).read_text(encoding="utf-8"))
        self.assertEqual(read("data/synonyms.json"), read("mobile/assets/food-synonyms.json"))


if __name__ == "__main__":
    unittest.main()
