import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from core import Engine, profile_context
from taste import QUESTIONS, onboarding

class TasteTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.engine=Engine(mode='demo',log_dir=self.tmp.name)
    def tearDown(self): self.tmp.cleanup()
    def test_five_questions_with_optional_text(self):
        self.assertEqual([q['id'] for q in QUESTIONS], ['spice','seafood','protein','ethnicity','preparation'])
        for q in QUESTIONS:
            if q['id']=='ethnicity':
                self.assertTrue(q['optional']); self.assertEqual(q['title'], 'What is your ethnicity?')
                self.assertEqual(q['inputType'], 'text')
            else: self.assertEqual(len(q['options']),3)
    def test_full_flow_needs_no_ai(self):
        answers=[]
        self.engine.mode='live'
        with patch.object(self.engine,'choice',side_effect=AssertionError('No AI for fixed questions')), patch('taste.history',side_effect=AssertionError('No menu retrieval')):
            for q in QUESTIONS:
                result=onboarding(self.engine,{'answers':answers})
                self.assertFalse(result['done']); self.assertEqual(result['question']['id'],q['id'])
                answers.append({'questionID':q['id'],'choice':'skip' if q['id']=='ethnicity' else q['options'][0]['id']})
            result=onboarding(self.engine,{'answers':answers})
        self.assertTrue(result['done']); self.assertIsNone(result['question'])
        self.assertEqual(len(result['tastePreferences']),4)
        self.assertNotIn('ethnicity',result['tastePreferences'])
    def test_rejects_wrong_order_and_invalid_answers(self):
        for answers in [[{'questionID':'spice','choice':'wrong'}], [{'questionID':'seafood','choice':'yes'}], [{'questionID':'spice','choice':'hot'}]*2]:
            with self.assertRaises(ValueError): onboarding(self.engine,{'answers':answers})
    def test_ethnicity_excluded_from_prediction_context(self):
        context=profile_context({'ethnicity':'Test ethnicity', 'tastePreferences':{'ethnicity':'Test ethnicity','spice':'mild','preparation':'crispy'}},[],'2026-12-05')
        self.assertNotIn('Test ethnicity',str(context))
        self.assertEqual(context['explicit']['answers'][0]['answer'],'Mild')
        self.assertEqual(context['explicit']['answers'][1]['answer'],'Crispy and fried')
