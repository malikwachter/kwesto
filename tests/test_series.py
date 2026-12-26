"""Tests for the game rules: series of projects, the finish window and the look back."""
import json
import unittest
from datetime import timedelta

from game_base import Basics, UID, game
import api   # after game_base: it adds app/ to the path
import backup


class TestSeries(Basics):
    def add(self, title, kind="todo", **values):
        return game.add_quest(self.db, UID, self.now, title, kind, **values)

    def finished(self, title="Site v1.2", work=False, **values):
        """A project with one task, ticked today."""
        p = self.add(title, "project", **values)
        self.task = self.add("Task", project_id=p)
        self.work = self.add("", "daily", work_of=p) if work else None
        self.tick()
        return p

    def tick(self, done=True):
        game.check_quest(self.db, UID, self.now, self.task, done)

    def follow(self, p, **wanted):
        return game.finish_project(self.db, UID, self.now, p, {"follow": {"title": "Next", **wanted}})

    def row(self, quest_id):
        return self.db.execute("SELECT * FROM quests WHERE id = ?", (quest_id,)).fetchone()

    def work_of(self, p):
        return self.db.execute("SELECT * FROM quests WHERE project_id = ? AND kind = 'daily'", (p,)).fetchone()

    def shown(self, p):
        return next((q for q in game.state(self.db, UID, self.now)["quests"] if q["id"] == p), None)

    def chain(self, p):
        return game.chain_of(game.series_links(self.db, UID), p)

    def next_day(self, days=1):
        for _ in range(days):
            self.now += timedelta(days=1)
            game.settle(self.db, UID, self.now)

    def refused(self, key, do, *args, **values):
        with self.assertRaises(game.GameError) as e:
            do(*args, **values)
        self.db.rollback()   # like the server does after an error
        self.assertEqual(e.exception.key, key)

    # ------------------------------------------------------------------ The follow-up
    def test_titles_count_up(self):
        for old, new in (("v1.2", "v1.3"), ("v1.9", "v1.10"), ("Part 09", "Part 10"), ("Trip", "Trip (2)"),
                         ("Trip (2)", "Trip (3)"), ("x" * 100, "x" * 96 + " (2)")):
            self.assertEqual(game.next_title(old), new)

    def test_takes_along_what_is_ticked(self):
        label = game.add_label(self.db, UID, "Web", 1)
        p = self.add("Site", "project", weight=3, note="Goal", due="2027-03-01", milestones=3)
        game.set_quest_labels(self.db, UID, p, [label])
        game.add_section(self.db, UID, p, "Data")
        idea, = game.add_ideas(self.db, UID, self.now, [{"title": "Dark mode"}], project_id=p)
        self.task = self.add("Task", project_id=p)
        self.tick()
        new = self.follow(p, due="2027-06-01", ideas=True, shape=True, note=True)
        q = self.shown(new)
        self.assertEqual((q["weight"], q["milestones"], q["note"], q["labels"], q["due"]), (3, 3, "Goal", [label], "2027-06-01"))
        self.assertEqual([s["name"] for s in q["sections"]], ["Data"])
        self.assertEqual(q["tasks"], {"done": 0, "total": 0})
        self.assertEqual(self.db.execute("SELECT project_id FROM ideas WHERE id = ?", (idea,)).fetchone()[0], new)
        self.assertIsNone(self.work_of(new))

    def test_takes_nothing_unasked(self):
        p = self.finished(weight=3, note="Goal", work=True)
        game.add_ideas(self.db, UID, self.now, [{"title": "Dark mode"}], project_id=p)
        q = self.shown(self.follow(p))
        self.assertEqual((q["weight"], q["note"], q["due"], q["has_work"]), (2, None, None, False))
        self.assertEqual(game.open_ideas(self.db, p), 1)

    def test_only_a_finished_project_and_only_one(self):
        p = self.add("Site", "project")
        self.refused("error.project_not_found", self.follow, p)
        p = self.finished()
        self.refused("error.due_in_past", self.follow, p, due="2020-01-01")
        new = self.follow(p)
        self.refused("error.series_taken", self.follow, p)
        self.assertIsNone(game.follow_offer(self.db, UID, self.now, p)["follow"])
        game.delete_quest(self.db, UID, self.now, new)   # removed unfinished: room for another one
        self.assertEqual(self.chain(self.follow(p))[0], p)

    # ------------------------------------------------------------------ The daily's streak
    def test_same_day_the_streak_comes_at_the_day_change(self):
        p = self.finished(work=True)
        self.db.execute("UPDATE quests SET streak = 5, best_streak = 9 WHERE id = ?", (self.work,))
        w = self.work_of(self.follow(p, work=True))
        self.assertEqual((w["streak"], w["start_day"]), (0, game.day_plus(game.today_of(self.db, UID, self.now).isoformat(), 1)))
        self.next_day()
        w = self.row(w["id"])
        self.assertEqual((w["streak"], w["best_streak"], w["streak_from"]), (6, 9, self.work))   # with the day of the finish
        self.db.execute("UPDATE quests SET streak = 2 WHERE id = ?", (w["id"],))
        self.next_day()
        self.assertEqual(self.row(w["id"])["streak"], 0)   # missed: it gets the old streak only once

    def test_opened_again_the_new_daily_goes(self):
        p = self.finished(work=True)
        self.db.execute("UPDATE quests SET streak = 5 WHERE id = ?", (self.work,))
        new = self.follow(p, work=True)
        self.tick(False)
        self.next_day()
        self.assertFalse(self.shown(new)["has_work"])
        self.assertEqual(self.row(self.work_of(new)["id"])["streak"], 0)
        self.assertTrue(self.shown(p)["has_work"])

    def test_after_closing_the_day_it_comes_at_once(self):
        p = self.finished(work=True)
        self.db.execute("UPDATE quests SET streak = 5 WHERE id = ?", (self.work,))
        game.close_day(self.db, UID, self.now)
        w = self.work_of(self.follow(p, work=True))
        self.assertEqual((w["streak"], w["streak_from"]), (6, self.work))

    def test_the_streak_lives_only_once(self):
        """Follow-up made, then unlinked or removed, then another one: on the day of the finish and the day after."""
        for days in (0, 1):
            for removed in (False, True):
                p = self.finished(work=True)
                self.db.execute("UPDATE quests SET streak = 5 WHERE id = ?", (self.work,))
                self.next_day(days)
                first = self.follow(p, work=True)
                if removed:
                    game.delete_quest(self.db, UID, self.now, first)
                else:
                    game.set_follows(self.db, UID, first, None)
                offer = game.follow_offer(self.db, UID, self.now, p)["follow"]["work"]["streak"]
                self.assertEqual(offer, (5 + days) if removed else None)
                second = self.follow(p, work=True)
                self.next_day(1 - days)
                streaks = [self.work_of(x)["streak"] for x in (first, second) if not self.row(x)["deleted_from"]]
                self.assertEqual(streaks, [6] if removed else [6, 0])

    def test_a_removed_daily_that_was_done_keeps_the_streak(self):
        """Something removed today still counts today. Making and removing follow-ups paid the streak bonus each time."""
        for ticked_back in (False, True):
            with self.subTest(ticked_back=ticked_back):
                p = self.finished(work=True)
                self.db.execute("UPDATE quests SET streak = 5 WHERE id = ?", (self.work,))
                self.next_day()
                first = self.follow(p, work=True)
                self.task = self.add("Task", project_id=first)
                self.add("Still open", project_id=first)
                self.tick()
                if ticked_back:   # nothing was paid in the end: free again
                    self.tick(False)
                game.delete_quest(self.db, UID, self.now, first)
                offer = game.follow_offer(self.db, UID, self.now, p)["follow"]["work"]["streak"]
                self.assertEqual(offer, 6 if ticked_back else None)
                self.assertEqual(self.work_of(self.follow(p, work=True))["streak"], 6 if ticked_back else 0)

    def test_the_streak_is_not_free_again_further_down_the_series(self):
        p = self.finished(work=True)
        self.db.execute("UPDATE quests SET streak = 5 WHERE id = ?", (self.work,))
        self.next_day()
        second = self.follow(p, work=True)
        self.task = self.add("Task", project_id=second)
        self.tick()
        third = self.follow(second, work=True)
        self.assertEqual(self.work_of(third)["streak_from"], self.work_of(second)["id"])
        game.delete_quest(self.db, UID, self.now, second)   # the one in between goes, its streak is with the third already
        game.set_follows(self.db, UID, second, None)
        self.assertIsNone(game.follow_offer(self.db, UID, self.now, p)["follow"]["work"]["streak"])

    def test_the_next_day_it_starts_today_and_later_from_zero(self):
        for days, streak in ((1, 6), (2, 0)):
            p = self.finished(work=True)
            self.db.execute("UPDATE quests SET streak = 5, remind_time = '05:00', remind_on = 1 WHERE id = ?", (self.work,))
            self.next_day(days)
            self.assertEqual(game.follow_offer(self.db, UID, self.now, p)["follow"]["work"], {"streak": streak or None})
            w = self.work_of(self.follow(p, work=True))
            self.assertEqual((w["streak"], w["remind_time"]), (streak, "05:00"))
            if streak:   # its reminder is over for today, still today counts
                self.assertEqual(w["start_day"], game.today_of(self.db, UID, self.now).isoformat())

    # ------------------------------------------------------------------ The window
    def test_the_window_waits_for_an_answer(self):
        p = self.finished()
        self.assertFalse(self.shown(p)["finish_ask"])   # no ideas, no series: only the button
        idea, = game.add_ideas(self.db, UID, self.now, [{"title": "Dark mode"}], project_id=p)
        self.assertTrue(self.shown(p)["finish_ask"])
        game.finish_project(self.db, UID, self.now, p, {"ideas": "along"})
        self.assertFalse(self.shown(p)["finish_ask"])
        self.assertEqual(game.state(self.db, UID, self.now)["ideas"], [])
        self.tick(False)   # opened again: the idea is back, and the next finish asks again
        self.assertEqual([i["id"] for i in game.state(self.db, UID, self.now)["ideas"]], [idea])
        self.tick()
        self.assertTrue(self.shown(p)["finish_ask"])
        self.next_day()   # nobody answered: kept, and its follow-up can still take it along
        i = self.db.execute("SELECT * FROM ideas").fetchone()
        self.assertEqual((i["project_id"], i["gone"]), (p, None))
        self.assertIsNone(game.state(self.db, UID, self.now)["ideas"][0]["project_id"])   # the page doesn't show the project any more

    def test_a_part_says_if_it_still_counts(self):
        p = self.finished()
        self.follow(p)
        game.delete_quest(self.db, UID, self.now, p)
        for counts in (True, False):
            part = game.series(self.db, UID, self.now, p)[-1]
            entry, = game.trash(self.db, UID, self.now)["entries"]
            self.assertEqual((part["id"], part["counts"], entry["counts"]), (p, counts, counts))
            self.next_day()

    def test_look_back(self):
        p = self.finished()
        game.finish_project(self.db, UID, self.now, p, {"went_well": " Small tasks ", "next_time": ""})
        new = self.follow(p)
        self.assertEqual(self.shown(new)["series"]["look"], {"title": "Site v1.2", "went_well": "Small tasks", "next_time": None})
        self.next_day(3)
        game.finish_project(self.db, UID, self.now, p, {"next_time": "Start earlier"})   # later, from the archive
        full = game.opened(self.db, UID, self.now, str(p))
        self.assertEqual((full["went_well"], full["next_time"]), ("Small tasks", "Start earlier"))
        self.refused("error.text_too_long", game.finish_project, self.db, UID, self.now, p, {"went_well": "x" * 501})

    # ------------------------------------------------------------------ The chain
    def test_linking_later_never_makes_a_circle(self):
        a, b, c = (self.finished(t) for t in "ABC")
        game.set_follows(self.db, UID, b, a)
        game.set_follows(self.db, UID, c, b)
        self.assertEqual(self.chain(b), [a, b, c])
        self.refused("error.series_taken", game.set_follows, self.db, UID, a, c)
        self.refused("error.series_taken", game.set_follows, self.db, UID, a, a)
        d = self.add("D", "project")
        self.refused("error.series_taken", game.set_follows, self.db, UID, d, a)   # A has a follow-up already
        self.refused("error.project_not_found", game.set_follows, self.db, UID, c, d)   # D isn't finished
        self.assertEqual([x["id"] for x in game.earlier_parts(self.db, UID, b)], [a])
        self.assertEqual([x["id"] for x in game.earlier_parts(self.db, UID)], [c])
        game.set_follows(self.db, UID, c, None)
        self.assertEqual(self.chain(c), [c])

    def test_a_new_project_is_not_made_when_the_link_is_refused(self):
        self.refused("error.project_not_found", api.api_quest_new, self.db, UID, self.now,
                     {"title": "New", "kind": "project", "follows_id": 99}, ())
        self.assertEqual(self.db.execute("SELECT count(*) FROM quests").fetchone()[0], 0)

    def test_the_chain_closes_over_a_removed_part_and_keeps_an_erased_one(self):
        a, b, c = (self.finished(t) for t in "ABC")
        game.set_follows(self.db, UID, b, a)
        game.set_follows(self.db, UID, c, b)
        self.next_day(2)
        game.to_trash(self.db, UID, self.now, str(b))
        game.finish_project(self.db, UID, self.now, b, {"went_well": "Secret"})
        game.purge_quest(self.db, UID, self.now, b)
        parts = game.series(self.db, UID, self.now, c)
        self.assertEqual([(q["title"], q["erased"]) for q in parts], [("C", False), ("", True), ("A", False)])
        self.assertIsNone(self.row(b)["went_well"])
        self.db.execute("UPDATE quests SET done_day = NULL, deleted_from = created_day WHERE id = ?", (b,))   # as if removed unfinished
        self.assertEqual(self.chain(c), [a, c])

    def test_the_page_gets_the_last_parts(self):
        last = self.finished("P 1")
        for _ in range(6):
            new = self.follow(last, title="P")
            self.task = self.add("Task", project_id=new)
            self.tick()
            last = new
        view = self.shown(last)["series"]
        self.assertEqual((len(view["parts"]), view["more"]), (game.SERIES_SHOWN, 2))
        self.assertEqual(view["parts"][-1]["id"], last)

    def test_a_backup_keeps_the_chain_but_no_circle(self):
        self.db.execute("INSERT INTO accounts (id, name, password) VALUES (1, 'Anna', ''), (2, 'Ben', '')")
        a, b, c, d = (self.finished(t) for t in "ABCD")
        game.set_follows(self.db, UID, b, a)
        rows = [dict(r) for r in self.db.execute("SELECT * FROM quests")]
        for r in rows:   # hand-made: C and D follow each other, and D's task follows A too
            r["follows_id"] = {b: a, c: d, d: c, self.task: a}.get(r["id"])
        backup.write_tables(self.db, 2, json.loads(json.dumps({"quests": rows})))
        titles = {r["id"]: r["title"] for r in self.db.execute("SELECT id, title FROM quests WHERE user_id = 2")}
        found = {(titles[r["id"]], titles[r["follows_id"]]) for r in self.db.execute(
            "SELECT id, follows_id FROM quests WHERE user_id = 2 AND follows_id IS NOT NULL")}
        self.assertIn(("B", "A"), found)
        self.assertEqual(len(found), 2)   # one link of the circle is left, it is none any more
        links = game.series_links(self.db, 2)
        self.assertEqual(max(len(game.chain_of(links, i)) for i, t in titles.items() if t in "ABCD"), 2)


if __name__ == "__main__":
    unittest.main()
