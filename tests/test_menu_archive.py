import copy
import sqlite3
import json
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
            self.assertEqual(db.execute('select count(*) from meal_options').fetchone()[0],12)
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
    def test_legacy_migration_preserves_all_links_and_is_idempotent(self):
        with sqlite3.connect(self.path) as db:
            db.executescript("CREATE TABLE menu_contents(id TEXT PRIMARY KEY, stations_json TEXT NOT NULL); CREATE TABLE menu_occurrences(date TEXT,hall TEXT,meal TEXT,content_id TEXT,status TEXT,PRIMARY KEY(date,hall,meal));")
            db.execute('INSERT INTO menu_contents VALUES (?,?)', ('content', '[]'))
            for day in ['2026-11-01','2026-11-02']:
                for hall in ['evk','parkside','university-village']:
                    db.execute('INSERT INTO menu_occurrences VALUES (?,?,?,?,?)', (day,hall,'dinner','content','available'))
                db.execute('INSERT INTO menu_occurrences VALUES (?,?,?,?,?)', (day,'evk','breakfast',None,'missing'))
        for _ in range(2):
            with connect(self.path) as db:
                self.assertEqual(db.execute('SELECT count(*) FROM days').fetchone()[0],2)
                self.assertEqual(db.execute('SELECT count(*) FROM meal_periods').fetchone()[0],4)
                self.assertEqual(db.execute('SELECT count(*) FROM meal_options').fetchone()[0],8)
                self.assertEqual(db.execute('SELECT count(*) FROM menu_contents').fetchone()[0],1)
                self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(),[])
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute("INSERT INTO meal_options VALUES (1,'fourth-hall','content','available')")
        self.assertTrue(self.path.with_suffix('.pre-days.sqlite3').exists())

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

    def test_neither_is_retained_as_comparison_evidence(self):
        vote={'date':'2026-11-01','meal':'lunch','hall':'none','menus':demo_menus('2026-11-01','lunch'),'source':'historical-comparison'}
        prior=profile_context({},[vote],'2026-12-06')['earlierVotes']
        self.assertEqual(len(prior),1)
        self.assertEqual(prior[0]['hall'],'none')
        self.assertEqual(len(prior[0]['menus']),3)
        self.assertEqual(profile_context({},[dict(vote,source='daily-choice')],'2026-12-06')['earlierVotes'],[])
