"""Content-deduplicated SQLite archive and historical onboarding comparisons."""
import hashlib
import json
from pathlib import Path
import sqlite3

DB = Path(__file__).resolve().parents[1] / 'data/menus.sqlite3'


def connect(path=DB):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.execute('PRAGMA foreign_keys=ON')
    try:
        legacy = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='menu_occurrences'").fetchone()
        if legacy:
            backup = path.with_suffix('.pre-days.sqlite3')
            if not backup.exists():
                with sqlite3.connect(backup) as target: db.backup(target)
        db.executescript("""
            BEGIN IMMEDIATE;
            CREATE TABLE IF NOT EXISTS menu_contents (
                id TEXT PRIMARY KEY, stations_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS days (
                date TEXT PRIMARY KEY
            );
            CREATE TABLE IF NOT EXISTS meal_periods (
                id INTEGER PRIMARY KEY,
                day_date TEXT NOT NULL REFERENCES days(date),
                category TEXT NOT NULL CHECK(category IN ('breakfast','brunch','lunch','dinner')),
                UNIQUE(day_date,category)
            );
            CREATE TABLE IF NOT EXISTS meal_options (
                meal_period_id INTEGER NOT NULL REFERENCES meal_periods(id),
                hall TEXT NOT NULL CHECK(hall IN ('evk','parkside','university-village')),
                content_id TEXT REFERENCES menu_contents(id),
                status TEXT NOT NULL CHECK(status IN ('available','missing','stale')),
                CHECK((status='available' AND content_id IS NOT NULL) OR
                      (status!='available' AND content_id IS NULL)),
                PRIMARY KEY(meal_period_id,hall)
            );
        """)
        if legacy:
            db.execute('INSERT OR IGNORE INTO days SELECT DISTINCT date FROM menu_occurrences')
            db.execute('INSERT OR IGNORE INTO meal_periods(day_date,category) SELECT DISTINCT date,meal FROM menu_occurrences')
            db.execute("""INSERT INTO meal_options
                SELECT p.id,o.hall,o.content_id,o.status FROM menu_occurrences o
                JOIN meal_periods p ON p.day_date=o.date AND p.category=o.meal""")
            db.execute('DROP TABLE menu_occurrences')
        db.commit()
        return db
    except Exception:
        db.rollback(); db.close()
        raise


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
    db.execute('INSERT OR IGNORE INTO days VALUES (?)', (menu['date'],))
    db.execute('INSERT OR IGNORE INTO meal_periods(day_date,category) VALUES (?,?)',
               (menu['date'], menu['meal']))
    period = db.execute('SELECT id FROM meal_periods WHERE day_date=? AND category=?',
                        (menu['date'], menu['meal'])).fetchone()[0]
    db.execute("""INSERT INTO meal_options VALUES (?,?,?,?)
        ON CONFLICT(meal_period_id,hall) DO UPDATE SET content_id=excluded.content_id,status=excluded.status""",
        (period, menu['id'], key, menu['status']))


def comparisons(path=DB):
    from core import HALLS
    if not Path(path).exists(): return []
    with connect(path) as db:
        rows = db.execute('''SELECT p.day_date,o.hall,p.category,o.content_id,c.stations_json
            FROM meal_options o JOIN meal_periods p ON p.id=o.meal_period_id
            JOIN menu_contents c ON c.id=o.content_id
            WHERE o.status='available' ORDER BY p.day_date DESC,p.category,o.hall''').fetchall()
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
