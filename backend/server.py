"""Local-development backend. No third-party Python dependencies."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import argparse
import hmac
import re
from config import load_env
from core import Engine
from taste import onboarding as taste_onboarding

load_env()
engine = Engine()

class Handler(BaseHTTPRequestHandler):
    def reply(self, code, value):
        body = json.dumps(value, allow_nan=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            return self.reply(200, {"status": "ok", "mode": engine.mode, "provider": engine.provider.name,
                                    "modelConfigured": engine.provider.configured})
        if self.path.startswith('/special-images/'):
            token = os.environ.get('PLATE_ACCESS_TOKEN', '')
            if token and not hmac.compare_digest(self.headers.get('Authorization', ''), 'Bearer ' + token):
                return self.reply(401, {'error': 'Access token required'})
            from special_images import image_bytes
            try:
                body = image_bytes(engine, self.path[len('/special-images/'):])
            except FileNotFoundError:
                return self.reply(404, {'error': 'Not found'})
            except Exception:
                return self.reply(503, {'error': 'Image temporarily unavailable'})
            self.send_response(200)
            self.send_header('Content-Type', 'image/jpeg')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'private, max-age=86400')
            self.end_headers(); self.wfile.write(body)
            return
        if self.path.startswith('/story-images/'):
            token = os.environ.get('PLATE_ACCESS_TOKEN', '')
            if token and not hmac.compare_digest(self.headers.get('Authorization', ''), 'Bearer ' + token):
                return self.reply(401, {'error': 'Access token required'})
            name = self.path[len('/story-images/'):]
            if not re.fullmatch(r'[a-f0-9]{64}\.(png|jpg)', name): return self.reply(404, {'error': 'Not found'})
            from stories import LIBRARY, read_record
            try:
                record = read_record(name.split('.')[0])
                if record.get('status') != 'approved' or record.get('image') != name:
                    return self.reply(404, {'error': 'Not found'})
                body = (LIBRARY / 'images' / name).read_bytes()
            except (OSError, ValueError): return self.reply(404, {'error': 'Not found'})
            self.send_response(200)
            self.send_header('Content-Type', 'image/png' if name.endswith('.png') else 'image/jpeg')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'private, max-age=300')
            self.end_headers(); self.wfile.write(body)
            return
        self.reply(404, {"error": "Not found"})

    def do_POST(self):
        token = os.environ.get("PLATE_ACCESS_TOKEN", "")
        if token and not hmac.compare_digest(self.headers.get("Authorization", ""), "Bearer " + token):
            return self.reply(401, {"error": "Set the matching backend access token in Plate Settings."})
        if self.path not in ("/recommend", "/onboarding", "/taste-onboarding", "/meal-availability", "/menu-photo", "/saved-probability", "/menu-comparison"):
            return self.reply(404, {"error": "Not found"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or (self.path != "/recommend" and length > 500_000):
                return self.reply(413, {"error": "Request body is empty or exceeds this endpoint’s size limit"})
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError("Expected an object")
            if self.path == "/menu-comparison":
                from menu_archive import next_comparison
                result = next_comparison(engine, body)
            elif self.path == "/saved-probability":
                result = engine.saved_probability(body)
            elif self.path == "/menu-photo":
                from special_images import photo_for_menu
                from core import HALLS
                menu = body.get('menu')
                if not isinstance(menu, dict) or menu.get('id') not in HALLS or not isinstance(menu.get('stations'), list):
                    raise ValueError('Invalid saved menu')
                result = {'photos': photo_for_menu(engine, menu)}
            elif self.path == "/meal-availability":
                result = engine.meal_availability(body)
            elif self.path == "/taste-onboarding":
                result = taste_onboarding(engine, body)
            else:
                result = engine.recommend(body) if self.path == "/recommend" else engine.onboarding(body)
            self.reply(200, result)
        except (ValueError, KeyError, TypeError, AttributeError):
            self.reply(400, {"error": "Invalid request or model response. Check backend configuration; onboarding can be skipped."})
        except Exception:
            self.reply(503, {"error": "Service unavailable. Try again, or skip onboarding."})

    def log_message(self, fmt, *args):
        pass  # Structured traces contain the useful evidence, never headers.

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--lan", action="store_true", help="Allow a phone on the local network; requires PLATE_ACCESS_TOKEN")
    args = parser.parse_args()
    if args.lan and not os.environ.get("PLATE_ACCESS_TOKEN"):
        parser.error("Set PLATE_ACCESS_TOKEN in .env before using --lan")
    host = "0.0.0.0" if args.lan else "127.0.0.1"
    port = int(os.environ.get("PORT", "8765"))
    print(f"Plate backend: port {port} | {engine.mode} | {engine.provider.name} | {'LAN' if args.lan else 'loopback'}", flush=True)
    ThreadingHTTPServer((host, port), Handler).serve_forever()
