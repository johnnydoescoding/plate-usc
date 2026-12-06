import copy
import tempfile
import unittest
from pathlib import Path
import sys
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from core import Engine, demo_menus, profile_context
from menu_archive import connect, save_menu, comparisons, next_comparison

class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)/'menus.sqlite3'
    def test_dedup_preserves_dates_and_meals(self):
        with connect(self.path) as db:
            for date in ['2026-11-01','2026-11-02']:
                for meal in ['lunch','dinner']:
                    for menu in demo_menus(date,'lunch'):
                        menu['meal'] = meal
                        save_menu(db,menu)
            self.assertEqual(db.execute('select count(*) from menu_contents').fetchone()[0],3)
            self.assertEqual(db.execute('select count(*) from menu_occurrences').fetchone()[0],12)
        options = comparisons(self.path)
        self.assertEqual(len(options),2) # repeated lineups skipped, meal category preserved
        for item in options:
            self.assertEqual(len(item['menus']),3)
            self.assertTrue(all(m['date']==item['date'] and m['meal']==item['meal'] for m in item['menus']))
        engine=Engine(mode='demo')
        with patch('special_images.photo_for_menu',return_value=[]):
            result=next_comparison(engine,{'answeredIDs':[c['id'] for c in options]},self.path)
        self.assertIsNone(result['comparison'])
        self.assertEqual(result['target'],10)
    def test_content_normalizes_order_but_preserves_real_changes(self):
        menu=demo_menus('2026-11-01','lunch')[0]
        with connect(self.path) as db:
            save_menu(db,menu)
            copy_menu=copy.deepcopy(menu); copy_menu['date']='2026-11-02'
            copy_menu['stations'][0]['items'].reverse()
            save_menu(db,copy_menu)
            self.assertEqual(db.execute('select count(*) from menu_contents').fetchone()[0],1)
            copy_menu['stations'][0]['items'][0]['name']='Different dish'
            save_menu(db,copy_menu)
            self.assertEqual(db.execute('select count(*) from menu_contents').fetchone()[0],2)
    def test_requires_three_halls_and_distinct_food(self):
        with connect(self.path) as db:
            menus=demo_menus('2026-11-01','lunch')
            for menu in menus[:2]: save_menu(db,menu)
        self.assertEqual(comparisons(self.path),[])
        with connect(self.path) as db:
            for menu in menus:
                menu['stations']=menus[0]['stations'];save_menu(db,menu)
        self.assertEqual(comparisons(self.path),[])
    def test_comparison_evidence_is_marked_hypothetical(self):
        vote={'date':'2026-11-01','meal':'lunch','hall':'evk','menus':demo_menus('2026-11-01','lunch'),'source':'historical-comparison'}
        context=profile_context({},[vote],'2026-12-06')
        self.assertEqual(context['earlierVotes'][0]['source'],'historical-comparison')
