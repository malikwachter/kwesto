"""Accounts: who may log in, with which role, and their settings.

Roles (each one may do everything the one before it may):
  user    plays the game
  tester  may also switch on the dev mode to try things out (makes it a test account for good)
  admin   may also manage accounts (create, change role, reset password, delete)

Passwords are never stored, only a hash made with scrypt (Python standard library).
A hash cannot be turned back into the password; at login the typed password is
hashed again and the two hashes are compared.
"""
import hashlib
import json
import hmac
import re
import secrets
import time
import zoneinfo
from datetime import datetime, timedelta

import changes
from db import delete_game
import game
from game import GameError
import sessions
import totp

# ---------------------------------------------------------------------------
# Tuning knobs
# ---------------------------------------------------------------------------
ROLES = ["user", "tester", "admin"]        # in order: every role may do what the ones before it may
LANGUAGES = ["de", "en"]                  # must match LANGUAGES in static/i18n.js (one file i18n-<code>.js each)
NAME_PATTERN = r"[A-Za-z0-9_.-]{1,30}"    # only plain letters: "аdmin" with a Cyrillic а would look like "admin"
PASSWORD_MIN = 8
PASSWORD_MAX = 256                        # long passphrases are welcome, endless ones are not
SCRYPT = {"n": 2**16, "r": 8, "p": 1}     # how much work one hash costs: slows down guessing
OLD_SCRYPT = {"n": 2**14, "r": 8, "p": 1}  # the cost of hashes from before v0.12 ("salt$hash", no cost stored)
MAX_FAILS = 5                             # wrong passwords in a row (login, or asked again) ...
LOCK_SECONDS = 300                        # ... then 5 minutes without any password check
HA_TOKEN_BYTES = 32                       # random bytes in a Home Assistant token: far too many to guess
HA_TOKEN_PREFIX = "kw_"                   # makes the token recognisable (in HA's config, in a leak scanner)
# Display settings: name -> allowed values, the first one is the default. They change nothing in the game,
# but live in the account so a phone and a desktop look the same. Must match PAGES in static/core.js.
PREFS = {
    "start": ("quests", "hero", "shop", "chronicle", "stats", "settings"),   # page shown after opening the app
    "bag": ("all", "gear", "use", "decor"),   # tab of the inventory on the hero page
    "font": ("normal", "small", "large"),
    "calm": (False, True),             # fewer animations
    "vibrate": (True, False),          # short vibration patterns (boss hit, critical hit, level-up), phones only
    "sound": (False, True),            # a tone while the battle pointer is in the zone: aiming without looking
    "rail": (False, True),             # desktop sidebar folded to icons
    "done": ("fold", "normal", "end"),  # done quests: folded behind one line / where they are / at the end
    "confirm_delete": (True, False),   # ask before deleting a quest
    "weight": (2, 1, 3),               # weight a new quest starts with in the form
    "milestones": tuple(range(1, 13)),   # milestones a new project starts with (game.PROJECT_MILESTONES_MAX)
    "sort": ("weight", "created", "title"),   # old: one order for all lists; now only the start value of LISTS
    # color scheme; the first one is the default (Glut). Old "lava" is gone: set_prefs turns it into "glut",
    # and a saved "lava" that is still in an account reads as the default too. auto follows the device.
    "theme": ("glut", "dark", "light", "contrast", "auto", "forest", "ocean", "rubin", "verlies", "arcade", "handheld", "siegel", "kohle"),
    # bar look: standard = what the color scheme says (later Rubin: symbols), bars, or symbols
    "bars": ("standard", "bars", "icons"),
    "css": (True, False),              # the own CSS (set_custom_css) is used; off keeps the text
    "date": ("auto", "dmy", "mdy", "iso"),   # dates: like the language / 11.12. / 12/11 / 2026-12-11 (with year)
    "clock": ("24", "12"),             # times: 16:30 / 4:30 PM; first value = how it always looked
    # Reminders of the Android app (game.reminders): each kind on or off. Quiet hours are Android's own
    # "do not disturb", so they are not here.
    "remind_battle": (True, False),    # battle waiting, before its deadline
    "remind_result": (True, False),    # result of an auto battle
    "remind_badge": (True, False),     # a new badge (game.badge_news), mostly from the day change
    "remind_evening": (True, False),   # quests still open in the evening (with the streak if it is at risk)
    "remind_hour": game.REMIND_EVENING_HOURS,   # … at this hour; deadlines count from it too
    "remind_daily": (True, False),     # a daily's own time (each daily has its own switch, off at first)
    "remind_due": (True, False),       # a to-do's or project's deadline and milestones (each quest picks how early)
    "remind_week_goal": (True, False),   # a habit's weekly goal needs every day left
    "remind_hp": (True, False),        # HP low, in the morning
    "remind_overdue": (True, False),   # a project overdue and quiet for days
    "remind_encounter": (True, False),   # a random encounter waits (the boss widget shows it anyway)
    "remind_goal": (True, False),      # enough gold for the reward saved for
    "remind_morning": (False, True),   # overview of the day, in the morning
    "remind_morning_hour": game.REMIND_MORNING_HOURS,   # … at this hour (also HP low and overdue)
    "remind_review": (False, True),    # week review on the week's last day
    "remind_sticky": (False, True),    # quiet lasting notification with the quests open today
    "remind_promote": (False, True),   # … highlighted in the status bar (Android 16, only if the app can)
}
# Order and filter of each quest list (⇅ and ⏷ above the list), saved as the pref "lists":
#   {"daily": {"sort": "weight", "rev": false, "stars": [1, 2, 3], "today": false, "only": [],
#              "labels": [], "compact": false}, ...}
# sort: what a list can be ordered by (each has its natural direction, "rev" turns it round).
# only: filters that keep just the quests with a checklist / a note / overdue ones.
# today: dailies only, also show the ones not due today (hidden by default).
# labels: only quests with one of these labels (ids; 0 = without any label), empty = no label filter.
# compact: one line per quest. labels and compact came with v0.12: a view without them gets them empty/off.
# Must match LIST_SORTS and LIST_ONLY in static/core.js.
LISTS = {
    "daily": {"sorts": ("weight", "created", "title", "urgency", "streak", "progress", "time"), "only": ("checklist", "note")},
    "todo": {"sorts": ("weight", "created", "title", "urgency", "progress"), "only": ("checklist", "note", "overdue")},
    "habit": {"sorts": ("weight", "created", "title", "streak"), "only": ("note",)},
    "project": {"sorts": ("weight", "created", "title", "urgency", "progress"), "only": ("note", "overdue")},
    "task": {"sorts": ("weight", "created", "title", "progress"), "only": ("checklist", "note")},
}
# The first-visit tour of each page (tour.js), saved as the pref "tour": the pages whose tour was seen,
# or ["skip"] after "skip the tour". An account from before the tour has none saved: it knows the game, so
# that reads as ["skip"] (help can start the tour again).
TOUR = ("quests", "hero", "shop", "chronicle", "stats", "settings", "skip")
CUSTOM_CSS_MAX = 20_000   # characters of own CSS: room for a whole color scheme, small enough for every answer


