"""The API: one function per address under /api/..., and ROUTES, the list of all of them with
who may call them. server.py checks the login and calls these functions; they call the game.
"""
import logging
import threading
from datetime import datetime
from urllib.parse import urlsplit

import accounts
import backup
import changes
import courses
import game
import ical
import legal
import outages
import prefs
import qr
import rhythm
import second_factor
import sessions
import snapshots

from config import DATA, HA_TOKEN, HA_USER, KEY

log = logging.getLogger("kwesto")   # the same log as server.py

# Which session the request that is running right now came with. Most API functions don't need it,
# only those about logins ("this device"). Every request runs in its own thread; threading.local
# gives each thread its own value, so two requests can never mix them up.
# Also the server's address as the browser named it (only for the label in the authenticator app).
this_request = threading.local()


# ---------------------------------------------------------------------------
# API: every function gets (db, now, data, groups) and returns a dictionary.
# data = JSON from the request, groups = parts of the address (e.g. the quest id)
# ---------------------------------------------------------------------------
def name_of(db, uid):
    """The account name for the log (the id, if the account is gone)."""
    account = accounts.get(db, uid)
    return account["name"] if account else uid


def api_state(db, uid, now, data, g):
    """The admin's also holds how the server is: {"copy", "failed", "damaged"}, see snapshots.report."""
    account = accounts.get(db, uid)
    server = {"server": snapshots.report(DATA / "kwesto.db")} if account["role"] == "admin" else {}
    return game.state(db, uid, now) | server | {"account": accounts.view(account) | {"ha_linked": ha_linked(db, account)}}


def ha_linked(db, account):
    """Can Home Assistant play this game? With its own token, or as KW_HA_USER of the shared one.
    Then the app shows quest ids (HA can check off by id). Here and not in accounts.view:
    only the server knows KW_HA_TOKEN."""
    if account["ha_token"]:
        return True
    shared = accounts.find(db, HA_USER) if HA_TOKEN else None
    return bool(shared and shared["id"] == account["id"])


def api_help(db, uid, now, data, g):
    """The help page's numbers (game.help_view): its texts are in the language files."""
    return game.help_view(db, uid, now)


def api_stats(db, uid, now, data, g):
    """The statistics page. Its own address, so the years of data are only read when the page is opened."""
    return game.stats(db, uid, now)


def api_quest_stats(db, uid, now, data, g):
    """One daily or good habit with its calendar: only read when its popup opens."""
    return game.quest_history(db, uid, now, int(g[0]))


def api_archive(db, uid, now, data, g):
    """The archive in the chronicle. Its own address: it grows with every done to-do, so it is only
    read when the page is opened, one page at a time, and without the projects' notes and tasks
    (see api_archive_entry). ?show=all|project|todo|daily|habit|idea &q=search words &before=bookmark."""
    page = game.archive(db, uid, now, data.get("show", "all"), data.get("before"), data.get("q"))
    return page | {"trash": game.trash_count(db, uid, game.today_of(db, uid, now).isoformat())}   # for the button below it


def api_week(db, uid, now, data, g):
    """The week preview: only read when its popup opens, the state stays small."""
    return game.week_preview(db, uid, now)


def api_notes(db, uid, now, data, g):
    """The notes that are too long for the state (game.short_note)."""
    return game.long_notes(db, uid)


def api_archive_entry(db, uid, now, data, g):
    """One entry of the archive or trash bin: a project's note and tasks, otherwise the values for "make a copy"
    (creating the copy is the normal /api/quests)."""
    quest = game.opened(db, uid, now, g[0])
    if g[0].isdecimal():   # an idea ("i12") has no follow-up
        quest["can_follow"] = int(g[0]) not in game.series_links(db, uid)[2]
    quest["links"] = game.link_targets(db, uid, quest.get("note"), *(i["note"] for i in quest.get("idea_list", [])))
    return {"quest": quest}


def api_linked(db, uid, now, data, g):
    """A note's link to something that left the quest page: its entry in the archive or trash bin."""
    return game.linked_entry(db, uid, now, g[0])


def api_series(db, uid, now, data, g):
    """Every part of a project's series, for the window behind the forts."""
    return {"parts": game.series(db, uid, now, int(g[0]))}


def api_earlier(db, uid, now, data, g):
    """The projects a project can continue. ?for=<id>, without it for a new one."""
    project_id = int(data["for"]) if str(data.get("for") or "").isdecimal() else None
    before = game.series_links(db, uid)[1].get(project_id)
    return {"projects": game.earlier_parts(db, uid, project_id), "before": before}


def api_follows(db, uid, now, data, g):
    game.set_follows(db, uid, int(g[0]), data.get("follows_id"))


def api_finish_offer(db, uid, now, data, g):
    return game.follow_offer(db, uid, now, int(g[0]))


