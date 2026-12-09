"""The web server of Kwesto. Python standard library only, no packages needed.

Start (locally, to try it out):
    KW_PASSWORD=test KW_COOKIE_SECURE=0 python3 app/server.py
Then in the browser: http://localhost:8080

What this file does:
  1. Serve the files from static/ (the app in the browser)
  2. Provide the API under /api/... (JSON in, JSON out)
  3. Check the login (name + password for the app, token for Home Assistant)
The game rules live in game.py, accounts in accounts.py.

Settings via environment variables:
  KW_PASSWORD       password of the first account "admin", only used while no account exists yet
  KW_HA_TOKEN       token for Home Assistant (empty = HA API off)
  KW_HA_USER        whose game Home Assistant sees and changes (account name, default: admin)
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
from contextlib import contextmanager
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import accounts
import db as database
import game
import rhythm

DATA = Path(os.environ.get("KW_DATA", "data"))
PASSWORD = os.environ.get("KW_PASSWORD", "")
HA_TOKEN = os.environ.get("KW_HA_TOKEN", "")
HA_USER = os.environ.get("KW_HA_USER", "admin")
PORT = int(os.environ.get("KW_PORT", "8080"))
COOKIE_SECURE = os.environ.get("KW_COOKIE_SECURE", "1") == "1"
STATIC = (Path(__file__).parent / "static").resolve()
SESSION_SECONDS = 90 * 24 * 3600   # stay logged in for 90 days
LOGIN_DELAY_SECONDS = 1.5          # wait after every wrong password
LOGIN_MAX_FAILS = 5                # wrong passwords in a row for one name ...
LOGIN_LOCK_SECONDS = 300           # ... then that name has to wait 5 minutes
# name -> (wrong passwords in a row, locked until). Only in memory: a restart forgets it, which is fine.
# Counted per name, not per address: behind a reverse proxy every request seems to come from the proxy.
FAILED_LOGINS = {}

DATA.mkdir(parents=True, exist_ok=True)
DB = database.connect(DATA / "kwesto.db")
LOCK = threading.Lock()            # only one request at a time touches the database


@contextmanager
def database_turn():
    """`with database_turn():` = this request alone works on the database.
    If an action fails halfway (e.g. the quest is written, then the checklist is too long),
    rollback() throws away its unsaved changes. Otherwise the next request's commit() would save them."""
    with LOCK:
        try:
            yield
        except BaseException:
            DB.rollback()
            raise
accounts.ensure_first_admin(DB, PASSWORD)   # very first start: account "admin" (does nothing later)

# Secret key for signing the login cookies. Created once and stored.
_key_file = DATA / "session_key"
if not _key_file.exists():
    _key_file.write_text(secrets.token_hex(32))
    _key_file.chmod(0o600)
KEY = _key_file.read_text().strip().encode()

# Sent with every answer. The browser then only runs scripts from this server (a smuggled-in
# <script> or onclick="…" is blocked) and refuses to show Kwesto inside a foreign page's frame,
# so nobody can lay invisible buttons over it. Inline style="…" stays allowed: the bars use it.
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                               "frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
    "X-Frame-Options": "DENY",            # the same for older browsers
    "X-Content-Type-Options": "nosniff",  # take Content-Type as it is, don't guess
    "Referrer-Policy": "no-referrer",
}

mimetypes.add_type("application/manifest+json", ".webmanifest")
mimetypes.add_type("text/javascript", ".js")


# ---------------------------------------------------------------------------
# Login
# ---------------------------------------------------------------------------
# The cookie is "account id.session key.expiry time.signature". The signature (HMAC) is made with the
# secret KEY, so nobody can change the id to log in as someone else. The session key comes from
# the account (accounts.new_session_key): a new password gives a new key, and old cookies stop working.
def sign(text):
    return hmac.new(KEY, text.encode(), hashlib.sha256).hexdigest()


def create_session(account):
    content = f"{account['id']}.{account['session_key']}.{int(time.time()) + SESSION_SECONDS}"
    return f"{content}.{sign(content)}"


