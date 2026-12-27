"""Copies of the whole database file, for the server's operator (not a player's export, see backup.py).

Why: SQLite in WAL mode keeps recent changes in a second file (kwesto.db-wal). Copying kwesto.db alone
while the server runs can give a broken or old copy. VACUUM INTO writes one complete, consistent file
instead, without stopping the server. The operator's own backup (of the data folder) then takes these.

Two kinds:
- nightly: data/backups/kwesto-YYYY-MM-DD.db, once a day, the newest NIGHTLY_KEEP are kept
- before an upgrade: data/pre-upgrade-vX.Y.Z.db, made when a new version starts on an older database
  for the first time (its upgrade() may change the tables at once, and an auto-update gives no warning).
  The newest UPGRADE_KEEP are kept.

If the database is damaged (a dying disk, a file copied over the running one), no copy is made and none is deleted:
otherwise the good ones would be gone after NIGHTLY_KEEP nights. The admin sees both, damage and failed copies
(report()), and /health says "not ok".

Deleted accounts stay in these copies until the copies are removed (at most NIGHTLY_KEEP days for the
nightly ones). docs/privacy-template.md says so.
"""
import errno
import logging
import os
import re
import sqlite3
import threading
import time
from datetime import datetime, timedelta

import changes

log = logging.getLogger("kwesto")

NIGHTLY_KEEP = 7       # nightly copies kept: one week back
UPGRADE_KEEP = 3       # copies from before an upgrade kept: the last three versions
NIGHTLY_HOUR = 3       # the day's copy is made at the first check from 3:00 on (server time): at night if it runs
AHEAD = ".ahead"       # added to the name of a copy made while the clock ran ahead (set_aside)
CHECK_SECONDS = 3600   # how often the background thread looks whether today's copy is missing
VERSION_COUNTER = "last_version"   # row in the table counters: the version that last opened the database

# What is wrong right now: damaged = what SQLite said, copy = why the last nightly copy failed (a key from reason()).
# save = why the last try to save something in the database failed (the same keys), until one works again.
# Only in memory: after a restart all of it is looked at again at once.
TROUBLE = {"damaged": None, "copy": None, "save": None}
# What integrity_check also reports, but is no damage: a rule of a column that older rows don't keep
NO_DAMAGE = re.compile(r"(NULL value in|CHECK constraint failed in|non-unique entry in index) ")


# ---------------------------------------------------------------------------
# Is the database sound?
# ---------------------------------------------------------------------------
def corrupt(error):
    """Does this error of SQLite say that the file itself is broken? (Not: locked, full, read-only.)"""
    code = getattr(error, "sqlite_errorcode", None)
    return code is not None and code & 0xFF in (sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB)


def cant_save(error):
    """Does this error of SQLite say that nothing can be written? ("full", "rights" or "other", see reason(), else None.)"""
    code = getattr(error, "sqlite_errorcode", 0) & 0xFF
    return reason(error) if code in (sqlite3.SQLITE_FULL, sqlite3.SQLITE_READONLY, sqlite3.SQLITE_IOERR, sqlite3.SQLITE_CANTOPEN) else None


def damage(path):
    """Reads the whole database file. What SQLite says is broken in it, or None."""
    db = sqlite3.connect(path)   # an own connection: it only reads, so the server's requests go on meanwhile
    try:
        said = [row[0] for row in db.execute("PRAGMA integrity_check")]
    except sqlite3.DatabaseError as e:
        if not corrupt(e):
            raise
        return str(e)
    finally:
        db.close()
    return next((line for line in said if line != "ok" and not NO_DAMAGE.match(line)), None)


def note_damage(said):
    if said and not TROUBLE["damaged"]:
        log.error("the database is damaged: %s. No new copies are made and none are deleted", said.replace("\n", " ")[:200])
    TROUBLE["damaged"] = said


def damaged_text(path, said):
    """For a server that can't start with this file: what is wrong and what to do, in one message."""
    last = last_copy(path)
    return (f"Kwesto did not start: the database {path} is damaged ({said}). "
            + (f"The last copy of it is backups/kwesto-{last}.db. Put it in the place of kwesto.db, delete kwesto.db-wal and"
               " kwesto.db-shm, then start again." if last else "There is no nightly copy of it in backups/."))


def readable(path):
    """Can the file be opened and read right now? For /health: with an own connection, so it notices a file that is
    gone (the folder isn't mounted any more), which the server's open connection may not."""
    try:
        db = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
        try:
            db.execute("SELECT count(*) FROM accounts").fetchone()
        finally:
            db.close()
    except sqlite3.Error as e:
        log.error("the database can't be read: %s", e)
        if corrupt(e):
            note_damage(str(e))
        return False
    return True