def api_finish(db, uid, now, data, g):
    """The window "project finished": look back, ideas, follow-up (see game.finish_project)."""
    return {"id": game.finish_project(db, uid, now, int(g[0]), data)}


def api_to_trash(db, uid, now, data, g):
    game.to_trash(db, uid, now, g[0])
    return {}


def api_to_archive(db, uid, now, data, g):
    game.to_archive(db, uid, now, g[0])
    return {}


def api_trash(db, uid, now, data, g):
    """The trash bin, one page at a time: ?after=bookmark."""
    return game.trash(db, uid, now, data.get("after"))


def api_trash_purge(db, uid, now, data, g):
    game.purge_quest(db, uid, now, g[0])
    return {}


def api_trash_empty(db, uid, now, data, g):
    game.empty_trash(db, uid, now, data.get("mark"))
    return {}


def api_changes(db, uid, now, data, g):
    """All versions with their release notes: only read when the player taps the version."""
    return {"version": changes.CURRENT, "changes": changes.VERSIONS}


def api_news_seen(db, uid, now, data, g):
    prefs.news_seen(db, uid)


def api_battle(db, uid, now, data, g):
    return {"battle": game.battle_view(db, uid, now)}


def api_battle_turn(db, uid, now, data, g):
    return game.player_battle_turn(db, uid, now, data.get("action"), data.get("quality", 0), data.get("item"))


def api_practice(db, uid, now, data, g):
    return {"battle": game.practice_view(db, uid, now)}


def api_practice_turn(db, uid, now, data, g):
    return game.practice_turn(db, uid, now, data.get("turn"), data.get("quality"), data.get("hp"))


def api_badges_seen(db, uid, now, data, g):
    """The page showed the new badges as toasts, or the app as a notification: no news any more."""
    game.badges_seen(db, uid, data.get("steps"))


def api_lucky_seen(db, uid, now, data, g):
    """The page showed the Lucky Day (its popup, or the end of the battle)."""
    game.lucky_seen(db, uid, str(data.get("day")))


def api_quest_new(db, uid, now, data, g, source="app"):
    labels = game.clean_quest_labels(db, uid, data["labels"]) if "labels" in data else None   # before: all or nothing
    follows = game.check_follows(db, uid, data["follows_id"]) if data.get("follows_id") and data.get("kind") == "project" else None
    new_id = game.add_quest(db, uid, now, data.get("title"), data.get("kind", "todo"), data.get("weight", 2),
                            data.get("rhythm") or "* * *", data.get("due"), source, data.get("start"),
                            data.get("checklist"), bool(data.get("bad")), data.get("habit_id"),
                            data.get("week_goal"), data.get("project_id"), data.get("milestones"), data.get("work_of"),
                            data.get("note"), reminder_of(data), catch_up=data.get("catch_up") is True,
                            from_item=data.get("from_item"), section_id=data.get("section_id"))
    if labels:
        game.set_quest_labels(db, uid, new_id, labels)
    if follows:
        game.set_follows(db, uid, new_id, follows)
    return {"id": new_id, "later": game.first_day_later(db, new_id, game.today_of(db, uid, now).isoformat())}


def api_quest_many(db, uid, now, data, g):
    """Several quests at once from the form's "one per line" ({lines: [{title, weight}], …the form's fields})."""
    labels = game.clean_quest_labels(db, uid, data["labels"]) if "labels" in data else None
    ids = game.add_quests(db, uid, now, data.get("lines"), data.get("kind", "todo"),
                          rhythm_expr=data.get("rhythm") or "* * *", due=data.get("due"), start=data.get("start"),
                          bad=bool(data.get("bad")), week_goal=data.get("week_goal"), project_id=data.get("project_id"),
                          habit_id=data.get("habit_id"), work_of=data.get("work_of"), reminder=reminder_of(data),
                          catch_up=data.get("catch_up") is True, section_id=data.get("section_id"))
    if labels:
        game.set_labels_of(db, uid, ids, labels)
    # All lines share the rhythm and the start, so one day stands for all of them
    return {"ids": ids, "later": game.first_day_later(db, ids[0], game.today_of(db, uid, now).isoformat())}


def api_idea_new(db, uid, now, data, g):
    """One idea, or one per line like api_quest_many ({lines: [{title, weight}], …})."""
    lines = data["lines"] if "lines" in data else [{"title": data.get("title"), "weight": data.get("weight", 2)}]
    return {"ids": game.add_ideas(db, uid, now, lines, data.get("note"), data.get("project_id"), data.get("labels"), data.get("checklist"))}


def api_idea_edit(db, uid, now, data, g):
    game.edit_idea(db, uid, now, int(g[0]), data.get("title"), data.get("weight", 2), data.get("note"),
                   data.get("project_id"), data.get("labels"))


