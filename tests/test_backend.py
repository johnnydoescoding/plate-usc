import copy
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from core import Engine, HALLS, PAIRS, demo_menus, normalize_menu, profile_context, validate_distribution
from providers import Provider

class BackendTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.engine = Engine(mode='demo', log_dir=self.tmp.name)
        self.request = {'date':'2026-12-05','meal':'lunch','profile':{'likes':['chicken'],'dislikes':['pasta']},'history':[]}
    def tearDown(self): self.tmp.cleanup()
    def test_clear_preference(self):
        r = self.engine.recommend(self.request)
        self.assertEqual(max(r['probabilities'],key=r['probabilities'].get),'university-village')
        validate_distribution(r['probabilities'],HALLS)
    def test_distribution_rejects_invalid(self):
        for p in [{'a':-1,'b':2},{'a':float('nan'),'b':1},{'a':.8,'b':.8},{'a':True,'b':0},{'a':1}]:
            with self.assertRaises(ValueError): validate_distribution(p,['a','b'])
    def test_onboarding_stops_without_repeats(self):
        answers=[]; profile={}
        for _ in range(3):
            r=self.engine.onboarding({'profile':profile,'answers':answers})
            self.assertNotIn(r['pair']['id'],[a['pairID'] for a in answers])
            answers.append({'pairID':r['pair']['id'],'choice':'left'})
            profile={'inferences':r['inferences']}
        self.assertTrue(self.engine.onboarding({'profile':profile,'answers':answers})['done'])
    def test_onboarding_rejects_repeat(self):
        a={'pairID':PAIRS[0]['id'],'choice':'left'}
        with self.assertRaises(ValueError): self.engine.onboarding({'answers':[a,a]})
    def test_explicit_overrides_inference_and_no_future_history(self):
        c=profile_context({'dislikes':['chicken'],'inferences':{'chicken':'like'}},[
            {'date':'2026-12-05','hall':'evk'}, {'date':'2026-12-06','hall':'evk'}],'2026-12-05')
        self.assertEqual(c['tentative'],{}); self.assertEqual(c['earlierVotes'],[])
    def test_stale_menu(self):
        r=normalize_menu({'date':'20261204','location':'everybodys-kitchen'},'evk','2026-12-05','lunch')
        self.assertEqual(r['status'],'stale'); self.assertEqual(r['stations'],[])
    def test_missing_brunch(self):
        r=normalize_menu({'date':'20261205','location':'everybodys-kitchen','meals':[{'name':'Brunch'}]},'evk','2026-12-05','brunch')
        self.assertEqual(r['status'],'missing')
    def test_wrong_hall(self):
        with self.assertRaises(ValueError): normalize_menu({'date':'20261205','location':'wrong'},'evk','2026-12-05','lunch')
    def test_failed_model_keeps_menus(self):
        self.engine.mode='live'; self.engine.menus=lambda d,m:demo_menus(d,m)
        self.engine.choice=lambda *args: (_ for _ in ()).throw(TimeoutError())
        r=self.engine.recommend(self.request)
        self.assertEqual(r['predictionStatus'],'unavailable'); self.assertEqual(len(r['menus']),3)
    def test_no_menus(self):
        self.engine.menus=lambda d,m:[]
        r=self.engine.recommend(self.request)
        self.assertEqual(r['probabilities'],{}); self.assertTrue(r['partial'])
    def test_meal_switch(self):
        a=self.engine.recommend(self.request)
        b=self.engine.recommend(dict(self.request,meal='dinner'))
        self.assertNotEqual(a['menus'],b['menus']); self.assertEqual(b['meal'],'dinner')
    def test_both_provider_envelopes(self):
        answer={'type':'choice','choice':'a','probabilities':{'a':1}}
        for name in ['cloudflare','jev']:
            with patch.dict(os.environ,{'DECISION_PROVIDER':name}):
                p=Provider(); raw={'answers':{'decision':answer},'model':'test'}
                if name=='cloudflare': raw={'success':True,'result':raw}
                self.assertEqual(p.unwrap(raw)[0],answer)
    def test_context_bounded(self):
        votes=[{'date':f'2026-11-{i:02}','hall':'evk','menus':demo_menus('2026-11-01','lunch')} for i in range(1,30)]
        self.assertEqual(len(profile_context({},votes,'2026-12-05')['earlierVotes']),5)

    def test_identical_menus_skip_model(self):
        menus=demo_menus('2026-12-05','lunch')
        for m in menus: m['stations']=copy.deepcopy(menus[0]['stations'])
        self.engine.mode='live'; self.engine.menus=lambda *args:menus
        with patch.object(self.engine,'choice',side_effect=AssertionError('Unnecessary model call')):
            r=self.engine.recommend(dict(self.request,profile={}))
        self.assertEqual(set(r['probabilities'].values()),{1/3})

    def test_confounded_followup_candidates(self):
        self.engine.mode='live'
        choices=[]
        def choose(state,instructions,options):
            choices.append(list(options))
            key='uncertain' if 'uncertain' in options else 'heat-only'
            return {'choice':key,'probabilities':{k:int(k==key) for k in options}},{}
        self.engine.choice=choose
        result=self.engine.onboarding({'answers':[{'pairID':'protein-or-heat','choice':'right'}]})
        self.assertEqual(set(choices[-1]),{'heat-only','protein-only'})
        self.assertEqual(result['pair']['id'],'heat-only')

if __name__=='__main__': unittest.main()
