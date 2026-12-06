import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from core import Engine, profile_context, identical_without_evidence, demo_menus
from taste import QUESTIONS, BY_ID, onboarding

class TasteTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.engine=Engine(mode='demo',log_dir=self.tmp.name)
    def tearDown(self): self.tmp.cleanup()
    def test_three_or_fewer_simple_options(self):
        for q in QUESTIONS:
            self.assertLessEqual(len(q['options']),3)
            self.assertEqual(len({x['id'] for x in q['options']}),len(q['options']))
    def test_first_question_needs_no_ai_or_history(self):
        self.engine.mode='live'
        with patch('taste.history',side_effect=AssertionError('Unnecessary fetch')):
            r=onboarding(self.engine,{'profile':{},'answers':[]})
        self.assertEqual(r['question']['id'],'spice')
    def test_three_answers_finish_and_are_explicit(self):
        answers=[]
        for _ in range(3):
            r=onboarding(self.engine,{'date':'2026-12-05','answers':answers})
            self.assertNotIn(r['question']['id'],[a['questionID'] for a in answers])
            answers.append({'questionID':r['question']['id'],'choice':r['question']['options'][0]['id']})
        r=onboarding(self.engine,{'date':'2026-12-05','answers':answers})
        self.assertTrue(r['done']); self.assertIsNone(r['question']); self.assertEqual(len(r['tastePreferences']),3)
    def test_rejects_invalid_and_repeated_answers(self):
        for answers in [[{'questionID':'spice','choice':'made-up'}],[{'questionID':'spice','choice':'hot'}]*2]:
            with self.assertRaises(ValueError): onboarding(self.engine,{'answers':answers})
    def test_history_and_answers_reach_selection(self):
        self.engine.mode='live'; received={}
        menus={'status':'available','snapshotCount':1,'snapshots':[{'date':'2026-12-04','hall':'evk','dishes':['Chicken tacos']}]}
        def choice(state,instructions,options):
            received.update(state); self.assertNotIn('spice',options)
            return {'choice':'cuisine','probabilities':{k:int(k=='cuisine') for k in options}},{}
        self.engine.choice=choice
        with patch('taste.history',return_value=menus):
            r=onboarding(self.engine,{'date':'2026-12-05','answers':[{'questionID':'spice','choice':'mild'}]})
        self.assertEqual(received['recentUSCMenus'],menus)
        self.assertEqual(received['preferences']['explicit']['answers'][0]['answer'],'Keep it mild')
        self.assertEqual(r['selectionSource'],'ai')
    def test_failure_preserves_answer_and_labels_fallback(self):
        self.engine.mode='live'
        self.engine.choice=lambda *args: (_ for _ in ()).throw(TimeoutError())
        with patch('taste.history',return_value={'status':'unavailable','snapshots':[]}):
            r=onboarding(self.engine,{'date':'2026-12-05','answers':[{'questionID':'spice','choice':'hot'}]})
        self.assertEqual(r['tastePreferences'],{'spice':'hot'})
        self.assertEqual(r['selectionSource'],'fallback')
    def test_taste_answers_reach_recommendation_context(self):
        context=profile_context({'tastePreferences':{'spice':'mild'}},[],'2026-12-05')
        self.assertEqual(context['explicit']['answers'][0]['answer'],'Keep it mild')
        self.assertFalse(identical_without_evidence(demo_menus('2026-12-05','lunch'),context))

if __name__=='__main__': unittest.main()
