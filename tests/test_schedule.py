import unittest
from copy import deepcopy

from recipe_rag.schedule import validate_schedule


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


if __name__ == '__main__':
    unittest.main()