def api_idea_plan(db, uid, now, data, g):
    """{"kind": "todo" or "project", "project_id": for a task}."""
    return {"id": game.plan_idea(db, uid, now, int(g[0]), data.get("kind", "todo"), data.get("project_id"))}


def api_idea_delete(db, uid, now, data, g):
    game.remove_idea(db, uid, now, int(g[0]))


def api_idea_archive(db, uid, now, data, g):
    game.remove_idea(db, uid, now, int(g[0]), archive=True)


def api_to_idea(db, uid, now, data, g):
    idea_id, messages = game.to_idea(db, uid, now, int(g[0]))
    return {"id": idea_id, "messages": messages}


def reminder_of(data):
    """The reminder settings the request sends (remind_time, remind_on, remind_before). Only the keys
    it really has: on an edit, a key left out keeps its value (see game.edit_quest)."""
    return {k: data[k] for k in game.REMIND_COLUMNS if k in data}


def api_rhythm(db, uid, now, data, g):
    """Preview for the form: is the expression valid, when are the next dates?"""
    start = data.get("start") or game.today_of(db, uid, now).isoformat()
    expression = data.get("expression", "")
    if not isinstance(expression, str) or not isinstance(start, str):
        raise game.GameError("error.invalid_input")
    # Like add_quest: with a time that is over already, a new daily counts from tomorrow
    start, expression = game.start_after_time(db, uid, now, start, expression, game.clean_remind_time(data.get("remind_time")))
    try:
        first = datetime.fromisoformat(start).date()
    except ValueError:
        raise game.GameError("error.invalid_input") from None
    try:
        dates = rhythm.upcoming(expression, first)
    except rhythm.RhythmError as e:
        return {"valid": False, "error": e.key, "params": e.params}
    # gaps: is there a day it is not due? Without one nothing can be caught up (the next date always replaces it)
    return {"valid": True, "parts": rhythm.describe(expression), "gaps": rhythm.has_gaps(expression, first),
            "upcoming": [d.isoformat() for d in dates]}


def same_game(db, uid, data):
    """A tick or tap the app queued offline names the game it was made in ("game", the id from
    /api/widget; an older app sends none). After an import or a new game every quest has a new id, and
    an old id may belong to another quest now: what waited from the old game is refused, before any
    quest is looked up."""
    if data.get("game") is not None and data["game"] != game.game_id(db, uid):
        raise game.GameError("error.other_game")


def target(data, name):
    """The state a tap wants, or None = the other one. The page says which: sent twice (the first answer got lost, or
    another device was faster), a tick stays a tick instead of being taken back."""
    if data.get(name) is not None and not isinstance(data[name], bool):
        raise game.GameError("error.invalid_input")
    return data.get(name)


def api_check(db, uid, now, data, g):
    """Without data it toggles. The page sends {"done": true or false}. The app's notification sends {"done": true, "day": "…"}:
    only ever checks off, and only on the notification's game day. With "queued": true (a click the app
    kept while offline) a past day counts too."""
    done, day = target(data, "done"), data.get("day")
    if day is not None and not isinstance(day, str):
        raise game.GameError("error.invalid_input")
    if data.get("queued") and done is True and day:
        # Queued offline by the app: counts for its own day, also after the day change (game.check_late).
        same_game(db, uid, data)
        return {"messages": game.check_late(db, uid, now, int(g[0]), day)}
    return {"messages": game.check_quest(db, uid, now, int(g[0]), done, day)}


def api_tap(db, uid, now, data, g):
    """Habits: +1 tap for today, or with {"undo": true} one tap back. "habit" = the habit afterwards
    (game.habit_item), so the app's habit widget redraws without asking again.
    Queued offline by the app: {"queued": true, "day", "tap": its id} counts for its own day (game.tap_late).
    The app may give a tap for today its "tap" id too: if the answer gets lost, it queues the tap with the same id."""
    if data.get("queued"):
        same_game(db, uid, data)
        messages = game.tap_late(db, uid, now, int(g[0]), data.get("day"), data.get("tap"))
    elif data.get("tap") is not None:
        if data.get("undo"):
            raise game.GameError("error.invalid_input")   # taking back is never queued, so it has no id
        messages = game.tap_late(db, uid, now, int(g[0]), game.today_of(db, uid, now).isoformat(), data["tap"])
    else:
        messages = game.tap_habit(db, uid, now, int(g[0]), bool(data.get("undo")))
    return {"messages": messages, "habit": game.tapped_habit(db, uid, now, int(g[0]))}


