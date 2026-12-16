"""Two-factor login with a 6-digit code from an authenticator app (TOTP, RFC 6238).

The server and the app on the phone share a random secret. Both turn "secret + current time"
into the same 6 digits, a new number every 30 seconds. At login the server asks for that number
after the password: a stolen password alone is no longer enough.
Works with every authenticator app (Aegis, 2FAS, FreeOTP, Bitwarden, KeePassXC, …).

Recovery codes are for a lost phone: each one works once instead of the 6 digits. Only their
hashes are stored, like for passwords; the codes themselves are shown once when they are made.

Only the math lives here; which account has what is in accounts.py.
"""
import base64
import hashlib
import hmac
import secrets
import struct
from urllib.parse import quote, urlencode

DIGITS = 6
PERIOD = 30                 # seconds one code is valid
WINDOW = 1                  # also accept the code before and after: a phone clock 30 s off still works
SECRET_BYTES = 20           # 160 bits, as RFC 4226 recommends (32 characters in base32)
RECOVERY_COUNT = 10
RECOVERY_LENGTH = 10        # characters per code, shown as two groups of five
RECOVERY_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"   # without 0/o, 1/l/i: easy to type off paper
CODE_MAX = 40               # longer input is never a code (and never gets hashed)
ISSUER = "Kwesto"


def new_secret():
    return base64.b32encode(secrets.token_bytes(SECRET_BYTES)).decode()


def code_at(secret, step):
    """The code for one 30-second step (RFC 4226: HMAC-SHA1 of the step, "dynamically truncated")."""
    digest = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{number % 10 ** DIGITS:0{DIGITS}d}"


def matching_step(secret, code, when, used_step=None):
    """The time step this code belongs to, or None. Steps up to used_step were used already:
    a code seen once (over a shoulder, in a stolen request) never works a second time."""
    now = int(when // PERIOD)
    for step in range(now - WINDOW, now + WINDOW + 1):
        if (used_step is None or step > used_step) and hmac.compare_digest(code_at(secret, step), code):
            return step
    return None


def normalize(code):
    """What the person typed, without spaces and dashes, in lower case ("12 34 56", "ABCDE-FGHJK")."""
    if not isinstance(code, str) or len(code) > CODE_MAX:
        return ""
    return "".join(code.split()).replace("-", "").lower()


def is_code(text):
    """6 digits: a code from the app. Anything else may be a recovery code."""
    return len(text) == DIGITS and text.isdigit()


def uri(secret, account_name, host=""):
    """The otpauth:// link the authenticator app reads (from the QR code, or tapped on the phone).
    The label carries the server's address, so two Kwesto servers don't look the same in the app."""
    label = f"{ISSUER}:{account_name}" + (f"@{host}" if host else "")
    query = urlencode({"secret": secret, "issuer": ISSUER, "algorithm": "SHA1", "digits": DIGITS, "period": PERIOD})
    return f"otpauth://totp/{quote(label)}?{query}"


def new_recovery_codes():
    """RECOVERY_COUNT new codes like "abcde-fghjk", about 49 bits each: far too many to guess."""
    codes = []
    for _ in range(RECOVERY_COUNT):
        text = "".join(secrets.choice(RECOVERY_ALPHABET) for _ in range(RECOVERY_LENGTH))
        codes.append(f"{text[:5]}-{text[5:]}")
    return codes


def recovery_hash(code):
    """sha256 is enough (no scrypt): the codes are random and long, and wrong tries are counted."""
    return hashlib.sha256(normalize(code).encode()).hexdigest()