# ---------------------------------------------------------------------------
# Passwords
# ---------------------------------------------------------------------------
def scrypt(password, salt, n, r, p):
    # scrypt needs 128 * r * n bytes of memory (64 MB for 2**16); Python refuses more than 32 MB
    # unless maxmem allows it
    return hashlib.scrypt(password.encode(errors="surrogatepass"), salt=salt, n=n, r=r, p=p, maxmem=256 * r * n)


def hash_password(password):
    """Returns "scrypt$16$8$1$salt$hash": the cost (n as a power of two, r, p) is stored with the hash,
    so a later version can raise it without breaking the hashes already stored.
    The random salt makes the same password look different every time."""
    salt = secrets.token_bytes(16)
    c = SCRYPT
    return f"scrypt${c['n'].bit_length() - 1}${c['r']}${c['p']}${salt.hex()}${scrypt(password, salt, **c).hex()}"


def read_hash(stored):
    """(cost, salt, digest) of a stored hash. The old shape "salt$hash" had the fixed OLD_SCRYPT cost."""
    parts = stored.split("$")
    if len(parts) == 6 and parts[0] == "scrypt":
        return {"n": 2 ** int(parts[1]), "r": int(parts[2]), "p": int(parts[3])}, parts[4], parts[5]
    salt, _, digest = stored.partition("$")
    return OLD_SCRYPT, salt, digest


def needs_rehash(stored):
    """Made with another cost than today's: it gets a new hash at the next successful login."""
    return read_hash(stored)[0] != SCRYPT


DUMMY_HASH = hash_password(secrets.token_hex(16))   # for log_in() with an unknown name, see there


def password_ok(password, stored):
    cost, salt, digest = read_hash(stored)
    test = scrypt(password, bytes.fromhex(salt), **cost)
    return hmac.compare_digest(test.hex(), digest)   # compare_digest: takes the same time either way


