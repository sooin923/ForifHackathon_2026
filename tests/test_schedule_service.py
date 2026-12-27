import unittest
from copy import deepcopy
from unittest.mock import patch

from recipe_rag import schedule_service as service


def output(order_no=1, *, burner=True):
    return {'schedule_steps': [dict(step_no=1, description='물 끓이기', minutes=5,
                                    minutes_estimated=True, uses_burner=burner,
                                    cookware='냄비', needs_hands=False, is_prep=False,
                                    wait_level=3, depends_on=[], continuous_from=None)],
            'source_order_nos': [[order_no]], 'review_notes': []}


class TestScheduleService(unittest.TestCase):
    def test_unsaved_video_or_text_recipe(self):
        for recipe in (
            {'source': 'user', 'title': '영상에서 분석한 요리', 'source_url': 'https://example.com/video',
             'ingredients': [{'name': '물', 'amount': '200ml', 'food_id': None}],
             'steps': [{'order_no': 3, 'description': '물을 끓인다.'}], 'cooking_time': None},
            {'title': '텍스트에서 분석한 요리', 'ingredients_raw': '물 200ml',
             'steps': [{'order_no': 3, 'description': '물을 끓인다.'}], 'cooking_time': 20},
        ):
            with self.subTest(title=recipe['title']):
                before = deepcopy(recipe)

                def requester(model, effort, prompt, payload, error):
                    self.assertIsNone(payload['id'])
                    self.assertEqual(payload['steps'], recipe['steps'])
                    self.assertEqual(payload['title'], recipe['title'])
                    self.assertNotIn('source_url', payload)
                    self.assertTrue(prompt.startswith(service.RULES.read_text(encoding='utf-8')))
                    return output(3), {'input_tokens': 12, 'output_tokens': 8, 'total_tokens': 20}

                with patch('recipe_rag.schedule_service.load_env'):
                    details = service.convert_recipe_details(recipe, model='mock-model', requester=requester)
                    steps = service.convert_recipe(recipe, model='mock-model', requester=requester)
                self.assertEqual(recipe, before)
                self.assertEqual(steps, details['schedule_steps'])
                self.assertTrue(details['has_schedule'])
                self.assertEqual(details['source_order_nos'], [[3]])
                self.assertEqual(details['usage']['total_tokens'], 20)

    def test_missing_fields_and_empty_steps(self):
        recipe = {'title': '미확인 조리법', 'steps': [{'order_no': 1, 'description': '물을 준비한다.'}]}
        with patch('recipe_rag.schedule_service.load_env'):
            details = service.convert_recipe_details(recipe, model='mock', requester=lambda *a: (output(burner=None), {}))
            self.assertFalse(details['has_schedule'])
            self.assertEqual(details['missing'][0]['fields'], ['uses_burner'])
            result = service.convert_recipe_details({'title': '원문 없음', 'steps': []}, model='mock',
                                                    requester=lambda *a: self.fail('No source steps: API must not be called'))
        self.assertEqual(result['schedule_steps'], [])
        self.assertFalse(result['has_schedule'])

    def test_reject_unparsed_or_invalid_recipe(self):
        for recipe in ('raw recipe text', {'title': 'missing steps'},
                       {'title': 'bad steps', 'steps': ['water']},
                       {'title': 'duplicate', 'steps': [{'order_no': 1, 'description': 'a'},
                                                        {'order_no': 1, 'description': 'b'}]}):
            with self.subTest(recipe=recipe), self.assertRaises(ValueError):
                service.convert_recipe(recipe, requester=lambda *a: self.fail('Invalid input: API must not be called'))

    def test_api_error_propagates(self):
        def requester(*args):
            raise service.FatalApiError('mock network failure')

        with patch('recipe_rag.schedule_service.load_env'), self.assertRaises(service.FatalApiError):
            service.convert_recipe({'title': '물', 'steps': [{'order_no': 1, 'description': '끓인다.'}]},
                                   model='mock', requester=requester)


if __name__ == '__main__':
    unittest.main()