def session_account(db, value):
    """The account from a valid cookie, otherwise None (also for old cookies without a session key)."""
    try:
        uid, key, expires, signature = value.split(".")
        if hmac.compare_digest(signature, sign(f"{uid}.{key}.{expires}")) and int(expires) > time.time():
            account = accounts.get(db, int(uid))
            if accounts.session_ok(account, key):
                return account
    except (ValueError, AttributeError):
        pass
    return None


# ---------------------------------------------------------------------------
# API: every function gets (db, now, data, groups) and returns a dictionary.
# data = JSON from the request, groups = parts of the address (e.g. the quest id)
# ---------------------------------------------------------------------------
def api_state(db, uid, now, data, g):
    return game.state(db, uid, now) | {"account": accounts.view(accounts.get(db, uid))}


def api_battle(db, uid, now, data, g):
    return {"battle": game.battle_view(db, uid, now)}


def api_battle_turn(db, uid, now, data, g):
    return game.battle_turn(db, uid, now, data.get("action"), data.get("quality", 0), data.get("item"))


def api_quest_new(db, uid, now, data, g, source="app"):
    new_id = game.add_quest(db, uid, now, data.get("title"), data.get("kind", "todo"), data.get("weight", 2),
                            data.get("rhythm") or "* * *", data.get("due"), source, data.get("start"),
                            data.get("checklist"), bool(data.get("bad")), data.get("habit_id"))
    return {"id": new_id}


def api_rhythm(db, uid, now, data, g):
    """Preview for the form: is the expression valid, when are the next dates?"""
    start = data.get("start") or game.game_day(now).isoformat()
    try:
        dates = rhythm.upcoming(data.get("expression", ""), datetime.fromisoformat(start).date())
    except rhythm.RhythmError as e:
        return {"valid": False, "error": e.key, "params": e.params}
    return {"valid": True, "parts": rhythm.describe(data["expression"]),
            "upcoming": [d.isoformat() for d in dates]}


def api_check(db, uid, now, data, g):
    return {"messages": game.check_quest(db, uid, now, int(g[0]))}


def api_tap(db, uid, now, data, g):
    """Habits: +1 tap for today, or with {"undo": true} one tap back."""
    return {"messages": game.tap_habit(db, uid, now, int(g[0]), bool(data.get("undo")))}


def api_edit(db, uid, now, data, g):
    game.edit_quest(db, uid, now, int(g[0]), data.get("title"), data.get("weight", 2),
                    data.get("rhythm"), data.get("due"), data.get("checklist"))


def api_check_item(db, uid, now, data, g):
    return {"messages": game.check_item(db, uid, now, int(g[0]))}


def api_delete(db, uid, now, data, g):
    game.delete_quest(db, uid, now, int(g[0]))


def api_close_day(db, uid, now, data, g):
    game.close_day(db, uid, now)


def api_item_use(db, uid, now, data, g):
    return {"messages": [game.use_item(db, uid, now, int(g[0]))]}


def api_item_equip(db, uid, now, data, g):
    game.equip(db, uid, now, int(g[0]))


def api_shop_buy(db, uid, now, data, g):
    game.buy(db, uid, now, g[0])


def api_reward_new(db, uid, now, data, g):
    game.add_reward(db, uid, data.get("title"), data.get("price"))


def api_reward_buy(db, uid, now, data, g):
    game.buy_reward(db, uid, now, int(g[0]))


def api_reward_delete(db, uid, now, data, g):
    game.delete_reward(db, uid, int(g[0]))


def api_pause(db, uid, now, data, g):
    game.set_pause(db, uid, now, data.get("day", ""), bool(data.get("on", True)))


def api_pet_name(db, uid, now, data, g):
    game.rename_pet(db, uid, data.get("name"))


def api_settings(db, uid, now, data, g):
    if "language" in data:
        accounts.set_language(db, uid, data["language"])


def api_accounts(db, uid, now, data, g):
    return {"accounts": accounts.overview(db)}


