"""The web server of Kwesto. Python standard library only, no packages needed.

Start (locally, to try it out):
    KW_PASSWORD=test KW_COOKIE_SECURE=0 python3 app/server.py
Then in the browser: http://localhost:8080

What this file does:
  1. Serve the files from static/ (the app in the browser)
  2. Provide the API under /api/... (JSON in, JSON out)
  3. Check the login (password cookie for the app, token for Home Assistant)
The game rules live in game.py.

Settings via environment variables:
  KW_PASSWORD       password for the app (required)
  KW_HA_TOKEN       token for Home Assistant (empty = HA API off)
  KW_DATA           folder for the database (default: data)
  KW_PORT           port (default: 8080)
  KW_COOKIE_SECURE  1 = cookie only over HTTPS (default), 0 for local tests

Errors are sent as {"error": key, "params": {...}}. The app translates the key
(see static/i18n.js), so the server itself stays free of any language.
"""
import hashlib
import hmac
import json
import mimetypes
import os
import re
import secrets
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import db as database
import game
import rhythm

DATA = Path(os.environ.get("KW_DATA", "data"))
PASSWORD = os.environ.get("KW_PASSWORD", "")
HA_TOKEN = os.environ.get("KW_HA_TOKEN", "")
PORT = int(os.environ.get("KW_PORT", "8080"))
COOKIE_SECURE = os.environ.get("KW_COOKIE_SECURE", "1") == "1"
STATIC = (Path(__file__).parent / "static").resolve()
SESSION_SECONDS = 90 * 24 * 3600   # stay logged in for 90 days

DATA.mkdir(parents=True, exist_ok=True)
DB = database.connect(DATA / "kwesto.db")
LOCK = threading.Lock()            # only one request at a time touches the database

# Secret key for signing the login cookies. Created once and stored.
_key_file = DATA / "session_key"
if not _key_file.exists():
    _key_file.write_text(secrets.token_hex(32))
    _key_file.chmod(0o600)
KEY = _key_file.read_text().strip().encode()

mimetypes.add_type("application/manifest+json", ".webmanifest")
mimetypes.add_type("text/javascript", ".js")


# ---------------------------------------------------------------------------
# Login
# ---------------------------------------------------------------------------
def create_session():
    expires = str(int(time.time()) + SESSION_SECONDS)
    signature = hmac.new(KEY, expires.encode(), hashlib.sha256).hexdigest()
    return f"{expires}.{signature}"


def session_valid(value):
    try:
        expires, signature = value.split(".", 1)
        correct = hmac.new(KEY, expires.encode(), hashlib.sha256).hexdigest()
        return hmac.compare_digest(signature, correct) and int(expires) > time.time()
    except (ValueError, AttributeError):
        return False


# ---------------------------------------------------------------------------
# API: every function gets (db, now, data, groups) and returns a dictionary.
# data = JSON from the request, groups = parts of the address (e.g. the quest id)
# ---------------------------------------------------------------------------
def api_state(db, now, data, g):
    return game.state(db, now)


def api_battle(db, now, data, g):
    return {"battle": game.battle_view(db, now)}


def api_battle_turn(db, now, data, g):
    return game.battle_turn(db, now, data.get("action"), data.get("quality", 0), data.get("item"))


def api_quest_new(db, now, data, g, source="app"):
    new_id = game.add_quest(db, now, data.get("title"), data.get("kind", "todo"), data.get("weight", 2),
                            data.get("rhythm") or "* * *", data.get("due"), source, data.get("start"))
    return {"id": new_id}


def api_rhythm(db, now, data, g):
    """Preview for the form: is the expression valid, when are the next dates?"""
    start = data.get("start") or game.game_day(now).isoformat()
    try:
        dates = rhythm.upcoming(data.get("expression", ""), datetime.fromisoformat(start).date())
    except rhythm.RhythmError as e:
        return {"valid": False, "error": e.key, "params": e.params}
    return {"valid": True, "parts": rhythm.describe(data["expression"]),
            "upcoming": [d.isoformat() for d in dates]}


