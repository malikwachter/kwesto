"""The web server of Kwesto. Python standard library only, no packages needed.

Start (locally, to try it out):
    KW_PASSWORD=test KW_COOKIE_SECURE=0 python3 app/server.py
Then in the browser: http://localhost:8080

What this file does:
  1. Serve the files from static/ (the app in the browser)
  2. Provide the API under /api/... (JSON in, JSON out)
  3. Check the login (name + password for the app, token for Home Assistant)
The game rules live in the package game/, accounts in accounts.py.

Settings via environment variables:
  KW_PASSWORD       password of the first account "admin", only used while no account exists yet
  KW_HA_TOKEN       shared token for Home Assistant, fallback for the per-account tokens made in ⚙ (empty = off)
  KW_HA_USER        whose game Home Assistant plays with KW_HA_TOKEN (account name, default: admin)
  KW_DATA           folder for the database (default: data)
  KW_PORT           port (default: 8080)
  KW_COOKIE_SECURE  1 = cookie only over HTTPS (default), 0 for local tests
  KW_SOURCE_URL     where this server's source code is (AGPL: changed it? point to your version)

Errors are sent as {"error": key, "params": {...}}. The app translates the key
(see static/i18n.js), so the server itself stays free of any language.
"""
import hashlib
import hmac
import ipaddress
import json
import logging
import math
import mimetypes
import os
import re
import secrets
import sys
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

import accounts
import backup
import changes
import courses
import db as database
import game
import legal
import qr
import rhythm
import sessions

DATA = Path(os.environ.get("KW_DATA", "data"))
PASSWORD = os.environ.get("KW_PASSWORD", "")
HA_TOKEN = os.environ.get("KW_HA_TOKEN", "")
HA_USER = os.environ.get("KW_HA_USER", "admin")
PORT = int(os.environ.get("KW_PORT", "8080"))
COOKIE_SECURE = os.environ.get("KW_COOKIE_SECURE", "1") == "1"
TRUST_PROXY = os.environ.get("KW_TRUST_PROXY", "0") == "1"
HA_TOKEN_MIN = 32                  # shorter tokens get a warning at the start
# Kwesto is under the AGPL: everyone who uses it over the network may get its source code. The page
# links there (login page and ⚙). Whoever runs a changed version sets KW_SOURCE_URL to their own code.
SOURCE_URL_DEFAULT = "https://github.com/malikwachter/kwesto"
SOURCE_URL = os.environ.get("KW_SOURCE_URL", SOURCE_URL_DEFAULT).strip()
if not re.fullmatch(r"https?://[^\s\"'<>]{1,300}", SOURCE_URL):
    SOURCE_URL = SOURCE_URL_DEFAULT   # (a warning follows at the start, see main())

