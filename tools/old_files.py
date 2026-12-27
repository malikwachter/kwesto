"""Writes the old files for tests/fixtures/: plays three weeks on an OLD release's own code and keeps
its database (as SQL text) and its backup file. Example data only, no real names.

    git archive v0.12.0 | tar -x -C /tmp/kw-v0.12.0      # the release, unpacked somewhere outside the repo
    python3 tools/old_files.py /tmp/kw-v0.12.0/app tests/fixtures

Run it for every release that changes the tables (a new step in db.UPGRADES) and for every new
backup FORMAT; tests/test_old_files.py then loads the new files too. Its own data folder is a
temporary one, the real data/ is never touched. Only the old server's route functions are called,
so every row is what that version really wrote. Works from v0.1.0 (one player, no accounts) on.
From v0.16.0 on its heartbeat is called too, and its clock shows the day played: outage days need both.
"""
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

app, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
tag = app.parent.name.removeprefix("kw-")   # the folder's name is the version: kw-v0.12.0 -> v0.12.0
data = Path(tempfile.mkdtemp())
os.environ.update(KW_DATA=str(data), KW_PASSWORD="test", KW_COOKIE_SECURE="0")
sys.path.insert(0, str(app))
os.chdir(app.parent)
import server  # noqa: E402
try:
    import api as routes   # v0.9+: the route functions live in api.py
except ImportError:
    routes = server

DB = server.DB
game = server.game
accounts = getattr(server, "accounts", None)   # v0.1.0 had one player and no accounts
# apply_clock lives in prefs.py since v0.12; up to there accounts passed it on, and server only knew accounts
GameError = game.GameError
uid = 1
start = datetime(2026, 3, 2, 9, 0)   # a Monday
log = []


def call(name, now, data=None, g=()):
    f = getattr(routes, name, None)
    if f is None:
        log.append(f"missing {name}")
        return {}
    args = (data or {}, tuple(str(x) for x in g))
    if accounts is None:
        game.settle(DB, now)
        call_it = lambda: f(DB, now, *args)
    else:
        getattr(server, "prefs", accounts).apply_clock(DB, accounts.get(DB, uid))
        game.settle(DB, uid, now)
        call_it = lambda: f(DB, uid, now, *args)
    try:
        r = call_it() or {}
        DB.commit()
        return r
    except GameError as e:
        DB.rollback()
        log.append(f"{name} {data} -> {e.key}")
        return {}


now = start
call("api_settings", now, {"prefs": {"theme": "forest"}})
call("api_settings", now, {"language": "en"})
ids = {}
for key, q in {
    "teeth": {"title": "Brush teeth", "kind": "daily", "weight": 1, "rhythm": "* * *",
              "checklist": [{"text": "Top"}, {"text": "Bottom"}]},
    "workout": {"title": "Workout", "kind": "daily", "weight": 3, "rhythm": "* * 1,3,5"},
    "plants": {"title": "Water the plants", "kind": "daily", "weight": 1, "rhythm": "* * 2,4,6"},
    "tax": {"title": "Tax return", "kind": "todo", "weight": 3, "due": "2026-03-10"},
    "shelf": {"title": "Build the shelf", "kind": "todo", "weight": 2},
    "water": {"title": "Drink water", "kind": "habit", "weight": 1},
    "snack": {"title": "Late snack", "kind": "habit", "weight": 1, "bad": True},
    "garden": {"title": "Garden", "kind": "project", "weight": 3, "due": "2026-04-30",
               "milestones": 3, "note": "**Goal:** herbs by summer"},
}.items():
    r = call("api_quest_new", now, q)
    if "id" in r:
        ids[key] = r["id"]
if "garden" in ids:   # projects came with v0.3, labels with v0.13: an older version just skips what it doesn't know
    label = call("api_label_new", now, {"name": "Outside", "color": 3}).get("id")
    for key, q in {
        "soil": {"title": "Buy soil", "weight": 1},
        "bed": {"title": "Build a raised bed", "weight": 3, "checklist": [{"text": "Boards"}, {"text": "Screws"}]},
        "herbs": {"title": "Sow herbs", "weight": 2, "note": "Basil, chives"},
        "gnome": {"title": "Paint the gnome", "weight": 1},
    }.items():
        q |= {"kind": "todo", "project_id": ids["garden"]} | ({"labels": [label]} if label else {})
        ids[key] = call("api_quest_new", now, q).get("id")
    call("api_quest_new", now, {"title": "", "kind": "daily", "rhythm": "* * *", "work_of": ids["garden"]})
