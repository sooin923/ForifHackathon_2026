"""Offline synthetic fixtures: no live data is claimed or written by these tests."""
import json
import tempfile
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from recipe_rag.collect import ApiError, collect, parse_page, read_collected
from recipe_rag.config import DIMENSIONS
from recipe_rag.embeddings import Embeddings
from recipe_rag.index import index_record
from recipe_rag.prepare import FoodDictionary, group_rows, mafra_recipe, mfds_recipe, parse_mfds_ingredients, parse_minutes, parse_servings
from recipe_rag.search import PANTRY, RecipeSearch, reciprocal_rank_fusion, rerank


class TestRecipeData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.foods = FoodDictionary()

    def test_dictionary(self):
        self.assertGreaterEqual(len(self.foods.foods), 200)
        self.assertEqual(self.foods.resolve("달걀"), self.foods.resolve("계란"))
        for a, b in (("파스타면", "스파게티면"), ("대파", "쪽파"), ("두부", "순두부"), ("돼지고기 삼겹살", "돼지고기 목살")):
            self.assertIsNotNone(self.foods.resolve(a))
            self.assertNotEqual(self.foods.resolve(a), self.foods.resolve(b))
        self.assertIsNone(self.foods.resolve("미등록 재료 샘플"))

    def test_mfds_fields(self):
        step = "1. 재료를 손질한다.\n"
        row = {"RCP_SEQ": "9", "RCP_NM": "TEST 요리", "RCP_PAT2": "반찬", "RCP_WAY2": "볶기", "INFO_WGT": "200",
               "RCP_PARTS_DTLS": "주재료: 계란 2개, 양파(1/2개), 대파 3g(1작은술), 소금 약간, 미등록재료 5g",
               "MANUAL01": step, "MANUAL02": "", "MANUAL03": "3. 익힌다."}
        r = mfds_recipe(row, self.foods)
        self.assertEqual(r["id"], "mfds_9")
        self.assertIsNone(r["servings"])
        self.assertEqual(r["ingredients_raw"], row["RCP_PARTS_DTLS"])
        self.assertEqual(r["ingredients"][0]["food_id"], self.foods.resolve("계란"))
        self.assertEqual(r["ingredients"][1]["amount"], "(1/2개)")
        self.assertEqual(r["ingredients"][2]["amount"], "3g(1작은술)")
        self.assertIsNone(r["ingredients"][-1]["food_id"])
        self.assertEqual(r["steps"], [{"order_no": 1, "description": step}, {"order_no": 3, "description": "3. 익힌다."}])
        self.assertEqual(r["schedule_steps"], [])
        self.assertIn("볶기", r["embed_text"])
        self.assertNotIn("name_norm", r["ingredients"][0])

    def test_mafra_join(self):
        row = {"RECIPE_ID": 4, "RECIPE_NM_KO": "TEST 국", "TY_NM": "국", "QNT": "2인분", "COOKING_TIME": "1시간 10분", "LEVEL_NM": "쉬움"}
        ingredients = group_rows([{"RECIPE_ID": 4, "IRDNT_SN": 1, "IRDNT_NM": "두부", "IRDNT_CPCTY": "1/2모"}])
        steps = group_rows([{"RECIPE_ID": 4, "COOKING_NO": 2, "COOKING_DC": "끓인다"}, {"RECIPE_ID": 4, "COOKING_NO": 1, "COOKING_DC": "썬다"}])
        r = mafra_recipe(row, ingredients["4"], steps["4"], self.foods)
        self.assertEqual(r["id"], "mafra_4")
        self.assertEqual(r["servings"], 2)
        self.assertEqual(r["cooking_time"], 70)
        self.assertEqual(r["cooking_time_raw"], "1시간 10분")
        self.assertEqual([s["order_no"] for s in r["steps"]], [1, 2])
        self.assertIsNone(r["ingredients_raw"])
        self.assertEqual(r["ingredients"][0]["amount"], "1/2모")

    def test_mafra_step_order_collision(self):
        raw = {"RECIPE_ID": 4, "RECIPE_NM_KO": "TEST 국"}
        steps = [{"COOKING_NO": 1, "ROW_NUM": 15, "COOKING_DC": "둘째 원문"},
                 {"COOKING_NO": 1, "ROW_NUM": 10, "COOKING_DC": "첫째 원문"},
                 {"COOKING_NO": 3, "ROW_NUM": 16, "COOKING_DC": "셋째 원문"}]
        recipe = mafra_recipe(raw, [], steps, self.foods)
        self.assertEqual(recipe["steps"], [{"order_no": 1, "description": "첫째 원문"},
                                          {"order_no": 2, "description": "둘째 원문"},
                                          {"order_no": 3, "description": "셋째 원문"}])

    def test_ambiguous_numbers(self):
        self.assertIsNone(parse_servings("2~3인분"))
        self.assertIsNone(parse_minutes("약 20분"))
        self.assertIsNone(parse_minutes("20~30분"))
        self.assertEqual(parse_minutes("20분"), 20)

    def test_page_status(self):
        payload = json.dumps({"COOKRCP01": {"total_count": "1", "RESULT": {"CODE": "INFO-000"}, "row": [{"RCP_SEQ": "1"}]}})
        rows, count = parse_page("mfds", payload)
        self.assertEqual(count, 1)
        self.assertEqual(len(rows), 1)
        with self.assertRaises(ApiError):
            parse_page("mfds", json.dumps({"RESULT": {"CODE": "INFO-100"}}))
        with self.assertRaises(ApiError):
            parse_page("mfds", "<html>error</html>")

    def test_ranking(self):
        a = self.foods.resolve("계란")
        b = self.foods.resolve("양파")
        meta = {"matched": {"food_ids": json.dumps([a]), "unknown_ingredients": 0, "cooking_time": 10},
                "missing": {"food_ids": json.dumps([b]), "unknown_ingredients": 0, "cooking_time": 10},
                "unknown": {"food_ids": json.dumps([a]), "unknown_ingredients": 0, "cooking_time": -1},
                "too_long": {"food_ids": json.dumps([a]), "unknown_ingredients": 0, "cooking_time": 90}}
        ranked = rerank(dict.fromkeys(meta, 0.8), meta, {a}, set(), 20)
        self.assertEqual([x["id"] for x in ranked], ["matched", "missing", "unknown"])
        self.assertEqual(set(ranked[0]), {"id", "score"})
        # 시간 제한이 없으면 시간을 모르는 레시피도 재료가 맞으면 앞에 온다
        ranked = rerank(dict.fromkeys(meta, 0.8), meta, {a}, set())
        self.assertLess([x["id"] for x in ranked].index("unknown"), [x["id"] for x in ranked].index("missing"))
        fusion = reciprocal_rank_fusion(["a", "b"], ["b", "c"])
        self.assertGreater(fusion["b"], fusion["a"])

    def test_ranking_prefers_main_ingredients_over_seasoning(self):
        ids = {name: self.foods.resolve(name) for name in PANTRY}
        self.assertEqual([name for name, id_ in ids.items() if id_ is None], [])
        def meta(*names):
            return {"food_ids": json.dumps([self.foods.resolve(n) for n in names]), "unknown_ingredients": 0, "cooking_time": -1}
        records = {"seasoning_only": meta("콩", "간장", "참기름", "설탕"), "main": meta("두부", "소금", "고춧가루", "식초")}
        have = {self.foods.resolve(n) for n in ("두부", "간장", "참기름", "설탕")}
        ranked = rerank(dict.fromkeys(records, 0), records, have, set(ids.values()), None, False)
        self.assertEqual(ranked[0]["id"], "main")

    def test_embedding_cache_with_mock(self):
        with tempfile.TemporaryDirectory() as directory:
            e = Embeddings(Path(directory) / "cache.db")
            with patch.object(e, "_request", side_effect=lambda texts: [[0.125] * DIMENSIONS for _ in texts]) as request:
                result = e.embed(["테스트", "테스트", "다른 테스트"])
                self.assertEqual(len(result), 3)
                self.assertEqual(len(result[0]), DIMENSIONS)
                self.assertEqual(request.call_count, 1)
                self.assertEqual(e.api_vectors, 2)
                e.embed(["테스트"])
                self.assertEqual(request.call_count, 1)
                self.assertEqual(e.cache_hits, 1)

    def test_resumable_collection_with_mock(self):
        def payload(start, end):
            rows = [{"RCP_SEQ": str(i)} for i in range(start, min(end, 5) + 1)]
            return json.dumps({"COOKRCP01": {"total_count": "5", "RESULT": {"CODE": "INFO-000"}, "row": rows}}).encode()

        with tempfile.TemporaryDirectory() as directory:
            with patch("recipe_rag.collect.RAW", Path(directory)), \
                 patch("recipe_rag.collect.page_url", side_effect=lambda service, start, end: (start, end)), \
                 patch("recipe_rag.collect.request_bytes", side_effect=lambda url: payload(*url)) as request:
                self.assertEqual(collect("mfds", batch=2), 5)
                self.assertEqual(request.call_count, 3)
                self.assertEqual(len(read_collected("mfds")), 5)
                self.assertEqual(collect("mfds", batch=2), 5)
                self.assertEqual(request.call_count, 3)
                self.assertEqual((Path(directory) / "mfds" / "000001_000002.json").read_bytes(), payload(1, 2))

    def test_search_and_user_upsert_with_mock_dependencies(self):
        class FakeKiwi:
            def tokenize(self, text):
                return [types.SimpleNamespace(form=term, tag="NNG") for term in text.split()]

        class FakeBM25:
            def __init__(self, tokens):
                self.tokens = tokens

            def get_scores(self, terms):
                return [len(set(terms).intersection(tokens)) for tokens in self.tokens]

        class FakeCollection:
            def __init__(self):
                self.rows = {}

            def upsert(self, ids, documents, metadatas, embeddings):
                for id_, doc, meta in zip(ids, documents, metadatas):
                    self.rows[id_] = (doc, meta)

            def get(self, include):
                return {"ids": list(self.rows), "documents": [r[0] for r in self.rows.values()], "metadatas": [r[1] for r in self.rows.values()]}

            def query(self, query_embeddings, n_results, include, where=None, ids=None):
                selected = [id_ for id_, (_, meta) in self.rows.items() if (ids is None or id_ in ids) and (where is None or meta["cooking_time"] <= where["cooking_time"]["$lte"])]
                return {"ids": [selected[:n_results]], "distances": [[0.1] * len(selected[:n_results])]}

        class FakeEmbedding:
            def embed(self, texts):
                return [[0.125] * DIMENSIONS for _ in texts]

        modules = {"kiwipiepy": types.SimpleNamespace(Kiwi=FakeKiwi), "rank_bm25": types.SimpleNamespace(BM25Okapi=FakeBM25)}
        with patch.dict(sys.modules, modules):
            collection = FakeCollection()
            searcher = RecipeSearch(collection=collection, embeddings=FakeEmbedding())
            recipe = {"id": "user_111", "source": "user", "title": "테스트 두부", "category": "국", "cooking_time": 10,
                      "ingredients": [{"name": "두부", "food_id": self.foods.resolve("두부"), "amount": "1모"}], "steps": []}
            searcher.add_recipe(recipe)
            self.assertEqual(len(searcher.ids), 1)
            self.assertEqual(searcher.search("두부", [self.foods.resolve("두부")], 15)[0]["id"], "user_111")
            self.assertEqual(searcher.search("", [self.foods.resolve("두부")])[0]["id"], "user_111")
            self.assertEqual(searcher.search("두부", [], 5), [])
            searcher.add_recipe({**recipe, "id": "user_222", "title": "테스트 쌈장", "category": "양념장"})
            self.assertEqual([x["id"] for x in searcher.search("", [self.foods.resolve("두부")])], ["user_111"])
            self.assertIn("user_222", [x["id"] for x in searcher.search("쌈장", [])])
            collection.rows.pop("user_222")
            recipe["title"] = "테스트 수정 두부"
            searcher.add_recipe(recipe)
            self.assertEqual(len(searcher.ids), 1)
            self.assertEqual(searcher.metadata["user_111"]["title"], recipe["title"])


if __name__ == "__main__":
    unittest.main()
