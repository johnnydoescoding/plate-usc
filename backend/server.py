"""Local-development backend. No third-party Python dependencies."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import argparse
import hmac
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
        self.reply(404, {"error": "Not found"})

    def do_POST(self):
        token = os.environ.get("PLATE_ACCESS_TOKEN", "")
        if token and not hmac.compare_digest(self.headers.get("Authorization", ""), "Bearer " + token):
            return self.reply(401, {"error": "Set the matching backend access token in Plate Settings."})
        if self.path not in ("/recommend", "/onboarding", "/taste-onboarding", "/meal-availability"):
            return self.reply(404, {"error": "Not found"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 500_000:
                return self.reply(413, {"error": "Request body must be between 1 and 500000 bytes"})
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError("Expected an object")
            if self.path == "/meal-availability":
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