# ---------------------------------------------------------------------------
# The copies
# ---------------------------------------------------------------------------
def last_copy(path, today=None):
    """The day of the newest nightly copy ("YYYY-MM-DD") or None. Not one from a clock that ran ahead (see prune)."""
    today = f"{today or datetime.now():%Y-%m-%d}"
    days = [f.stem.removeprefix("kwesto-") for f in (path.parent / "backups").glob("kwesto-*.db")]
    return max((day for day in days if day <= today), default=None)


def report(path):
    """For the admin's page: the day of the last nightly copy, why the newest one failed (or None), is the file damaged."""
    return {"copy": last_copy(path), "failed": TROUBLE["copy"], "damaged": TROUBLE["damaged"] is not None}


def reason(error):
    """Why a copy failed, as a key for the page: "full", "rights" or "other" (the log has the details)."""
    code = getattr(error, "sqlite_errorcode", 0) & 0xFF
    if getattr(error, "errno", None) in (errno.ENOSPC, errno.EDQUOT) or code == sqlite3.SQLITE_FULL:
        return "full"
    if getattr(error, "errno", None) in (errno.EACCES, errno.EPERM, errno.EROFS) or code in (
            sqlite3.SQLITE_CANTOPEN, sqlite3.SQLITE_READONLY, sqlite3.SQLITE_PERM):
        return "rights"
    return "other"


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
        os.chmod(temp, 0o600)
        os.replace(temp, target)
    except BaseException:
        temp.unlink(missing_ok=True)   # half a copy only takes the space the next one needs
        raise
    finally:
        db.close()


def drop_halves(folder, pattern):
    """A copy cut off halfway because the server was stopped leaves its .tmp. A nightly one has another date than the
    next copy, so nothing would ever overwrite it. Called before a copy: on a full disk it may need just this space."""
    for left in folder.glob(pattern + ".tmp"):
        left.unlink(missing_ok=True)


def prune(folder, pattern, keep, order, newest=None):
    """Deletes all but the `keep` newest files matching `pattern`; `order(file)` says how new a file is.
    Not the file times: a copied or restored folder gets new ones. newest: a file that says it is newer than this one
    comes from a time when the clock ran ahead. It takes no place and stays until its day has come."""
    files = sorted((f for f in folder.glob(pattern) if newest is None or order(f) <= newest), key=order, reverse=True)
    for old in files[keep:]:
        old.unlink(missing_ok=True)


def set_aside(path, now):
    """The clock had jumped ahead and is right again (outages.clock_went_back): a copy made meanwhile bears the name of a
    day that is still to come. When it came, no copy would be made, and this one would pass as that day's. Renamed, not
    deleted: if it is the clock that is wrong now, these are the good ones. nightly() removes each a week after its day."""
    for file in (path.parent / "backups").glob("kwesto-*.db"):
        if file.name > f"kwesto-{now:%Y-%m-%d}.db":
            os.replace(file, file.with_name(file.name + AHEAD))
            log.warning("backups/%s was made while the clock ran ahead: it is now %s", file.name, file.name + AHEAD)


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
    if said := damage(path):   # changing the tables of a damaged file could break the rest
        raise SystemExit(damaged_text(path, said))
    target = path.parent / f"pre-upgrade-v{version}.db"
    drop_halves(path.parent, "pre-upgrade-v*.db")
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
    note_damage(damage(path))
    if TROUBLE["damaged"]:
        return None
    drop_halves(target.parent, "kwesto-*.db")
    try:
        copy_into(path, target)
    except (OSError, sqlite3.Error) as e:
        TROUBLE["copy"] = reason(e)
        raise
    TROUBLE["copy"] = None
    prune(target.parent, "kwesto-*.db", NIGHTLY_KEEP, lambda f: f.name, newest=target.name)   # the date in the name sorts
    for old in target.parent.glob("kwesto-*.db" + AHEAD):
        if old.name < f"kwesto-{now - timedelta(days=NIGHTLY_KEEP):%Y-%m-%d}.db":
            old.unlink(missing_ok=True)
    log.info("nightly copy of the database: backups/%s", target.name)
    return target


def start_nightly(path):
    """Background thread: looks at the start whether the database is sound, then every CHECK_SECONDS whether today's
    copy is missing. daemon=True: it never keeps the server from stopping."""
    def loop():
        try:
            note_damage(damage(path))
        except Exception:
            log.exception("could not check the database")
        while True:
            try:
                nightly(path)
            except Exception:   # a full disk must not end the thread: it tries again in an hour
                log.exception("the nightly copy of the database failed")
            time.sleep(CHECK_SECONDS)
    threading.Thread(target=loop, name="nightly-copy", daemon=True).start()