def api_account_new(db, uid, now, data, g):
    new_id = accounts.create(db, data.get("name"), data.get("password"), data.get("role", "user"))
    game.settle(db, new_id, now)   # creates the hero right away
    return {"id": new_id}


def api_account_role(db, uid, now, data, g):
    accounts.set_role(db, int(g[0]), data.get("role"))


def api_account_password(db, uid, now, data, g):
    accounts.set_password(db, int(g[0]), data.get("password"))
    if int(g[0]) == uid:   # the admin's own account: keep this device logged in
        return {"_session": create_session(accounts.get(db, uid))}


def api_account_delete(db, uid, now, data, g):
    accounts.delete(db, int(g[0]))


def api_password(db, uid, now, data, g):
    """Change your own password. All other devices are logged out, this one gets a new cookie."""
    accounts.change_own_password(db, uid, data.get("old"), data.get("new"))
    return {"_session": create_session(accounts.get(db, uid))}


def api_dev_enable(db, uid, now, data, g):
    game.dev_enable(db, uid, now)


def api_dev_tool(db, uid, now, data, g):
    return {"messages": game.dev_tool(db, uid, now, g[0], data.get("item"), data.get("step"))}


def api_ha_status(db, uid, now, data, g):
    return game.ha_status(db, uid, now)


def api_ha_quest(db, uid, now, data, g):
    return api_quest_new(db, uid, now, data, g, source="ha")


def api_ha_complete(db, uid, now, data, g):
    return {"messages": game.ha_complete(db, uid, now, data.get("id"), data.get("title"))}


