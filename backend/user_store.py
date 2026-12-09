"""Private, installation-scoped history. Secrets are headers, never database IDs/logs."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
from contextlib import contextmanager

from core import HALLS, MEALS, profile_context


def identity(secret):
    if not isinstance(secret, str) or not re.fullmatch(r'[0-9a-fA-F]{64}', secret):
        raise PermissionError('A private user credential is required')
    return hashlib.sha256(secret.encode()).hexdigest()


class UserStore:
    def __init__(self, path=None):
        self.path = Path(path or os.environ.get('PLATE_USER_DB', Path(__file__).resolve().parents[1] / 'data/users.sqlite3'))

    @contextmanager
    def connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path, timeout=15)
        db.execute('PRAGMA foreign_keys=ON')
        db.executescript('''
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY, profile TEXT NOT NULL, progress TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS user_choices (
                user_id TEXT NOT NULL REFERENCES users(id), kind TEXT NOT NULL,
                choice_key TEXT NOT NULL, value TEXT NOT NULL,
                PRIMARY KEY(user_id, kind, choice_key));
        ''')
        try:
            with db:
                yield db
        finally:
            db.close()

    def read(self, secret):
        user = identity(secret)
        with self.connect() as db:
            row = db.execute('SELECT profile,progress FROM users WHERE id=?', (user,)).fetchone()
            if not row:
                return {'exists': False, 'data': None}
            values = db.execute('SELECT kind,value FROM user_choices WHERE user_id=? ORDER BY rowid', (user,)).fetchall()
        return {'exists': True, 'data': {
            'profile': json.loads(row[0]), 'progress': json.loads(row[1]),
            'votes': [json.loads(v) for kind, v in values if kind == 'daily'],
            'practiceChoices': [json.loads(v) for kind, v in values if kind == 'practice']}}

    def sync(self, secret, changes):
        user = identity(secret)
        if not isinstance(changes, dict) or set(changes) - {'profile', 'progress', 'votes', 'practiceChoices'}:
            raise ValueError('Invalid user changes')
        profile = changes.get('profile')
        if profile is not None:
            if not isinstance(profile, dict): raise ValueError('Invalid profile')
            # Preserve the existing privacy boundary even for a hand-written client.
            profile = {k: v for k, v in profile.items() if k in ('likes', 'dislikes', 'inferences', 'tastePreferences')}
            profile_context(profile, [], '9999-12-31')
        progress = changes.get('progress')
        if progress is not None:
            if not isinstance(progress, dict) or not isinstance(progress.get('tasteAnswers', []), list):
                raise ValueError('Invalid progress')
            progress = {k: v for k, v in progress.items() if k in ('tasteAnswers', 'onboarded', 'preferencesEntered')}
            progress['tasteAnswers'] = [{'questionID': a['questionID'], 'choice': 'skip' if a['questionID'] == 'ethnicity' else a['choice']}
                                        for a in progress.get('tasteAnswers', [])]
        rows = []
        for field, kind in [('votes', 'daily'), ('practiceChoices', 'practice')]:
            values = changes.get(field, [])
            if not isinstance(values, list): raise ValueError('Invalid choices')
            for vote in values:
                if not isinstance(vote, dict) or not isinstance(vote.get('id'), str) or not vote['id']:
                    raise ValueError('Invalid choice')
                dt.date.fromisoformat(vote['date'])
                if vote['meal'] not in MEALS or vote['hall'] not in (*HALLS, *(['none'] if kind == 'practice' else [])):
                    raise ValueError('Invalid hall or meal')
                menus = vote.get('menus')
                if not isinstance(menus, list) or not menus or len({m['id'] for m in menus}) != len(menus):
                    raise ValueError('Invalid menu snapshots')
                if any(m['id'] not in HALLS or m['date'] != vote['date'] or m['meal'] != vote['meal'] for m in menus):
                    raise ValueError('Menu snapshot does not match choice')
                # Keep display snapshots intact; model filtering still happens in core.
                value = {k: v for k, v in vote.items() if k in ('id', 'date', 'meal', 'hall', 'menus', 'traceID', 'mode', 'predictionSeen', 'savedProbability')}
                value['source'] = 'historical-comparison' if kind == 'practice' else 'daily-choice'
                profile_context({}, [value], '9999-12-31')
                rows.append((user, kind, vote['date'] if kind == 'daily' else vote['id'], json.dumps(value, allow_nan=False)))
        with self.connect() as db:
            db.execute('INSERT OR IGNORE INTO users VALUES (?,?,?)', (user, '{}', '{}'))
            if profile is not None: db.execute('UPDATE users SET profile=? WHERE id=?', (json.dumps(profile, allow_nan=False), user))
            if progress is not None: db.execute('UPDATE users SET progress=? WHERE id=?', (json.dumps(progress, allow_nan=False), user))
            db.executemany('INSERT INTO user_choices VALUES (?,?,?,?) ON CONFLICT(user_id,kind,choice_key) DO UPDATE SET value=excluded.value', rows)
        return {'ok': True}

    def recommendation_request(self, secret, request):
        stored = self.read(secret)
        if not stored['exists']:
            raise LookupError('Sync your saved choices before requesting predictions.')
        data = stored['data']
        return {'date': request['date'], 'meal': request['meal'], 'profile': data['profile'],
                'history': data['votes'] + data['practiceChoices']}