def api_edit(db, uid, now, data, g):
    if "project_id" in data:   # all or nothing: a move that would fail stops the edit too
        q, project_id = game.check_move(db, uid, now, int(g[0]), data["project_id"])
    elif "section_id" in data:
        q = game.own_quest(db, uid, int(g[0]), kind="todo")
        project_id = q["project_id"]
    if "follows_id" in data:   # a project's "Continues …", first and not saved yet: refused, nothing else changes either
        game.set_follows(db, uid, int(g[0]), data["follows_id"], commit=False)
    if "section_id" in data:   # of the project it is in afterwards
        game.clean_section(db, uid, data["section_id"], project_id)
    labels = game.clean_quest_labels(db, uid, data["labels"]) if "labels" in data else None   # the same for labels
    game.edit_quest(db, uid, now, int(g[0]), data.get("title"), data.get("weight", 2),
                    data.get("rhythm"), data.get("due"), data.get("checklist"), data.get("week_goal"),
                    data.get("milestones"), data.get("note"), data.get("hourglass") is True, reminder_of(data),
                    data["catch_up"] is True if "catch_up" in data else None)
    if labels is not None:     # before a move, so the copy takes them along
        game.set_labels_of(db, uid, [int(g[0])], labels)
    if "project_id" in data:   # only to-dos and tasks send it: moving into, between or out of projects
        new_id, messages = game.move_quest(db, uid, now, int(g[0]), data["project_id"])
        if "section_id" in data:
            game.set_section(db, uid, new_id, data["section_id"])
        return {"id": new_id, "messages": messages}
    if "section_id" in data:
        game.set_section(db, uid, int(g[0]), data["section_id"])


def api_split(db, uid, now, data, g):
    """{"check": true} only asks whether it may be split, before the window opens."""
    if data.get("check"):
        game.check_split(db, uid, now, int(g[0]))
        return {}
    return {"id": game.split_quest(db, uid, now, int(g[0]), data.get("titles"), data.get("big", 0), data.get("items", []))}


def api_several(db, uid, now, data, g):
    """Several open tasks in one go: {ids, do, …} (game.change_several)."""
    return {"messages": game.change_several(db, uid, now, data.get("ids"), data.get("do"), data)}


def api_section_new(db, uid, now, data, g):
    return {"id": game.add_section(db, uid, data.get("project_id"), data.get("name"))}


def api_section_edit(db, uid, now, data, g):
    """One of {"name"}, {"up": true or false} (one place) and {"folded": true, false or null}."""
    section_id = game.own_section(db, uid, g[0])["id"]   # also with none of the keys: an unknown one is refused
    if "name" in data:
        game.rename_section(db, uid, section_id, data["name"])
    if "up" in data:
        game.move_section(db, uid, section_id, data["up"] is True)
    if "folded" in data:
        game.fold_section(db, uid, section_id, data["folded"])


def api_section_delete(db, uid, now, data, g):
    game.delete_section(db, uid, int(g[0]))


def api_label_new(db, uid, now, data, g):
    return {"id": game.add_label(db, uid, data.get("name"), data.get("color"))}


def api_label_edit(db, uid, now, data, g):
    game.edit_label(db, uid, int(g[0]), data.get("name"), data.get("color"))


def api_label_delete(db, uid, now, data, g):
    game.delete_label(db, uid, int(g[0]))


def api_check_item(db, uid, now, data, g):
    return {"messages": game.check_item(db, uid, now, int(g[0]), target(data, "done"))}


def api_let_go(db, uid, now, data, g):
    game.let_go(db, uid, now, int(g[0]))


def api_working(db, uid, now, data, g):
    game.set_working(db, uid, now, int(g[0]), data.get("on") is True)


def api_delete(db, uid, now, data, g):
    """A project with ideas says what happens to them: {"ideas": "along"} takes them with it, otherwise they stay."""
    return {"messages": game.delete_quest(db, uid, now, int(g[0]), ideas_too=data.get("ideas") == "along")}


def api_put_away(db, uid, now, data, g):
    """Out of the list into the archive: the same as deleting, only kept."""
    return {"messages": game.delete_quest(db, uid, now, int(g[0]), archive=True, ideas_too=data.get("ideas") == "along")}


def api_close_day(db, uid, now, data, g):
    game.close_day(db, uid, now)
    game.note_close(db, uid, now, data.get("mood"))   # the mood picked in its dialog (logbook on)


def api_item_use(db, uid, now, data, g):
    return {"messages": [game.use_item(db, uid, now, int(g[0]))]}


def api_item_equip(db, uid, now, data, g):
    game.equip(db, uid, now, int(g[0]), target(data, "on"))


def api_item_sell(db, uid, now, data, g):
    return {"messages": [game.sell(db, uid, now, g[0], data.get("all") is True)]}


def api_shop_buy(db, uid, now, data, g):
    game.buy(db, uid, now, g[0])


def api_reward_new(db, uid, now, data, g):
    game.add_reward(db, uid, data.get("title"), data.get("price"))