def api_check(db, now, data, g):
    return {"messages": game.check_quest(db, now, int(g[0]))}


def api_delete(db, now, data, g):
    game.delete_quest(db, now, int(g[0]))
    return {}


def api_close_day(db, now, data, g):
    game.close_day(db, now)
    return {}


def api_item_use(db, now, data, g):
    return {"messages": [game.use_item(db, now, int(g[0]))]}


def api_item_equip(db, now, data, g):
    game.equip(db, now, int(g[0]))
    return {}


def api_shop_buy(db, now, data, g):
    game.buy(db, now, g[0])
    return {}


def api_reward_new(db, now, data, g):
    game.add_reward(db, data.get("title"), data.get("price"))
    return {}


def api_reward_buy(db, now, data, g):
    game.buy_reward(db, now, int(g[0]))
    return {}


def api_reward_delete(db, now, data, g):
    db.execute("DELETE FROM rewards WHERE id = ?", (int(g[0]),))
    db.commit()
    return {}


def api_pause(db, now, data, g):
    game.set_pause(db, now, data.get("day", ""), bool(data.get("on", True)))
    return {}


def api_pet_name(db, now, data, g):
    game.rename_pet(db, data.get("name"))
    return {}


def api_ha_status(db, now, data, g):
    return game.ha_status(db, now)


def api_ha_quest(db, now, data, g):
    return api_quest_new(db, now, data, g, source="ha")


def api_ha_complete(db, now, data, g):
    return {"messages": game.ha_complete(db, now, data.get("id"), data.get("title"))}