def rehash(db, uid, password_hash):
    """Stores a hash made with today's cost (made outside the database lock, see server.py login).
    Sessions and the Home Assistant token stay: the password itself is the same."""
    db.execute("UPDATE accounts SET password = ? WHERE id = ?", (password_hash, uid))
    db.commit()


# ---------------------------------------------------------------------------
# Accounts
# ---------------------------------------------------------------------------
def create(db, name, password, role="user", check_password=True):
    """Creates an account and returns its id. The game itself starts on the first request (game.settle)."""
    name = name.strip() if isinstance(name, str) else ""
    if not re.fullmatch(NAME_PATTERN, name):
        raise GameError("error.bad_account_name")
    if check_password:
        check_new_password(password)
    if role not in ROLES:
        raise GameError("error.bad_role")
    if find(db, name):
        raise GameError("error.account_exists")
    uid = last_account_id(db) + 1   # never an id that a deleted account had
    # A new player starts on the running version: "new in …" only shows after the next update.
    db.execute("INSERT INTO accounts (id, name, password, role, news_seen) VALUES (?, ?, ?, ?, ?)",
               (uid, name, hash_password(password), role, changes.seen_now()))
    db.execute("INSERT OR REPLACE INTO counters (name, value) VALUES ('last_account_id', ?)", (uid,))
    db.commit()
    return uid


def last_account_id(db):
    """The highest account id ever given out, deleted accounts included (see "counters" in db.py).
    max(id) covers databases from before the counter existed."""
    return db.execute("""SELECT max(coalesce((SELECT value FROM counters WHERE name = 'last_account_id'), 0),
                                    coalesce((SELECT max(id) FROM accounts), 0))""").fetchone()[0]


def ensure_first_admin(db, password):
    """Without any account nobody could log in. So on the very first start an account
    "admin" is created with the password from KW_PASSWORD. It gets id 1, which means
    a game from the time before accounts becomes its game. Later starts change nothing."""
    if db.execute("SELECT 1 FROM accounts").fetchone() or not password:
        return None
    # The short local test password ("test") must work too, so no length check here.
    return create(db, "admin", password, "admin", check_password=False)


# ---------------------------------------------------------------------------
# Open sign-up
# ---------------------------------------------------------------------------
# Off by default: only the admin creates accounts. Switched on in ⚙ (accounts), anybody who can
# reach the server may create one for themselves (role "user"), in the browser or the Android app.
# Stored in the table "site" like the imprint: it belongs to the server, no backup holds it.
def signup_open(db):
    return db.execute("SELECT 1 FROM site WHERE key = 'signup' AND value = '1'").fetchone() is not None


def set_signup(db, admin_uid, admin_password, on):
    """Switch open sign-up on or off. Asks for the admin's own password, like every other change to
    accounts: with a stolen admin cookie alone nobody can open the door for their own accounts."""
    require_password(db, admin_uid, admin_password)
    if not isinstance(on, bool):
        raise GameError("error.invalid_input")
    if on:
        db.execute("INSERT INTO site (key, value) VALUES ('signup', '1') "
                   "ON CONFLICT (key) DO UPDATE SET value = excluded.value")
    else:
        db.execute("DELETE FROM site WHERE key = 'signup'")
    db.commit()


def check_new_password(password):
    if not isinstance(password, str) or len(password) < PASSWORD_MIN:
        raise GameError("error.password_too_short", min=PASSWORD_MIN)
    if len(password) > PASSWORD_MAX:
        raise GameError("error.password_too_long", max=PASSWORD_MAX)


def find(db, name):
    if not isinstance(name, str):
        return None
    return db.execute("SELECT * FROM accounts WHERE name = ?", (name.strip(),)).fetchone()


def get(db, uid):
    return db.execute("SELECT * FROM accounts WHERE id = ?", (uid,)).fetchone()


def log_in(db, name, password):
    """Returns the account id, or None. Unknown name and wrong password look the same from outside,
    so nobody can find out which names exist. That includes the time: checking a password takes
    a moment (scrypt), so for an unknown name a made-up hash is checked as well. Otherwise a fast
    "no" would give away that the name does not exist."""
    return check_login(find(db, name), password)


def check_login(account, password):
    """log_in() without the database: the account row (or None for an unknown name) was read before.
    So the server can run the slow scrypt outside its database lock (server.py, login)."""
    if not isinstance(password, str) or len(password) > PASSWORD_MAX:
        account, password = None, ""   # can never be right, but takes the same time
    ok = password_ok(password, account["password"] if account else DUMMY_HASH)
    if account and needs_rehash(account["password"]):
        # An old hash is checked faster than an unknown name's DUMMY_HASH. Without this extra work
        # the time would tell that the name exists.
        password_ok(password, DUMMY_HASH)
    return account["id"] if account and ok else None


