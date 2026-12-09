"""Controlled transport experiment, using local state/trace inputs; publishes counts only.

No external model calls: replay one recorded model result so both paths have
identical menus/output. Timing measures local HTTP + storage, not live inference.
"""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import statistics
import sys
import tempfile
import threading
import time
import urllib.request
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from core import Engine, profile_context
from user_store import UserStore
import server


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--state', required=True)
    parser.add_argument('--trace', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    state = json.loads(Path(args.state).read_text())
    trace = json.loads(Path(args.trace).read_text())
    profile = dict(state['profile']); profile.pop('ethnicity', None)
    target = {k: trace['result'][k] for k in ('date', 'meal')}
    before = dict(target, profile=profile, history=state['votes'] + state.get('practiceChoices', []))
    migration = {'profile': profile, 'votes': state['votes'], 'practiceChoices': state.get('practiceChoices', []),
                 'progress': {'tasteAnswers': state.get('tasteAnswers', []), 'onboarded': state['onboarded'], 'preferencesEntered': state['preferencesEntered']}}
    encode = lambda v: json.dumps(v, separators=(',', ':'), ensure_ascii=False).encode()
    secret = 'a' * 64  # disposable test identity, never used by the app
    with tempfile.TemporaryDirectory() as directory:
        store = UserStore(Path(directory) / 'users.sqlite3')
        engine = Engine(mode='live', log_dir=Path(directory) / 'logs')
        engine.menus = lambda date, meal: copy.deepcopy(trace['result']['menus'])
        captured = []
        def choice(context, instructions, options):
            captured.append(context)
            return {'probabilities': trace['result']['probabilities']}, {'experiment': 'recorded-output-replay'}
        engine.choice = choice
        http = server.ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        threading.Thread(target=http.serve_forever, daemon=True).start()
        def request(route, data):
            body = encode(data)
            req = urllib.request.Request(f'http://127.0.0.1:{http.server_port}'+route, body,
                {'Content-Type': 'application/json', 'X-Plate-User-Token': secret})
            started = time.perf_counter()
            with urllib.request.urlopen(req) as response: result = json.load(response)
            return result, (time.perf_counter() - started) * 1000
        try:
            with patch.object(server, 'users', store), patch.object(server, 'engine', engine), \
                 patch.dict(os.environ, {'PLATE_ACCESS_TOKEN': ''}), patch('special_images.photo_for_menu', return_value=[]):
                _, migration_ms = request('/user/sync', migration)
                samples = {'before': [], 'after': []}
                for i in range(20):
                    order = [('before', before), ('after', target)]
                    if i % 2: order.reverse()
                    for name, body in order:
                        result, elapsed = request('/recommend', body)
                        assert result['predictionStatus'] == 'ready'
                        assert result['probabilities'] == trace['result']['probabilities']
                        samples[name].append(elapsed)
                # Semantic equality ignores dictionary/answer ordering; no history loss.
                reference = captured[0]
                assert all(c == reference for c in captured)
                restored = UserStore(store.path).recommendation_request(secret, target)
                assert profile_context(restored['profile'], restored['history'], target['date']) == reference['profile']
                assert not store.read('b'*64)['exists']
                result = {
                    'experiment': 'Remote user history', 'baselineCommit': 'ec5713908118c0d4d8a0a2cc6b9c7deacc8642c2',
                    'sourceTrace': trace['id'], 'mode': 'controlled local HTTP; recorded menus and model output; no new provider calls',
                    'serialization': 'compact UTF-8 JSON; request-body bytes only, excludes headers/TLS',
                    'beforeRequestBytes': len(encode(before)), 'afterRequestBytes': len(encode(target)),
                    'reductionPercent': round(100 * (1-len(encode(target))/len(encode(before))), 4),
                    'oneTimeMigrationBytes': len(encode(migration)), 'oneTimeMigrationMs': round(migration_ms, 3),
                    'runsPerVariant': 20, 'medianLocalRoundTripMs': {k: round(statistics.median(v), 3) for k,v in samples.items()},
                    'all40ResultsValid': True, 'all40ModelInputsIdentical': True, 'historyCount': len(reference['profile']['earlierVotes']),
                    'survivesReopeningDatabase': True, 'otherUserCannotReadHistory': True,
                    'modelInputTokenSavings': 0,
                    'limitations': ['Migration and changed-choice uploads still carry snapshots.', 'Local replay timings do not measure internet or live-model latency.', 'No cross-device login or recovery UI; installation credential is in Keychain.', 'No accuracy improvement claimed.']}
                Path(args.output).parent.mkdir(parents=True, exist_ok=True)
                Path(args.output).write_text(json.dumps(result, indent=2)+'\n')
                print(json.dumps(result, indent=2))
        finally:
            http.shutdown(); http.server_close()


if __name__ == '__main__': main()
