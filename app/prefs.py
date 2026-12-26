"""Account settings: display prefs (PREFS), the order and filter of each quest list (LISTS),
the page tour, own CSS, language and the account's clock (day change, battle deadline, zone).
"""
import json
import zoneinfo
from datetime import timedelta

import changes
import game
from game import GameError
import accounts   # and accounts.py imports this module: fine, as neither uses the other while loading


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
    "smart": (False, True),            # quest page: one order for everything (smart-view.js) instead of a list per kind
    "compact": (False, True),          # quest page: one line per quest, in every list and the smart view
    "raid_open": (False, True),        # a project's boss card: small, or whole with all it says
    "task_group": ("section", "label", "none"),   # a project's tasks: in their sections, by first label or as one list
    "done": ("fold", "normal", "end"),  # done quests: folded behind one line / where they are / at the end
    "confirm_delete": (True, False),   # ask before deleting a quest
    "trash_days": game.TRASH_DAYS,     # the trash bin erases an entry after so many days (0 = never), see game/trash.py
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
    # The calendar feed (game/feed.py): what goes in, and whether the entries carry the quests' titles
    "cal_projects": (True, False),
    "cal_todos": (True, False),
    "cal_pauses": (False, True),
    "cal_names": (True, False),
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
    "remind_lonely": (True, False),    # the pet misses you: twice after days with nothing done, in the morning
    "remind_overdue": (True, False),   # a project overdue and quiet for days
    "remind_encounter": (True, False),   # a random encounter waits (the boss widget shows it anyway)
    "remind_goal": (True, False),      # enough gold for the reward saved for
    "remind_morning": (False, True),   # overview of the day, in the morning
    "remind_morning_hour": game.REMIND_MORNING_HOURS,   # … at this hour (also HP low, the lonely pet, overdue and the week review)
    "remind_review": (False, True),    # review of the finished week, on the new week's first morning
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
# labels came with v0.12: a view without them gets them empty.
# compact: one line per quest, per list only in v0.12. Since v0.13 the pref "compact" counts for all of them; the
# field stays accepted (pages and backups from before still send it).
# "smart" is the smart view: it has its own order, only its filter counts.
# Must match LIST_SORTS and LIST_ONLY in static/core.js.
LISTS = {
    "daily": {"sorts": ("weight", "created", "title", "urgency", "streak", "progress", "time"), "only": ("checklist", "note")},
    "todo": {"sorts": ("weight", "created", "title", "urgency", "progress"), "only": ("checklist", "note", "overdue")},
    "habit": {"sorts": ("weight", "created", "title", "streak"), "only": ("note",)},
    "project": {"sorts": ("weight", "created", "title", "urgency", "progress"), "only": ("note", "overdue")},
    "task": {"sorts": ("weight", "created", "title", "progress"), "only": ("checklist", "note")},
    "smart": {"sorts": ("weight",), "only": ("checklist", "note", "overdue")},
}
# The first-visit tour of each page (tour.js), saved as the pref "tour": the pages whose tour was seen,
# or ["skip"] after "skip the tour". An account from before the tour has none saved: it knows the game, so
# that reads as ["skip"] (help can start the tour again).
TOUR = ("quests", "hero", "shop", "chronicle", "stats", "settings", "skip")
# The order of the lists on the quest page, saved as the pref "order": always all of them, each once.
# Must match LIST_ORDER in static/list-order.js.
ORDER = ("daily", "todo", "project", "habit")
CUSTOM_CSS_MAX = 20_000   # characters of own CSS: room for a whole color scheme, small enough for every answer
VIEW_KEYS = {"sort", "rev", "stars", "today", "only"}   # every view has these …
VIEW_LATER = {"labels": [], "compact": False}           # … and these since v0.12 (older pages don't send them)
CALENDAR = tuple(key for key in PREFS if key.startswith("cal_"))   # what a calendar link shows: an import sets them with the game


