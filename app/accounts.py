"""Accounts: who may log in, with which role, passwords, sign-up, Home Assistant tokens.
Two-factor login lives in second_factor.py, the settings in prefs.py.

Roles (each one may do everything the one before it may):
  user    plays the game
  tester  may also switch on the dev mode to try things out (makes it a test account for good)
  admin   may also manage accounts (create, change role, reset password, delete)

Passwords are never stored, only a hash made with scrypt (Python standard library).
A hash cannot be turned back into the password; at login the typed password is
hashed again and the two hashes are compared.
"""
import hashlib
import hmac
import re
import secrets
import time
import zoneinfo
from datetime import datetime, timedelta

import changes
import prefs
import second_factor
from db import delete_game
from game import GameError
import sessions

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
KEY_BYTES = 32                            # random bytes in a key for another app: far too many to guess
HA_TOKEN_PREFIX = "kw_"                   # makes the token recognisable (in HA's config, in a leak scanner)
CALENDAR_KEY_PREFIX = "kc_"               # … and the key in the calendar feed's link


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
        # An old hash alone is checked much faster than an unknown name's DUMMY_HASH, which would tell
        # that the name exists. With this extra work it takes longer instead: still a difference, but a
        # small one, and only until this account logs in once (then its hash has today's cost).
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
    # The Home Assistant token and the calendar link go too: a new password means "every way in is new".
    db.execute("UPDATE accounts SET password = ?, ha_token = NULL, ha_token_used = NULL,"
               " calendar_key = NULL, calendar_used = NULL WHERE id = ?", (hash_password(password), uid))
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
# Keys for other apps: the Home Assistant token and the key in the calendar feed's link, one each per account
# ---------------------------------------------------------------------------
# The names are the columns in accounts; how a key starts tells what it is for.
HA, CALENDAR = "ha_token", "calendar_key"
KEY_PREFIX = {HA: HA_TOKEN_PREFIX, CALENDAR: CALENDAR_KEY_PREFIX}
KEY_USED = {HA: "ha_token_used", CALENDAR: "calendar_used"}


def key_hash(key):
    """sha256 is enough here (passwords need the slow scrypt): the key is long and random,
    so there is nothing to guess even with a fast hash. And fast matters: HA asks often."""
    return hashlib.sha256(key.encode()).hexdigest()


def new_key(db, uid, kind, password, code=None):
    """Creates a new key (the old one stops working) and returns it. It is shown only this once:
    only its hash is stored. The password (and with two-factor login a code) is asked for, so a
    stolen cookie can't make itself a lasting way in."""
    require_password(db, uid, password)
    second_factor.require_code(db, uid, code)
    key = KEY_PREFIX[kind] + secrets.token_urlsafe(KEY_BYTES)
    db.execute(f"UPDATE accounts SET {kind} = ?, {KEY_USED[kind]} = NULL WHERE id = ?", (key_hash(key), uid))
    db.commit()
    return key


def delete_key(db, uid, kind):
    db.execute(f"UPDATE accounts SET {kind} = NULL, {KEY_USED[kind]} = NULL WHERE id = ?", (uid,))
    db.commit()


def find_by_key(db, kind, key, when=None):
    """The account this key belongs to, or None. Also notes when it was used (to the minute,
    real time in the account's time zone, not the server's: in a container that is often UTC),
    so the owner can see whether the other app is connected, or someone else uses the key."""
    if not isinstance(key, str) or not key.startswith(KEY_PREFIX[kind]):
        return None
    account = db.execute(f"SELECT * FROM accounts WHERE {kind} = ?", (key_hash(key),)).fetchone()
    if account:
        used = (when or clock(account["timezone"])).strftime("%Y-%m-%d %H:%M")
        if account[KEY_USED[kind]] != used:   # HA may ask every few seconds: write once per minute at most
            db.execute(f"UPDATE accounts SET {KEY_USED[kind]} = ? WHERE id = ?", (used, account["id"]))
            db.commit()
    return account


def new_ha_token(db, uid, password, code=None):
    return new_key(db, uid, HA, password, code)


def delete_ha_token(db, uid):
    delete_key(db, uid, HA)


def find_by_ha_token(db, token, when=None):
    return find_by_key(db, HA, token, when)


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
            "test_account": bool(account["test_account"]),
            "ha_token": bool(account["ha_token"]), "ha_token_used": account["ha_token_used"],
            "calendar_link": bool(account["calendar_key"]), "calendar_used": account["calendar_used"],
            "day_change_hour": account["day_change_hour"], "timezone": account["timezone"],
            "battle_deadline_hour": account["battle_deadline_hour"], "prefs": prefs.prefs(account),
            "custom_css": account["custom_css"] or "",
            "totp": bool(account["totp_secret"]), "totp_recovery_left": second_factor.recovery_left(account),
            "clock_next": prefs.clock_settings(account) if account["clock_next"] else None,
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