# (method, address as a regular expression, function, who may call it: "app" or "ha")
ROUTES = [
    ("GET", r"/api/state", api_state, "app"),
    ("GET", r"/api/battle", api_battle, "app"),
    ("POST", r"/api/battle/turn", api_battle_turn, "app"),
    ("POST", r"/api/quests", api_quest_new, "app"),
    ("POST", r"/api/rhythm", api_rhythm, "app"),
    ("POST", r"/api/quests/(\d+)/check", api_check, "app"),
    ("POST", r"/api/quests/(\d+)/delete", api_delete, "app"),
    ("POST", r"/api/close-day", api_close_day, "app"),
    ("POST", r"/api/items/(\d+)/use", api_item_use, "app"),
    ("POST", r"/api/items/(\d+)/equip", api_item_equip, "app"),
    ("POST", r"/api/shop/(\w+)/buy", api_shop_buy, "app"),
    ("POST", r"/api/rewards", api_reward_new, "app"),
    ("POST", r"/api/rewards/(\d+)/buy", api_reward_buy, "app"),
    ("POST", r"/api/rewards/(\d+)/delete", api_reward_delete, "app"),
    ("POST", r"/api/pauses", api_pause, "app"),
    ("POST", r"/api/pet/name", api_pet_name, "app"),
    ("GET", r"/api/ha/status", api_ha_status, "ha"),
    ("POST", r"/api/ha/quest", api_ha_quest, "ha"),
    ("POST", r"/api/ha/complete", api_ha_complete, "ha"),
]


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    server_version = "Kwesto"

    def do_GET(self):
        self.handle_request("GET")

    def do_POST(self):
        self.handle_request("POST")

    def log_message(self, format, *args):   # shorter log, without query parameters
        if self.path.startswith("/api/rhythm"):
            return   # the form preview asks on every click, that would flood the log
        print(f"{self.command} {self.path.split('?')[0]} -> {args[1] if len(args) > 1 else ''}", flush=True)

    # --- Responses ---
    def respond(self, status, body, content_type="application/json; charset=utf-8", headers=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def error(self, status, key, **params):
        self.respond(status, {"error": key, "params": params})

    def read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length == 0:
            return {}
        if length > 100_000:
            raise game.GameError("error.too_large")
        data = json.loads(self.rfile.read(length))
        return data if isinstance(data, dict) else {}

    def logged_in(self):
        for part in (self.headers.get("Cookie") or "").split(";"):
            name, _, value = part.strip().partition("=")
            if name == "kw_session" and session_valid(value):
                return True
        return False

    def ha_allowed(self):
        header = self.headers.get("Authorization") or ""
        return bool(HA_TOKEN) and hmac.compare_digest(header, f"Bearer {HA_TOKEN}")

    # --- Dispatching ---
    def handle_request(self, method):
        path = self.path.split("?")[0]
        try:
            if path == "/health":
                return self.respond(200, b"ok", "text/plain")
            if path.startswith("/api/"):
                return self.api(method, path)
            if method == "GET":
                return self.file(path)
            self.error(405, "error.method_not_allowed")
        except game.GameError as e:
            self.error(400, e.key, **e.params)
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as e:
            self.error(400, "error.invalid_input", detail=str(e))
        except Exception as e:   # unexpected error: into the log, but no details to the outside
            print("ERROR:", repr(e), flush=True)
            self.error(500, "error.internal")

    def api(self, method, path):
        if method == "POST" and "application/json" not in (self.headers.get("Content-Type") or ""):
            return self.error(415, "error.json_only")   # also protects against foreign forms
        if path == "/api/login" and method == "POST":
            return self.login()
        if path == "/api/logout" and method == "POST":
            return self.respond(200, {}, headers={"Set-Cookie": self.cookie("", 0)})
        if path == "/api/logged-in":
            return self.respond(200, {"logged_in": self.logged_in()})

        for r_method, pattern, function, who in ROUTES:
            match = re.fullmatch(pattern, path)
            if r_method != method or not match:
                continue
            if who == "app" and not self.logged_in():
                return self.error(401, "error.login_required")
            if who == "ha" and not self.ha_allowed():
                return self.error(401, "error.bad_token")
            data = self.read_json() if method == "POST" else {}
            with LOCK:
                now = datetime.now()
                game.settle(DB, now)          # settle past days first
                result = function(DB, now, data, match.groups())
            return self.respond(200, {"ok": True, **result})
        self.error(404, "error.not_found")

    def cookie(self, value, max_age):
        secure = "; Secure" if COOKIE_SECURE else ""
        return f"kw_session={value}; Path=/; HttpOnly; SameSite=Lax; Max-Age={max_age}{secure}"

    def login(self):
        data = self.read_json()
        if PASSWORD and hmac.compare_digest(str(data.get("password", "")).encode(), PASSWORD.encode()):
            return self.respond(200, {"ok": True},
                                headers={"Set-Cookie": self.cookie(create_session(), SESSION_SECONDS)})
        time.sleep(1.5)   # slows down password guessing
        self.error(401, "error.wrong_password")

    def file(self, path):
        if path == "/":
            path = "/index.html"
        target = (STATIC / path.lstrip("/")).resolve()
        if STATIC not in target.parents or not target.is_file():   # no escaping from static/
            target = STATIC / "index.html"
        content_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if content_type.startswith("text/") or content_type.endswith("json") or content_type.endswith("javascript"):
            content_type += "; charset=utf-8"
        headers = {"Cache-Control": "no-cache"}
        if target.name == "sw.js":
            headers["Service-Worker-Allowed"] = "/"
        self.respond(200, target.read_bytes(), content_type, headers)


def main():
    if not PASSWORD:
        print("WARNING: KW_PASSWORD is not set, nobody can log in.", flush=True)
    if not HA_TOKEN:
        print("Note: KW_HA_TOKEN is not set, the Home Assistant API is off.", flush=True)
    with LOCK:
        game.settle(DB, datetime.now())
    try:
        # Creating the server takes the port; only then is it really running.
        server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
        print(f"Kwesto is running on port {PORT}.", flush=True)
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nKwesto stopped. See you soon!", flush=True)
    except OSError as e:
        if e.errno == 98:
            print(f"Port {PORT} is already in use. Is Kwesto still running in another terminal?", flush=True)
        else:
            raise


if __name__ == "__main__":
    main()
