"""Settings of the server, read once at the start from environment variables.

Settings via environment variables:
  KW_PASSWORD       password of the first account "admin", only used while no account exists yet
  KW_HA_TOKEN       shared token for Home Assistant, fallback for the per-account tokens made in ⚙ (empty = off)
  KW_HA_USER        whose game Home Assistant plays with KW_HA_TOKEN (account name, default: admin)
  KW_DATA           folder for the database (default: data)
  KW_PORT           port (default: 8080)
  KW_COOKIE_SECURE  1 = cookie only over HTTPS (default), 0 for local tests
  KW_SOURCE_URL     where this server's source code is (AGPL: changed it? point to your version)
  KW_TRUST_PROXY    1 = behind a reverse proxy: take the client address from X-Forwarded-For (default 0)

Also the secret key that signs the login cookies (made at the very first start).
"""
import os
import re
import secrets
from pathlib import Path

# Everything the server writes (database, its -wal/-shm files, key, nightly copies) is readable only
# for the user it runs as: the database holds password hashes and two-factor secrets.
os.umask(0o077)

DATA = Path(os.environ.get("KW_DATA", "data"))
PASSWORD = os.environ.get("KW_PASSWORD", "")
HA_TOKEN = os.environ.get("KW_HA_TOKEN", "")
HA_TOKEN_MIN = 32                  # shorter shared tokens are refused: easy to guess
HA_TOKEN_SHORT = 0 < len(HA_TOKEN) < HA_TOKEN_MIN   # main() in server.py logs it as an error
if HA_TOKEN_SHORT:
    HA_TOKEN = ""                  # as if not set: Home Assistant only works with the tokens made in ⚙
HA_USER = os.environ.get("KW_HA_USER", "admin")
PORT = int(os.environ.get("KW_PORT", "8080"))
COOKIE_SECURE = os.environ.get("KW_COOKIE_SECURE", "1") == "1"
TRUST_PROXY = os.environ.get("KW_TRUST_PROXY", "0") == "1"
# Kwesto is under the AGPL: everyone who uses it over the network may get its source code. The page
# links there (login page and ⚙). Whoever runs a changed version sets KW_SOURCE_URL to their own code.
SOURCE_URL_DEFAULT = "https://github.com/malikwachter/kwesto"
SOURCE_URL = os.environ.get("KW_SOURCE_URL", SOURCE_URL_DEFAULT).strip()
if not re.fullmatch(r"https?://[^\s\"'<>]{1,300}", SOURCE_URL):
    SOURCE_URL = SOURCE_URL_DEFAULT   # (a warning follows at the start, see main())

DATA.mkdir(parents=True, exist_ok=True)

# Secret key for signing the login cookies and backup files. Created once and stored.
KEY_MIN = 32   # characters; a new key has 64


def read_key(path):
    """The stored key. An empty or cut-off file (a start stopped right after creating it, a full disk)
    would sign cookies and backup files with a key anyone knows, so the server does not start then."""
    key = path.read_text().strip()
    if len(key) < KEY_MIN:
        raise SystemExit(f"{path} holds no usable key (shorter than {KEY_MIN} characters). Delete it and start"
                         " again: a new key is made, everyone logs in again and older backup files count as foreign.")
    return key.encode()


_key_file = DATA / "session_key"
if not _key_file.exists():
    # os.open with 0o600 creates it readable for the owner only from the first moment
    # (write_text + chmod left it readable for others for a short while).
    with os.fdopen(os.open(_key_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        f.write(secrets.token_hex(32))
KEY = read_key(_key_file)
