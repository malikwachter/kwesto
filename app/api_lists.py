"""The API of the lists beside the quest list: the archive, the trash bin, ideas, a list's
sections and a project's series. One function per address, like in api.py, which holds ROUTES (who
may call what) and imports these by name. They are here so that api.py stays a file one can read
in one go. Nothing in this file needs the request itself: every function only passes on to the game.
"""
import game


# ---------------------------------------------------------------------------
# The archive
# ---------------------------------------------------------------------------
def api_archive(db, uid, now, data, g):
    """The archive in the chronicle. Its own address: it grows with every done to-do, so it is only
    read when the page is opened, one page at a time, and without the projects' notes and tasks
    (see api_archive_entry). ?show=all|project|todo|daily|habit|idea &q=search words &before=bookmark."""
    page = game.archive(db, uid, now, data.get("show", "all"), data.get("before"), data.get("q"))
    return page | {"trash": game.trash_count(db, uid, game.today_of(db, uid, now).isoformat())}   # for the button below it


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


# ---------------------------------------------------------------------------
# The trash bin
# ---------------------------------------------------------------------------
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


# ---------------------------------------------------------------------------
# Ideas
# ---------------------------------------------------------------------------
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


# ---------------------------------------------------------------------------
# Sections of a list
# ---------------------------------------------------------------------------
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


# ---------------------------------------------------------------------------
# A project's series
# ---------------------------------------------------------------------------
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
