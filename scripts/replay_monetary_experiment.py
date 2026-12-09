"""Reconstruct historical feature/revert behavior without credentials or model calls.

This is a new backend regression replay, not a recreated historical user study.
"""
import argparse
import io
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile

RUNNER = r'''
import copy,json,sys,tempfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path.cwd()/'backend'))
from core import Engine,demo_menus
cases=[]
for scenario in ['menu_failure','prediction_failure','normal_menu']:
 with tempfile.TemporaryDirectory() as logs:
  engine=Engine(mode='live',log_dir=logs)
  menus=demo_menus('2026-12-06','dinner')
  calls=[]
  def choice(state,instructions,options):
   calls.append('value' if '14' in options else 'preference')
   if scenario=='prediction_failure': raise TimeoutError('injected')
   if '14' in options:return {'choice':'14'},{}
   return {'choice':'evk','probabilities':{'evk':0.4,'parkside':0.35,'university-village':0.25}},{}
  engine.choice=choice
  if scenario=='menu_failure':
   def failed(*a,**k):raise TimeoutError('injected')
   engine.json_request=failed
  else:engine.menus=lambda date,meal:copy.deepcopy(menus)
  with patch('stories.photos_for_menu',return_value=[]):
   result=engine.recommend({'date':'2026-12-06','meal':'dinner','profile':{},'history':[]})
  intact=scenario=='menu_failure' or [m['stations'] for m in result['menus']]==[m['stations'] for m in menus]
  if scenario=='menu_failure':passed=not result['probabilities'] and all(m.get('fetchFailed') for m in result['menus'])
  elif scenario=='prediction_failure':passed=not result['probabilities'] and intact and all(m['status']=='available' for m in result['menus'])
  else:passed=intact and result['predictionStatus']=='ready' and abs(sum(result['probabilities'].values())-1)<0.001
  assert passed
  cases.append({'scenario':scenario,'backendCriteriaPass':passed,'preferenceCalls':calls.count('preference'),'valueCalls':calls.count('value'),
    'valueFieldsPresent':sum('restaurantValue' in m for m in result['menus']),
    'estimatedAmounts':[m.get('restaurantValue',{}).get('amount') if m.get('restaurantValue') else None for m in result['menus']]})
print(json.dumps(cases))
'''

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',required=True);args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    result={'method':'New deterministic backend replay; immediate injected exceptions; no fresh provider calls or UI testing.',
            'versions':{},'limitations':['Normal-case $14 is a fixed test double, not a new model price estimate.',
            'P1/P2 backend criteria are retested; full UI/timing criteria are not.',
            'Historical review was qualitative; no ground-truth price error or user-study score was measured.']}
    with tempfile.TemporaryDirectory() as tmp:
        for revision in ['3c43c79','35bbb28','0188a84']:
            path=Path(tmp)/revision;path.mkdir()
            archive=subprocess.check_output(['git','archive',revision],cwd=root)
            with tarfile.open(fileobj=io.BytesIO(archive)) as tar:tar.extractall(path,filter='data')
            output=subprocess.check_output(['python3','-c',RUNNER],cwd=path,text=True)
            result['versions'][revision]=json.loads(output)
    Path(args.output).parent.mkdir(parents=True,exist_ok=True)
    Path(args.output).write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))

if __name__=='__main__':main()
