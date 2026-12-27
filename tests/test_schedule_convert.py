import json
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from recipe_rag import schedule_convert as converter


def recipe(id_='mfds_123', steps=None):
    return {'id': id_, 'title': 'sample', 'ingredients_raw': None, 'ingredients': [],
            'steps': [{'order_no': 1, 'description': 'water'}] if steps is None else steps,
            'cooking_time': None, 'schedule_steps': []}


def valid_output():
    return {'schedule_steps': [dict(step_no=1, description='water', minutes=10,
                                    minutes_estimated=True, uses_burner=True, cookware='pot',
                                    needs_hands=False, is_prep=False, wait_level=3,
                                    depends_on=[], continuous_from=None)],
            'source_order_nos': [[1]], 'review_notes': []}


class TestScheduleConversion(unittest.TestCase):
    def test_retry_and_preserve_source(self):
        original = recipe()
        before = deepcopy(original)
        wrong = valid_output()
        wrong['schedule_steps'][0]['minutes'] = 0
        calls = []

        def requester(model, effort, prompt, row, error):
            calls.append(error)
            return (wrong if len(calls) == 1 else valid_output()), {'input_tokens': 10, 'output_tokens': 20, 'total_tokens': 30}

        result = converter.convert_one(original, 'mock-model', 'low', 'prompt', 'rules', requester)
        self.assertEqual(original, before)
        self.assertEqual(len(calls), 2)
        self.assertIsNotNone(calls[1])
        self.assertEqual(result['usage']['total_tokens'], 60)
        self.assertTrue(converter.validate_update(original, result)['has_schedule'])

    def test_empty_source_does_not_call_api(self):
        original = recipe(steps=[])

        def requester(*args):
            self.fail('Empty steps must not call OpenAI')

        update = converter.convert_one(original, 'mock-model', 'low', 'prompt', 'rules', requester)
        self.assertEqual(update['schedule_steps'], [])
        self.assertFalse(converter.validate_update(original, update)['has_schedule'])

    def test_normalizes_before_retry(self):
        original = recipe()
        response = valid_output()
        step = response['schedule_steps'][0]
        response['schedule_steps'].extend([
            dict(step, step_no=2, depends_on=[1]),
            dict(step, step_no=3, uses_burner=False, is_prep=True, depends_on=[1, 2]),
        ])
        response['source_order_nos'] = [[1], [1], [1]]
        calls = []

        def requester(*args):
            calls.append(args)
            return response, {}

        result = converter.convert_one(original, 'mock-model', 'low', 'prompt', 'rules', requester)
        self.assertEqual(len(calls), 1)
        self.assertEqual(result['schedule_steps'][2]['depends_on'], [2])
        self.assertFalse(result['schedule_steps'][2]['is_prep'])
        self.assertEqual(len(result['review_notes']), 2)
        self.assertEqual(response['schedule_steps'][2]['depends_on'], [1, 2])
        self.assertTrue(response['schedule_steps'][2]['is_prep'])

    def test_reject_changed_original(self):
        original = recipe()
        update = converter.convert_one(original, 'mock-model', 'low', 'prompt', 'rules', lambda *a: (valid_output(), {}))
        original['steps'][0]['description'] = 'changed'
        with self.assertRaisesRegex(ValueError, 'hash mismatch'):
            converter.validate_update(original, update)

    def test_saved_result_and_partial_merge(self):
        sample = recipe()
        demo = [recipe(f'mfds_{i}') for i in range(5)]
        rows = [*demo, sample, recipe('mfds_pending')]
        updates = [converter.convert_one(r, 'mock-model', 'low', 'prompt', 'rules', lambda *a: (valid_output(), {})) for r in [*demo, sample]]
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.multiple(converter, DATA=root, OUTPUT=root/'all.jsonl', CHECKPOINT=root/'checkpoint', REPORT=root/'report.json'):
                converter.write_json(converter.CHECKPOINT / 'rules' / 'mfds_123.json', updates[-1])
                cached = converter.load_saved(rows, updates[:5], 'rules')
                self.assertEqual(list(cached), ['mfds_123'])
                summary = converter.merge_results(rows, updates[:5], cached, {})
                self.assertEqual(summary['pending_ids'], ['mfds_pending'])
                self.assertEqual(summary['schedule_ready'], 6)
                self.assertEqual(len(converter.read_jsonl(root/'all.jsonl')), 1)
                self.assertEqual(rows[-1]['schedule_steps'], [])
                self.assertIsNone(sample['cooking_time'])
                self.assertEqual(sample['steps'], [{'order_no': 1, 'description': 'water'}])
                converter.write_json(converter.REPORT, {'failed': {'mfds_pending': 'previous error', 'mfds_123': 'already fixed'}})
                summary = converter.merge_results(rows, updates[:5], cached, {'_run': 'network error'})
                self.assertEqual(summary['failed'], {'mfds_pending': 'previous error', '_run': 'network error'})


if __name__ == '__main__':
    unittest.main()
