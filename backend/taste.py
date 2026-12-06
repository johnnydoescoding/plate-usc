"""Short, bounded onboarding questions; exact answers are explicit preferences."""
import concurrent.futures
import datetime as dt
import json
from pathlib import Path

QUESTIONS = [
    {"id":"spice", "title":"How much spice do you like?", "options":[
        {"id":"mild","label":"Mild"}, {"id":"medium","label":"Some heat"}, {"id":"hot","label":"Very spicy"}]},
    {"id":"seafood", "title":"How do you feel about seafood?", "options":[
        {"id":"yes","label":"Love it"}, {"id":"sometimes","label":"Sometimes"}, {"id":"no","label":"Avoid it"}]},
    {"id":"protein", "title":"What kind of main dish do you prefer?", "options":[
        {"id":"meat","label":"Meat"}, {"id":"plant","label":"Plant-based"}, {"id":"either","label":"Either"}]},
    {"id":"ethnicity", "title":"What is your ethnicity?", "inputType":"text", "optional":True, "options":[]},
    {"id":"preparation", "title":"How do you prefer your food cooked?", "options":[
        {"id":"crispy","label":"Crispy and fried"}, {"id":"grilled","label":"Grilled or roasted"}, {"id":"either","label":"Either"}]},
]
BY_ID = {q['id']:q for q in QUESTIONS}

def descriptions(preferences):
    if not isinstance(preferences,dict): raise ValueError('Invalid taste preferences')
    result=[]
    for key,value in preferences.items():
        if key not in BY_ID: continue
        q=BY_ID[key]
        option=next((o for o in q['options'] if o['id']==value),None)
        if option: result.append({'question':q['title'],'answer':option['label']})
    return result

def history(engine, today):
    """Use the preceding seven campus dates, across all meal periods; never invent history."""
    from core import HALLS, MEALS, normalize_menu
    day=dt.date.fromisoformat(today)
    dates=[(day-dt.timedelta(days=i)).isoformat() for i in range(1,8)]
    archive=Path(__file__).resolve().parents[1]/'data/menu-history'
    def one(task):
        date,hall=task
        y,m,d=date.split('-'); path=archive/f'{date}-{hall}.json'
        try:
            if path.exists(): raw=json.loads(path.read_text())
            else:
                raw=engine.cached((hall,date),lambda:engine.json_request(
                    f'https://hospitality.usc.edu/wp-json/hsp-api/v1/get-res-dining-menus/{hall}?y={y}&m={m}&d={d}', timeout=8))
            menus=[normalize_menu(raw,hall,date,meal) for meal in MEALS]
            valid=[m for m in menus if m['status']=='available']
            if valid and not path.exists():
                archive.mkdir(parents=True,exist_ok=True)
                # Unique temporary file prevents concurrent first-visit writes from colliding.
                import uuid
                temp=path.with_suffix('.'+str(uuid.uuid4())+'.tmp')
                temp.write_text(json.dumps(raw)); temp.replace(path)
            names=sorted({i['name'] for m in valid for s in m['stations'] for i in s['items']})
            return {'date':date,'hall':hall,'dishes':names[:45]} if names else None
        except Exception:
            return None
    with concurrent.futures.ThreadPoolExecutor(max_workers=7) as pool:
        snapshots=[x for x in pool.map(one,[(d,h) for d in dates for h in HALLS]) if x]
    return {'from':dates[-1],'through':dates[0],'snapshotCount':len(snapshots),'expectedSnapshots':21,
            'snapshots':snapshots,'status':'available' if snapshots else 'unavailable'}

def onboarding(engine, request):
    import time
    started = time.monotonic()
    answers = request.get('answers', [])
    if not isinstance(answers, list) or len(answers) > 5: raise ValueError('At most five answers')
    tastes = {}
    for index, answer in enumerate(answers):
        question = QUESTIONS[index]
        choice = answer.get('choice')
        if answer.get('questionID') != question['id']: raise ValueError('Unexpected question order')
        if question['id'] == 'ethnicity':
            if choice != 'skip': raise ValueError('Ethnicity text stays on the device')
        else:
            if choice not in [option['id'] for option in question['options']]: raise ValueError('Invalid answer')
            tastes[question['id']] = choice
    done = len(answers) == 5
    result = {'question': None if done else QUESTIONS[len(answers)], 'tastePreferences': tastes,
              'done': done, 'mode': engine.mode, 'selectionSource': 'fixed', 'historyStatus': 'not-needed'}
    # Only explicit food answers enter logs or model context.
    result['traceID'] = engine.trace('taste-onboarding', {'answers': answers}, result.copy(), started)
    return result
