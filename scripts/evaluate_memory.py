"""Compare equal probability, explicit-only, and earlier-vote context on blind choices.
Usage: python3 scripts/evaluate_memory.py /path/to/plate-feedback.json --output /path/to/report.json
Legacy exports only: current choices no longer save per-vote profiles.
Uses real provider calls. Only live votes with a saved profile and predictionSeen=false qualify.
"""
import argparse
import copy
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from config import load_env
from core import Engine
load_env()
p=argparse.ArgumentParser()
p.add_argument('export',type=Path)
p.add_argument('--output',type=Path,required=True)
p.add_argument('--from-date',required=True,help='First held-out date, YYYY-MM-DD; choose before examining results')
a=p.parse_args()
votes=sorted(json.loads(a.export.read_text())['votes'],key=lambda x:x['date'])
engine=Engine(mode='live')
rows=[]
for vote in votes:
    if vote['date']<a.from_date or vote.get('mode')!='live' or vote.get('predictionSeen') is not False or not vote.get('profile'):
        continue
    available=[m['id'] for m in vote['menus'] if m['status']=='available']
    if vote['hall'] not in available: continue
    engine.menus=lambda date,meal,vote=vote:copy.deepcopy(vote['menus'])
    explicit=dict(vote['profile'],inferences={})
    earlier=[v for v in votes if v['date']<vote['date'] and v.get('mode')=='live']
    distributions={'equal':{h:1/len(available) for h in available}}
    trace_ids={}
    for name,history in [('explicit',[]),('memory',earlier)]:
        r=engine.recommend({'date':vote['date'],'meal':vote['meal'],'profile':explicit,'history':history})
        if r['predictionStatus']=='ready': distributions[name]=r['probabilities']
        trace_ids[name]=r['traceID']
    scores={}
    for name,d in distributions.items():
        # Fractional credit for ties avoids arbitrary hall-order bias in the equal baseline.
        best=max(d.values()); winners=[h for h,v in d.items() if abs(v-best)<1e-9]
        scores[name]={'accuracy':1/len(winners) if vote['hall'] in winners else 0,
                      'brier':sum((prob-int(h==vote['hall']))**2 for h,prob in d.items())}
    rows.append({'date':vote['date'],'meal':vote['meal'],'chosen':vote['hall'],'probabilities':distributions,'scores':scores,'traceIDs':trace_ids})
# Paired comparison: only rows with all three predictions count toward aggregate scores.
complete=[r for r in rows if len(r['scores'])==3]
summary={name:{metric:sum(r['scores'][name][metric] for r in complete)/len(complete) for metric in ['accuracy','brier']} for name in ['equal','explicit','memory']} if complete else {}
a.output.parent.mkdir(parents=True,exist_ok=True)
a.output.write_text(json.dumps({'heldOutFrom':a.from_date,'eligibleCases':len(rows),'pairedCases':len(complete),'summary':summary,'cases':rows},indent=2))
print(f'Evaluated {len(complete)} paired held-out choices. Output saved; no accuracy claim is valid with zero cases.')
