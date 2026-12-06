import json
import os
import sys
import threading
import unittest
import urllib.request
import urllib.error
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from server import Handler, ThreadingHTTPServer

class MenuPhotoTests(unittest.TestCase):
    def test_saved_snapshot_lookup_and_auth(self):
        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        menu = {'id': 'evk', 'status': 'available', 'date': '2026-08-17', 'meal': 'dinner',
                'stations': [{'name':'Hot Line', 'items':[{'name':'RICE BOWL BAR'}, {'name':'Rice'}]}]}
        url = f'http://127.0.0.1:{server.server_port}/menu-photo'
        def request(body, token='test-token'):
            return urllib.request.Request(url, json.dumps(body).encode(),
                {'Authorization':'Bearer '+token, 'Content-Type':'application/json'})
        with patch.dict(os.environ, {'PLATE_ACCESS_TOKEN':'test-token'}), patch('special_images.photo_for_menu', return_value=[{'image':'saved.jpg'}]) as lookup:
            with self.assertRaises(urllib.error.HTTPError) as err:
                urllib.request.urlopen(request({'menu':menu}, 'wrong'))
            self.assertEqual(err.exception.code, 401)
            lookup.assert_not_called()
            with urllib.request.urlopen(request({'menu':menu})) as response:
                self.assertEqual(json.load(response), {'photos':[{'image':'saved.jpg'}]})
            self.assertEqual(lookup.call_args.args[1], menu)
            with self.assertRaises(urllib.error.HTTPError) as err:
                urllib.request.urlopen(request({'menu': {'id':'bad', 'stations':[]}}))
            self.assertEqual(err.exception.code, 400)
