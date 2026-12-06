"""Content-deduplicated SQLite archive and historical onboarding comparisons."""
import hashlib
import json
from pathlib import Path
import sqlite3

DB = Path(__file__).resolve().parents[1] / 'data/menus.sqlite3'


def connect(path=DB):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.execute('PRAGMA foreign_keys=ON')
    db.executescript('''
        CREATE TABLE IF NOT EXISTS menu_contents (
            id TEXT PRIMARY KEY, stations_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS menu_occurrences (
            date TEXT NOT NULL, hall TEXT NOT NULL, meal TEXT NOT NULL,
            content_id TEXT REFERENCES menu_contents(id), status TEXT NOT NULL,
            PRIMARY KEY(date, hall, meal)
        );
    ''')
    return db


def content_key(stations):
    # Ordering/whitespace/capitalization differences do not duplicate the same menu.
    canonical = sorted((s.get('name', '').strip().casefold(), sorted(
        (i['name'].strip().casefold(), sorted(x.strip().casefold() for x in i.get('labels', [])))
        for i in s.get('items', []))) for s in stations)
    return hashlib.sha256(json.dumps(canonical, ensure_ascii=False).encode()).hexdigest()


def save_menu(db, menu):
    key = content_key(menu['stations']) if menu['status'] == 'available' else None
    if key:
        db.execute('INSERT OR IGNORE INTO menu_contents VALUES (?,?)',
                   (key, json.dumps(menu['stations'], ensure_ascii=False)))
    db.execute('INSERT OR REPLACE INTO menu_occurrences VALUES (?,?,?,?,?)',
               (menu['date'], menu['id'], menu['meal'], key, menu['status']))


def comparisons(path=DB):
    from core import HALLS
    if not Path(path).exists(): return []
    with connect(path) as db:
        rows = db.execute('''SELECT o.date,o.hall,o.meal,o.content_id,c.stations_json
            FROM menu_occurrences o JOIN menu_contents c ON c.id=o.content_id
            WHERE o.status='available' ORDER BY o.date DESC,o.meal,o.hall''').fetchall()
    groups = {}
    for date, hall, meal, key, stations in rows:
        if hall not in HALLS: continue
        groups.setdefault((date, meal), []).append((key, {'id': hall, 'name': HALLS[hall][0],
            'date': date, 'meal': meal, 'status': 'available', 'message': '', 'stations': json.loads(stations)}))
    result = []; seen = set()
    for (date, meal), options in groups.items():
        # Repeat lineups, even if halls swap, should not consume another onboarding step.
        keys = sorted(key for key, _ in options)
        if len(options) != 3 or len(set(keys)) < 2: continue
        signature = hashlib.sha256(json.dumps([meal, keys]).encode()).hexdigest()
        if signature in seen: continue
        seen.add(signature)
        result.append({'id': signature, 'date': date, 'meal': meal, 'menus': [menu for _, menu in options]})
    # Alternate categories rather than asking ten consecutive breakfasts.
    categories = {meal: [c for c in result if c['meal'] == meal] for meal in ('dinner','lunch','brunch','breakfast')}
    ordered = []
    while any(categories.values()):
        for entries in categories.values():
            if entries: ordered.append(entries.pop(0))
    return ordered


def next_comparison(engine, request, path=DB):
    answered = request.get('answeredIDs', [])
    if not isinstance(answered, list) or any(not isinstance(x, str) for x in answered):
        raise ValueError('Invalid comparison history')
    choices = comparisons(path)
    next_item = next((c for c in choices if c['id'] not in set(answered)), None)
    if next_item:
        from special_images import photo_for_menu
        for menu in next_item['menus']:
            try: menu['storyPhotos'] = photo_for_menu(engine, menu)
            except Exception: menu['storyPhotos'] = []
    return {'comparison': next_item, 'availableCount': len(choices), 'target': 10}
