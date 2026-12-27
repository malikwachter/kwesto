"""The web server of Kwesto. Python standard library only, no packages needed.

Start (locally, to try it out):
    KW_PASSWORD=test KW_COOKIE_SECURE=0 python3 app/server.py
Then in the browser: http://localhost:8080

What this file does:
  1. Serve the files from static/ (the app in the browser)
  2. Provide the API under /api/... (JSON in, JSON out; the functions and ROUTES are in api.py and api_lists.py)
  3. Check the login (name + password for the app, token for Home Assistant)
The game rules live in the package game/, accounts in accounts.py.


Settings via environment variables: see config.py.

Errors are sent as {"error": key, "params": {...}}. The app translates the key
(see static/i18n.js and i18n-<language>.js), so the server itself stays free of any language.
"""
import gzip
import hashlib
import hmac
import ipaddress
import json
import logging
import math
import mimetypes
import os
import re
import signal
import sqlite3
import sys
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

import accounts
import backup
import changes
import db as database
import game
import legal
import once
import outages
import prefs
import second_factor
import sessions
import snapshots

from api import ONCE, ROUTES, name_of, this_request
from limits import FAILED_LOGINS, LOGIN_LOCK_SECONDS, LOGIN_MAX_FAILS, client_group, forget_old_fails, log_ip, signup_wait
from config import COOKIE_SECURE, DATA, HA_TOKEN, HA_TOKEN_MIN, HA_TOKEN_SHORT, HA_USER, KEY, PASSWORD, PORT, SOURCE_URL, TRUST_PROXY


# One log line per event, with time and level. Podman/journald collect it from the terminal output.
# Never into the log: passwords, tokens, cookies, quest titles. Typed input like a login name is
# written with %r (in quotes, a line break shows as \n), so nobody can forge extra log lines.
log = logging.getLogger("kwesto")
STATIC = (Path(__file__).parent / "static").resolve()
BODY_MAX = 100_000                 # biggest request the app sends (a quest with a long checklist) …
BODY_MAX_IMPORT = 2 * backup.IMPORT_MAX_BYTES   # … except an imported file (sent as text, its quotes and line breaks get escaped)
HEALTH_WAIT_SECONDS = 10           # /health: a request that keeps the database for longer than this hangs
STOP_WAIT_SECONDS = 5              # stopping: how long a running action may take (podman kills after 10)
LOGIN_DELAY_SECONDS = 1.5          # wait after every wrong password (login, or asked again)

DB_FILE = DATA / "kwesto.db"
NEW_GAME = not DB_FILE.exists()    # main() says so: with players it means that the data folder is missing
try:
    snapshots.before_upgrade(DB_FILE)   # a new version may change the tables at once: copy them first
    DB = database.connect(DB_FILE)
except sqlite3.DatabaseError as e:
    # one clear message instead of a traceback
    if snapshots.corrupt(e):
        raise SystemExit(snapshots.damaged_text(DB_FILE, e)) from None
    if not snapshots.cant_save(e):
        raise
    raise SystemExit(f"Kwesto did not start: the database {DB_FILE} can't be opened or written ({e})."
                     " Is the disk full, is the folder mounted, may Kwesto write there? (Also kwesto.db-wal and kwesto.db-shm.)") from None
snapshots.remember_version(DB)
LOCK = threading.Lock()            # only one request at a time touches the database
# A password check costs about 64 MB for a moment (accounts.SCRYPT) and the login runs it outside LOCK,
# so many logins at once would add up without a limit. At most this many run together, the others wait
# their turn. (Every other password check runs inside LOCK, one at a time anyway.)
HASHING = threading.BoundedSemaphore(4)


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


def heartbeat():
    """outages.beat(), and what it says about the disk: it writes every few minutes, so it notices when that fails."""
    try:
        if outages.beat(DB, again=snapshots.TROUBLE["save"] is not None):
            snapshots.TROUBLE["save"] = None
    except sqlite3.Error as e:
        snapshots.TROUBLE["save"] = snapshots.cant_save(e)
        raise