def api_reward_buy(db, uid, now, data, g):
    game.buy_reward(db, uid, now, int(g[0]))


def api_reward_delete(db, uid, now, data, g):
    game.delete_reward(db, uid, int(g[0]))


def api_reward_goal(db, uid, now, data, g):
    game.set_goal(db, uid, int(g[0]))


def api_festival(db, uid, now, data, g):
    return {"messages": game.answer_festival(db, uid, now, data.get("action"))}


def api_mood(db, uid, now, data, g):
    # "How was yesterday?" (or changing today's answer): level 1-6, 0 = leave the day out.
    game.set_mood(db, uid, now, data.get("day"), data.get("level"))


def api_mood_delete(db, uid, now, data, g):
    game.delete_moods(db, uid)


def api_suggestion(db, uid, now, data, g):
    # The answer to a Schonzeit/Schwungzeit suggestion: "start", "later" or "never".
    game.answer_suggestion(db, uid, now, data.get("kind"), data.get("action"))


def api_encounter(db, uid, now, data, g):
    return {"messages": game.answer_encounter(db, uid, now, int(g[0]), data.get("action"),
                                               data.get("item"), data.get("quality"))}


def api_pause(db, uid, now, data, g):
    # A range ("from", "to") or one day ("day", as older apps send it).
    first = str(data.get("from") or data.get("day") or "")
    game.set_pauses(db, uid, now, first, str(data.get("to") or first), bool(data.get("on", True)))


def api_pet_name(db, uid, now, data, g):
    game.rename_pet(db, uid, data.get("name"), now)


def api_pet_meet(db, uid, now, data, g):
    game.meet_pet(db, uid, data.get("name"), now)


def api_pet_grow(db, uid, now, data, g):
    game.grow_pet(db, uid, now)


def api_settings(db, uid, now, data, g):
    if "language" in data:
        prefs.set_language(db, uid, data["language"])
    if "prefs" in data:
        prefs.set_prefs(db, uid, data["prefs"])
    if "custom_css" in data:
        prefs.set_custom_css(db, uid, data["custom_css"])
    if "custom_css" in data or "prefs" in data:   # the "stylish" badge: right away, a setting has no game day
        acc = accounts.get(db, uid)
        game.check_style(db, uid, now, bool(acc["custom_css"]) and prefs.prefs_or_default(acc)["css"])
    if "battle_deadline" in data:
        game.set_battle_deadline(db, uid, data["battle_deadline"])
    if "difficulty" in data:
        game.set_difficulty(db, uid, now, data["difficulty"])
    if "mood_log" in data:
        game.set_mood_log(db, uid, now, data["mood_log"])
    suggest = data.get("suggest") or {}
    if not isinstance(suggest, dict):
        raise game.GameError("error.invalid_input")
    for kind, on in suggest.items():   # {"rest": false}: switch one kind's suggestions
        game.set_suggest(db, uid, kind, on)
    if "week_start" in data:
        game.set_week_start(db, uid, now, data["week_start"])
    if "day_change" in data or "timezone" in data:   # waits for the next game day
        if prefs.set_clock(db, uid, data.get("day_change"), data.get("timezone")):
            return {"messages": [game.msg("msg.clock_planned")]}


def api_ha_token_new(db, uid, now, data, g):
    """A new Home Assistant token for the own account. The answer is the only time it is ever shown."""
    return {"token": accounts.new_ha_token(db, uid, data.get("password"), data.get("code"))}


def api_ha_token_delete(db, uid, now, data, g):
    accounts.delete_ha_token(db, uid)


def api_calendar(db, uid, now, data, g):
    """The calendar feed: a calendar file, not JSON (see "calendar" at ROUTES). A calendar app knows no language
    setting of ours: the account's own counts, else the one the page put into the link (?lang=de)."""
    account = accounts.get(db, uid)
    settings = prefs.prefs_or_default(account)
    entries = game.feed_entries(db, uid, now, projects=settings["cal_projects"], todos=settings["cal_todos"],
                                pauses=settings["cal_pauses"])
    return ical.calendar_file(entries, now, game.game_id(db, uid), account["language"] or data.get("lang"), settings["cal_names"],
                              this_request.address)


def api_calendar_link_new(db, uid, now, data, g):
    """A new link for the calendar feed. The answer is the only time it is ever shown."""
    key = accounts.new_key(db, uid, accounts.CALENDAR, data.get("password"), data.get("code"))
    return {"path": f"/api/calendar/{key}.ics"}


def api_calendar_link_delete(db, uid, now, data, g):
    accounts.delete_key(db, uid, accounts.CALENDAR)


def api_accounts(db, uid, now, data, g):
    return {"accounts": accounts.overview(db, accounts.get(db, uid)["timezone"]), "signup": accounts.signup_open(db)}


