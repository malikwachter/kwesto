"""Tests for the game rules: ideas, planning them, a to-do going back to one, archive and trash bin, the end of their project."""
import json
import unittest

from game_base import Basics, UID, game
import api   # after game_base: it adds app/ to the path


class TestIdeas(Basics):
    def setUp(self):
        super().setUp()
        self.db.execute("INSERT INTO accounts (id, name, password) VALUES (1, 'Anna', '')")

    def add(self, title, kind="todo", **values):
        return game.add_quest(self.db, UID, self.now, title, kind, **values)

    def quest(self, quest_id):
        return self.db.execute("SELECT * FROM quests WHERE id = ?", (quest_id,)).fetchone()

    def idea(self, title, weight=2, **values):
        return game.add_ideas(self.db, UID, self.now, [{"title": title, "weight": weight}], **values)[0]

    def ideas(self):
        return {i["title"]: i for i in game.state(self.db, UID, self.now)["ideas"]}

    def titles(self, where, *args):
        return [e["title"] for e in where(self.db, UID, self.now, *args)["entries"]]

    def test_an_idea_does_nothing_in_the_game(self):
        project = self.add("Garden", "project", due="2026-12-20")
        task = self.add("Dig", project_id=project)
        self.idea("Gnome", 3, project_id=project)
        q = next(q for q in game.state(self.db, UID, self.now)["quests"] if q["id"] == project)
        self.assertEqual((q["tasks"], q["raid"]["hp"]), ({"done": 0, "total": 1}, 2))
        game.check_quest(self.db, UID, self.now, task)   # the only task: the idea doesn't keep the project open
        self.assertEqual(self.quest(project)["done_day"], "2026-12-07")
        self.assertEqual(len(game.day_balance(self.db, UID, "2026-12-07")[0]), 0)

    def test_values_are_checked_and_edited_at_once(self):
        label = game.add_label(self.db, UID, "Bug", 1)
        project = self.add("Garden", "project")
        idea = self.idea("Gnome", note="red hat", labels=[label], project_id=project)
        game.edit_idea(self.db, UID, self.now, idea, "Gnomes", 1)   # no project any more; note and labels stay
        row = self.ideas()["Gnomes"]
        self.assertEqual((row["weight"], row["note"], row["labels"], row["project_id"]), (1, "red hat", [label], None))
        game.delete_label(self.db, UID, label)
        self.assertEqual(self.ideas()["Gnomes"]["labels"], [])
        for bad in ([], [{"title": " "}], ["x"], [{"title": "ok"}, {"title": "x", "weight": 4}], [{"title": "x"}] * 51):
            with self.assertRaises(game.GameError):
                game.add_ideas(self.db, UID, self.now, bad)
        with self.assertRaises(game.GameError):
            self.idea("Long", note="x" * 2001)
        with self.assertRaises(game.GameError):   # another account's
            game.edit_idea(self.db, UID + 1, self.now, idea, "Mine", 1)
        self.assertEqual(list(self.ideas()), ["Gnomes"])

    def test_at_most_so_many(self):
        for _ in range(10):
            game.add_ideas(self.db, UID, self.now, [{"title": "x"}] * 50)
        with self.assertRaises(game.GameError):
            self.idea("One more")
        game.remove_idea(self.db, UID, self.now, 1)   # gone ones don't count
        self.idea("One more")

    def test_long_notes_come_apart_from_the_state(self):
        idea = self.idea("Trip", note="sea " * 100)
        row = self.ideas()["Trip"]
        self.assertEqual((len(row["note"]), game.long_notes(self.db, UID)["ideas"][idea]),
                         (200, {"rev": row["note_rev"], "note": ("sea " * 100).strip()}))

    def test_planning_makes_a_real_quest(self):
        label = game.add_label(self.db, UID, "Bug", 1)
        project = self.add("Garden", "project")
        todo = game.plan_idea(self.db, UID, self.now, self.idea("Bake", 3, note="rye", labels=[label]))
        task = game.plan_idea(self.db, UID, self.now, self.idea("Gnome"), project_id=project)
        own = game.plan_idea(self.db, UID, self.now, self.idea("Trip"), "project")
        q = self.quest(todo)
        self.assertEqual((q["kind"], q["weight"], q["note"], q["created_day"], game.quest_label_ids(self.db, todo)),
                         ("todo", 3, "rye", "2026-12-07", [label]))
        self.assertEqual((self.quest(task)["project_id"], self.quest(own)["kind"]), (project, "project"))
        self.assertEqual(self.ideas(), {})
        for kind, target in (("daily", None), ("project", project), ("todo", todo)):
            with self.assertRaises(game.GameError):
                game.plan_idea(self.db, UID, self.now, self.idea("Bad"), kind, target)

    def test_a_todo_becomes_an_idea_and_comes_back_whole(self):
        label = game.add_label(self.db, UID, "Bug", 1)
        todo = self.add("Taxes", weight=1, note="forms", due="2026-12-06", checklist=[{"text": "Sort"}, {"text": "Send"}])
        game.set_quest_labels(self.db, UID, todo, [label])
        first = game.checklist_rows(self.db, todo)[0]["id"]
        game.check_item(self.db, UID, self.now, first)
        self.later(days=1)
        game.edit_quest(self.db, UID, self.now, todo, "Taxes", 3, due="2026-12-06")
        idea, _ = game.to_idea(self.db, UID, self.now, todo)
        # No way out of tonight's attack: the to-do left behind still counts today
        self.assertIn("Taxes", [q["title"] for q in game.day_balance(self.db, UID, "2026-12-08")[0]])
        self.assertEqual((self.titles(game.trash), self.titles(game.archive)), ([], []))
        self.assertEqual((self.ideas()["Taxes"]["weight"], self.ideas()["Taxes"]["labels"]), (3, [label]))
        new = game.plan_idea(self.db, UID, self.now, idea)
        # The new stars wait for tomorrow, as they did before it went back
        self.assertEqual((self.quest(new)["weight"], json.loads(self.quest(new)["pending"])["weight"]), (1, 3))
        self.assertEqual([(c["text"], c["done_day"]) for c in game.checklist_rows(self.db, new)], [("Sort", "2026-12-07"), ("Send", None)])
        self.assertEqual((self.quest(new)["due"], game.quest_label_ids(self.db, new)), (None, [label]))
        self.later(days=1)
        self.assertEqual((self.quest(new)["weight"], self.titles(game.trash)), (3, []))   # the one left behind is no trash of its own
        self.assertNotIn("Taxes", [q["title"] for q in game.day_balance(self.db, UID, "2026-12-09")[0]])

    def test_heavier_stars_only_wait_on_the_day_it_went_back(self):
        for days, edited, weight in ((0, 3, 1), (1, 3, 3), (0, 1, 1)):   # also when the idea itself got them
            idea, _ = game.to_idea(self.db, UID, self.now, self.add("Taxes", weight=1))
            game.edit_idea(self.db, UID, self.now, idea, "Taxes", edited)
            self.later(days=days)
            new = self.quest(game.plan_idea(self.db, UID, self.now, idea))
            self.assertEqual((new["weight"], json.loads(new["pending"] or "{}").get("weight")), (weight, 3 if weight != edited else None))

    def test_a_copy_from_the_archive_keeps_the_checklist(self):
        todo = self.add("Trip", checklist=[{"text": "Tent"}, {"text": "Map"}])
        game.check_item(self.db, UID, self.now, game.checklist_rows(self.db, todo)[0]["id"])
        self.later(days=1)
        idea, _ = game.to_idea(self.db, UID, self.now, todo)
        game.remove_idea(self.db, UID, self.now, idea, archive=True)
        full = api.api_archive_entry(self.db, UID, self.now, {}, (f"i{idea}",))["quest"]
        self.assertEqual(full["checklist"], [{"text": "Tent"}, {"text": "Map"}])
        copy, = api.api_idea_new(self.db, UID, self.now, {k: full[k] for k in ("title", "weight", "note", "checklist")}, ())["ids"]
        new = game.plan_idea(self.db, UID, self.now, copy)
        self.assertEqual([(c["text"], c["done_day"]) for c in game.checklist_rows(self.db, new)], [("Tent", None), ("Map", None)])

    def test_the_checklist_goes_below_a_projects_note(self):
        todo = self.add("Trip", note="sea", checklist=[{"text": "Tent"}, {"text": "Map"}])
        idea, _ = game.to_idea(self.db, UID, self.now, todo)
        self.assertEqual(self.quest(game.plan_idea(self.db, UID, self.now, idea, "project"))["note"], "sea\n\n- [ ] Tent\n- [ ] Map")

    def test_what_can_not_go_back(self):
        done, daily = self.add("Done"), self.add("Run", "daily")
        game.check_quest(self.db, UID, self.now, done)
        for quest_id in (done, daily, self.add("Garden", "project"), 999):
            with self.assertRaises(game.GameError):
                game.to_idea(self.db, UID, self.now, quest_id)
        self.assertEqual(self.ideas(), {})

    def test_a_task_that_goes_back_still_counts_in_its_section(self):
        """Like deleting: otherwise the idea would be a way out of a milestone."""
        def missing(as_idea):
            project = self.add("P", "project", due="2026-12-17", milestones=2)
            tasks = [self.add(t, project_id=project) for t in "abcd"]
            for task in tasks[:2]:
                (game.to_idea if as_idea else game.delete_quest)(self.db, UID, self.now, task)
            return next(q for q in game.state(self.db, UID, self.now)["quests"] if q["id"] == project)["milestone"]["missing"]
        self.assertEqual(missing(True), missing(False))

    def test_archive_and_trash_bin(self):
        a, b, c = self.idea("Bake"), self.idea("Trip", note="to the sea"), self.idea("Sing")
        self.add("Nothing")
        game.remove_idea(self.db, UID, self.now, a)
        game.remove_idea(self.db, UID, self.now, b, archive=True)
        self.assertEqual((self.titles(game.trash), self.titles(game.archive, "idea"), list(self.ideas())), (["Bake"], ["Trip"], ["Sing"]))
        self.assertEqual(game.archive(self.db, UID, self.now, words="SEA")["entries"][0]["id"], f"i{b}")
        entry = game.trash(self.db, UID, self.now)["entries"][0]
        self.assertEqual((entry["id"], entry["counts"], entry["left"]), (f"i{a}", False, 30))   # nothing to wait for
        self.assertEqual(game.opened(self.db, UID, self.now, f"i{b}")["note"], "to the sea")
        game.to_trash(self.db, UID, self.now, f"i{b}")
        game.to_archive(self.db, UID, self.now, f"i{a}")
        self.assertEqual((self.titles(game.trash), self.titles(game.archive)), (["Trip"], ["Bake"]))
        with self.assertRaises(game.GameError):   # a quest with the same number is another entry
            game.to_trash(self.db, UID, self.now, a)
        with self.assertRaises(game.GameError):   # still in the list
            game.to_trash(self.db, UID, self.now, f"i{c}")
        self.later(days=30)
        self.assertEqual((self.titles(game.trash), self.titles(game.archive)), ([], ["Bake"]))

    def test_pages_go_on_across_quests_and_ideas(self):
        for n in range(20):
            game.remove_idea(self.db, UID, self.now, self.idea(f"i{n}"))
            game.delete_quest(self.db, UID, self.now, self.add(f"q{n}"))
        self.later(days=1)
        for place, start in ((game.trash, []), (game.archive, ["all"])):
            seen, mark = [], None
            while True:
                page = place(self.db, UID, self.now, *start, mark)
                seen += [e["title"] for e in page["entries"]]
                mark = page["next"]
                if not mark:
                    break
            self.assertEqual((len(seen), len(set(seen))), (40, 40))
            self.db.execute("UPDATE quests SET trashed = NULL")
            self.db.execute("UPDATE ideas SET trashed = NULL")

    def test_an_idea_that_was_a_todo_today_waits_for_the_battle(self):
        idea, _ = game.to_idea(self.db, UID, self.now, self.add("Taxes", due="2026-12-07", note="secret"))
        game.remove_idea(self.db, UID, self.now, idea)
        self.assertTrue(game.trash(self.db, UID, self.now)["entries"][0]["counts"])
        with self.assertRaises(game.GameError):
            game.purge_quest(self.db, UID, self.now, f"i{idea}")
        self.later(days=1)
        self.assertIn("Taxes", self.stored())
        game.purge_quest(self.db, UID, self.now, f"i{idea}")
        self.assertNotIn("Taxes", self.stored())   # the to-do it once was goes too, and the battle's text
        self.assertNotIn("secret", self.stored())

    def stored(self):
        """Every text the game still holds."""
        return "".join(str(tuple(r)) for table in ("quests", "ideas", "checklist", "battles", "events")
                       for r in self.db.execute(f"SELECT * FROM {table}"))

    def test_a_project_goes_with_or_without_its_ideas(self):
        for ideas_too in (False, True):
            project = self.add("Garden", "project")
            self.idea("Gnome", project_id=project)
            old = self.idea("Pond", project_id=project)
            game.remove_idea(self.db, UID, self.now, old, archive=True)   # an entry of its own already
            game.delete_quest(self.db, UID, self.now, project, ideas_too=ideas_too)
            live = game.state(self.db, UID, self.now)["ideas"]
            self.assertEqual([(i["title"], i["project_id"]) for i in live], [("Gnome", None)])   # the first round's one
        entry = next(e for e in game.trash(self.db, UID, self.now)["entries"] if e["id"] == project)
        self.assertEqual(entry["ideas"], 1)
        self.assertEqual(game.opened(self.db, UID, self.now, project)["idea_list"], [{"title": "Gnome", "weight": 2, "note": None}])
        self.assertNotIn("Gnome", self.titles(game.trash))
        self.later(days=1)
        self.db.execute("DELETE FROM ideas WHERE gone IS NULL")   # the one that stayed
        game.empty_trash(self.db, UID, self.now, game.trash(self.db, UID, self.now)["mark"])
        self.assertNotIn("Gnome", self.stored())
        self.assertEqual(self.titles(game.archive), ["Pond", "Pond"])

    def test_ideas_of_a_finished_project_stay(self):
        project = self.add("Garden", "project")
        task = self.add("Dig", project_id=project)
        self.idea("Gnome", project_id=project)
        game.check_quest(self.db, UID, self.now, task)
        self.assertEqual(self.ideas()["Gnome"]["project_id"], project)   # its day isn't over: the tick can be taken back
        self.later(days=1)
        self.assertIsNone(self.ideas()["Gnome"]["project_id"])

    def test_a_follow_up_takes_the_ideas_at_any_time(self):
        for close, days in ((True, 0), (False, 1), (False, 40)):
            project = self.add("Garden", "project")
            task = self.add("Dig", project_id=project)
            gnome, pond, fence = self.idea("Gnome", project_id=project), self.idea("Pond", project_id=project), self.idea("Fence", project_id=project)
            other = self.add("House", "project")
            game.check_quest(self.db, UID, self.now, task)
            if close:
                game.close_day(self.db, UID, self.now)
            self.later(days=days)
            # Edited meanwhile: the page sends "no project", as it shows it. Only another project takes it away.
            game.edit_idea(self.db, UID, self.now, gnome, "Big gnome", 1, project_id=project if close else None)
            game.edit_idea(self.db, UID, self.now, pond, "Pond", 2, project_id=other)
            game.remove_idea(self.db, UID, self.now, fence)
            self.assertEqual(game.follow_offer(self.db, UID, self.now, project)["ideas"], 1)
            new = game.finish_project(self.db, UID, self.now, project, {"follow": {"title": "Next", "ideas": True}})
            self.assertEqual(self.ideas()["Big gnome"]["project_id"], new)
            self.db.execute("DELETE FROM ideas")

    def test_erasing_a_project_spares_a_task_that_is_an_idea_now(self):
        project = self.add("Garden", "project")
        task = self.add("Dig", project_id=project)
        self.add("Rake", project_id=project)
        idea, _ = game.to_idea(self.db, UID, self.now, task)   # both on the same day
        game.delete_quest(self.db, UID, self.now, project)
        self.later(days=1)
        game.purge_quest(self.db, UID, self.now, project)
        self.assertEqual(game.link_targets(self.db, UID, f"[[#{task}]]")[task]["id"], f"i{idea}")
        self.assertNotIn("Rake", self.stored())
        game.remove_idea(self.db, UID, self.now, idea)
        game.empty_trash(self.db, UID, self.now, game.trash(self.db, UID, self.now)["mark"])   # with the idea it goes
        self.assertNotIn("Dig", self.stored())

    def test_erasing_a_finished_project_leaves_its_ideas(self):
        project = self.add("Garden", "project")
        task = self.add("Dig", project_id=project)
        self.idea("Gnome", project_id=project)
        game.check_quest(self.db, UID, self.now, task)
        self.later(days=1)
        game.to_trash(self.db, UID, self.now, project)
        game.purge_quest(self.db, UID, self.now, project)
        self.assertEqual(list(self.ideas()), ["Gnome"])
        self.assertIsNone(self.db.execute("SELECT project_id FROM ideas").fetchone()[0])

    def test_deleting_the_game_takes_everything(self):
        project = self.add("Garden", "project")
        label = game.add_label(self.db, UID, "Bug", 1)
        self.idea("Gnome", project_id=project, labels=[label])
        game.to_idea(self.db, UID, self.now, self.add("Dig", project_id=project))
        import db as database
        database.delete_game(self.db, UID)
        self.assertEqual([self.db.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ("ideas", "idea_labels", "quests")], [0, 0, 0])

    def test_a_broken_checklist_is_no_harm(self):
        self.assertEqual(game.idea_items('[{"text": "a", "done_day": "x"}, 3, {"text": 4}, {"text": " "}]'), [{"text": "a", "done_day": None}])
        self.assertEqual((game.idea_items("{"), game.idea_items(json.dumps({"a": 1})), game.idea_items(None)), ([], [], []))


if __name__ == "__main__":
    unittest.main()