if hasattr(routes, "api_finish"):   # v0.15: a series, sections, ideas, the hammer, the trash bin
    ids["fence"] = call("api_quest_new", now, {"title": "Fence", "kind": "project", "weight": 2, "due": "2026-03-20"}).get("id")
    section = call("api_section_new", now, {"project_id": ids["fence"], "name": "Front"}).get("id")
    ids["paint"] = call("api_quest_new", now, {"title": "Paint the fence", "kind": "todo", "project_id": ids["fence"], "section_id": section}).get("id")
    call("api_quest_new", now, {"title": "", "kind": "daily", "rhythm": "* * *", "work_of": ids["fence"]})
    call("api_idea_new", now, {"title": "A gate", "project_id": ids["fence"], "note": "Second hand?", "labels": [label]})
    ids["pond"] = (call("api_idea_new", now, {"title": "A small pond"}).get("ids") or [None])[0]
    ids["lamp"] = call("api_quest_new", now, {"title": "Fix the lamp", "kind": "todo"}).get("id")
# v0.16: outage days, and a project deleted after its day was closed. For both the old server asks its own clock
# for an account's time (accounts.now) instead of taking the request's `now`, so that clock shows the day played.
outages = getattr(server, "outages", None)
if outages:
    accounts.clock = lambda zone: now
    ids["shed"] = call("api_quest_new", now, {"title": "Shed", "kind": "project", "weight": 2, "due": "2026-03-27"}).get("id")
    call("api_quest_new", now, {"title": "Sort the tools", "kind": "todo", "project_id": ids["shed"]})
call("api_reward_new", now, {"title": "Cinema", "price": 60})
call("api_pause", now, {"day": "2026-03-14", "on": True})
call("api_pet_name", now, {"name": "Pip"})

for day in range(21):
    now = start + timedelta(days=day, hours=1)
    miss = day % 5 == 4           # a bad day now and then
    if outages and day in (16, 17):
        # The heartbeat the server writes before a request. One note on the 18th, the next a day later: it was off in
        # between, and the 18th becomes an outage day (what was ticked that morning stays).
        outages.beat(DB, now.timestamp())
    for key in ("teeth", "workout", "plants"):
        if key in ids and not (miss and key != "teeth"):
            call("api_check", now, {}, (ids[key],))
    if "water" in ids:
        for _ in range(day % 3):
            call("api_tap", now, {}, (ids["water"],))
    if "snack" in ids and day % 4 == 0:
        call("api_tap", now, {}, (ids["snack"],))
    if day == 5 and "tax" in ids:
        call("api_check", now, {}, (ids["tax"],))
    if day == 8 and "shelf" in ids:
        call("api_edit", now, {"title": "Build the bookshelf", "weight": 2}, (ids["shelf"],))
    if day == 3 and "garden" in ids:
        call("api_check", now, {}, (ids["soil"],))
    if day == 6 and "garden" in ids:
        call("api_delete", now, {}, (ids["gnome"],))
    if day == 12:
        call("api_reward_buy", now, {}, (1,))
    if "fence" in ids:
        if day == 4:
            call("api_working", now, {"on": True}, (ids["herbs"],))
            call("api_idea_plan", now, {"kind": "todo"}, (ids["pond"],))
        if day == 7:
            call("api_to_idea", now, {}, (ids["lamp"],))
        if day == 10:
            call("api_check", now, {}, (ids["paint"],))
            call("api_finish", now, {"went_well": "Dry weather", "next_time": "Buy more paint",
                                     "follow": {"title": "Fence 2", "due": "2026-04-20", "ideas": True, "shape": True, "work": True}}, (ids["fence"],))
    if outages:
        if day == 13:   # closed by hand first: what deleting the project costs comes in the next battle (gone_late)
            call("api_close_day", now)
            call("api_delete", now, {}, (ids["shed"],))
        if day == 20:   # the admin marks yesterday, a bad day: its battle is given back
            marked = call("api_outages_mark", now, {"days": [(now - timedelta(days=1)).date().isoformat()]})
            if not marked.get("accounts"):
                log.append("no outage day marked")
call("api_state", now)

out.mkdir(parents=True, exist_ok=True)
if hasattr(routes, "api_export"):
    # With the settings (the "all" kind): that also is what the Android app writes into its folder.
    text = call("api_export", now, {"settings": True})["text"]
    (out / f"export-format{json.loads(text)['kwesto']}-{tag}.json").write_text(text)
DB.commit()
# As SQL text, not as a database file: readable in a diff, and nothing hidden in free pages.
(out / f"db-{tag}.sql").write_text("\n".join(DB.iterdump()) + "\n")
print(tag, "skipped:", json.dumps([x for x in log if "not_due_today" not in x]))