def may(account, role):
    """Does the account have at least this role? may(a, "tester") is true for testers and admins."""
    return ROLES.index(account["role"]) >= ROLES.index(role)


def get_or_fail(db, uid):
    account = get(db, uid)
    if not account:
        raise GameError("error.account_missing")
    return account


def is_last_admin(db, account):
    """Without an admin nobody could manage accounts any more, so the last one must stay."""
    if account["role"] != "admin":
        return False
    return db.execute("SELECT COUNT(*) FROM accounts WHERE role = 'admin'").fetchone()[0] <= 1


def set_password(db, uid, password, keep_session=None):
    """New password (own change or admin reset). Every device that was logged in into this account
    has to log in again, except keep_session: the device the change was made on."""
    get_or_fail(db, uid)
    check_new_password(password)
    # The Home Assistant token goes too: a new password means "every way in is new".
    db.execute("UPDATE accounts SET password = ?, ha_token = NULL, ha_token_used = NULL WHERE id = ?",
               (hash_password(password), uid))
    sessions.end_all(db, uid, keep=keep_session)
    db.commit()   # both together: never a new password with the old logins still alive


# account id -> (wrong passwords in a row, locked until) for require_password. Only in memory,
# like the login's counters (server.py): a restart forgets it, which is fine.
FAILED_PASSWORDS = {}


