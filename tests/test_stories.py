import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from stories import suggest_matches, write_record, read_record, approve, photos_for_menu

MENU = {'id': 'evk', 'date': '2026-08-17', 'meal': 'lunch', 'status': 'available',
        'stations': [{'name': 'Hot Line', 'items': [{'name': 'SOUTHERN BAR'}, {'name': 'Fried chicken'}]}]}


class StoryTests(unittest.TestCase):
    def test_text_matching_and_hall_scope(self):
        lines = [{'text': 'Southern Bar at EVK today 8/17! Crispy fried chicken', 'confidence': .98}]
        result = suggest_matches(lines, [MENU, dict(MENU, id='parkside')])
        self.assertEqual(result['hall'], 'evk')
        self.assertEqual(len(result['candidates']), 1)
        self.assertEqual(result['candidates'][0]['specialty'], 'SOUTHERN BAR')
        self.assertEqual(result['candidates'][0]['menuDate'], '2026-08-17')

    def test_unrelated_low_confidence_and_multiple_halls(self):
        self.assertEqual(suggest_matches([{'text': 'Southern Bar EVK', 'confidence': .1}], [MENU])['candidates'], [])
        self.assertEqual(suggest_matches([{'text': 'Burger Bar EVK', 'confidence': .99}], [MENU])['candidates'], [])
        result = suggest_matches([{'text': 'Southern Bar EVK Parkside', 'confidence': .99}], [MENU])
        self.assertIsNone(result['hall'])
        chicken_bar = dict(MENU, stations=[{'items': [{'name': 'CHICKEN TENDER BAR'}]}])
        self.assertEqual(suggest_matches([{'text': 'Southern Bar EVK crispy fried chicken', 'confidence': .99}], [chicken_bar])['candidates'], [])

    def test_pending_not_published_and_conservative_reuse(self):
        with tempfile.TemporaryDirectory() as library:
            record = {'id': 'a'*64, 'image': 'a.png', 'status': 'pending', 'servedDate': None,
                      'match': None, 'candidates': suggest_matches([{'text': 'Southern Bar EVK', 'confidence': 1}], [MENU])['candidates']}
            write_record(record, library)
            self.assertEqual(photos_for_menu(MENU, library), [])
            approved = approve(record['id'], 0, library)
            self.assertIsNone(approved['servedDate'])
            self.assertEqual(photos_for_menu(MENU, library)[0]['label'], 'Previous serving')
            self.assertEqual(photos_for_menu(dict(MENU, id='parkside'), library), [])
            changed = dict(MENU, stations=[{'items': [{'name': 'SOUTHERN BAR'}, {'name': 'Fish'}]}])
            self.assertEqual(photos_for_menu(changed, library), [])
            with self.assertRaises(ValueError): approve(record['id'], -1, library)
            with self.assertRaises(ValueError): read_record('../bad', library)

if __name__ == '__main__': unittest.main()