def healthy():
    """For /health: the server is only well if its database can be reached, read and written and isn't damaged. Whoever watches it
    decides what follows: deploy/kwesto.container only marks the container, a restart wouldn't mend the file."""
    if not LOCK.acquire(timeout=HEALTH_WAIT_SECONDS):
        log.error("a request has kept the database for more than %d seconds", HEALTH_WAIT_SECONDS)
        return False
    try:
        if snapshots.TROUBLE["save"]:   # is there room again?
            heartbeat()
    except sqlite3.Error:
        DB.rollback()
    finally:
        LOCK.release()
    return snapshots.TROUBLE["damaged"] is None and snapshots.TROUBLE["save"] is None and snapshots.readable(DB_FILE)


accounts.ensure_first_admin(DB, PASSWORD)   # very first start: account "admin" (does nothing later)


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
if COOKIE_SECURE:   # runs behind HTTPS: the browser shall never again open it over plain HTTP (HSTS)
    SECURITY_HEADERS["Strict-Transport-Security"] = "max-age=31536000"

mimetypes.add_type("application/manifest+json", ".webmanifest")
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/markdown", ".md")   # static/custom-css.md: the guide for writing own CSS with an AI


# ---------------------------------------------------------------------------
# Login
# ---------------------------------------------------------------------------
# The cookie is "account id.session key.expiry time.signature". The signature (HMAC) is made with the
# secret KEY, so nobody can change the id to log in as someone else. The session key belongs to one
# device's login (sessions.py): when that session is deleted (logged out, new password), the cookie
# stops working. Cookies from before the session list look the same: their key became a session.
def sign(text):
    return hmac.new(KEY, text.encode(), hashlib.sha256).hexdigest()


def create_session(db, uid, agent):
    """A new login for this device (agent = its User-Agent): the cookie's value."""
    key, expires = sessions.create(db, uid, agent)
    content = f"{uid}.{key}.{expires}"
    return f"{content}.{sign(content)}"


def cookie_parts(value):
    """(account id, session key) from a cookie whose signature fits and that hasn't run out, otherwise
    None. Needs no database (so no LOCK): the server checks it before reading a big request."""
    try:
        uid, key, expires, signature = value.split(".")
        if hmac.compare_digest(signature, sign(f"{uid}.{key}.{expires}")) and int(expires) > time.time():
            return int(uid), key
    except (ValueError, AttributeError, TypeError):   # TypeError: compare_digest refuses characters like "ä"
        pass
    return None


def cookie_session(db, value, agent=""):
    """The session (a row of the table) from a valid cookie, otherwise None."""
    parts = cookie_parts(value)
    return sessions.find(db, *parts, agent) if parts else None


def log_path(path):
    """A request's address for a log line, without the key in a calendar link: whoever reads the log
    must not be able to read the calendar. The key also goes by its own look (kc_…), wherever it stands: a link
    pasted wrongly (a slash too many, a typo before it) ends as a 404 in the log, and its key is still the right one."""
    path = re.sub(r"(/api/calendar/)[^/?\s]*", r"\1…", path)
    return re.sub(r"kc(_|%5F)[\w%-]+", "kc_…", path, flags=re.IGNORECASE)[:200]


def shown_host(host):
    """The Host header without the port, if it looks like an address, else "" (it is only a label)."""
    host = (host or "").rsplit(":", 1)[0] if (host or "").count(":") == 1 else (host or "")
    return host if re.fullmatch(r"[A-Za-z0-9.\-\[\]:]{1,100}", host) else ""



# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------
def reject_constant(name):
    """json.loads would otherwise accept NaN and Infinity, which no browser sends: refuse them."""
    raise ValueError(f"{name} is not allowed in JSON")