def api_signup_setting(db, uid, now, data, g):
    accounts.set_signup(db, uid, data.get("admin_password"), data.get("open"))
    log.info("open sign-up switched %s by %r", "on" if data.get("open") else "off", name_of(db, uid))


def api_outages(db, uid, now, data, g):
    """{"protect": bool, "days": [{"day", "outage", "open"}]}, see outages.overview."""
    return outages.overview(db, uid, now)


def api_outages_protect(db, uid, now, data, g):
    if type(data.get("on")) is not bool:
        raise game.GameError("error.invalid_input")
    outages.set_protected(db, data["on"])
    log.info("protection of outage days switched %s by %r", "on" if data["on"] else "off", name_of(db, uid))


def api_outages_mark(db, uid, now, data, g):
    """{"days": ["2026-12-24", …]} for all accounts. The page names the days and asks first: there is no way back."""
    count = outages.mark(db, uid, now, data.get("days"))
    log.info("outage days marked by %r: %s, accounts changed: %d", name_of(db, uid), ", ".join(sorted(data["days"])), count)
    return {"accounts": count} | outages.overview(db, uid, now)


def api_outage_seen(db, uid, now, data, g):
    game.outage_seen(db, uid)


# An admin's changes to accounts ask for the admin's own password ("admin_password"), like the
# player's own risky actions do: with a stolen admin cookie alone nobody can make themselves an
# admin account, reset the admin's password or delete accounts.
def api_account_new(db, uid, now, data, g):
    accounts.require_password(db, uid, data.get("admin_password"))
    new_id = accounts.create(db, data.get("name"), data.get("password"), data.get("role", "user"))
    # Creates the hero right away, on the new account's own clock: `now` is the admin's, whose time zone
    # or dev mode's time travel would put the new game's first day (its trial day) on another date.
    game.settle(db, new_id, accounts.now(accounts.get(db, new_id)))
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
    result = second_factor.totp_setup(db, uid, data.get("password"), this_request.host)
    return result | {"qr": qr.encode(result["uri"])}


def api_totp_enable(db, uid, now, data, g):
    """Step 2: the first code from the app. Returns the recovery codes, shown only this once."""
    codes = second_factor.totp_enable(db, uid, data.get("code"))
    log.info("two-factor login switched on: %r", name_of(db, uid))
    return {"recovery": codes}


def api_totp_recovery(db, uid, now, data, g):
    codes = second_factor.totp_new_recovery(db, uid, data.get("password"), data.get("code"))
    log.info("new recovery codes: %r", name_of(db, uid))
    return {"recovery": codes}


def api_totp_disable(db, uid, now, data, g):
    second_factor.totp_disable(db, uid, data.get("password"), code=data.get("code"))
    log.info("two-factor login switched off: %r", name_of(db, uid))


def api_account_totp_off(db, uid, now, data, g):
    """An admin switches off someone's two-factor login (phone and recovery codes lost)."""
    accounts.require_password(db, uid, data.get("admin_password"))
    target = accounts.get_or_fail(db, int(g[0]))
    # A note in the player's own chronicle (in their game time), so they notice if they didn't ask
    # for it. Written first: totp_disable() commits both together.
    game.event(db, target["id"], accounts.now(target), "event.totp_off_by_admin", admin=name_of(db, uid))
    second_factor.totp_disable(db, target["id"], check=False)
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
    messages = game.dev_tool(db, uid, now, g[0], data.get("item"), data.get("step"))
    if g[0] == "reset":   # the labels went with the game: the saved list filters must not point at them
        prefs.drop_label_filters(db, uid)
    return {"messages": messages}


def api_export(db, uid, now, data, g):
    """The own game as a file. "settings": true = with the settings (the "all" kind)."""
    with_settings = data.get("settings") is True
    day = game.today_of(db, uid, now).isoformat()
    return {"text": backup.export(db, uid, now, KEY, with_settings),
            "name": f"kwesto-{day}-{'all' if with_settings else 'game'}.json",
            "game": game.game_id(db, uid)}   # the app keeps backups of an earlier game apart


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
    courses.count_preview(uid)   # inside the lock: quick, and two requests at once can't both slip past

    def fetch_outside_lock():
        found = courses.preview(data.get("url"))
        for lesson in found["lessons"]:
            lesson["weight"] = courses.weight_for(lesson["minutes"])
        # Only the host: the full address says as much about the player as a quest title, and may hold a token
        log.info("course preview by %r: %s lessons from %r (%s)", name, len(found["lessons"]),
                 urlsplit(found["url"]).hostname, found["method"])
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
    labels = game.clean_quest_labels(db, uid, data["labels"]) if "labels" in data else None   # the project's own
    # The course page goes into the project's note, unless the player wrote one
    note = data.get("note") or (data.get("url") if isinstance(data.get("url"), str) else None)
    follows = game.check_follows(db, uid, data["follows_id"]) if data.get("follows_id") else None
    project_id = game.add_quest(db, uid, now, data.get("title"), "project", data.get("weight", 2),
                                due=data.get("due"), milestones=data.get("milestones"), note=note)
    for title, weight, url in tasks:
        game.add_quest(db, uid, now, title, "todo", weight, project_id=project_id, note=url)
    if labels:
        game.set_quest_labels(db, uid, project_id, labels)
    if follows:
        game.set_follows(db, uid, project_id, follows)
    return {"id": project_id, "tasks": len(tasks)}