# (method, address as a regular expression, function, who may call it)
#   "app"    any logged-in account
#   "tester" logged-in accounts with the role tester or admin (dev mode)
#   "admin"  logged-in accounts with the role admin
#   "ha"     Home Assistant with its token (plays the game of KW_HA_USER)
ROUTES = [
    ("POST", r"/api/settings", api_settings, "app"),
    ("GET", r"/api/accounts", api_accounts, "admin"),
    ("POST", r"/api/accounts", api_account_new, "admin"),
    ("POST", r"/api/accounts/(\d+)/role", api_account_role, "admin"),
    ("POST", r"/api/accounts/(\d+)/password", api_account_password, "admin"),
    ("POST", r"/api/accounts/(\d+)/delete", api_account_delete, "admin"),
    ("POST", r"/api/password", api_password, "app"),
    ("POST", r"/api/dev/enable", api_dev_enable, "tester"),
    ("POST", r"/api/dev/(\w+)", api_dev_tool, "tester"),
    ("GET", r"/api/state", api_state, "app"),
    ("GET", r"/api/battle", api_battle, "app"),
    ("POST", r"/api/battle/turn", api_battle_turn, "app"),
    ("POST", r"/api/quests", api_quest_new, "app"),
    ("POST", r"/api/rhythm", api_rhythm, "app"),
    ("POST", r"/api/quests/(\d+)/check", api_check, "app"),
    ("POST", r"/api/quests/(\d+)/tap", api_tap, "app"),
    ("POST", r"/api/quests/(\d+)/edit", api_edit, "app"),
    ("POST", r"/api/quests/(\d+)/delete", api_delete, "app"),
    ("POST", r"/api/checklist/(\d+)/check", api_check_item, "app"),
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
    timeout = 30   # seconds: a connection that sends nothing for this long is closed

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
        for k, v in (SECURITY_HEADERS | (headers or {})).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def error(self, status, key, **params):
        self.respond(status, {"error": key, "params": params})

    def read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length == 0:
            return {}
        if length < 0 or length > 100_000:
            raise game.GameError("error.too_large")
        data = json.loads(self.rfile.read(length))
        return data if isinstance(data, dict) else {}

    def logged_in(self):
        """The logged-in account, or None. Call it inside the LOCK (it reads the database)."""
        for part in (self.headers.get("Cookie") or "").split(";"):
            name, _, value = part.strip().partition("=")
            if name == "kw_session":
                return session_account(DB, value)
        return None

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
            print("Invalid input:", repr(e), flush=True)   # details into the log, not to the outside
            self.error(400, "error.invalid_input")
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
            with database_turn():
                return self.respond(200, {"logged_in": bool(self.logged_in())})

        for r_method, pattern, function, who in ROUTES:
            match = re.fullmatch(pattern, path)
            if r_method != method or not match:
                continue
            # Read the request body before taking the lock: a phone with a weak signal may take
            # a while to send it, and nobody else should have to wait for that.
            data = self.read_json() if method == "POST" else {}
            with database_turn():
                # Whose game is it? For the app: the account from the cookie. For HA: KW_HA_USER.
                if who == "ha":
                    if not self.ha_allowed():
                        return self.error(401, "error.bad_token")
                    account = accounts.find(DB, HA_USER)
                    if not account:
                        return self.error(400, "error.ha_user_missing", name=HA_USER)
                else:
                    account = self.logged_in()   # None if the account no longer exists or the key changed
                    if not account:
                        return self.error(401, "error.login_required")
                    if who == "admin" and not accounts.may(account, "admin"):
                        return self.error(403, "error.admin_only")
                    if who == "tester" and not accounts.may(account, "tester"):
                        return self.error(403, "error.tester_only")
                now = accounts.now(account)                  # with the dev mode's time travel
                game.settle(DB, account["id"], now)          # settle past days first
                # A function that only does something returns nothing: then the answer is just {"ok": true}.
                result = function(DB, account["id"], now, data, match.groups()) or {}
            # A function may hand out a new login cookie (after a password change).
            session = result.pop("_session", None)
            headers = {"Set-Cookie": self.cookie(session, SESSION_SECONDS)} if session else {}
            return self.respond(200, {"ok": True, **result}, headers=headers)
        self.error(404, "error.not_found")

    def cookie(self, value, max_age):
        secure = "; Secure" if COOKIE_SECURE else ""
        return f"kw_session={value}; Path=/; HttpOnly; SameSite=Lax; Max-Age={max_age}{secure}"

    def login(self):
        """The wait after a wrong password slows down one guesser. Many guesses sent at the same
        time would not wait for each other, so after LOGIN_MAX_FAILS the name itself is locked for a while.
        While locked, no password is checked at all, the right one neither: otherwise guessing could just go on."""
        data = self.read_json()
        name = str(data.get("name") or "").strip().lower()   # "Admin" and "admin" count together
        now = time.time()
        with database_turn():
            fails, locked_until = FAILED_LOGINS.get(name, (0, 0))
            locked = locked_until > now
            uid = None if locked else accounts.log_in(DB, data.get("name"), data.get("password"))
            session = uid and create_session(accounts.get(DB, uid))
            if session:
                FAILED_LOGINS.pop(name, None)
            elif not locked:
                fails += 1
                FAILED_LOGINS[name] = (fails, now + LOGIN_LOCK_SECONDS if fails >= LOGIN_MAX_FAILS else 0)
                if len(FAILED_LOGINS) > 1000:   # many made-up names: forget those that are not locked
                    for old in [n for n, (_, until) in FAILED_LOGINS.items() if until < now]:
                        del FAILED_LOGINS[old]
        if session:
            return self.respond(200, {"ok": True},
                                headers={"Set-Cookie": self.cookie(session, SESSION_SECONDS)})
        if locked:
            return self.error(429, "error.too_many_logins", minutes=LOGIN_LOCK_SECONDS // 60)
        time.sleep(LOGIN_DELAY_SECONDS)   # outside the lock, so others don't wait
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
    with database_turn():
        uids = accounts.all_ids(DB)
        for uid in uids:   # catch up on the days the server was off, for every account
            game.settle(DB, uid, accounts.now(accounts.get(DB, uid)))
    if not uids:
        print("WARNING: no account yet and KW_PASSWORD is not set, nobody can log in.", flush=True)
    if not HA_TOKEN:
        print("Note: KW_HA_TOKEN is not set, the Home Assistant API is off.", flush=True)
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
