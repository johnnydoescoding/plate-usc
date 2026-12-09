import copy
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request
import urllib.error
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from user_store import UserStore
from core import demo_menus, profile_context
import server

class RemoteHistoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'users.sqlite3'; self.store = UserStore(self.path)
        self.secret = 'a' * 64
        self.vote = {'id': 'one', 'date': '2026-12-05', 'meal': 'lunch', 'hall': 'evk',
                     'menus': demo_menus('2026-12-05', 'lunch'), 'traceID': 'test', 'mode': 'demo'}
        self.data = {'profile': {'likes': ['chicken'], 'dislikes': [], 'inferences': {}, 'ethnicity': 'must-not-store'},
                     'progress': {'tasteAnswers': [{'questionID': 'ethnicity', 'choice': 'must-not-store'}], 'onboarded': True, 'preferencesEntered': True},
                     'votes': [self.vote], 'practiceChoices': []}

    def test_persistence_context_equivalence_and_privacy(self):
        self.store.sync(self.secret, self.data)
        restored = UserStore(self.path).read(self.secret)['data']
        request = self.store.recommendation_request(self.secret, {'date': '2026-12-08', 'meal': 'dinner'})
        self.assertEqual(profile_context(self.data['profile'], [self.vote], '2026-12-08'),
                         profile_context(request['profile'], request['history'], '2026-12-08'))
        self.assertNotIn('ethnicity', restored['profile'])
        self.assertNotIn('must-not-store', self.path.read_bytes().decode(errors='ignore'))
        self.assertNotIn(self.secret, self.path.read_bytes().decode(errors='ignore'))
        self.assertFalse(self.store.read('b' * 64)['exists'])
        with self.assertRaises(PermissionError): self.store.read('bad')

    def test_retry_replacement_neither_and_transaction(self):
        self.store.sync(self.secret, self.data); self.store.sync(self.secret, self.data)
        changed = dict(self.vote, id='different-id', hall='parkside')
        practice = dict(self.vote, id='comparison', hall='none')
        self.store.sync(self.secret, {'votes': [changed], 'practiceChoices': [practice]})
        result = self.store.read(self.secret)['data']
        self.assertEqual(len(result['votes']), 1); self.assertEqual(result['votes'][0]['hall'], 'parkside')
        self.assertEqual(result['practiceChoices'][0]['hall'], 'none')
        broken = copy.deepcopy(changed); broken['menus'][0]['meal'] = 'dinner'
        with self.assertRaises(ValueError): self.store.sync(self.secret, {'profile': {'likes': ['bad']}, 'votes': [broken]})
        self.assertEqual(self.store.read(self.secret)['data'], result)

    def test_http_small_request_auth_isolation_and_stored_context(self):
        http = server.ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        threading.Thread(target=http.serve_forever, daemon=True).start()
        self.addCleanup(http.server_close); self.addCleanup(http.shutdown)
        def call(route, body, secret=self.secret, access='test'):
            req = urllib.request.Request(f'http://127.0.0.1:{http.server_port}'+route, json.dumps(body).encode(),
                {'Content-Type': 'application/json', 'Authorization': 'Bearer '+access, 'X-Plate-User-Token': secret})
            with urllib.request.urlopen(req) as r: return json.load(r)
        with patch.object(server, 'users', self.store), patch.dict(os.environ, {'PLATE_ACCESS_TOKEN': 'test'}), \
             patch.object(server.engine, 'recommend', return_value={'checked': True}) as prediction:
            for secret, access in [('', 'test'), (self.secret, 'wrong')]:
                with self.assertRaises(urllib.error.HTTPError) as err: call('/user/state', {}, secret, access)
                self.assertEqual(err.exception.code, 401)
            call('/user/sync', self.data)
            self.assertTrue(call('/user/state', {})['exists'])
            self.assertFalse(call('/user/state', {}, 'b'*64)['exists'])
            target = {'date': '2026-12-08', 'meal': 'lunch'}
            self.assertEqual(call('/recommend', target), {'checked': True})
            resolved = prediction.call_args.args[0]
            self.assertEqual(len(resolved['history']), 1)
            self.assertEqual(resolved['history'][0]['menus'], self.vote['menus'])
            with self.assertRaises(urllib.error.HTTPError) as err: call('/recommend', target, 'b'*64)
            self.assertEqual(err.exception.code, 409)
