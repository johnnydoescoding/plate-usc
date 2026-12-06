import base64
import copy
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from core import Engine
from special_images import featured, photo_for_menu, image_bytes

MENU = {'id': 'evk', 'status': 'available', 'stations': [
    {'name': 'Hot Line', 'items': [{'name': n} for n in [
        'Unrelated pasta', 'RICE BOWL BAR', 'Steamed Jasmine Rice', 'Orange Chicken',
        'Bean Sprouts', 'BURGER BAR', 'Beef patty']]},
    {'name': 'Dessert', 'items': [{'name': 'Chocolate cake'}]}]}

class SpecialImageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.engine = Engine(mode='live')
        env = patch.dict(os.environ, {'CLOUDFLARE_ACCOUNT_ID':'test', 'CLOUDFLARE_AUTH_TOKEN':'test'})
        env.start(); self.addCleanup(env.stop)

    def photo(self, menu=MENU):
        with patch('special_images.photos_for_menu', return_value=[]):
            return photo_for_menu(self.engine, menu, self.temp.name)

    def test_only_items_under_featured_bar(self):
        photo = self.photo()[0]
        spec = (Path(self.temp.name) / (photo['storyID'] + '.json')).read_text()
        self.assertIn('Orange Chicken', spec)
        for excluded in ['Unrelated pasta', 'Beef patty', 'Chocolate cake', 'BURGER BAR']:
            self.assertNotIn(excluded, spec)
        self.assertEqual(photo['label'], 'AI-generated illustration')

    def test_no_special_or_missing_menu_never_shows_photo(self):
        for menu in [dict(MENU, status='missing'), dict(MENU, stations=[]),
                     dict(MENU, stations=[{'items':[{'name':'SALAD BAR'}, {'name':'Lettuce'}]}])]:
            with patch('special_images.photos_for_menu') as lookup:
                self.assertEqual(photo_for_menu(self.engine, menu, self.temp.name), [])
                lookup.assert_not_called()

    def test_real_photo_wins_without_generating(self):
        with patch('special_images.photos_for_menu', return_value=[{'image':'real.jpg'}]):
            self.assertEqual(photo_for_menu(self.engine, MENU, self.temp.name), [{'image':'real.jpg'}])
        self.assertEqual(list(Path(self.temp.name).iterdir()), [])

    def test_cache_tracks_items_not_date_or_hall(self):
        first = self.photo()[0]
        self.assertEqual(self.photo(dict(MENU, id='parkside', date='2027-01-01'))[0]['image'], first['image'])
        changed = copy.deepcopy(MENU)
        changed['stations'][0]['items'][3]['name'] = 'Orange Shrimp'
        self.assertNotEqual(self.photo(changed)[0]['image'], first['image'])

    def test_generation_cached_and_unknown_paths_rejected(self):
        name = self.photo()[0]['image']
        data = b'\xff\xd8\xfftest\xff\xd9'
        response = {'success':True, 'result':{'image':base64.b64encode(data).decode()}}
        with patch.object(self.engine, 'json_request', return_value=response) as call:
            self.assertEqual(image_bytes(self.engine, name, self.temp.name), data)
            self.assertEqual(image_bytes(self.engine, name, self.temp.name), data)
            call.assert_called_once()
        for name in ['../image.jpg', 'a'*64+'.jpg']:
            with self.assertRaises(FileNotFoundError): image_bytes(self.engine, name, self.temp.name)

    def test_failed_generation_cools_down(self):
        name = self.photo()[0]['image']
        with patch.object(self.engine, 'json_request', side_effect=TimeoutError) as call:
            with self.assertRaises(TimeoutError): image_bytes(self.engine, name, self.temp.name)
            with self.assertRaises(RuntimeError): image_bytes(self.engine, name, self.temp.name)
            call.assert_called_once()

    def test_priority_matches_card(self):
        menu = copy.deepcopy(MENU)
        menu['stations'].insert(0, {'name':'Grill', 'items':[{'name':'TACO BAR'}, {'name':'Tortilla'}]})
        self.assertEqual(featured(menu)[0], 'RICE BOWL BAR')
