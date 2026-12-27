import unittest
from copy import deepcopy

from recipe_rag.schedule import normalize_generated_schedule, validate_schedule


class TestScheduleValidation(unittest.TestCase):
    def setUp(self):
        self.steps = [
            dict(step_no=1, description='water', minutes=10, minutes_estimated=True,
                 uses_burner=True, cookware='pot', needs_hands=False, is_prep=False,
                 wait_level=3, depends_on=[], continuous_from=None),
            dict(step_no=2, description='pasta', minutes=8, minutes_estimated=False,
                 uses_burner=True, cookware='pot', needs_hands=False, is_prep=False,
                 wait_level=3, depends_on=[1], continuous_from=1),
        ]

    def test_valid_and_missing(self):
        self.assertTrue(validate_schedule(self.steps)['has_schedule'])
        self.assertFalse(validate_schedule([])['has_schedule'])
        self.steps[1].update(minutes=None, minutes_estimated=None)
        self.assertFalse(validate_schedule(self.steps)['has_schedule'])
        self.assertEqual(validate_schedule(self.steps)['missing'][0]['fields'], ['minutes'])
        with self.assertRaisesRegex(ValueError, 'minutes is required'):
            validate_schedule(self.steps, require_minutes=True)

    def test_reject_invalid_fields(self):
        for change in ({'minutes': 0}, {'minutes': None}, {'depends_on': [2]},
                       {'depends_on': []}, {'cookware': 'pan'}, {'is_prep': True},
                       {'uses_burner': 1}, {'wait_level': 4}):
            steps = deepcopy(self.steps)
            steps[1].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_schedule(steps)

    def test_reject_redundant_dependencies(self):
        self.steps.append(dict(self.steps[1], step_no=3, depends_on=[1, 2], continuous_from=2))
        with self.assertRaisesRegex(ValueError, 'redundant'):
            validate_schedule(self.steps)

    def test_normalize_redundant_dependencies_preserves_continuity(self):
        self.steps.append(dict(self.steps[1], step_no=3, depends_on=[1, 2], continuous_from=2))
        original = deepcopy(self.steps)
        normalized, notes = normalize_generated_schedule(self.steps)
        self.assertEqual(self.steps, original)
        self.assertEqual(normalized[2], dict(original[2], depends_on=[2]))
        self.assertEqual(normalized[:2], original[:2])
        self.assertTrue(notes)
        self.assertTrue(validate_schedule(normalized, require_minutes=True)['has_schedule'])

    def test_normalize_prep_after_heating(self):
        self.steps.append(dict(self.steps[1], step_no=3, uses_burner=False, cookware=None,
                               is_prep=True, depends_on=[2], continuous_from=None))
        self.steps.append(dict(self.steps[2], step_no=4, depends_on=[3]))
        normalized, notes = normalize_generated_schedule(self.steps)
        self.assertEqual([s['is_prep'] for s in normalized], [False, False, False, False])
        self.assertEqual(len(notes), 2)
        self.assertTrue(validate_schedule(normalized)['has_schedule'])

    def test_normalize_prep_unknown_not_guessed(self):
        self.steps[0].update(uses_burner=None, is_prep=None)
        self.steps[1].update(uses_burner=False, is_prep=True, continuous_from=None)
        normalized, _ = normalize_generated_schedule(self.steps)
        self.assertIsNone(normalized[1]['is_prep'])
        self.assertFalse(validate_schedule(normalized)['has_schedule'])

    def test_normalize_implied_direct_continuity(self):
        self.steps[1]['depends_on'] = []
        normalized, notes = normalize_generated_schedule(self.steps)
        self.assertEqual(normalized[1]['depends_on'], [1])
        self.assertEqual(normalized[1]['continuous_from'], 1)
        self.assertTrue(notes)
        self.assertTrue(validate_schedule(normalized)['has_schedule'])

    def test_conflicting_continuity_must_not_be_erased(self):
        self.steps[1]['continuous_from'] = None
        self.steps.append(dict(self.steps[1], step_no=3, depends_on=[1, 2], continuous_from=1))
        with self.assertRaisesRegex(ValueError, 'intervening dependency'):
            normalize_generated_schedule(self.steps)


if __name__ == '__main__':
    unittest.main()
