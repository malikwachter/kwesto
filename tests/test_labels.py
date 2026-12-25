"""Labels: the player's own colored categories on quests. Order only, no game effect."""
import unittest

from game_base import Basics, UID
import game


class TestLabels(Basics):
    def error(self, f, *args):
        with self.assertRaises(game.GameError) as caught:
            f(*args)
        return caught.exception.key

    def test_make_rename_and_delete(self):
        bug = game.add_label(self.db, UID, "  Bug ", 3)
        paper = game.add_label(self.db, UID, "Paperwork", 8)
        self.assertEqual(game.labels_view(self.db, UID),
                         [{"id": bug, "name": "Bug", "color": 3}, {"id": paper, "name": "Paperwork", "color": 8}])
        game.edit_label(self.db, UID, bug, "Bugs", 1)
        self.assertEqual(game.labels_view(self.db, UID)[0], {"id": bug, "name": "Bugs", "color": 1})
        game.edit_label(self.db, UID, bug, "bugs", 1)   # its own name in other letters: fine
        quest = game.add_quest(self.db, UID, self.now, "Fix login", "todo")
        game.set_quest_labels(self.db, UID, quest, [bug, paper])
        game.delete_label(self.db, UID, bug)
        self.assertEqual(game.quest_label_ids(self.db, quest), [paper])   # gone from the quest, the quest stays
        self.assertEqual(self.error(game.edit_label, self.db, UID, bug, "x", 1), "error.label_not_found")

    def test_names_colors_and_limits_are_checked(self):
        game.add_label(self.db, UID, "Bug", 1)
        self.assertEqual(self.error(game.add_label, self.db, UID, "BUG", 2), "error.label_exists")
        self.assertEqual(self.error(game.add_label, self.db, UID, "  ", 2), "error.label_name_missing")
        self.assertEqual(self.error(game.add_label, self.db, UID, "x" * 21, 2), "error.text_too_long")
        for color in (0, 9, "red", True, None):
            self.assertEqual(self.error(game.add_label, self.db, UID, "Ok", color), "error.invalid_input", color)
        for i in range(game.LABELS_MAX - 1):
            game.add_label(self.db, UID, f"L{i}", 1)
        self.assertEqual(self.error(game.add_label, self.db, UID, "One more", 1), "error.labels_full")

    def test_a_quest_has_at_most_three_of_its_own_labels(self):
        ids = [game.add_label(self.db, UID, f"L{i}", 1) for i in range(4)]
        quest = game.add_quest(self.db, UID, self.now, "Walk", "daily")
        game.set_quest_labels(self.db, UID, quest, [ids[2], ids[0], ids[2]])   # twice counts once, the order stays
        self.assertEqual(game.quest_label_ids(self.db, quest), [ids[2], ids[0]])
        self.assertEqual(self.error(game.set_quest_labels, self.db, UID, quest, ids), "error.labels_per_quest")
        for bad in ("1", [True], [str(ids[0])], None, [10**30], [0]):   # 10**30: too big for the database to look up
            self.assertEqual(self.error(game.set_quest_labels, self.db, UID, quest, bad), "error.invalid_input", bad)
        other = UID + 1   # another player (the base makes no account rows: the game only needs the id)
        foreign = game.add_label(self.db, other, "Ben's", 1)
        self.assertEqual(self.error(game.set_quest_labels, self.db, UID, quest, [foreign]), "error.label_not_found")
        self.assertEqual(self.error(game.set_quest_labels, self.db, other, quest, [foreign]), "error.quest_not_found")
        self.assertEqual(game.quest_label_ids(self.db, quest), [ids[2], ids[0]])   # a refused list changes nothing
        game.set_quest_labels(self.db, UID, quest, [])
        self.assertEqual(game.quest_label_ids(self.db, quest), [])

    def test_the_page_gets_them_and_nothing_in_the_game_changes(self):
        bug = game.add_label(self.db, UID, "Bug", 2)
        plain = game.add_quest(self.db, UID, self.now, "Plain", "todo")
        tagged = game.add_quest(self.db, UID, self.now, "Tagged", "todo")
        game.set_quest_labels(self.db, UID, tagged, [bug])
        state = game.state(self.db, UID, self.now)
        self.assertEqual(state["labels"], [{"id": bug, "name": "Bug", "color": 2}])
        quests = {q["title"]: q for q in state["quests"]}
        self.assertEqual(quests["Plain"]["labels"], [])
        self.assertEqual(quests["Tagged"]["labels"], [bug])
        before = self.p()["xp"]
        game.check_quest(self.db, UID, self.now, plain)
        plain_xp = self.p()["xp"] - before
        game.check_quest(self.db, UID, self.now, tagged)
        self.assertEqual(self.p()["xp"] - before, 2 * plain_xp)   # a label pays nothing extra

    def test_a_moved_quest_keeps_its_labels(self):
        bug = game.add_label(self.db, UID, "Bug", 2)
        todo = game.add_quest(self.db, UID, self.now, "Fix", "todo")
        project = game.add_quest(self.db, UID, self.now, "App", "project")
        game.set_quest_labels(self.db, UID, todo, [bug])
        new_id, _ = game.move_quest(self.db, UID, self.now, todo, project)
        self.assertEqual(game.quest_label_ids(self.db, new_id), [bug])

    def test_a_copy_from_the_archive_keeps_its_labels(self):
        bug = game.add_label(self.db, UID, "Bug", 1)
        todo = game.add_quest(self.db, UID, self.now, "Fix", "todo")
        game.set_quest_labels(self.db, UID, todo, [bug])
        game.check_quest(self.db, UID, self.now, todo)
        self.later(days=1)                                         # done yesterday: in the archive
        self.assertEqual(game.opened(self.db, UID, self.now, todo)["labels"], [bug])

    def test_erasing_a_quest_takes_its_labels_too(self):
        bug = game.add_label(self.db, UID, "Bug", 2)
        todo = game.add_quest(self.db, UID, self.now, "Fix", "todo")
        game.set_quest_labels(self.db, UID, todo, [bug])
        game.check_quest(self.db, UID, self.now, todo)
        self.later(days=1)
        game.to_trash(self.db, UID, self.now, todo)
        game.purge_quest(self.db, UID, self.now, todo)
        self.assertEqual(game.quest_label_ids(self.db, todo), [])

    def test_deleting_the_game_deletes_them(self):
        bug = game.add_label(self.db, UID, "Bug", 2)
        todo = game.add_quest(self.db, UID, self.now, "Fix", "todo")
        game.set_quest_labels(self.db, UID, todo, [bug])
        import db as database
        database.delete_game(self.db, UID)
        self.assertEqual(self.db.execute("SELECT count(*) FROM labels").fetchone()[0], 0)
        self.assertEqual(self.db.execute("SELECT count(*) FROM quest_labels").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