def require_password(db, uid, password, when=None):
    """For actions that need the password once more (new password, HA token, deleting, importing,
    an admin's changes to accounts), so someone at an unlocked phone or with a stolen cookie can't
    do them. Returns the account. Like the login, MAX_FAILS wrong passwords lock it for a while:
    otherwise a stolen cookie could guess the password as fast as scrypt runs. While locked the
    right password doesn't help either, so guessing can't just go on. (The server waits a moment
    after every wrong one, see server.py.)"""
    account = get_or_fail(db, uid)
    when = time.time() if when is None else when
    fails, locked_until = FAILED_PASSWORDS.get(uid, (0, 0))
    if locked_until > when:
        raise GameError("error.too_many_logins", minutes=LOCK_SECONDS // 60)
    if not password_ok(str(password or ""), account["password"]):
        fails += 1
        FAILED_PASSWORDS[uid] = (fails, when + LOCK_SECONDS if fails >= MAX_FAILS else 0)
        raise GameError("error.wrong_old_password")
    FAILED_PASSWORDS.pop(uid, None)
    return account


# ---------------------------------------------------------------------------
# Two-factor login (6-digit code from an authenticator app, see totp.py)
# ---------------------------------------------------------------------------
# Optional for every account. Set up in ⚙: password, then scan the QR code, then type the first code
# (only then is it switched on: a mistyped secret can't lock anybody out). An admin can switch it off
# for an account whose phone and recovery codes are both gone.
def totp_setup(db, uid, password, host=""):
    """A new secret, waiting for its first code (totp_enable). Returns what the page shows."""
    account = require_password(db, uid, password)
    if account["totp_secret"]:
        raise GameError("error.totp_on_already")
    secret = totp.new_secret()
    db.execute("UPDATE accounts SET totp_pending = ? WHERE id = ?", (secret, uid))
    db.commit()
    return {"secret": secret, "uri": totp.uri(secret, account["name"], host)}


def totp_enable(db, uid, code, when=None):
    """The first code from the app proves it has the secret: now the login asks for codes.
    Returns the recovery codes, shown this once."""
    account = get_or_fail(db, uid)
    if not account["totp_pending"]:
        raise GameError("error.totp_no_setup")
    step = totp.matching_step(account["totp_pending"], totp.normalize(code), time.time() if when is None else when)
    if step is None:
        raise GameError("error.wrong_code")
    db.execute("UPDATE accounts SET totp_secret = totp_pending, totp_pending = NULL, totp_step = ? WHERE id = ?",
               (step, uid))
    return new_recovery_codes(db, uid)   # commits both together


def totp_new_recovery(db, uid, password, code=None):
    """New recovery codes; the old ones stop working (e.g. after the paper with them got lost)."""
    account = require_password(db, uid, password)
    if not account["totp_secret"]:
        raise GameError("error.totp_off")
    require_code(db, uid, code)
    return new_recovery_codes(db, uid)


def new_recovery_codes(db, uid):
    """Stores the hashes of new recovery codes (the old ones stop working) and returns the codes."""
    codes = totp.new_recovery_codes()
    db.execute("UPDATE accounts SET totp_recovery = ? WHERE id = ?",
               (json.dumps([totp.recovery_hash(c) for c in codes]), uid))
    db.commit()
    return codes


def totp_disable(db, uid, password=None, check=True, code=None):
    """Switch the two-factor login off: by the player (with the password and a code) or by an admin
    (check=False, the admin's own password was asked for before)."""
    if check:
        require_password(db, uid, password)
        require_code(db, uid, code)
    else:
        get_or_fail(db, uid)
    db.execute("""UPDATE accounts SET totp_secret = NULL, totp_pending = NULL, totp_step = NULL,
                  totp_recovery = NULL WHERE id = ?""", (uid,))
    db.commit()
    FAILED_CODES.pop(uid, None)


def recovery_left(account):
    return len(json.loads(account["totp_recovery"] or "[]"))


# account id -> (wrong codes in a row, locked until). Per account, not per address: only someone who
# knows the password gets this far, and a guesser with many addresses must not get more tries.
FAILED_CODES = {}


def second_factor(db, account, code, when=None):
    """The login's second step, after the right password. Returns
    "ok"       no two-factor login, or the right 6-digit code
    "recovery" a recovery code was used (it is gone now)
    "missing"  a code is needed but none came: the page asks for it
    "wrong"    neither a fitting code nor an unused recovery code
    "locked"   MAX_FAILS wrong codes in a row: no code is checked for LOCK_SECONDS
    Call it inside the server's lock: the used step is written, so the same code can't log in twice."""
    if not account["totp_secret"]:
        return "ok"
    if not isinstance(code, str) or not code.strip():
        return "missing"
    when = time.time() if when is None else when
    uid = account["id"]
    fails, locked_until = FAILED_CODES.get(uid, (0, 0))
    if locked_until > when:
        return "locked"
    result = check_code(db, account, totp.normalize(code), when)
    if result == "wrong":
        fails += 1
        FAILED_CODES[uid] = (fails, when + LOCK_SECONDS if fails >= MAX_FAILS else 0)
    else:
        FAILED_CODES.pop(uid, None)
    return result


def require_code(db, uid, code, when=None):
    """With two-factor login on, changes that would keep someone in for good (switching it off,
    new recovery codes, a Home Assistant token) also need a code: a stolen cookie plus the password
    are not enough then. A recovery code counts too (phone lost). Wrong codes count like at login.
    Without two-factor login this does nothing. Call it after require_password()."""
    result = second_factor(db, get_or_fail(db, uid), code, when)
    if result == "missing":
        raise GameError("error.code_required")
    if result == "wrong":
        raise GameError("error.wrong_code")
    if result == "locked":
        raise GameError("error.too_many_logins", minutes=LOCK_SECONDS // 60)


def check_code(db, account, text, when):
    """second_factor() without the counting: "ok", "recovery" or "wrong"."""
    if not text:
        return "wrong"
    if totp.is_code(text):
        step = totp.matching_step(account["totp_secret"], text, when, account["totp_step"])
        if step is None:
            return "wrong"
        db.execute("UPDATE accounts SET totp_step = ? WHERE id = ?", (step, account["id"]))
        db.commit()
        return "ok"
    hashes = json.loads(account["totp_recovery"] or "[]")
    digest = totp.recovery_hash(text)
    if digest not in hashes:
        return "wrong"
    hashes.remove(digest)
    db.execute("UPDATE accounts SET totp_recovery = ? WHERE id = ?", (json.dumps(hashes), account["id"]))
    db.commit()
    return "recovery"


def log_out_others(db, uid, password, this_session):
    """"Log out all other devices": with the password, so someone with a stolen cookie can't
    throw the owner out of all their devices. Returns how many were logged out."""
    require_password(db, uid, password)
    count = sessions.end_all(db, uid, keep=this_session)
    db.commit()
    return count


def change_own_password(db, uid, old, new, this_session=None):
    """The old password is asked for, so someone at an unlocked phone can't take over the account.
    This device stays logged in, all others are logged out."""
    require_password(db, uid, old)
    set_password(db, uid, new, keep_session=this_session)


# ---------------------------------------------------------------------------
# Home Assistant token (one per account)
# ---------------------------------------------------------------------------
def ha_token_hash(token):
    """sha256 is enough here (passwords need the slow scrypt): the token is long and random,
    so there is nothing to guess even with a fast hash. And fast matters: HA asks often."""
    return hashlib.sha256(token.encode()).hexdigest()


def new_ha_token(db, uid, password, code=None):
    """Creates a new token (the old one stops working) and returns it. It is shown only this once:
    only its hash is stored. The password (and with two-factor login a code) is asked for, so a
    stolen cookie can't make itself a lasting way in."""
    require_password(db, uid, password)
    require_code(db, uid, code)
    token = HA_TOKEN_PREFIX + secrets.token_urlsafe(HA_TOKEN_BYTES)
    db.execute("UPDATE accounts SET ha_token = ?, ha_token_used = NULL WHERE id = ?", (ha_token_hash(token), uid))
    db.commit()
    return token


def delete_ha_token(db, uid):
    db.execute("UPDATE accounts SET ha_token = NULL, ha_token_used = NULL WHERE id = ?", (uid,))
    db.commit()


def find_by_ha_token(db, token, when=None):
    """The account this token belongs to, or None. Also notes when it was used (to the minute,
    real time in the account's time zone, not the server's: in a container that is often UTC),
    so the owner can see whether HA is connected, or someone else uses the token."""
    if not isinstance(token, str) or not token.startswith(HA_TOKEN_PREFIX):
        return None
    account = db.execute("SELECT * FROM accounts WHERE ha_token = ?", (ha_token_hash(token),)).fetchone()
    if account:
        used = (when or clock(account["timezone"])).strftime("%Y-%m-%d %H:%M")
        if account["ha_token_used"] != used:   # HA may ask every few seconds: write once per minute at most
            db.execute("UPDATE accounts SET ha_token_used = ? WHERE id = ?", (used, account["id"]))
            db.commit()
    return account


def set_role(db, uid, role):
    account = get_or_fail(db, uid)
    if role not in ROLES:
        raise GameError("error.bad_role")
    if role != "admin" and is_last_admin(db, account):
        raise GameError("error.last_admin")
    # test_account stays as it is: once a test account, always a test account (even as "user").
    db.execute("UPDATE accounts SET role = ? WHERE id = ?", (role, uid))
    db.commit()


def delete(db, uid):
    """Deletes the account together with its whole game. Cannot be undone."""
    account = get_or_fail(db, uid)
    if is_last_admin(db, account):
        raise GameError("error.last_admin")
    delete_game(db, uid)
    sessions.end_all(db, uid)   # not in delete_game: the dev reset and an import keep you logged in
    db.execute("DELETE FROM accounts WHERE id = ?", (uid,))
    db.commit()
    # With WAL, changes first go to a second file (kwesto.db-wal) and old page copies can stay
    # there for a while. The checkpoint writes everything into the main file and empties the WAL,
    # so nothing of the account is left anywhere (secure_delete has zeroed the rows, see db.py).
    db.execute("PRAGMA wal_checkpoint(TRUNCATE)")


def delete_own(db, uid, password):
    """A player deletes their own account, at once and for good. The password is asked for,
    so nobody at an unlocked phone (or with a stolen cookie) can wipe someone else's game."""
    require_password(db, uid, password)
    delete(db, uid)


def all_ids(db):
    return [row["id"] for row in db.execute("SELECT id FROM accounts ORDER BY id")]


def overview(db, zone=None):
    """The list for the admin. Without password hashes, of course. "Last active" in the admin's
    time zone (`zone`): to the admin, 20:00 should mean 20:00 on their own clock."""
    rows = db.execute("""SELECT id, name, role, test_account, last_active, totp_secret IS NOT NULL AS totp
                         FROM accounts ORDER BY name""")
    return [dict(r) | {"last_active": sessions.shown(r["last_active"], zone)} for r in rows]


def view(account):
    """What the app may know about the logged-in account."""
    return {"name": account["name"], "role": account["role"], "language": account["language"],
            "test_account": bool(account["test_account"]), "on_leaderboard": bool(account["on_leaderboard"]),
            "ha_token": bool(account["ha_token"]), "ha_token_used": account["ha_token_used"],
            "day_change_hour": account["day_change_hour"], "timezone": account["timezone"],
            "battle_deadline_hour": account["battle_deadline_hour"], "prefs": prefs(account),
            "custom_css": account["custom_css"] or "",
            "totp": bool(account["totp_secret"]), "totp_recovery_left": recovery_left(account),
            "clock_next": clock_settings(account) if account["clock_next"] else None,
            "version": changes.CURRENT, "news": changes.unseen(account["news_seen"])}


def clock(zone):
    """The wall-clock time in a time zone, without the zone attached ("naive"), like every time in the
    database. Empty zone = the server's own clock (a container often runs on UTC)."""
    if not zone:
        return datetime.now()
    return datetime.now(zoneinfo.ZoneInfo(zone)).replace(tzinfo=None)


def now(account):
    """The account's game time: its time zone's clock plus the dev mode's time travel (0 for normal
    accounts). Every request uses this instead of datetime.now(), so both reach every rule."""
    return clock(account["timezone"]) + timedelta(minutes=account["time_offset"])


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
def set_leaderboard(db, uid, on):
    """Show or hide your own numbers on the other players' leaderboard."""
    if not isinstance(on, bool):
        raise GameError("error.invalid_input")
    db.execute("UPDATE accounts SET on_leaderboard = ? WHERE id = ?", (int(on), uid))
    db.commit()


def allowed_pref(key, value):
    """True if value is one of the choices. The type must match too: in Python 1 == True,
    but a 1 sent instead of true is a mistake we don't want to store."""
    if key == "lists":
        return allowed_lists(value)
    if key == "tour":
        return isinstance(value, list) and all(type(v) is str and v in TOUR for v in value) and len(set(value)) == len(value)
    return key in PREFS and any(value == v and type(value) is type(v) for v in PREFS[key])


def list_default(name, old_sort="weight"):
    """A list's view before the player changed it: the order from the old single setting ("sort"),
    all stars, and for dailies the ones not due today hidden."""
    return {"sort": old_sort if old_sort in LISTS[name]["sorts"] else "weight", "rev": False,
            "stars": [1, 2, 3], "today": False, "only": []} | VIEW_LATER


VIEW_KEYS = {"sort", "rev", "stars", "today", "only"}   # every view has these …
VIEW_LATER = {"labels": [], "compact": False}           # … and these since v0.12 (older pages don't send them)


def allowed_view(name, view):
    """One list's view as the browser sends it: every field present (the newer ones may be missing),
    every value known. A label id the account no longer has is fine: the page ignores it."""
    rules = LISTS[name]
    if isinstance(view, dict) and VIEW_KEYS <= set(view) <= VIEW_KEYS | set(VIEW_LATER):
        view = VIEW_LATER | view
        labels = view["labels"]
        if not (isinstance(view["compact"], bool) and isinstance(labels, list) and len(labels) <= game.LABELS_MAX + 1
                and all(type(i) is int and 0 <= i < 10**18 for i in labels) and len(set(labels)) == len(labels)):
            return False
    else:
        return False
    return (isinstance(view, dict)
            and view["sort"] in rules["sorts"] and isinstance(view["rev"], bool) and isinstance(view["today"], bool)
            and isinstance(view["stars"], list) and all(type(s) is int and s in (1, 2, 3) for s in view["stars"])
            and len(set(view["stars"])) == len(view["stars"])
            and isinstance(view["only"], list) and all(o in rules["only"] for o in view["only"])
            and len(set(view["only"])) == len(view["only"]))


def allowed_lists(value):
    """The "lists" pref: some or all of the lists, each with a complete view."""
    return (isinstance(value, dict) and all(name in LISTS for name in value)
            and all(allowed_view(name, view) for name, view in value.items()))


def lists_of(saved):
    """Every list's view, from what was saved. A list never changed (or saved by an older version)
    starts from the old single order setting, so nobody's lists jump around after the update."""
    old_sort = saved.get("sort") if allowed_pref("sort", saved.get("sort")) else "weight"
    stored = saved.get("lists") if isinstance(saved.get("lists"), dict) else {}
    return {name: VIEW_LATER | stored[name] if allowed_view(name, stored.get(name)) else list_default(name, old_sort)
            for name in LISTS}


def prefs(account):
    """The account's display settings with defaults filled in, or None if it never saved any
    (the browser then sends the ones it remembered from before they lived in the account)."""
    if account["prefs"] is None:
        return None
    saved = json.loads(account["prefs"])
    return {key: saved[key] if allowed_pref(key, saved.get(key)) else choices[0] for key, choices in PREFS.items()} \
        | {"lists": lists_of(saved), "tour": saved["tour"] if allowed_pref("tour", saved.get("tour")) else ["skip"]}


def prefs_or_default(account):
    """Like prefs(), but an account that never saved any gets the defaults (for the server's own use)."""
    return prefs(account) or {key: choices[0] for key, choices in PREFS.items()}


def set_prefs(db, uid, changes):
    """Saves some display settings, e.g. {"font": "large"}. All are checked first: one wrong value
    and nothing is saved."""
    if isinstance(changes, dict) and changes.get("theme") == "lava":   # old backups still say lava: Glut now
        changes = changes | {"theme": "glut"}
    if not isinstance(changes, dict) or not all(allowed_pref(k, v) for k, v in changes.items()):
        raise GameError("error.invalid_input")
    # Never saved before: a new account (it gets the tour, see TOUR), unless the change says otherwise
    saved = prefs(get(db, uid)) or {"tour": []}
    if "lists" in changes:   # one list at a time is enough: the others stay as they were
        changes = changes | {"lists": (saved.get("lists") or lists_of(saved)) | changes["lists"]}
    db.execute("UPDATE accounts SET prefs = ? WHERE id = ?", (json.dumps(saved | changes), uid))
    db.commit()


def news_seen(db, uid):
    """The player closed the news popup. The server stores the running version itself, so the browser
    cannot store anything else (and an old tab cannot hide the news of a newer version)."""
    db.execute("UPDATE accounts SET news_seen = ? WHERE id = ?", (changes.seen_now(), uid))
    db.commit()


def set_custom_css(db, uid, text):
    """Saves the player's own CSS. The server does not check what it says: CSS cannot run code, the
    Content-Security-Policy blocks url() to other servers, and it only ever reaches its own account.
    Only the length is limited. Empty = none."""
    if not isinstance(text, str) or len(text) > CUSTOM_CSS_MAX:
        raise GameError("error.invalid_input")
    db.execute("UPDATE accounts SET custom_css = ? WHERE id = ?", (text.strip() or None, uid))
    db.commit()


def set_language(db, uid, language):
    if language not in LANGUAGES:
        raise GameError("error.bad_language")
    db.execute("UPDATE accounts SET language = ? WHERE id = ?", (language, uid))
    db.commit()


def set_clock(db, uid, hour=None, zone=None):
    """Day change (0-6 o'clock) and time zone. Both decide which game day it is, so a change must
    never skip a day (it would be settled at once) or bring a settled one back (fought or ticked twice).
    It waits in clock_next until the next game day under the old clock has begun and both clocks show
    the same day. Never at once, even when today would stay today: a zone many hours behind (or a later
    day change) would stretch the running day on demand, an instant relief without a quota. Planned
    for tomorrow it is relief in advance, like a pause day. Returns True if it waits (always, unless
    it changes nothing). Picking the current values again cancels a waiting change."""
    account = get_or_fail(db, uid)
    new = clock_settings(account)
    if hour is not None:
        if type(hour) is not int or hour not in game.DAY_CHANGE_HOURS:   # bool is an int too, so no isinstance
            raise GameError("error.invalid_input")
        new["day_change_hour"] = hour
    if zone is not None:
        if zone != "" and (not isinstance(zone, str) or zone not in zoneinfo.available_timezones()):
            raise GameError("error.bad_timezone")
        new["timezone"] = zone
    if new == {"day_change_hour": account["day_change_hour"], "timezone": account["timezone"]}:
        db.execute("UPDATE accounts SET clock_next = NULL WHERE id = ?", (uid,))
        db.commit()
        return False
    tomorrow = game.game_day(now(account), account["day_change_hour"]) + timedelta(days=1)
    db.execute("UPDATE accounts SET clock_next = ? WHERE id = ?", (json.dumps(new | {"from": tomorrow.isoformat()}), uid))
    db.commit()
    return apply_clock(db, get(db, uid))["clock_next"] is not None


def clock_settings(account):
    """Day change and time zone as they will be: a waiting change, otherwise the current ones."""
    if account["clock_next"]:
        waiting = json.loads(account["clock_next"])
        return {"day_change_hour": waiting["day_change_hour"], "timezone": waiting["timezone"]}   # without "from"
    return {"day_change_hour": account["day_change_hour"], "timezone": account["timezone"]}


def apply_clock(db, account):
    """Takes a waiting clock change as soon as the old and new clock show the same game day.
    The server calls this before every request. Returns the account as it is now."""
    if not account["clock_next"]:
        return account
    new = clock_settings(account)
    today = game.game_day(now(account), account["day_change_hour"])
    # "from": the first game day it may count on. Changes from before v0.12 have none: they only wait
    # for both clocks to show the same day, as they did then.
    waits_for = json.loads(account["clock_next"]).get("from")
    if (waits_for and today.isoformat() < waits_for) \
            or today != game.game_day(now(dict(account) | new), new["day_change_hour"]):
        return account
    db.execute("UPDATE accounts SET day_change_hour = ?, timezone = ?, clock_next = NULL WHERE id = ?",
               (new["day_change_hour"], new["timezone"], account["id"]))
    db.commit()
    return get(db, account["id"])
