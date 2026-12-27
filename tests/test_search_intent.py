import json
import unittest

from recipe_rag.intent import IntentMatcher
from recipe_rag.prepare import FoodDictionary
from recipe_rag.search import PANTRY
from recipe_rag.search_metrics import precision_at_k, compare


class SearchIntentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.foods = FoodDictionary()
        cls.matcher = IntentMatcher(cls.foods, {cls.foods.resolve(n) for n in PANTRY})

    def profile(self, title, names, steps='', category='반찬'):
        ids = [self.foods.resolve(n) for n in names]
        return self.matcher.profile({'title': title, 'food_ids': json.dumps([i for i in ids if i is not None])},
                                    f'음식 유형: {category}\n주요 재료: {", ".join(names)}\n조리 과정: {steps}')

    def test_natural_constraints(self):
        a = self.matcher.parse('양파 빼고 두부조림 20분 이내')
        self.assertEqual(a.required, [self.foods.resolve('두부')])
        self.assertEqual(a.excluded, [self.foods.resolve('양파')])
        self.assertEqual(a.max_minutes, 20)
        self.assertEqual(a.dish, 'braise')
        self.assertTrue(self.matcher.allows(self.profile('두부조림', ['두부']), a))
        self.assertFalse(self.matcher.allows(self.profile('두부조림', ['두부'], '양파를 넣는다'), a))

    def test_exclusions_in_source_steps(self):
        a = self.matcher.parse('돼지고기 없이 김치찌개')
        self.assertFalse(self.matcher.allows(self.profile('완자김치찌개', ['김치', '다진 돼지고기(등심)']), a))
        self.assertTrue(self.matcher.allows(self.profile('참치김치찌개', ['김치', '참치']), a))
        b = self.matcher.parse('고기 없는 비빔밥')
        self.assertFalse(self.matcher.allows(self.profile('채소비빔밥', ['밥'], '쇠고기를 볶는다'), b))

    def test_equipment_exclusion(self):
        a = self.matcher.parse('전자레인지 없이 계란 요리')
        self.assertFalse(self.matcher.allows(self.profile('계란찜', ['계란'], '전자렌지에 넣는다'), a))
        self.assertTrue(self.matcher.allows(self.profile('계란찜', ['계란'], '냄비에 찐다'), a))

    def test_precision_counts_missing_slots(self):
        case = {'query': 'test', 'have': [], 'max_minutes': None, 'results': {'hybrid': [{'relevant': True}, {'relevant': False}]}}
        self.assertEqual(precision_at_k([case])['hybrid']['precision'], 0.2)
        self.assertEqual(compare([case], [case])['hybrid']['delta'], 0)
        case['results']['hybrid'][0]['relevant'] = None
        self.assertIsNone(precision_at_k([case])['hybrid']['precision'])


if __name__ == '__main__':
    unittest.main()
