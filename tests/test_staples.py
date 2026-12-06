import datetime as dt
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from staples import classify
from core import compact_menus


def menu(date='2026-12-05', names=('Bread', 'Curry'), hall='evk', meal='lunch'):
    return dict(id=hall, date=date, meal=meal, status='available',
                stations=[dict(name='Main', items=[dict(name=n, labels=['Vegan']) for n in names])])


def past(count, bread_days):
    return [dict(menu=menu(date=(dt.date(2026, 12, 5)-dt.timedelta(days=i+1)).isoformat(),
                           names=(' BREAD ', 'Bread', 'Rice') if i < bread_days else ('Rice',)))
            for i in range(count)]


class StaplesTests(unittest.TestCase):
    def test_threshold_and_no_data_loss(self):
        original = menu()
        result = classify(original, past(10, 8))
        self.assertTrue(result['stations'][0]['items'][0]['isStaple'])
        self.assertFalse(result['stations'][0]['items'][1]['isStaple'])
        self.assertEqual(result['stations'][0]['items'][0]['labels'], ['Vegan'])
        self.assertNotIn('isStaple', original['stations'][0]['items'][0])
        self.assertFalse(classify(original, past(10, 7))['stations'][0]['items'][0]['isStaple'])

    def test_minimum_unique_days_and_scope(self):
        snapshots = past(6, 6)
        snapshots += [snapshots[0]] * 10
        snapshots += [dict(menu=menu(hall='parkside', date='2026-11-28')),
                      dict(menu=menu(meal='dinner', date='2026-11-28')),
                      dict(menu=menu(date='2026-11-20')), dict(menu=menu())]
        result = classify(menu(), snapshots)
        self.assertEqual(result['stapleHistoryDays'], 6)
        self.assertFalse(result['stations'][0]['items'][0]['isStaple'])
        self.assertTrue(classify(menu(), past(7, 7))['stations'][0]['items'][0]['isStaple'])

    def test_prediction_excerpt_prioritizes_rotating_dishes(self):
        current = menu(names=tuple(f'Staple {i}' for i in range(30)) + ('Special curry',))
        for item in current['stations'][0]['items'][:-1]: item['isStaple'] = True
        result = compact_menus([current])[0]
        self.assertEqual(result['stations'][0]['items'][0]['name'], 'Special curry')
        self.assertEqual(len(result['everydayStaples']), 15)


if __name__ == '__main__': unittest.main()