def allowed_pref(key, value):
    """True if value is one of the choices. The type must match too: in Python 1 == True,
    but a 1 sent instead of true is a mistake we don't want to store."""
    if key == "lists":
        return allowed_lists(value)
    if key == "order":
        return isinstance(value, list) and len(value) == len(ORDER) and all(name in value for name in ORDER)
    if key == "tour":
        return isinstance(value, list) and all(type(v) is str and v in TOUR for v in value) and len(set(value)) == len(value)
    return key in PREFS and any(value == v and type(value) is type(v) for v in PREFS[key])


def list_default(name, old_sort="weight"):
    """A list's view before the player changed it: the order from the old single setting ("sort"),
    all stars, and for dailies the ones not due today hidden."""
    return {"sort": old_sort if old_sort in LISTS[name]["sorts"] else "weight", "rev": False,
            "stars": [1, 2, 3], "today": False, "only": []} | VIEW_LATER


def allowed_view(name, view):
    """One list's view as the browser sends it: every field present (the newer ones may be missing),
    every value known. A label id the account no longer has is fine: the page ignores it."""
    rules = LISTS[name]
    if not isinstance(view, dict) or not VIEW_KEYS <= set(view) <= VIEW_KEYS | set(VIEW_LATER):
        return False
    view = VIEW_LATER | view
    labels = view["labels"]
    return (isinstance(view["compact"], bool) and isinstance(labels, list) and len(labels) <= game.LABELS_MAX + 1
            and all(type(i) is int and 0 <= i < 10**18 for i in labels) and len(set(labels)) == len(labels)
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
    if "compact" not in saved:   # from before v0.13, where each list had its own: on if they all were compact
        lists = lists_of(saved)
        saved["compact"] = all(lists[name]["compact"] for name in ORDER)
    return {key: saved[key] if allowed_pref(key, saved.get(key)) else choices[0] for key, choices in PREFS.items()} \
        | {"lists": lists_of(saved), "order": saved["order"] if allowed_pref("order", saved.get("order")) else list(ORDER),
           "tour": saved["tour"] if allowed_pref("tour", saved.get("tour")) else ["skip"]}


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
    saved = prefs(accounts.get(db, uid)) or {"tour": []}
    if "lists" in changes:   # one list at a time is enough: the others stay as they were
        changes = changes | {"lists": (saved.get("lists") or lists_of(saved)) | changes["lists"]}
    db.execute("UPDATE accounts SET prefs = ? WHERE id = ?", (json.dumps(saved | changes), uid))
    db.commit()


def drop_label_filters(db, uid):
    """The game was replaced (import, dev reset): its labels are gone, and the saved list views still
    filter by their ids. A new label can get such an id again, so the filters are emptied."""
    saved = prefs(accounts.get(db, uid))
    if saved and isinstance(saved.get("lists"), dict):
        views = {name: view | {"labels": []} if isinstance(view, dict) else view
                 for name, view in saved["lists"].items()}
        db.execute("UPDATE accounts SET prefs = ? WHERE id = ?", (json.dumps(saved | {"lists": views}), uid))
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
    if language not in accounts.LANGUAGES:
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
    account = accounts.get_or_fail(db, uid)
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
    tomorrow = game.game_day(accounts.now(account), account["day_change_hour"]) + timedelta(days=1)
    db.execute("UPDATE accounts SET clock_next = ? WHERE id = ?", (json.dumps(new | {"from": tomorrow.isoformat()}), uid))
    db.commit()
    return apply_clock(db, accounts.get(db, uid))["clock_next"] is not None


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
    today = game.game_day(accounts.now(account), account["day_change_hour"])
    # "from": the first game day it may count on. Changes from before v0.12 have none: they only wait
    # for both clocks to show the same day, as they did then.
    waits_for = json.loads(account["clock_next"]).get("from")
    if (waits_for and today.isoformat() < waits_for) \
            or today != game.game_day(accounts.now(dict(account) | new), new["day_change_hour"]):
        return account
    db.execute("UPDATE accounts SET day_change_hour = ?, timezone = ?, clock_next = NULL WHERE id = ?",
               (new["day_change_hour"], new["timezone"], account["id"]))
    db.commit()
    return accounts.get(db, account["id"])