def api_widget(db, uid, now, data, g):
    """For the Android app: its reminders, with ?home=1 the list for its widget "right now",
    with ?hero=1 the values for its widget "hero", with ?boss=1 the boss for its widget "boss & encounter",
    with ?habits=1 the habits for its widget "habits", with ?projects=1 the open projects for its widget "project",
    with ?streak=1 the profile streak for its tile "streak".
    "game" = the game's id (game.game_id), new after an import or a new game: the app then drops what it
    kept for the old one (the habit widgets' choices, ticks and taps still waiting), since every quest
    has a new id."""
    return game.reminders(db, uid, now, prefs.prefs_or_default(accounts.get(db, uid)),
                          home=data.get("home") == "1", hero=data.get("hero") == "1", boss=data.get("boss") == "1",
                          habits=data.get("habits") == "1", projects=data.get("projects") == "1",
                          streak=data.get("streak") == "1") | {"game": game.game_id(db, uid)}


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
#   "calendar" a calendar app with the key in the address (it can't send a header). Only GET (reading), and the
#            game stands still: no day is settled, no battle starts. The answer is a text, not JSON.
#   "public" anybody, without logging in. Only for texts the law wants readable for everybody.
#            Only GET (reading), never a game: the function gets no account (see the check below).
ROUTES = [
    ("GET", r"/api/legal", api_legal, "public"),
    ("POST", r"/api/legal", api_legal_save, "admin"),
    ("POST", r"/api/settings", api_settings, "app"),
    ("POST", r"/api/ha-token", api_ha_token_new, "app"),
    ("POST", r"/api/ha-token/delete", api_ha_token_delete, "app"),
    ("GET", r"/api/calendar/(kc_[A-Za-z0-9_-]{20,100})\.ics", api_calendar, "calendar"),
    ("POST", r"/api/calendar-link", api_calendar_link_new, "app"),
    ("POST", r"/api/calendar-link/delete", api_calendar_link_delete, "app"),
    ("GET", r"/api/accounts", api_accounts, "admin"),
    ("POST", r"/api/accounts", api_account_new, "admin"),
    ("POST", r"/api/accounts/signup", api_signup_setting, "admin"),
    ("GET", r"/api/outages", api_outages, "admin"),
    ("POST", r"/api/outages/protect", api_outages_protect, "admin"),
    ("POST", r"/api/outages/mark", api_outages_mark, "admin"),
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
    ("GET", r"/api/stats/quest/(\d{1,18})", api_quest_stats, "app"),
    ("GET", r"/api/help", api_help, "app"),
    ("GET", r"/api/archive", api_archive, "app"),
    ("GET", r"/api/archive/(i?\d{1,18})", api_archive_entry, "app"),
    ("GET", r"/api/linked/(i?\d{1,18})", api_linked, "app"),
    ("POST", r"/api/archive/(i?\d{1,18})/trash", api_to_trash, "app"),
    ("GET", r"/api/trash", api_trash, "app"),
    ("POST", r"/api/trash/(i?\d{1,18})/archive", api_to_archive, "app"),
    ("POST", r"/api/trash/(i?\d{1,18})/purge", api_trash_purge, "app"),
    ("POST", r"/api/trash/empty", api_trash_empty, "app"),
    ("GET", r"/api/week", api_week, "app"),
    ("GET", r"/api/notes", api_notes, "app"),
    ("GET", r"/api/widget", api_widget, "app"),
    ("GET", r"/api/changes", api_changes, "app"),
    ("POST", r"/api/news/seen", api_news_seen, "app"),
    ("POST", r"/api/outage/seen", api_outage_seen, "app"),
    ("GET", r"/api/battle", api_battle, "app"),
    ("POST", r"/api/battle/turn", api_battle_turn, "app"),
    ("GET", r"/api/practice", api_practice, "app"),
    ("POST", r"/api/practice/turn", api_practice_turn, "app"),
    ("POST", r"/api/badges/seen", api_badges_seen, "app"),
    ("POST", r"/api/lucky/seen", api_lucky_seen, "app"),
    ("POST", r"/api/quests", api_quest_new, "app"),
    ("POST", r"/api/quests/many", api_quest_many, "app"),
    ("POST", r"/api/quests/several", api_several, "app"),
    ("POST", r"/api/rhythm", api_rhythm, "app"),
    ("POST", r"/api/quests/(\d{1,18})/check", api_check, "app"),
    ("POST", r"/api/quests/(\d{1,18})/tap", api_tap, "app"),
    ("POST", r"/api/quests/(\d{1,18})/edit", api_edit, "app"),
    ("POST", r"/api/quests/(\d{1,18})/let-go", api_let_go, "app"),
    ("POST", r"/api/quests/(\d{1,18})/working", api_working, "app"),
    ("POST", r"/api/quests/(\d{1,18})/delete", api_delete, "app"),
    ("POST", r"/api/quests/(\d{1,18})/archive", api_put_away, "app"),
    ("POST", r"/api/quests/(\d{1,18})/idea", api_to_idea, "app"),
    ("POST", r"/api/ideas", api_idea_new, "app"),
    ("POST", r"/api/ideas/(\d{1,18})/edit", api_idea_edit, "app"),
    ("POST", r"/api/ideas/(\d{1,18})/plan", api_idea_plan, "app"),
    ("POST", r"/api/ideas/(\d{1,18})/delete", api_idea_delete, "app"),
    ("POST", r"/api/ideas/(\d{1,18})/archive", api_idea_archive, "app"),
    ("GET", r"/api/quests/(\d{1,18})/series", api_series, "app"),
    ("GET", r"/api/quests/(\d{1,18})/finish", api_finish_offer, "app"),
    ("POST", r"/api/quests/(\d{1,18})/finish", api_finish, "app"),
    ("GET", r"/api/earlier-projects", api_earlier, "app"),
    ("POST", r"/api/quests/(\d{1,18})/follows", api_follows, "app"),
    ("POST", r"/api/quests/(\d{1,18})/split", api_split, "app"),
    ("POST", r"/api/checklist/(\d{1,18})/check", api_check_item, "app"),
    ("POST", r"/api/close-day", api_close_day, "app"),
    ("POST", r"/api/mood", api_mood, "app"),
    ("POST", r"/api/mood/delete", api_mood_delete, "app"),
    ("POST", r"/api/suggestion", api_suggestion, "app"),
    ("POST", r"/api/items/(\d{1,18})/use", api_item_use, "app"),
    ("POST", r"/api/items/(\d{1,18})/equip", api_item_equip, "app"),
    ("POST", r"/api/items/(\w+)/sell", api_item_sell, "app"),   # by item key: one kind, not one piece
    ("POST", r"/api/shop/(\w+)/buy", api_shop_buy, "app"),
    ("POST", r"/api/sections", api_section_new, "app"),
    ("POST", r"/api/sections/(\d{1,18})", api_section_edit, "app"),
    ("POST", r"/api/sections/(\d{1,18})/delete", api_section_delete, "app"),
    ("POST", r"/api/labels", api_label_new, "app"),
    ("POST", r"/api/labels/(\d{1,18})", api_label_edit, "app"),
    ("POST", r"/api/labels/(\d{1,18})/delete", api_label_delete, "app"),
    ("POST", r"/api/rewards", api_reward_new, "app"),
    ("POST", r"/api/rewards/(\d{1,18})/buy", api_reward_buy, "app"),
    ("POST", r"/api/rewards/(\d{1,18})/delete", api_reward_delete, "app"),
    ("POST", r"/api/rewards/(\d{1,18})/goal", api_reward_goal, "app"),
    ("POST", r"/api/pauses", api_pause, "app"),
    ("POST", r"/api/encounters/(\d{1,18})", api_encounter, "app"),
    ("POST", r"/api/festival", api_festival, "app"),
    ("POST", r"/api/pet/name", api_pet_name, "app"),
    ("POST", r"/api/pet/meet", api_pet_meet, "app"),
    ("POST", r"/api/pet/grow", api_pet_grow, "app"),
    ("GET", r"/api/ha/status", api_ha_status, "ha"),
    ("POST", r"/api/ha/quest", api_ha_quest, "ha"),
    ("POST", r"/api/ha/complete", api_ha_complete, "ha"),
]
# What would count twice if the page sent it again because the answer got lost (once.py): creating, buying, using up.
# Not here: what only sets something (twice is the same as once) or refuses the second time by itself.
ONCE = {api_quest_new, api_quest_many, api_course_create, api_idea_new, api_idea_plan, api_split, api_finish, api_section_new,
        api_label_new, api_reward_new, api_reward_buy, api_shop_buy, api_item_use, api_item_sell, api_tap, api_encounter,
        api_festival, api_battle_turn}
# A safety net for later changes: a "public" address that could change something would be a hole.
assert all(method == "GET" for method, _, _, who in ROUTES if who == "public"), "public routes may only read"

