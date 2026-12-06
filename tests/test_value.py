import copy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from core import Engine, demo_menus
from value import estimate


class ValueTests(unittest.TestCase):
    def setUp(self):
        self.engine = Engine(mode='live')
        self.menu = demo_menus('2026-12-06', 'dinner')[0]

    def test_cache_reuses_across_halls_dates_but_invalidates_changed_food(self):
        with patch.object(self.engine, 'choice', return_value=({'choice': '21'}, {})) as model:
            self.assertEqual(estimate(self.engine, self.menu)['amount'], 21)
            other = dict(self.menu, id='parkside', date='2026-12-07')
            self.assertEqual(estimate(self.engine, other)['amount'], 21)
            self.assertEqual(model.call_count, 1)
            changed = copy.deepcopy(other)
            changed['stations'][0]['items'][0]['name'] = 'Beef short ribs'
            estimate(self.engine, changed)
            self.assertEqual(model.call_count, 2)
            state = model.call_args.args[0]
            self.assertNotIn('profile', state)
            self.assertNotIn('id', state)

    def test_missing_menu_never_calls_model(self):
        with patch.object(self.engine, 'choice') as model:
            self.assertIsNone(estimate(self.engine, dict(self.menu, status='missing')))
            model.assert_not_called()

    def test_invalid_or_unavailable_estimate_does_not_break_recommendations(self):
        for answer in ['unavailable', '999', '-1', '21.5']:
            with patch.object(self.engine, 'choice', return_value=({'choice': answer}, {})):
                self.engine.cache.clear()
                self.assertIsNone(estimate(self.engine, self.menu))
        with tempfile.TemporaryDirectory() as directory:
            self.engine.log_dir = Path(directory)
            with patch.object(self.engine, 'menus', return_value=[self.menu]), patch.object(self.engine, 'choice', side_effect=TimeoutError):
                result = self.engine.recommend({'date': '2026-12-06', 'meal': 'dinner'})
            self.assertEqual(result['probabilities'], {'evk': 1.0})
            self.assertIsNone(result['menus'][0]['restaurantValue'])

    def test_demo_is_explicitly_sample(self):
        self.engine.mode = 'demo'
        self.assertEqual(estimate(self.engine, self.menu)['source'], 'demo')