# One log line per event, with time and level. Podman/journald collect it from the terminal output.
# Never into the log: passwords, tokens, cookies, quest titles. Typed input like a login name is
# written with %r (in quotes, a line break shows as \n), so nobody can forge extra log lines.
log = logging.getLogger("kwesto")
STATIC = (Path(__file__).parent / "static").resolve()
BODY_MAX = 100_000                 # biggest request the app sends (a quest with a long checklist) …
BODY_MAX_IMPORT = 2 * backup.IMPORT_MAX_BYTES   # … except an imported file (sent as text, its quotes and line breaks get escaped)
LOGIN_DELAY_SECONDS = 1.5          # wait after every wrong password (login, or asked again)
LOGIN_MAX_FAILS = accounts.MAX_FAILS        # wrong passwords in a row for one name ...
LOGIN_LOCK_SECONDS = accounts.LOCK_SECONDS  # ... then that name has to wait 5 minutes
LOGIN_FORGET_SECONDS = 3600       # a count with no wrong password for an hour may be forgotten
# (name, address) -> (wrong passwords in a row, locked until, last try). Only in memory: a restart
# forgets it, which is fine. Per name AND address: a stranger can't lock you out of your own name.
# Behind a reverse proxy the address is only right with KW_TRUST_PROXY=1 (see client_ip).
FAILED_LOGINS = {}
SIGNUP_MAX = 10                   # tries to create an account per client address ...
SIGNUP_MAX_ALL = 50               # ... and from all addresses together ...
SIGNUP_WINDOW_SECONDS = 3600      # ... within an hour (a bot can't fill the server, nor test many names)
# address (or "*" for all) -> times of its recent sign-up tries. Only in memory, like FAILED_LOGINS.
SIGNUPS = {}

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
    # os.open with 0o600 creates it readable for the owner only from the first moment
    # (write_text + chmod left it readable for others for a short while).
    with os.fdopen(os.open(_key_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        f.write(secrets.token_hex(32))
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


def forget_old_fails(now):
    """Many made-up names fill FAILED_LOGINS. Past 1000 entries, those that are not locked and had no
    wrong password for LOGIN_FORGET_SECONDS go. A running count stays, even if it is not locked yet:
    otherwise a flood of names would reset it and the guessing could go on. Call it inside the LOCK."""
    if len(FAILED_LOGINS) > 1000:
        for old in [w for w, (_, until, last) in FAILED_LOGINS.items()
                    if until < now and last < now - LOGIN_FORGET_SECONDS]:
            del FAILED_LOGINS[old]


def client_group(ip):
    """Who counts as one client for the limits: an IPv4 address, or a whole IPv6 /64 network.
    One home or one server gets a /64 and can use any of its addresses, so counting single
    IPv6 addresses would let one machine try without end."""
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    if address.version == 6 and address.ipv4_mapped:
        return str(address.ipv4_mapped)
    if address.version == 6:
        return str(ipaddress.ip_network(f"{address}/64", strict=False))
    return str(address)


def signup_wait(client, now):
    """Seconds this client (client_group) has to wait before its next sign-up try, 0 = it may.
    Counts the try, for the client and for all together (SIGNUP_MAX_ALL: many addresses at once).
    Call it inside the LOCK. Tries older than the window are forgotten here."""
    for key in list(SIGNUPS):
        SIGNUPS[key] = [t for t in SIGNUPS[key] if t > now - SIGNUP_WINDOW_SECONDS]
        if not SIGNUPS[key]:
            del SIGNUPS[key]
    mine, everyone = SIGNUPS.setdefault(client, []), SIGNUPS.setdefault("*", [])
    for recent, limit in ((mine, SIGNUP_MAX), (everyone, SIGNUP_MAX_ALL)):
        if len(recent) >= limit:
            return recent[0] + SIGNUP_WINDOW_SECONDS - now
    mine.append(now)
    everyone.append(now)
    return 0


# Which session the request that is running right now came with. Most API functions don't need it,
# only those about logins ("this device"). Every request runs in its own thread; threading.local
# gives each thread its own value, so two requests can never mix them up.
# Also the server's address as the browser named it (only for the label in the authenticator app).
this_request = threading.local()


def shown_host(host):
    """The Host header without the port, if it looks like an address, else "" (it is only a label)."""
    host = (host or "").rsplit(":", 1)[0] if (host or "").count(":") == 1 else (host or "")
    return host if re.fullmatch(r"[A-Za-z0-9.\-\[\]:]{1,100}", host) else ""


# ---------------------------------------------------------------------------
# API: every function gets (db, now, data, groups) and returns a dictionary.
# data = JSON from the request, groups = parts of the address (e.g. the quest id)
# ---------------------------------------------------------------------------
def name_of(db, uid):
    """The account name for the log (the id, if the account is gone)."""
    account = accounts.get(db, uid)
    return account["name"] if account else uid


def api_state(db, uid, now, data, g):
    account = accounts.get(db, uid)
    return game.state(db, uid, now) | {"account": accounts.view(account) | {"ha_linked": ha_linked(db, account)}}


def ha_linked(db, account):
    """Can Home Assistant play this game? With its own token, or as KW_HA_USER of the shared one.
    Then the app shows quest ids (HA can check off by id). Here and not in accounts.view:
    only the server knows KW_HA_TOKEN."""
    if account["ha_token"]:
        return True
    shared = accounts.find(db, HA_USER) if HA_TOKEN else None
    return bool(shared and shared["id"] == account["id"])


def api_stats(db, uid, now, data, g):
    """The statistics page. Its own address, so the year of data is only read when the page is opened."""
    return game.stats(db, uid, now)


def api_archive(db, uid, now, data, g):
    """The archive in the chronicle. Its own address: it grows with every done to-do, so it is only
    read when the page is opened, one page at a time, and without the projects' notes and tasks
    (see api_archive_project). ?show=all|project|todo|deleted &q=search words &before=bookmark."""
    return game.archive(db, uid, now, data.get("show", "all"), data.get("before"), data.get("q"))


def api_week(db, uid, now, data, g):
    """The week preview: only read when its popup opens, the state stays small."""
    return game.week_preview(db, uid, now)


def api_archive_project(db, uid, now, data, g):
    return {"project": game.archived_project(db, uid, now, int(g[0]))}


def api_archive_copy(db, uid, now, data, g):
    """The values for "make a copy" of an archive entry. Creating the copy is the normal /api/quests."""
    return {"quest": game.archived_copy(db, uid, now, int(g[0]))}


def api_archive_purge(db, uid, now, data, g):
    game.purge_quest(db, uid, now, int(g[0]))
    return {}


def api_changes(db, uid, now, data, g):
    """All versions with their release notes: only read when the player taps the version."""
    return {"version": changes.CURRENT, "changes": changes.VERSIONS}


def api_news_seen(db, uid, now, data, g):
    accounts.news_seen(db, uid)


def api_battle(db, uid, now, data, g):
    return {"battle": game.battle_view(db, uid, now)}


def api_battle_turn(db, uid, now, data, g):
    return game.player_battle_turn(db, uid, now, data.get("action"), data.get("quality", 0), data.get("item"))


def api_badges_seen(db, uid, now, data, g):
    """The page showed the new badges as toasts, or the app as a notification: no news any more."""
    game.badges_seen(db, uid, data.get("steps"))


def api_quest_new(db, uid, now, data, g, source="app"):
    new_id = game.add_quest(db, uid, now, data.get("title"), data.get("kind", "todo"), data.get("weight", 2),
                            data.get("rhythm") or "* * *", data.get("due"), source, data.get("start"),
                            data.get("checklist"), bool(data.get("bad")), data.get("habit_id"),
                            data.get("week_goal"), data.get("project_id"), data.get("milestones"), data.get("work_of"),
                            data.get("note"), reminder_of(data))
    return {"id": new_id}


def reminder_of(data):
    """The reminder settings the request sends (remind_time, remind_on, remind_before). Only the keys
    it really has: on an edit, a key left out keeps its value (see game.edit_quest)."""
    return {k: data[k] for k in game.REMIND_COLUMNS if k in data}


def api_rhythm(db, uid, now, data, g):
    """Preview for the form: is the expression valid, when are the next dates?"""
    start = data.get("start") or game.today_of(db, uid, now).isoformat()
    try:
        dates = rhythm.upcoming(data.get("expression", ""), datetime.fromisoformat(start).date())
    except rhythm.RhythmError as e:
        return {"valid": False, "error": e.key, "params": e.params}
    return {"valid": True, "parts": rhythm.describe(data["expression"]),
            "upcoming": [d.isoformat() for d in dates]}


def api_check(db, uid, now, data, g):
    """Without data it toggles (the page). The app's notification sends {"done": true, "day": "…"}:
    only ever checks off, and only on the notification's game day."""
    done, day = data.get("done"), data.get("day")
    if (done is not None and not isinstance(done, bool)) or (day is not None and not isinstance(day, str)):
        raise game.GameError("error.invalid_input")
    return {"messages": game.check_quest(db, uid, now, int(g[0]), done, day)}


def api_tap(db, uid, now, data, g):
    """Habits: +1 tap for today, or with {"undo": true} one tap back."""
    return {"messages": game.tap_habit(db, uid, now, int(g[0]), bool(data.get("undo")))}


def api_edit(db, uid, now, data, g):
    if "project_id" in data:   # all or nothing: a move that would fail stops the edit too
        game.check_move(db, uid, now, int(g[0]), data["project_id"])
    game.edit_quest(db, uid, now, int(g[0]), data.get("title"), data.get("weight", 2),
                    data.get("rhythm"), data.get("due"), data.get("checklist"), data.get("week_goal"),
                    data.get("milestones"), data.get("note"), data.get("hourglass") is True, reminder_of(data))
    if "project_id" in data:   # only to-dos and tasks send it: moving into, between or out of projects
        new_id, messages = game.move_quest(db, uid, now, int(g[0]), data["project_id"])
        return {"id": new_id, "messages": messages}


def api_check_item(db, uid, now, data, g):
    return {"messages": game.check_item(db, uid, now, int(g[0]))}


def api_delete(db, uid, now, data, g):
    return {"messages": game.delete_quest(db, uid, now, int(g[0]))}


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
    game.rename_pet(db, uid, data.get("name"), now)


def api_settings(db, uid, now, data, g):
    if "language" in data:
        accounts.set_language(db, uid, data["language"])
    if "prefs" in data:
        accounts.set_prefs(db, uid, data["prefs"])
    if "custom_css" in data:
        accounts.set_custom_css(db, uid, data["custom_css"])
    if "custom_css" in data or "prefs" in data:   # the "stylish" badge: right away, a setting has no game day
        acc = accounts.get(db, uid)
        game.check_style(db, uid, now, bool(acc["custom_css"]) and accounts.prefs_or_default(acc)["css"])
    if "leaderboard" in data:
        accounts.set_leaderboard(db, uid, data["leaderboard"])
    if "battle_deadline" in data:
        game.set_battle_deadline(db, uid, data["battle_deadline"])
    if "difficulty" in data:
        game.set_difficulty(db, uid, now, data["difficulty"])
    if "week_start" in data:
        game.set_week_start(db, uid, now, data["week_start"])
    if "day_change" in data or "timezone" in data:   # waits for the next game day if it would move today's
        if accounts.set_clock(db, uid, data.get("day_change"), data.get("timezone")):
            return {"messages": [game.msg("msg.clock_planned")]}


def api_ha_token_new(db, uid, now, data, g):
    """A new Home Assistant token for the own account. The answer is the only time it is ever shown."""
    return {"token": accounts.new_ha_token(db, uid, data.get("password"), data.get("code"))}


def api_ha_token_delete(db, uid, now, data, g):
    accounts.delete_ha_token(db, uid)


def api_accounts(db, uid, now, data, g):
    return {"accounts": accounts.overview(db, accounts.get(db, uid)["timezone"]), "signup": accounts.signup_open(db)}


def api_signup_setting(db, uid, now, data, g):
    accounts.set_signup(db, uid, data.get("admin_password"), data.get("open"))
    log.info("open sign-up switched %s by %r", "on" if data.get("open") else "off", name_of(db, uid))


# An admin's changes to accounts ask for the admin's own password ("admin_password"), like the
# player's own risky actions do: with a stolen admin cookie alone nobody can make themselves an
# admin account, reset the admin's password or delete accounts.
def api_account_new(db, uid, now, data, g):
    accounts.require_password(db, uid, data.get("admin_password"))
    new_id = accounts.create(db, data.get("name"), data.get("password"), data.get("role", "user"))
    game.settle(db, new_id, now)   # creates the hero right away
    log.info("account created: %r (%s) by %r", name_of(db, new_id), accounts.get(db, new_id)["role"], name_of(db, uid))
    return {"id": new_id}


def api_account_role(db, uid, now, data, g):
    accounts.require_password(db, uid, data.get("admin_password"))
    accounts.set_role(db, int(g[0]), data.get("role"))
    log.info("role changed: %r is now %s, by %r", name_of(db, int(g[0])), accounts.get(db, int(g[0]))["role"],
             name_of(db, uid))


def api_account_password(db, uid, now, data, g):
    accounts.require_password(db, uid, data.get("admin_password"))
    keep = this_request.session if int(g[0]) == uid else None   # the admin's own account: keep this device logged in
    accounts.set_password(db, int(g[0]), data.get("password"), keep_session=keep)
    log.info("password reset: %r by %r", name_of(db, int(g[0])), name_of(db, uid))


def api_account_delete(db, uid, now, data, g):
    accounts.require_password(db, uid, data.get("admin_password"))
    name = name_of(db, int(g[0]))   # before deleting, afterwards it is gone
    accounts.delete(db, int(g[0]))
    log.warning("account deleted: %r by %r", name, name_of(db, uid))


def api_delete_own_account(db, uid, now, data, g):
    """Delete your own account, with the password. Only the id goes into the log, not the name:
    the player wanted everything gone. An empty "_session" clears this device's cookie."""
    accounts.delete_own(db, uid, data.get("password"))
    log.warning("account deleted by its owner: id=%s", uid)
    return {"_session": ""}


def api_legal(db, uid, now, data, g):
    """Imprint and privacy notice: readable without logging in (uid and now are None here)."""
    return {"texts": legal.texts(db)}


def api_legal_save(db, uid, now, data, g):
    legal.save(db, data)
    log.info("imprint/privacy changed by %r, now shown: %s", name_of(db, uid), legal.shown(db) or "none")


def api_totp_setup(db, uid, now, data, g):
    """Step 1 of the two-factor setup: a new secret, as text and as QR code for the authenticator app."""
    result = accounts.totp_setup(db, uid, data.get("password"), this_request.host)
    return result | {"qr": qr.encode(result["uri"])}


def api_totp_enable(db, uid, now, data, g):
    """Step 2: the first code from the app. Returns the recovery codes, shown only this once."""
    codes = accounts.totp_enable(db, uid, data.get("code"))
    log.info("two-factor login switched on: %r", name_of(db, uid))
    return {"recovery": codes}


def api_totp_recovery(db, uid, now, data, g):
    codes = accounts.totp_new_recovery(db, uid, data.get("password"), data.get("code"))
    log.info("new recovery codes: %r", name_of(db, uid))
    return {"recovery": codes}


def api_totp_disable(db, uid, now, data, g):
    accounts.totp_disable(db, uid, data.get("password"), code=data.get("code"))
    log.info("two-factor login switched off: %r", name_of(db, uid))


def api_account_totp_off(db, uid, now, data, g):
    """An admin switches off someone's two-factor login (phone and recovery codes lost)."""
    accounts.require_password(db, uid, data.get("admin_password"))
    target = accounts.get_or_fail(db, int(g[0]))
    # A note in the player's own chronicle (in their game time), so they notice if they didn't ask
    # for it. Written first: totp_disable() commits both together.
    game.event(db, target["id"], accounts.now(target), "event.totp_off_by_admin", admin=name_of(db, uid))
    accounts.totp_disable(db, target["id"], check=False)
    log.warning("two-factor login switched off: %r by %r", name_of(db, int(g[0])), name_of(db, uid))


def api_password(db, uid, now, data, g):
    """Change your own password. All other devices are logged out, this one stays."""
    accounts.change_own_password(db, uid, data.get("old"), data.get("new"), this_request.session)
    log.info("password changed: %r", name_of(db, uid))


def api_sessions(db, uid, now, data, g):
    """The own logins for ⚙ Account. Only read when that page is opened."""
    zone = accounts.get(db, uid)["timezone"]
    return {"sessions": sessions.overview(db, uid, this_request.session, zone)}


def api_session_name(db, uid, now, data, g):
    sessions.rename(db, uid, int(g[0]), data.get("name"))


def api_session_end(db, uid, now, data, g):
    """Log out one device. No password: the worst a stolen cookie can do with it is log someone out.
    If it is this device, its cookie is cleared as well (like the normal logout)."""
    sid = int(g[0])
    sessions.end(db, uid, sid)
    log.info("device logged out: %r session %s", name_of(db, uid), sid)
    if sid == this_request.session:
        return {"_session": ""}


def api_sessions_end_others(db, uid, now, data, g):
    count = accounts.log_out_others(db, uid, data.get("password"), this_request.session)
    log.info("all other devices logged out: %r (%d)", name_of(db, uid), count)
    return {"count": count}


def api_dev_enable(db, uid, now, data, g):
    game.dev_enable(db, uid, now)
    log.info("dev mode switched on: %r", name_of(db, uid))


def api_dev_tool(db, uid, now, data, g):
    log.info("dev tool %r used by %r", g[0], name_of(db, uid))
    return {"messages": game.dev_tool(db, uid, now, g[0], data.get("item"), data.get("step"))}


def api_export(db, uid, now, data, g):
    """The own game as a file. "settings": true = with the settings (the "all" kind)."""
    with_settings = data.get("settings") is True
    day = game.today_of(db, uid, now).isoformat()
    return {"text": backup.export(db, uid, now, KEY, with_settings),
            "name": f"kwesto-{day}-{'all' if with_settings else 'game'}.json"}


def api_import_check(db, uid, now, data, g):
    """What a file holds, before importing it: date, signature, unknown things. Changes nothing."""
    return backup.read(db, uid, now, KEY, data.get("text"))[1]


def api_import(db, uid, now, data, g):
    messages = backup.import_file(db, uid, now, KEY, data.get("text"), data.get("password"))
    log.warning("game imported: %r", name_of(db, uid))
    return {"messages": messages}


def api_course_preview(db, uid, now, data, g):
    """Fetches a course page and lists its lessons. Changes nothing (like /api/import/check).
    The fetch may take seconds: it runs after the lock ("_after_lock"), so nobody else waits for it."""
    name = name_of(db, uid)

    def fetch_outside_lock():
        found = courses.preview(data.get("url"))
        for lesson in found["lessons"]:
            lesson["weight"] = courses.weight_for(lesson["minutes"])
        log.info("course preview by %r: %s lessons from %r (%s)", name, len(found["lessons"]),
                 found["url"], found["method"])
        return found
    return {"_after_lock": fetch_outside_lock}


def api_course_create(db, uid, now, data, g):
    """Creates a project with one task per lesson, from the list the player kept in the preview.
    Everything is checked first, so a bad lesson stops it before anything exists."""
    lessons = data.get("lessons")
    if not isinstance(lessons, list) or not 1 <= len(lessons) <= courses.LESSONS_MAX:
        raise game.GameError("error.course_no_lessons")
    tasks = []
    for lesson in lessons:
        if not isinstance(lesson, dict):
            raise game.GameError("error.invalid_input")
        url = lesson.get("url")
        tasks.append((game.clean_title(lesson.get("title")), game.clean_weight(lesson.get("weight", 1)),
                      url if isinstance(url, str) and url.startswith(("http://", "https://")) else None))
    # The course page goes into the project's note, unless the player wrote one
    note = data.get("note") or (data.get("url") if isinstance(data.get("url"), str) else None)
    project_id = game.add_quest(db, uid, now, data.get("title"), "project", data.get("weight", 2),
                                due=data.get("due"), milestones=data.get("milestones"), note=note)
    for title, weight, url in tasks:
        game.add_quest(db, uid, now, title, "todo", weight, project_id=project_id, note=url)
    return {"id": project_id, "tasks": len(tasks)}


def api_widget(db, uid, now, data, g):
    """For the Android app: its reminders, with ?home=1 the list for its widget "right now",
    with ?hero=1 the values for its widget "hero"."""
    return game.reminders(db, uid, now, accounts.prefs_or_default(accounts.get(db, uid)),
                          home=data.get("home") == "1", hero=data.get("hero") == "1")


def api_ha_status(db, uid, now, data, g):
    return game.ha_status(db, uid, now)


def api_ha_quest(db, uid, now, data, g):
    if data.get("project") is not None:   # HA knows titles, not ids: "project": "Move" makes a task in it
        data = data | {"project_id": game.ha_project_id(db, uid, now, data["project"])}
    return api_quest_new(db, uid, now, data, g, source="ha")


def api_ha_complete(db, uid, now, data, g):
    return {"messages": game.ha_complete(db, uid, now, data.get("id"), data.get("title"))}


# (method, address as a regular expression, function, who may call it)
#   "app"    any logged-in account
#   "tester" logged-in accounts with the role tester or admin (dev mode)
#   "admin"  logged-in accounts with the role admin
#   "ha"     Home Assistant with a token (plays the game of the token's account, or KW_HA_USER)
#   "public" anybody, without logging in. Only for texts the law wants readable for everybody.
#            Only GET (reading), never a game: the function gets no account (see the check below).
ROUTES = [
    ("GET", r"/api/legal", api_legal, "public"),
    ("POST", r"/api/legal", api_legal_save, "admin"),
    ("POST", r"/api/settings", api_settings, "app"),
    ("POST", r"/api/ha-token", api_ha_token_new, "app"),
    ("POST", r"/api/ha-token/delete", api_ha_token_delete, "app"),
    ("GET", r"/api/accounts", api_accounts, "admin"),
    ("POST", r"/api/accounts", api_account_new, "admin"),
    ("POST", r"/api/accounts/signup", api_signup_setting, "admin"),
    ("POST", r"/api/accounts/(\d{1,18})/role", api_account_role, "admin"),
    ("POST", r"/api/accounts/(\d{1,18})/password", api_account_password, "admin"),
    ("POST", r"/api/accounts/(\d{1,18})/delete", api_account_delete, "admin"),
    ("POST", r"/api/accounts/(\d{1,18})/totp/delete", api_account_totp_off, "admin"),
    ("POST", r"/api/totp/setup", api_totp_setup, "app"),
    ("POST", r"/api/totp/enable", api_totp_enable, "app"),
    ("POST", r"/api/totp/recovery", api_totp_recovery, "app"),
    ("POST", r"/api/totp/delete", api_totp_disable, "app"),
    ("POST", r"/api/password", api_password, "app"),
    ("POST", r"/api/account/delete", api_delete_own_account, "app"),
    ("GET", r"/api/sessions", api_sessions, "app"),
    ("POST", r"/api/sessions/(\d{1,18})/name", api_session_name, "app"),
    ("POST", r"/api/sessions/(\d{1,18})/delete", api_session_end, "app"),
    ("POST", r"/api/sessions/others/delete", api_sessions_end_others, "app"),
    ("POST", r"/api/export", api_export, "app"),
    ("POST", r"/api/import/check", api_import_check, "app"),
    ("POST", r"/api/import", api_import, "app"),
    ("POST", r"/api/course/preview", api_course_preview, "app"),
    ("POST", r"/api/course/create", api_course_create, "app"),
    ("POST", r"/api/dev/enable", api_dev_enable, "tester"),
    ("POST", r"/api/dev/(\w+)", api_dev_tool, "tester"),
    ("GET", r"/api/state", api_state, "app"),
    ("GET", r"/api/stats", api_stats, "app"),
    ("GET", r"/api/archive", api_archive, "app"),
    ("GET", r"/api/archive/(\d{1,18})", api_archive_project, "app"),
    ("GET", r"/api/archive/(\d{1,18})/copy", api_archive_copy, "app"),
    ("POST", r"/api/archive/(\d{1,18})/purge", api_archive_purge, "app"),
    ("GET", r"/api/week", api_week, "app"),
    ("GET", r"/api/widget", api_widget, "app"),
    ("GET", r"/api/changes", api_changes, "app"),
    ("POST", r"/api/news/seen", api_news_seen, "app"),
    ("GET", r"/api/battle", api_battle, "app"),
    ("POST", r"/api/battle/turn", api_battle_turn, "app"),
    ("POST", r"/api/badges/seen", api_badges_seen, "app"),
    ("POST", r"/api/quests", api_quest_new, "app"),
    ("POST", r"/api/rhythm", api_rhythm, "app"),
    ("POST", r"/api/quests/(\d{1,18})/check", api_check, "app"),
    ("POST", r"/api/quests/(\d{1,18})/tap", api_tap, "app"),
    ("POST", r"/api/quests/(\d{1,18})/edit", api_edit, "app"),
    ("POST", r"/api/quests/(\d{1,18})/delete", api_delete, "app"),
    ("POST", r"/api/checklist/(\d{1,18})/check", api_check_item, "app"),
    ("POST", r"/api/close-day", api_close_day, "app"),
    ("POST", r"/api/items/(\d{1,18})/use", api_item_use, "app"),
    ("POST", r"/api/items/(\d{1,18})/equip", api_item_equip, "app"),
    ("POST", r"/api/shop/(\w+)/buy", api_shop_buy, "app"),
    ("POST", r"/api/rewards", api_reward_new, "app"),
    ("POST", r"/api/rewards/(\d{1,18})/buy", api_reward_buy, "app"),
    ("POST", r"/api/rewards/(\d{1,18})/delete", api_reward_delete, "app"),
    ("POST", r"/api/pauses", api_pause, "app"),
    ("POST", r"/api/pet/name", api_pet_name, "app"),
    ("GET", r"/api/ha/status", api_ha_status, "ha"),
    ("POST", r"/api/ha/quest", api_ha_quest, "ha"),
    ("POST", r"/api/ha/complete", api_ha_complete, "ha"),
]
# A safety net for later changes: a "public" address that could change something would be a hole.
assert all(method == "GET" for method, _, _, who in ROUTES if who == "public"), "public routes may only read"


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
        """http.server calls this once per answer. Only API calls and errors are written:
        a line for every app.js or every /health check would hide what matters."""
        path = self.path.split("?")[0]   # without query parameters
        status = int(code) if str(code).isdigit() or isinstance(code, int) else 0
        if status < 400 and (not path.startswith("/api/") or path == "/api/rhythm"):
            return   # (/api/rhythm: the form preview asks on every click)
        log.info("%s %r -> %s ip=%s", self.command, path[:200], status or code, self.client_ip())

    def log_error(self, format, *args):
        """Broken requests that http.server answers itself (bad request line, timeout)."""
        log.warning("bad request from %s: %r", self.client_ip(), (format % args)[:200])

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

    def foreign_origin(self):
        """Browsers send "Origin" with every POST: the page the request comes from. If that is not
        this server, a foreign page tries to act in the user's name with their cookie (CSRF).
        Requests without Origin (Home Assistant, scripts) carry no borrowed browser cookie, they pass."""
        origin = self.headers.get("Origin")
        return origin is not None and urlsplit(origin).netloc != self.headers.get("Host")

    # --- Responses ---
    def respond(self, status, body, content_type="application/json; charset=utf-8", headers=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode()
        if content_type.startswith("application/json"):   # game data: never keep a copy in a cache
            headers = {"Cache-Control": "no-store"} | (headers or {})
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for k, v in (SECURITY_HEADERS | (headers or {})).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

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
                return self.respond(200, b"ok", "text/plain")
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
            log.warning("invalid input on %s %r: %r ip=%s", method, path[:200], str(e)[:200], self.client_ip())
            self.error(400, "error.invalid_input")
        except Exception:   # unexpected error = a bug: the whole traceback into the log, nothing to the outside
            log.exception("internal error on %s %r", method, path[:200])
            self.error(500, "error.internal")

    def api(self, method, path):
        # The media type exactly ("text/plain; application/json" is not JSON), a charset after ";" is fine.
        media_type = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if method == "POST" and media_type != "application/json":
            return self.error(415, "error.json_only")   # also protects against foreign forms
        if method == "POST" and self.foreign_origin():
            log.warning("foreign page refused: origin=%r path=%r ip=%s",
                        self.headers.get("Origin")[:100], path[:200], self.client_ip())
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
                    log.info("logout: %r ip=%s", name_of(DB, session["user_id"]), self.client_ip())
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
                        log.warning("home assistant: wrong or missing token, path=%r ip=%s", path[:200], self.client_ip())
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
                                    path[:200], self.client_ip())
                        return self.error(403, f"error.{who}_only")
                account = accounts.apply_clock(DB, account)  # a waiting day change or time zone, once its day has come
                now = accounts.now(account)                  # with the dev mode's time travel
                game.settle(DB, account["id"], now)          # settle past days first
                # A function that only does something returns nothing: then the answer is just {"ok": true}.
                result = function(DB, account["id"], now, data, match.groups()) or {}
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
        ip, shown = self.client_ip(), name[:60]
        who, now = (name, client_group(ip)), time.time()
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
        uid = accounts.check_login(account, data.get("password"))   # scrypt: others may work meanwhile
        session = second = None
        if uid:
            with database_turn():
                now_stored = accounts.get(DB, uid)
                # Same password as when it was checked (not reset meanwhile, account not deleted)
                if now_stored and now_stored["password"] == account["password"]:
                    # With two-factor login the code comes along, in the same request as the password.
                    # Until it is right the try stays counted: guessing codes locks the name like
                    # guessing passwords (the page sends the password again with the code).
                    second = accounts.second_factor(DB, now_stored, data.get("code"))
                    if second in ("ok", "recovery"):
                        session = create_session(DB, uid, self.headers.get("User-Agent"))
                        FAILED_LOGINS.pop(who, None)
                        left = accounts.recovery_left(accounts.get(DB, uid))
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
        ip = self.client_ip()
        with database_turn():   # the answer goes out after the lock: a slow client holds up nobody
            closed = not accounts.signup_open(DB)
            wait = 0 if closed else signup_wait(client_group(ip), time.time())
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
    logging.basicConfig(level=logging.INFO, stream=sys.stdout,
                        format="%(asctime)s %(levelname)-7s %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
    with database_turn():
        uids = accounts.all_ids(DB)
        for uid in uids:   # catch up on the days the server was off, for every account
            try:
                game.settle(DB, uid, accounts.now(accounts.get(DB, uid)))
            except Exception:   # one broken game must not keep the server (and everyone else) from starting
                DB.rollback()
                log.exception("could not catch up account id=%s, it is tried again on its next request", uid)
    if not uids:
        log.warning("no account yet and KW_PASSWORD is not set, nobody can log in")
    if not HA_TOKEN:
        log.info("KW_HA_TOKEN is not set: Home Assistant only works with the tokens made in the accounts")
    elif len(HA_TOKEN) < HA_TOKEN_MIN:
        log.warning("KW_HA_TOKEN is shorter than %d characters: easy to guess, better use a long random one",
                    HA_TOKEN_MIN)
    if os.environ.get("KW_SOURCE_URL", SOURCE_URL).strip() != SOURCE_URL:
        log.warning("KW_SOURCE_URL is not an http(s) address, the page links to %s", SOURCE_URL)
    if not COOKIE_SECURE:
        log.warning("KW_COOKIE_SECURE=0: the login cookie also travels over plain HTTP. Only for local tests!")
    if TRUST_PROXY:
        log.info("KW_TRUST_PROXY=1: client addresses are taken from X-Forwarded-For")
    try:
        # Creating the server takes the port; only then is it really running.
        server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
        log.info("Kwesto is running on port %d", PORT)
        server.serve_forever()
    except KeyboardInterrupt:
        log.info("Kwesto stopped. See you soon!")
    except OSError as e:
        if e.errno == 98:
            log.error("port %d is already in use. Is Kwesto still running in another terminal?", PORT)
        else:
            raise


if __name__ == "__main__":
    main()
