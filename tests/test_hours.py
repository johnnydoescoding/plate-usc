import datetime as dt
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from hours import parse_hours, meal_deadlines, ZONE

PAGE = '''
<div class="hours-description" data-category="regular"><p>August 24, 2026 – December 4, 2026.</p></div>
<div class="hours-description active" data-category="study"><p>December 5, 2026 – December 8, 2026.</p></div>
<table data-location="405" data-category="regular"><tr><th>Fri</th><td>7:00AM – 10:00PM</td></tr></table>
<table data-location="405" data-category="study"><tr><th>12/05</th><td>8:30AM &#8211; 10:00PM</td></tr><tr><th>12/07</th><td>7:00AM – 9:00PM<br>10:00PM – 1:00AM</td></tr></table>
<table data-location="406" data-category="study"><tr><th>12/05</th><td>8:30AM – 8:00PM</td></tr></table>
<table data-location="407" data-category="study"><tr><th>12/05</th><td>Closed</td></tr></table>
'''


class HoursTests(unittest.TestCase):
    def test_special_dates_and_missing_schedule(self):
        hours = parse_hours(PAGE, '2026-12-05')
        self.assertEqual(hours['evk'][0][0].hour, 8)
        self.assertEqual(hours['evk'][0][1].hour, 22)
        self.assertEqual(hours['parkside'][0][1].hour, 20)
        self.assertEqual(hours['university-village'], [])
        self.assertEqual(parse_hours(PAGE, '2026-12-04')['evk'][0][0].hour, 7)
        self.assertEqual(parse_hours(PAGE, '2027-12-05'), {})
        self.assertEqual(parse_hours(PAGE, '2026-12-07')['evk'][1][1].day, 8)

    def test_meal_boundaries_and_last_available_hall(self):
        menus = {meal: [{'id': hall, 'status': 'available'} for hall in ['evk', 'parkside']]
                 for meal in ['breakfast', 'brunch', 'lunch', 'dinner']}
        hours = parse_hours(PAGE, '2026-12-05')
        deadlines = meal_deadlines(menus, hours, '2026-12-05')
        self.assertEqual([dt.datetime.fromtimestamp(deadlines[m], ZONE).hour for m in menus], [11, 16, 16, 22])
        menus['dinner'][0]['status'] = 'missing'
        self.assertEqual(dt.datetime.fromtimestamp(meal_deadlines(menus, hours, '2026-12-05')['dinner'], ZONE).hour, 20)
        self.assertEqual(meal_deadlines(menus, {}, '2026-12-05'), {})
        menus['dinner'][0]['fetchFailed'] = True
        self.assertNotIn('dinner', meal_deadlines(menus, hours, '2026-12-05'))

    def test_early_closing_caps_meal_and_closed_day(self):
        menus = {'lunch': [{'id': 'evk', 'status': 'available'}], 'dinner': [{'id': 'evk', 'status': 'available'}]}
        hours = {'evk': [(dt.datetime(2026, 12, 5, 7, tzinfo=ZONE), dt.datetime(2026, 12, 5, 14, tzinfo=ZONE))]}
        ends = meal_deadlines(menus, hours, '2026-12-05')
        self.assertEqual(dt.datetime.fromtimestamp(ends['lunch'], ZONE).hour, 14)
        self.assertEqual(dt.datetime.fromtimestamp(ends['dinner'], ZONE).hour, 0)

if __name__ == '__main__': unittest.main()
