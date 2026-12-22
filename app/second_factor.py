"""Two-factor login: a 6-digit code from an authenticator app (totp.py does the code maths),
plus recovery codes and the counter of wrong codes.

Split out of accounts.py in v0.12. accounts.py imports everything from here at its end, so
accounts.totp_setup() and the like keep working; import accounts, not this module directly.
"""
import json
import time

from game import GameError
import totp
from accounts import LOCK_SECONDS, MAX_FAILS, get_or_fail, require_password

# What accounts.py takes over with its star import: this module's own names, not what it imports itself.
__all__ = ["totp_setup", "totp_enable", "totp_new_recovery", "new_recovery_codes", "totp_disable",
           "recovery_left", "FAILED_CODES", "second_factor", "require_code", "check_code"]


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
