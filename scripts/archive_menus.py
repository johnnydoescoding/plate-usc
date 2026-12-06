#!/usr/bin/env python3
"""Fetch a date window into a content-deduplicated SQLite menu archive."""
import argparse
import concurrent.futures
import datetime as dt
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from core import Engine, HALLS, MEALS, normalize_menu
from menu_archive import connect, save_menu, comparisons, DB
from zoneinfo import ZoneInfo

parser = argparse.ArgumentParser()
parser.add_argument('--days', type=int, default=30)
parser.add_argument('--through', default=(dt.datetime.now(ZoneInfo('America/Los_Angeles')).date()-dt.timedelta(days=1)).isoformat())
args = parser.parse_args()
if not 1 <= args.days <= 366: parser.error('Choose 1–366 days')
end = dt.date.fromisoformat(args.through)
dates = [(end-dt.timedelta(days=n)).isoformat() for n in range(args.days)]
engine = Engine(mode='live')
legacy = DB.parent / 'menu-history'

def fetch(task):
    date, hall = task
    try:
        path = legacy / f'{date}-{hall}.json'
        if path.exists(): raw = json.loads(path.read_text())
        else:
            y,m,d = date.split('-')
            raw = engine.json_request(f'https://hospitality.usc.edu/wp-json/hsp-api/v1/get-res-dining-menus/{hall}?y={y}&m={m}&d={d}', timeout=25)
        menus = [normalize_menu(raw,hall,date,meal) for meal in MEALS]
        if any(m['status']=='stale' for m in menus): raise ValueError('Stale response')
        return menus, None
    except Exception as exc: return [], {'date':date,'hall':hall,'error':type(exc).__name__}

errors = []; done = 0
with connect() as db, concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
    for menus, error in pool.map(fetch, [(d,h) for d in dates for h in HALLS]):
        if error: errors.append(error)
        for menu in menus: save_menu(db,menu)
        done += 1
        if done % 15 == 0: print(f'Processed {done}/{args.days*3} hall-days',flush=True)
    db.commit()
    summary = {'from':dates[-1], 'through':dates[0], 'hallDays':done, 'errors':errors,
               'uniqueMenus':db.execute('SELECT count(*) FROM menu_contents').fetchone()[0],
               'occurrences':db.execute('SELECT count(*) FROM menu_occurrences').fetchone()[0],
               'availableOccurrences':db.execute("SELECT count(*) FROM menu_occurrences WHERE status='available'").fetchone()[0]}
summary['uniqueComparisons'] = len(comparisons())
print(json.dumps(summary, indent=2))
(DB.parent / 'menu-archive-report.json').write_text(json.dumps(summary,indent=2))
if errors: sys.exit(1)
