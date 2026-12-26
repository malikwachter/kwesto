"""Copies of the whole database file, for the server's operator (not a player's export, see backup.py).

Why: SQLite in WAL mode keeps recent changes in a second file (kwesto.db-wal). Copying kwesto.db alone
while the server runs can give a broken or old copy. VACUUM INTO writes one complete, consistent file
instead, without stopping the server. The operator's own backup (of the data folder) then takes these.

Two kinds:
- nightly: data/backups/kwesto-YYYY-MM-DD.db, once a day, the newest NIGHTLY_KEEP are kept
- before an upgrade: data/pre-upgrade-vX.Y.Z.db, made when a new version starts on an older database
  for the first time (its upgrade() may change the tables at once, and an auto-update gives no warning).
  The newest UPGRADE_KEEP are kept.

Deleted accounts stay in these copies until the copies are removed (at most NIGHTLY_KEEP days for the
nightly ones). docs/privacy-template.md says so.
"""
import logging
import os
import sqlite3
import threading
import time
from datetime import datetime

import changes

log = logging.getLogger("kwesto")

NIGHTLY_KEEP = 7       # nightly copies kept: one week back
UPGRADE_KEEP = 3       # copies from before an upgrade kept: the last three versions
NIGHTLY_HOUR = 3       # the day's copy is made at the first check from 3:00 on (server time): at night if it runs
CHECK_SECONDS = 3600   # how often the background thread looks whether today's copy is missing
VERSION_COUNTER = "last_version"   # row in the table counters: the version that last opened the database


def version_value(version):
    """"0.11.0" -> 11000, to store it in counters (whole numbers only). None for "dev"."""
    parts = changes.number(version)
    if parts is None:
        return None
    major, minor, patch = parts
    return major * 1_000_000 + minor * 1_000 + patch


def copy_into(source, target):
    """A consistent copy of the database `source` as the new file `target`.
    It is written under a temporary name first and renamed at the end: a copy cut off halfway
    (server stopped, disk full) never looks like a finished one."""
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)   # holds every game: owner only
    temp = target.with_name(target.name + ".tmp")
    temp.unlink(missing_ok=True)   # VACUUM INTO refuses to overwrite a file
    # An own connection: VACUUM INTO only reads, so the server's requests go on meanwhile (WAL mode).
    db = sqlite3.connect(source)
    try:
        db.execute("VACUUM INTO ?", (str(temp),))
    finally:
        db.close()
    os.chmod(temp, 0o600)
    os.replace(temp, target)


def prune(folder, pattern, keep, order, newest=None):
    """Deletes all but the `keep` newest files matching `pattern`; `order(file)` says how new a file is.
    Not the file times: a copied or restored folder gets new ones. newest: a file that says it is newer than this one
    comes from a time when the clock ran ahead. It takes no place and stays until its day has come."""
    files = sorted((f for f in folder.glob(pattern) if newest is None or order(f) <= newest), key=order, reverse=True)
    for old in files[keep:]:
        old.unlink(missing_ok=True)
    # A copy cut off halfway leaves its .tmp (see copy_into). A nightly one has another date than the next
    # copy, so nothing would ever overwrite it. Called right after a finished copy: no .tmp is in the making.
    for left in folder.glob(pattern + ".tmp"):
        left.unlink(missing_ok=True)


def upgrade_order(file):
    """pre-upgrade-v0.10.0.db -> (0, 10, 0): as text 0.10 would sort before 0.9."""
    return changes.number(file.name.removeprefix("pre-upgrade-v").removesuffix(".db")) or (0, 0, 0)


def before_upgrade(path, version=None):
    """Called before the database is opened for the server (db.connect runs upgrade()).
    Makes data/pre-upgrade-v<version>.db when this version is newer than the one that ran last.
    A database without the counter was last opened by v0.10 or older: that counts as older.
    Returns the copy's path, or None (new database, same version, or "dev" from the source folder)."""
    version = changes.CURRENT if version is None else version
    new = version_value(version)
    if new is None or not path.exists():
        return None
    db = sqlite3.connect(path)
    try:
        has_table = db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'counters'").fetchone()
        row = has_table and db.execute("SELECT value FROM counters WHERE name = ?", (VERSION_COUNTER,)).fetchone()
    finally:
        db.close()
    last = row[0] if row else 0
    if last >= new:
        if last > new:   # an older image on a newer database: upgrade() can't undo anything
            log.warning("the database was last opened by a newer Kwesto version than %s", version)
        return None
    target = path.parent / f"pre-upgrade-v{version}.db"
    try:
        copy_into(path, target)
    except (OSError, sqlite3.Error) as e:
        # No copy, no upgrade: the new version may change the tables at once, without a way back.
        # Logging is not set up yet at this point, so the reason goes out with the exit.
        raise SystemExit(f"Kwesto {version} did not start: the copy of the database before the upgrade"
                         f" ({target}) could not be written: {e}. Free space or make the folder writable,"
                         " then start again.") from None
    prune(path.parent, "pre-upgrade-v*.db", UPGRADE_KEEP, upgrade_order)
    log.info("copy of the database before the upgrade to %s: %s", version, target.name)
    return target


def remember_version(db, version=None):
    """After the upgrade: this version has opened the database. "dev" writes nothing, so a later
    real version still makes its copy."""
    value = version_value(changes.CURRENT if version is None else version)
    if value is not None:
        db.execute("INSERT INTO counters (name, value) VALUES (?, ?) "
                   "ON CONFLICT(name) DO UPDATE SET value = excluded.value", (VERSION_COUNTER, value))
        db.commit()


def nightly(path, now=None):
    """Makes today's copy in data/backups/ if it is missing and it is NIGHTLY_HOUR or later.
    Returns its path, or None if nothing was to do."""
    now = now or datetime.now()
    target = path.parent / "backups" / f"kwesto-{now:%Y-%m-%d}.db"
    if now.hour < NIGHTLY_HOUR or target.exists():
        return None
    copy_into(path, target)
    prune(target.parent, "kwesto-*.db", NIGHTLY_KEEP, lambda f: f.name, newest=target.name)   # the date in the name sorts
    log.info("nightly copy of the database: backups/%s", target.name)
    return target


def start_nightly(path):
    """Background thread: looks every CHECK_SECONDS whether today's copy is missing.
    daemon=True: it never keeps the server from stopping."""
    def loop():
        while True:
            try:
                nightly(path)
            except Exception:   # a full disk must not end the thread: it tries again in an hour
                log.exception("the nightly copy of the database failed")
            time.sleep(CHECK_SECONDS)
    threading.Thread(target=loop, name="nightly-copy", daemon=True).start()