class Handler(BaseHTTPRequestHandler):
    server_version = "Kwesto"
    timeout = 30   # seconds: a connection that sends nothing for this long is closed

    def do_GET(self):
        self.handle_request("GET")

    def do_POST(self):
        self.handle_request("POST")

    def log_request(self, code="-", size="-"):
        """http.server calls this once per answer. Only changes (POST) and errors are written:
        a line for every app.js, every /health check or every read (the Android app asks /api/widget
        at every alarm, the page /api/state whenever it is shown) would hide what matters."""
        path = getattr(self, "path", "").split("?")[0]   # without query parameters
        if not path:
            return   # a request line http.server couldn't read, so there is no address: log_error wrote it down
        status = int(code) if str(code).isdigit() or isinstance(code, int) else 0
        if status < 400 and (not path.startswith("/api/") or self.command == "GET" or path == "/api/rhythm"):
            return   # (/api/rhythm: the form preview asks on every click)
        log.info("%s %r -> %s ip=%s", self.command, log_path(path), status or code, self.log_ip())

    def log_error(self, format, *args):
        """Broken requests that http.server answers itself (bad request line, timeout)."""
        log.warning("bad request from %s: %r", self.log_ip(), log_path(format % args))

    def client_ip(self):
        """Who sent the request. Behind a reverse proxy every request seems to come from the proxy;
        the proxy writes the real address into X-Forwarded-For. That header is only trusted with
        KW_TRUST_PROXY=1: without a proxy anybody could write anything into it. The last entry is
        the one our own proxy added (earlier ones come from the client and may be made up)."""
        headers = getattr(self, "headers", None)   # missing if the request line itself was broken
        forwarded = (headers.get("X-Forwarded-For") or "") if TRUST_PROXY and headers else ""
        candidate = forwarded.split(",")[-1].strip()
        try:
            return str(ipaddress.ip_address(candidate))
        except ValueError:
            return self.client_address[0]

    def log_ip(self):
        """The sender's address shortened for a log line (see log_ip in limits.py)."""
        return log_ip(self.client_ip())

    def foreign_origin(self):
        """Browsers send "Origin" with every POST: the page the request comes from. If that is not
        this server, a foreign page tries to act in the user's name with their cookie (CSRF).
        Requests without Origin (Home Assistant, scripts) carry no borrowed browser cookie, they pass."""
        origin = self.headers.get("Origin")
        return origin is not None and urlsplit(origin).netloc != self.headers.get("Host")

    # --- Responses ---
    def end_headers(self):
        """Every answer says that it is Kwesto's, also the ones http.server gives by itself. Behind a reverse proxy the
        page (api in core.js, sw.js) and the Android app tell by it whether the server answered or only the proxy,
        which sends an error page of its own while Kwesto restarts. ("Server" won't do: many proxies write their own.)"""
        self.send_header("X-Kwesto", "1")
        super().end_headers()

    def respond(self, status, body, content_type="application/json; charset=utf-8", headers=None, packed=None):
        """packed: the body already gzipped (static files keep theirs, see file()), else packed here if needed."""
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode()
        if content_type.startswith("application/json"):   # game data: never keep a copy in a cache
            headers = {"Cache-Control": "no-store"} | (headers or {})
        if is_text(content_type):
            # The same address answers packed or not, depending on what the browser accepts: "Vary" tells
            # caches so, on every such answer (also an unpacked one), or a cache could hand the wrong one on.
            headers = (headers or {}) | {"Vary": "Accept-Encoding"}
        if self.packable(body, content_type):
            # Text shrinks to about a tenth (the quest page's data: 60 KB -> 5 KB after two years of
            # play), which a phone on a weak signal feels.
            body = packed if packed is not None else gzip.compress(body, compresslevel=6)
            headers = headers | {"Content-Encoding": "gzip"}
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for k, v in (SECURITY_HEADERS | (headers or {})).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def packable(self, body, content_type):
        """Pack with gzip? Only text (images are packed already), only from 1 KB on (below that the
        packing costs more than it saves) and only if the browser says it can unpack it."""
        accepted = "gzip" in (self.headers.get("Accept-Encoding") or "").lower()
        return is_text(content_type) and accepted and len(body) >= 1024

    def error(self, status, key, **params):
        self.respond(status, {"error": key, "params": params})

    def read_json(self, limit=BODY_MAX):
        length = int(self.headers.get("Content-Length") or 0)
        if length == 0:
            return {}
        if length < 0 or length > limit:
            raise game.GameError("error.too_large")
        data = json.loads(self.rfile.read(length), parse_constant=reject_constant)
        return data if isinstance(data, dict) else {}

    def cookie_value(self):
        """The login cookie as the browser sent it, or None."""
        for part in (self.headers.get("Cookie") or "").split(";"):
            name, _, value = part.strip().partition("=")
            if name == "kw_session":
                return value
        return None

    def session(self):
        """This device's session (sessions.py), or None. Call it inside the LOCK (it reads the database)."""
        value = self.cookie_value()
        return cookie_session(DB, value, self.headers.get("User-Agent")) if value is not None else None

    def logged_in(self):
        """The logged-in account, or None. Call it inside the LOCK."""
        session = self.session()
        return accounts.get(DB, session["user_id"]) if session else None

    def ha_account(self):
        """Whose game Home Assistant plays: the account whose own token it sends (made in ⚙),
        or else, with the old shared KW_HA_TOKEN, the account KW_HA_USER. Call it inside the LOCK.
        Returns (account, error key); exactly one of them is None."""
        header = self.headers.get("Authorization") or ""
        token = header.removeprefix("Bearer ")
        account = accounts.find_by_ha_token(DB, token)
        if account:
            return account, None
        # As bytes: compare_digest refuses strings with characters like "ä", a header might have them.
        if not (HA_TOKEN and hmac.compare_digest(header.encode(), f"Bearer {HA_TOKEN}".encode())):
            return None, "error.bad_token"
        account = accounts.find(DB, HA_USER)
        if not account:
            log.error("home assistant: account %r from KW_HA_USER does not exist", HA_USER)
            return None, "error.ha_user_missing"
        return account, None

    # --- Dispatching ---
    def handle_request(self, method):
        path = self.path.split("?")[0]
        try:
            if path == "/health":
                return self.respond(200, b"ok", "text/plain") if healthy() else self.respond(503, b"not ok", "text/plain")
            if path.startswith("/api/"):
                return self.api(method, path)
            if method == "GET":
                return self.file(path)
            self.error(405, "error.method_not_allowed")
        except game.GameError as e:
            if e.key == "error.wrong_old_password":   # asked again (accounts.require_password): slow down guessing,
                time.sleep(LOGIN_DELAY_SECONDS)       # here, outside the lock, so others don't wait
            self.error(400, e.key, **e.params)
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as e:
            # Details into the log, not to the outside (they could show how the server is built).
            log.warning("invalid input on %s %r: %r ip=%s", method, log_path(path), str(e)[:200], self.log_ip())
            self.error(400, "error.invalid_input")
        except (ConnectionError, TimeoutError) as e:   # the player's connection broke: nobody left to answer
            log.info("the connection broke on %s %r: %s ip=%s", method, log_path(path), type(e).__name__, self.log_ip())
            self.close_connection = True
        except Exception as e:   # unexpected error = a bug: the whole traceback into the log, nothing to the outside
            if snapshots.corrupt(e):
                snapshots.note_damage(str(e))   # or no bug: the admin sees it at once, not only after the next night
            elif why := snapshots.cant_save(e):   # no bug either: the player gets to know that nothing is saved
                snapshots.TROUBLE["save"] = why
                log.error("nothing can be saved (%s) on %s %r", e, method, log_path(path))
                return self.error(500, "error.disk_full" if why == "full" else "error.cant_save")
            log.exception("internal error on %s %r", method, log_path(path))
            self.error(500, "error.internal")

    def api(self, method, path):
        # The media type exactly ("text/plain; application/json" is not JSON), a charset after ";" is fine.
        media_type = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if method == "POST" and media_type != "application/json":
            return self.error(415, "error.json_only")   # also protects against foreign forms
        if method == "POST" and self.foreign_origin():
            log.warning("foreign page refused: origin=%r path=%r ip=%s",
                        self.headers.get("Origin")[:100], log_path(path), self.log_ip())
            return self.error(403, "error.foreign_origin")
        if path == "/api/login" and method == "POST":
            return self.login()
        if path == "/api/signup" and method == "POST":
            return self.signup()
        if path == "/api/logout" and method == "POST":
            with database_turn():
                session = self.session()
                if session:   # gone on the server too: a copy of the cookie is worthless now
                    sessions.end(DB, session["user_id"], session["id"])
                    log.info("logout: %r ip=%s", name_of(DB, session["user_id"]), self.log_ip())
            return self.respond(200, {}, headers={"Set-Cookie": self.cookie("", 0)})
        if path == "/api/logged-in":
            # The version goes along for the login page. Anybody may see it: the code is public anyway.
            # "legal": which of imprint/privacy are filled in, so the page knows which links to show.
            with database_turn():
                return self.respond(200, {"logged_in": bool(self.logged_in()), "version": changes.CURRENT,
                                          "legal": legal.shown(DB), "signup": accounts.signup_open(DB),
                                          "source": SOURCE_URL})

        for r_method, pattern, function, who in ROUTES:
            match = re.fullmatch(pattern, path)
            if r_method != method or not match:
                continue
            # Read the request body before taking the lock: a phone with a weak signal may take
            # a while to send it, and nobody else should have to wait for that.
            limit = BODY_MAX
            if path.startswith("/api/import"):
                # Up to 10 MB: only for a cookie with a fitting signature (checked without the database),
                # so a visitor without login can't make the server hold many big requests at once.
                if not cookie_parts(self.cookie_value()):
                    return self.error(401, "error.login_required")
                limit = BODY_MAX_IMPORT
            # GET: the values after "?" in the address (like /api/archive?show=todo), as texts.
            # max_num_fields: a request with thousands of them is refused (ValueError → "invalid input").
            data = (self.read_json(limit) if method == "POST"
                    else dict(parse_qsl(urlsplit(self.path).query, max_num_fields=10)))
            if who == "calendar":
                return self.calendar(function, match.group(1), data)
            with database_turn():
                # Fresh for every request: a thread might serve more than one, and a value left over
                # from the last one must never count as "this device".
                this_request.session = None
                this_request.host = shown_host(self.headers.get("Host"))
                if who == "public":   # no account, no game: nothing to settle
                    return self.respond(200, {"ok": True, **(function(DB, None, None, data, match.groups()) or {})})
                # Whose game is it? For the app: the account from the cookie. For HA: see ha_account().
                if who == "ha":
                    account, problem = self.ha_account()
                    if problem == "error.bad_token":
                        log.warning("home assistant: wrong or missing token, path=%r ip=%s", log_path(path), self.log_ip())
                        return self.error(401, problem)
                    if problem:
                        return self.error(400, problem, name=HA_USER)
                else:
                    session = self.session()   # None if this device was logged out (or the account deleted)
                    account = session and accounts.get(DB, session["user_id"])
                    if not account:
                        return self.error(401, "error.login_required")
                    this_request.session = session["id"]
                    if who in ("admin", "tester") and not accounts.may(account, who):
                        log.warning("forbidden: %r (%s) tried %r ip=%s", account["name"], account["role"],
                                    log_path(path), self.log_ip())
                        return self.error(403, f"error.{who}_only")
                try:
                    heartbeat()                               # was the server off, or did its clock jump? Before settle()
                    account = prefs.apply_clock(DB, account)  # a waiting day change or time zone, once its day has come
                    now = accounts.now(account)                  # with the dev mode's time travel
                    game.settle(DB, account["id"], now)          # settle past days first
                except sqlite3.Error as e:
                    if method != "GET" or not snapshots.cant_save(e):
                        raise
                    # The disk is full: nothing can be saved, but everything can still be looked at
                    DB.rollback()
                    account = accounts.get(DB, account["id"])
                    now = accounts.now(account)
                # A function that only does something returns nothing: then the answer is just {"ok": true}.
                sent = once.request_id(self.headers.get(once.HEADER)) if function in ONCE else None

                def action():
                    return function(DB, account["id"], now, data, match.groups()) or {}
                result = once.run(DB, account["id"], sent, action) if sent else action()
            # Slow work without the database (fetching a course page) comes back as a function and
            # runs here, after the lock: meanwhile everyone else can play on.
            after_lock = result.pop("_after_lock", None)
            if after_lock:
                result = after_lock()
            # A function may hand out a new login cookie (after a password change),
            # or an empty one that ends the login (after deleting the own account).
            session = result.pop("_session", None)
            headers = {} if session is None else {"Set-Cookie": self.cookie(session, sessions.lifetime() if session else 0)}
            return self.respond(200, {"ok": True, **result}, headers=headers)
        self.error(404, "error.not_found")

    def calendar(self, function, key, data):
        """The calendar feed: the key in the address says whose. Unlike every other request it settles
        nothing, so a calendar app fetching at night never plays the game. A wrong or deleted key looks
        like any address that doesn't exist."""
        with database_turn():
            this_request.address = self.own_address()
            account = accounts.find_by_key(DB, accounts.CALENDAR, key)
            text = function(DB, account["id"], accounts.now(account), data, ()) if account else None
        if text is None:
            return self.error(404, "error.not_found")
        self.respond(200, text.encode(), "text/calendar; charset=utf-8", headers={"Cache-Control": "no-store"})

    def own_address(self):
        """Where this server is, as the caller wrote it ("https://quests.example.org/"), or None."""
        host = self.headers.get("Host") or ""
        return f"http{'s' if COOKIE_SECURE else ''}://{host}/" if re.fullmatch(r"[A-Za-z0-9.\-\[\]:]{1,100}", host) else None

    def cookie(self, value, max_age):
        secure = "; Secure" if COOKIE_SECURE else ""
        return f"kw_session={value}; Path=/; HttpOnly; SameSite=Lax; Max-Age={max_age}{secure}"

    def login(self):
        """The wait after a wrong password slows down one guesser. Many guesses sent at the same
        time would not wait for each other, so after LOGIN_MAX_FAILS the name is locked for a while
        (for that address only, see FAILED_LOGINS).
        While locked, no password is checked at all, the right one neither: otherwise guessing could just go on.
        scrypt (the slow part, on purpose) runs outside the LOCK: a flood of made-up logins must not
        hold up everyone else's requests. So guesses really run at the same time now; that is why each
        one is counted BEFORE it is checked (and the count wiped when it was right): otherwise many
        guesses sent at once could all slip through before the first one is counted."""
        data = self.read_json()
        name = str(data.get("name") or "").strip().lower()   # "Admin" and "admin" count together
        full_ip, shown = self.client_ip(), name[:60]
        who, now = (name, client_group(full_ip)), time.time()   # the lock counts the full address (memory only)
        ip = log_ip(full_ip)   # the log only the shortened one
        with database_turn():   # quick: memory and one read, no scrypt
            fails, locked_until, _ = FAILED_LOGINS.get(who, (0, 0, 0))
            locked = locked_until > now
            if not locked:
                fails += 1
                FAILED_LOGINS[who] = (fails, now + LOGIN_LOCK_SECONDS if fails >= LOGIN_MAX_FAILS else 0, now)
                forget_old_fails(now)
                account = accounts.find(DB, data.get("name"))
        if locked:
            log.warning("login refused, name is locked: %r ip=%s", shown, ip)
            return self.error(429, "error.too_many_logins", minutes=LOGIN_LOCK_SECONDS // 60)
        with HASHING:
            uid = accounts.check_login(account, data.get("password"))   # scrypt: others may work meanwhile
            # An old hash gets today's cost (accounts.SCRYPT), also made here outside the lock
            new_hash = accounts.hash_password(data["password"]) if uid and accounts.needs_rehash(account["password"]) else None
        session = second = None
        if uid:
            with database_turn():
                now_stored = accounts.get(DB, uid)
                # Same password as when it was checked (not reset meanwhile, account not deleted)
                if now_stored and now_stored["password"] == account["password"]:
                    # With two-factor login the code comes along, in the same request as the password.
                    # Until it is right the try stays counted: guessing codes locks the name like
                    # guessing passwords (the page sends the password again with the code).
                    second = second_factor.second_factor(DB, now_stored, data.get("code"))
                    if second in ("ok", "recovery"):
                        if new_hash:
                            accounts.rehash(DB, uid, new_hash)
                        session = create_session(DB, uid, self.headers.get("User-Agent"))
                        FAILED_LOGINS.pop(who, None)
                        left = second_factor.recovery_left(accounts.get(DB, uid))
        if session:
            log.info("login%s: %r ip=%s", " with a recovery code" if second == "recovery" else "", shown, ip)
            extra = {"recovery_left": left} if second == "recovery" else {}
            return self.respond(200, {"ok": True, **extra},
                                headers={"Set-Cookie": self.cookie(session, sessions.lifetime())})
        if second == "locked":
            log.warning("login refused, too many wrong codes for %r ip=%s", shown, ip)
            return self.error(429, "error.too_many_logins", minutes=LOGIN_LOCK_SECONDS // 60)
        if second == "missing":   # right password: the page asks for the code now (no wait, nothing wrong yet)
            log.info("login needs the code: %r ip=%s", shown, ip)
            return self.error(401, "error.code_required")
        if second == "wrong":
            log.warning("login failed, wrong code: %r ip=%s (%d in a row)", shown, ip, fails)
        else:
            log.warning("login failed: %r ip=%s (%d in a row)", shown, ip, fails)
        if fails == LOGIN_MAX_FAILS:
            log.warning("login locked for %d min: %r ip=%s", LOGIN_LOCK_SECONDS // 60, shown, ip)
        time.sleep(LOGIN_DELAY_SECONDS)   # outside the lock, so others don't wait
        self.error(401, "error.wrong_code" if second == "wrong" else "error.wrong_password")

    def signup(self):
        """Open sign-up (if the admin switched it on): a new account with role "user", logged in
        right away like after a login. Every try counts against the address (SIGNUP_MAX an hour),
        so nobody can fill the server with accounts or find out many taken names."""
        data = self.read_json()
        full_ip = self.client_ip()
        ip = log_ip(full_ip)   # for the log; the limit counts the full address (memory only)
        with database_turn():   # the answer goes out after the lock: a slow client holds up nobody
            closed = not accounts.signup_open(DB)
            wait = 0 if closed else signup_wait(client_group(full_ip), time.time())
            if not closed and not wait:
                uid = accounts.create(DB, data.get("name"), data.get("password"))   # checks name and password
                account = accounts.get(DB, uid)
                game.settle(DB, uid, accounts.now(account))   # creates the hero right away
                session = create_session(DB, uid, self.headers.get("User-Agent"))
        if closed:
            return self.error(403, "error.signup_closed")
        if wait:
            log.warning("sign-up refused, too many from ip=%s", ip)
            return self.error(429, "error.too_many_signups", minutes=max(1, math.ceil(wait / 60)))
        log.info("sign-up: %r ip=%s", account["name"], ip)
        return self.respond(200, {"ok": True}, headers={"Set-Cookie": self.cookie(session, sessions.lifetime())})

    def file(self, path):
        if path == "/":
            path = "/index.html"
        target = STATIC_FILES.get(path)
        if target is None or not target.is_file():   # not on the list, or deleted since the start
            # 404, not index.html: a scanner shouldn't see every path as "exists", and a missing
            # picture or script shouldn't arrive as a page. The app only ever opens "/" itself.
            return self.respond(404, b"Not found", "text/plain")
        content_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if content_type.startswith("text/") or content_type.endswith("json") or content_type.endswith("javascript"):
            content_type += "; charset=utf-8"
        headers = {"Cache-Control": "no-cache"}
        if target.name == "sw.js":
            headers["Service-Worker-Allowed"] = "/"
        body, packed = static_bytes(target)
        self.respond(200, body, content_type, headers, packed=packed)


def is_text(content_type):
    """Text answers can be packed with gzip; images are packed already."""
    return content_type.startswith(("text/", "application/json", "application/javascript",
                                    "application/manifest+json", "image/svg+xml"))


def static_files():
    """{address: file} of everything in static/, e.g. "/icons/icon-192.png". A request is only looked up
    here, its address never becomes a file path: "/../server.py" is simply not on the list, so there
    is nothing to escape from. A link that leads out of static/ isn't listed either."""
    return {"/" + file.relative_to(STATIC).as_posix(): file for file in STATIC.rglob("*")
            if file.is_file() and file.resolve().is_relative_to(STATIC)}


# Made once at the start: an edited file is served at once, a new one after a restart.
STATIC_FILES = static_files()


# Static files as bytes and gzipped, by path: read and packed once, not at every request. The key holds
# the file's change time and size, so an edited file (a new version) is read again; old entries are
# dropped then. Only the few files in static/, so the memory stays small.
STATIC_CACHE = {}


def static_bytes(target):
    """(body, packed) of a static file; packed is None when packing makes no sense (see packable)."""
    stat = target.stat()
    stamp = (stat.st_mtime_ns, stat.st_size)
    cached = STATIC_CACHE.get(target)
    if cached and cached[0] == stamp:
        return cached[1:]
    body = target.read_bytes()
    text = is_text(mimetypes.guess_type(target.name)[0] or "")
    packed = gzip.compress(body, compresslevel=6) if text and len(body) >= 1024 else None
    STATIC_CACHE[target] = (stamp, body, packed)   # replaces the old entry of an edited file
    return body, packed


class WebServer(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        """A player's connection that broke while the answer was sent is no error of the server: no traceback."""
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            super().handle_error(request, client_address)


def stop(signum, frame):
    """podman stop, systemd: like Ctrl+C. Without this the first process of a container ignores the signal: it goes on
    for 10 seconds and is then killed in the middle of whatever it does."""
    raise KeyboardInterrupt


def main():
    logging.basicConfig(level=logging.INFO, stream=sys.stdout,
                        format="%(asctime)s %(levelname)-7s %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
    signal.signal(signal.SIGTERM, stop)
    if NEW_GAME:
        log.warning("no database in %s yet, made a new and empty one. If there are players already, their data folder is"
                    " missing here: stop the server and mount it", DATA)
    with database_turn():
        heartbeat()   # first of all: the days the server was off are no missed days (outages.py)
        uids = accounts.all_ids(DB)
        for uid in uids:   # catch up on the days the server was off, for every account
            try:
                game.settle(DB, uid, accounts.now(accounts.get(DB, uid)))
            except Exception:   # one broken game must not keep the server (and everyone else) from starting
                DB.rollback()
                log.exception("could not catch up account id=%s, it is tried again on its next request", uid)
    if not uids:
        log.warning("no account yet and KW_PASSWORD is not set, nobody can log in")
    if HA_TOKEN_SHORT:
        log.error("KW_HA_TOKEN is shorter than %d characters and is NOT used (easy to guess). Set a long random "
                  "one (python3 -c 'import secrets; print(secrets.token_urlsafe(32))') or a token per account in ⚙",
                  HA_TOKEN_MIN)
    elif not HA_TOKEN:
        log.info("KW_HA_TOKEN is not set: Home Assistant only works with the tokens made in the accounts")
    if os.environ.get("KW_SOURCE_URL", SOURCE_URL).strip() != SOURCE_URL:
        log.warning("KW_SOURCE_URL is not an http(s) address, the page links to %s", SOURCE_URL)
    if not COOKIE_SECURE:
        log.warning("KW_COOKIE_SECURE=0: the login cookie also travels over plain HTTP. Only for local tests!")
    if TRUST_PROXY:
        log.info("KW_TRUST_PROXY=1: client addresses are taken from X-Forwarded-For")
    snapshots.start_nightly(DB_FILE)
    outages.start_heartbeat(heartbeat, database_turn)
    try:
        # Creating the server takes the port; only then is it really running.
        server = WebServer(("0.0.0.0", PORT), Handler)
        log.info("Kwesto is running on port %d", PORT)
        server.serve_forever()
    except KeyboardInterrupt:
        # Let the action that runs right now finish. The lock is kept: nothing new begins before the process ends.
        if LOCK.acquire(timeout=STOP_WAIT_SECONDS):
            DB.close()   # also puts kwesto.db-wal back into kwesto.db, unless the nightly copy runs right now
        log.info("Kwesto stopped. See you soon!")
    except OSError as e:
        if e.errno == 98:
            log.error("port %d is already in use. Is Kwesto still running in another terminal?", PORT)
        else:
            raise


if __name__ == "__main__":
    main()
