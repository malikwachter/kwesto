"""Tests for the game rules: Achievements (badges).
Run with:  python3 -m unittest discover tests
"""


from game_base import UID, Basics  # sets the path to app/ first
import db as database  # noqa: E402
import game  # noqa: E402
import items  # noqa: E402


class TestAchievements(Basics):
    """Badges: given at the day change or the end of a battle, never twice, never taken back, no reward."""

    def badges(self):
        return {(r["key"], r["step"]) for r in self.db.execute("SELECT key, step FROM achievements WHERE user_id = ?", (UID,))}

    def test_home_assistant_sees_only_earned_badges(self):
        self.assertEqual(game.ha_status(self.db, UID, self.now)["badges"],
                         {"found": 0, "total": len(game.ACHIEVEMENTS), "steps": 0, "last": None})
        game.grant(self.db, UID, self.now, "bosses", 10, "2026-12-01")
        game.grant(self.db, UID, self.now, "bosses", 25, "2026-12-05")
        game.grant(self.db, UID, self.now, "first_pet", 1, "2026-12-03")
        badges = game.ha_status(self.db, UID, self.now)["badges"]
        self.assertEqual((badges["found"], badges["steps"]), (2, 3))   # two badges, three seals in all
        self.assertEqual(badges["last"], {"key": "bosses", "step": 25, "day": "2026-12-05"})

    def test_badge_news_until_shown(self):
        """New badges wait as news until the page (toast) or the app (notification) says it showed them."""
        self.assertIsNone(game.badge_news(self.db, UID))
        game.grant(self.db, UID, self.now, "bosses", 10, "2026-12-01")
        game.grant(self.db, UID, self.now, "first_pet", 1, "2026-12-01")
        news = game.badge_news(self.db, UID)
        self.assertEqual((news["steps"], news["count"]), (2, 2))
        self.assertEqual(news["new"][0], {"key": "first_pet", "step": 1, "day": "2026-12-01", "tier": 6})   # newest first
        self.assertEqual(game.state(self.db, UID, self.now)["badge_news"], news)
        game.grant(self.db, UID, self.now, "level", 10, "2026-12-02")   # comes in while the toast is up
        game.badges_seen(self.db, UID, news["steps"])
        self.assertEqual([b["key"] for b in game.badge_news(self.db, UID)["new"]], ["level"])   # stays news
        game.badges_seen(self.db, UID, 99)   # never above what there is
        self.assertIsNone(game.badge_news(self.db, UID))
        game.grant(self.db, UID, self.now, "streak", 30, "2026-12-03")
        self.assertEqual(game.badge_news(self.db, UID)["count"], 1)

    def test_badge_news_only_the_newest_by_name(self):
        for step in game.ACHIEVEMENTS["bosses"]:
            game.grant(self.db, UID, self.now, "bosses", step, "2026-12-01")
        news = game.badge_news(self.db, UID)
        self.assertEqual(news["count"], len(game.ACHIEVEMENTS["bosses"]))
        self.assertEqual(len(news["new"]), game.BADGE_NEWS_MAX)
        self.assertEqual(news["new"][0]["step"], game.ACHIEVEMENTS["bosses"][-1])

    def test_badge_news_after_a_reset_start_over(self):
        """Dev mode's reset deletes the badges and the player with its marker: new badges still show."""
        game.grant(self.db, UID, self.now, "bosses", 10, "2026-12-01")
        game.badges_seen(self.db, UID)
        database.delete_game(self.db, UID)
        game.settle(self.db, UID, self.now)   # creates the hero again
        game.grant(self.db, UID, self.now, "first_pet", 1, "2026-12-02")
        self.assertEqual(game.badge_news(self.db, UID)["new"][0]["key"], "first_pet")

    def test_badges_from_the_day_change_are_news_for_the_app(self):
        game.set_player(self.db, UID, best_level=10)
        self.later(days=1)
        on = game.reminders(self.db, UID, self.now, {"remind_badge": True})["badges"]
        self.assertEqual(on["new"][0]["key"], "level")
        self.assertIsNone(game.reminders(self.db, UID, self.now, {"remind_badge": False})["badges"])

    def boss_one_hit_from_the_tenth_victory(self):
        for _ in range(9):
            self.db.execute("INSERT INTO bosses (user_id, key, strength, hp_max, hp, start_day, end_day, status)"
                            " VALUES (1, 'shuffle_slime', 1, 10, 0, '2026-12-01', '2026-12-02', 'defeated')")
        q = game.add_quest(self.db, UID, self.now, "A", "daily", 3)
        game.active_boss(self.db, UID, game.game_day(self.now).isoformat(), self.now)
        self.db.execute("UPDATE bosses SET hp = 1 WHERE status = 'active'")
        game.check_quest(self.db, UID, self.now, q)

    def test_badges_shown_in_the_battle_are_no_news(self):
        self.boss_one_hit_from_the_tenth_victory()
        self.later(hours=20)
        game.badges_seen(self.db, UID)   # the page showed what the day change brought
        game.player_battle_turn(self.db, UID, self.now, "attack", 1.0)
        self.assertIn(("bosses", 10), self.badges())
        self.assertIsNone(game.badge_news(self.db, UID))

    def test_badges_of_an_auto_battle_stay_news(self):
        """Nobody watched the auto battle: its badges must still reach the player."""
        self.boss_one_hit_from_the_tenth_victory()
        self.later(days=2)   # the deadline passed: auto battle
        self.assertIn(("bosses", 10), self.badges())
        self.assertIn("bosses", [b["key"] for b in game.badge_news(self.db, UID)["new"]])

    def project(self, tasks=5, due="2026-12-17", milestones=1):
        pid = game.add_quest(self.db, UID, self.now, "Move", "project", 2, due=due, milestones=milestones)
        return pid, [game.add_quest(self.db, UID, self.now, f"Task {i}", "todo", 2, project_id=pid) for i in range(tasks)]

    def finish_over_three_days(self, tasks):
        """Ticks the tasks on Monday (2), Tuesday (1) and Wednesday (the rest): three active days."""
        for i, chunk in enumerate((tasks[:2], tasks[2:3], tasks[3:])):
            if i:
                self.later(days=1)
            for t in chunk:
                game.check_quest(self.db, UID, self.now, t)
        self.later(days=1)   # Thursday: Wednesday is settled

    def test_milestones_from_the_data_there_is(self):
        """An old game gets what it earned at its next day change: no backfill needed."""
        game.set_player(self.db, UID, best_level=25, best_streak=31)
        gold = self.p()["gold"]
        self.later(days=1)
        self.assertEqual(self.badges(), {("level", 10), ("level", 20), ("streak", 30)})
        self.assertEqual(self.p()["gold"], gold)   # only a badge, no reward
        self.later(days=1)
        events = self.db.execute("SELECT count(*) FROM events WHERE key = 'event.achievement'").fetchone()[0]
        self.assertEqual(events, 3)   # never twice

    def test_never_taken_back(self):
        game.set_player(self.db, UID, best_level=10)
        self.later(days=1)
        game.set_player(self.db, UID, best_level=1, level=1)   # whatever happens later
        self.later(days=1)
        self.assertIn(("level", 10), self.badges())

    def test_boss_victory_shows_the_badge_in_the_battle(self):
        for _ in range(9):
            self.db.execute("INSERT INTO bosses (user_id, key, strength, hp_max, hp, start_day, end_day, status)"
                            " VALUES (1, 'shuffle_slime', 1, 10, 0, '2026-12-01', '2026-12-02', 'defeated')")
        q = game.add_quest(self.db, UID, self.now, "A", "daily", 3)
        game.active_boss(self.db, UID, game.game_day(self.now).isoformat(), self.now)
        self.db.execute("UPDATE bosses SET hp = 1 WHERE status = 'active'")
        game.check_quest(self.db, UID, self.now, q)
        self.later(hours=20)
        result = self.click_through_battle()
        self.assertEqual(result["result"], "victory")
        shown = [m["params"] for m in result["messages"] if m["key"] == "battle.achievement"]
        self.assertEqual(shown, [{"badge": "bosses", "step": 10}, {"badge": "first_pet", "step": 1}])

    def test_bullseye_for_a_project_on_time(self):
        pid, tasks = self.project()
        self.finish_over_three_days(tasks)
        self.assertEqual(self.badges(), {("first_project", 1), ("on_time", 1)})

    def test_small_projects_earn_no_bullseye(self):
        """Four tasks on three days: on time, but too small (ON_TIME_MIN_TASKS)."""
        pid, tasks = self.project(tasks=4)
        self.finish_over_three_days(tasks)
        self.assertEqual(self.badges(), {("first_project", 1)})

    def test_projects_from_before_achievements_never_count(self):
        pid, tasks = self.project()
        self.db.execute("UPDATE quests SET on_time = NULL WHERE id = ?", (pid,))
        self.finish_over_three_days(tasks)
        self.assertNotIn(("on_time", 1), self.badges())

    def test_a_missed_milestone_is_not_on_time(self):
        pid, _ = self.project(tasks=2, due="2026-12-17", milestones=2)
        self.assertEqual(self.db.execute("SELECT on_time FROM quests WHERE id = ?", (pid,)).fetchone()[0], 1)
        self.later(days=9)   # nothing done until the 16th: the half-way check was missed
        self.assertEqual(self.db.execute("SELECT on_time FROM quests WHERE id = ?", (pid,)).fetchone()[0], 0)

    def test_three_in_a_row(self):
        self.assertEqual(game.longest_run([True, True, False, True]), 2)
        self.assertEqual(game.longest_run([]), 0)

    def counts(self, day="2026-12-07"):
        return game.achievement_counts(self.db, UID, day)

    def add_days(self, rows):
        """Settled days straight into the table: (day, planned, done, pause)."""
        self.db.executemany("INSERT OR REPLACE INTO days (user_id, day, planned, done, pause) VALUES (1, ?, ?, ?, ?)", rows)

    def test_week_goal_hero_counts_good_habits_with_three_days_or_more(self):
        """A goal of 2 days and a bad habit's limit (never tapped = weeks for nothing) don't count."""
        for goal, bad, weeks in ((3, 0, 5), (2, 0, 30), (3, 1, 40)):
            q = game.add_quest(self.db, UID, self.now, "Habit", "habit", 2, bad=bool(bad))
            self.db.execute("UPDATE quests SET week_goal = ?, best_streak = ? WHERE id = ?", (goal, weeks, q))
        self.assertEqual(self.counts()["week_goals"], 5)

    def test_unbreakable_counts_days_since_the_last_death_without_pauses(self):
        self.add_days([("2026-11-01", 2, 2, 0), ("2026-11-02", 0, 0, 1), ("2026-11-03", 2, 0, 0), ("2026-11-04", 2, 2, 0)])
        p = self.p()
        self.assertEqual(game.days_without_death(self.db, UID, p, "2026-11-04"), 3)   # never died, pause left out
        self.db.execute("INSERT INTO events (user_id, time, key) VALUES (1, '2026-11-03T12:00', 'event.died')")
        self.assertEqual(game.days_without_death(self.db, UID, self.p(), "2026-11-04"), 1)   # old game: the chronicle
        game.set_player(self.db, UID, died_on="2026-11-01")
        self.assertEqual(game.days_without_death(self.db, UID, self.p(), "2026-11-04"), 2)   # died_on wins

    def test_companion_is_the_pets_level(self):
        self.assertEqual(self.counts()["companion"], 0)
        self.db.execute("INSERT INTO pet (user_id, species, level) VALUES (1, 'fox', 12)")
        self.assertEqual(self.counts()["companion"], 12)

    def test_collector_counts_only_loot(self):
        """Start kit (in the logbook already), shop and dev tools don't count, a second find neither."""
        found = list(game.ITEMS)[:3]
        for key in found + found[:1]:
            game.event(self.db, UID, self.now, "event.found", item=key)
        game.event(self.db, UID, self.now, "event.dev_item", item=list(game.ITEMS)[5])
        game.event(self.db, UID, self.now, "event.found", item="made_up")
        self.assertEqual(self.counts()["collector"], 3)

    def test_the_last_collector_step_can_be_reached(self):
        """Only drop() writes "found", and it never hands out seasonal goods: "all" of every item was 27
        while 23 kinds can drop. Food comes from the pet, not from a drop either."""
        loot = {k for k, v in items.ITEMS.items() if not v.get("season") and k != "pet_food"}
        self.assertEqual(items.ACHIEVEMENTS["collector"][-1], len(loot))
        for key in loot:
            game.event(self.db, UID, self.now, "event.found", item=key)
        self.assertEqual(self.counts()["collector"], items.ACHIEVEMENTS["collector"][-1])

    def test_monsters_needs_every_kind_of_boss(self):
        def beaten(key, status="defeated"):
            self.db.execute("INSERT INTO bosses (user_id, key, strength, hp_max, hp, start_day, end_day, status)"
                            " VALUES (1, ?, 1, 10, 0, '2026-11-01', '2026-11-02', ?)", (key, status))
        kinds = list(game.BOSSES)
        for key in kinds[:-1]:
            beaten(key)
            beaten(key)
        beaten(kinds[-1], "fled")   # fled is not beaten
        self.assertEqual(self.counts()["monsters"], 0)
        beaten(kinds[-1])
        self.assertEqual(self.counts()["monsters"], 1)

    def test_big_project_counts_at_most_five_tasks_a_day(self):
        pid, tasks = self.project(tasks=25)
        days = ["2026-12-01"] * 9 + ["2026-12-02"] * 4 + ["2026-12-03"] * 4 + ["2026-12-04"] * 4 + ["2026-12-05"] * 4
        for t, d in zip(tasks, days):
            self.db.execute("UPDATE quests SET done_day = ? WHERE id = ?", (d, t))
        self.db.execute("UPDATE quests SET done_day = '2026-12-05' WHERE id = ?", (pid,))
        p = self.db.execute("SELECT * FROM quests WHERE id = ?", (pid,)).fetchone()
        self.assertEqual(game.big_project_tasks(self.db, p), 5 + 4 * 4)   # 9 on the first day: only 5 count
        self.db.execute("UPDATE quests SET done_day = '2026-12-04' WHERE done_day = '2026-12-05' AND id != ?", (pid,))
        self.assertEqual(game.big_project_tasks(self.db, p), 0)   # only 4 active days
        self.assertEqual(self.counts()["big_project"], 0)

    def test_perfect_week(self):
        start, end = game.week_of(self.db, UID, "2027-01-06")
        week = [game.day_plus(start, i) for i in range(7)]
        self.add_days([(d, 2, 2, 0) for d in week])
        self.assertEqual(game.perfect_weeks(self.db, UID, end), 1)
        self.assertEqual(game.perfect_weeks(self.db, UID, week[5]), 0)   # not over yet
        self.add_days([(week[0], 0, 0, 1), (week[1], 0, 0, 0)])   # a pause and an empty day: neutral
        self.assertEqual(game.perfect_weeks(self.db, UID, end), 1)
        self.add_days([(week[2], 0, 0, 1)])   # only 4 days with something due left: too few
        self.assertEqual(game.perfect_weeks(self.db, UID, end), 0)
        self.add_days([(week[2], 2, 2, 0), (week[3], 3, 2.5, 0)])   # one day not fully done
        self.assertEqual(game.perfect_weeks(self.db, UID, end), 0)

    def test_anniversary_counts_on_without_end(self):
        self.assertEqual(game.full_years("2024-02-29", "2025-02-28"), 0)
        self.assertEqual(game.full_years("2024-02-29", "2025-03-01"), 1)
        self.assertEqual(game.full_years(None, "2025-03-01"), 0)
        self.add_days([("2024-12-01", 0, 0, 0)])   # the first game day, two years ago
        self.later(days=1)
        self.assertEqual({s for k, s in self.badges() if k == "anniversary"}, {1, 2})

    def test_single_badges_from_the_data_there_is(self):
        c = self.counts()
        for key in ("rewarded", "namer", "fully_equipped", "comeback", "identity_crisis", "regular"):
            self.assertEqual(c[key], 0, key)
        game.add_reward(self.db, UID, "Cake", 5)
        game.set_player(self.db, UID, gold=1000, streak=7)
        game.buy_reward(self.db, UID, self.now, 1)
        self.db.execute("INSERT INTO pet (user_id, species) VALUES (1, 'fox')")
        game.rename_pet(self.db, UID, "Rex", self.now)
        game.add_item(self.db, UID, self.now, "leather_cap", equipped=True)   # sword and vest come with the start
        c = self.counts()
        self.assertEqual((c["rewarded"], c["namer"], c["saver"]), (1, 1, 995))
        self.assertEqual(c["fully_equipped"], 0)   # no shoes yet
        self.assertEqual(c["comeback"], 0)   # a streak of 7, but never died
        game.add_item(self.db, UID, self.now, "cloth_shoes", equipped=True)
        game.set_player(self.db, UID, died_on="2026-11-01")
        c = self.counts()
        self.assertEqual((c["fully_equipped"], c["comeback"]), (1, 7))

    def test_identity_crisis_counts_real_renames(self):
        """The first name and the same name again are no rename."""
        self.db.execute("INSERT INTO pet (user_id, species) VALUES (1, 'fox')")
        for name in ("A", "B", "B", "C", "D", "E"):
            game.rename_pet(self.db, UID, name, self.now)
        self.assertEqual(self.counts()["identity_crisis"], 4)
        game.rename_pet(self.db, UID, "F", self.now)
        self.later(days=1)
        self.assertIn(("identity_crisis", 5), self.badges())

    def test_regular_counts_the_same_reward(self):
        game.set_player(self.db, UID, gold=1000)
        game.add_reward(self.db, UID, "Cake", 1)
        game.add_reward(self.db, UID, "Film", 1)
        for _ in range(9):
            game.buy_reward(self.db, UID, self.now, 1)
        game.buy_reward(self.db, UID, self.now, 2)
        self.assertEqual(self.counts()["regular"], 9)

    def test_close_call_and_got_up_at_the_end_of_a_battle(self):
        day = "2026-12-07"
        plan = {"done": ["A"], "attacks": []}
        game.set_player(self.db, UID, hp=4)
        game.battle_badges(self.db, UID, self.now, day, plan, {"was_hit": False}, [])
        self.assertEqual(self.badges(), set())   # low HP, but not hit in this battle; the streak never broke
        game.event(self.db, UID, self.now, "event.streak_broken", days=5, day="2026-12-05")
        game.battle_badges(self.db, UID, self.now, day, plan, {"was_hit": True}, [])
        self.assertEqual(self.badges(), {("close_call", 1)})   # broken two days before: not the very next day
        game.event(self.db, UID, self.now, "event.streak_broken", days=5, day="2026-12-06")
        messages = []
        game.battle_badges(self.db, UID, self.now, day, plan, {"was_hit": True}, messages)
        self.assertEqual(self.badges(), {("close_call", 1), ("got_up", 1)})
        self.assertEqual([m["params"]["badge"] for m in messages], ["got_up"])   # close call not twice

    def test_bullseye_counts_gold_hits_over_battles(self):
        for hit in (1.0, 1.0, 0.9, 1.0, 1.0, 1.0, 1.0):
            game.note_bullseye(self.db, UID, self.now, hit, [])
        self.assertEqual(self.p()["gold_row"], 4)   # the 0.9 started over
        self.assertEqual(self.badges(), set())
        game.note_bullseye(self.db, UID, self.now, 1.0, [])
        self.assertEqual(self.badges(), {("bullseye", 5)})

    def test_undecided_needs_five_unchecks_of_one_quest(self):
        game.UNCHECKS.clear()
        q = game.add_quest(self.db, UID, self.now, "A", "todo", 1)
        game.check_quest(self.db, UID, self.now, q)
        for _ in range(4):
            game.check_quest(self.db, UID, self.now, q)   # off
            game.check_quest(self.db, UID, self.now, q)   # on again
        self.assertEqual(self.badges(), set())
        game.check_quest(self.db, UID, self.now, q)
        game.check_quest(self.db, UID, self.now, q)
        self.assertEqual(self.badges(), {("undecided", 5)})

    def test_stylish_only_with_own_css_on(self):
        game.check_style(self.db, UID, self.now, False)
        self.assertEqual(self.badges(), set())
        game.check_style(self.db, UID, self.now, True)
        self.assertEqual(self.badges(), {("stylish", 1)})

    def test_back_from_holiday(self):
        self.add_days([("2026-11-0" + str(i), 0, 0, 1) for i in range(1, 8)]
                      + [("2026-11-08", 0, 0, 0), ("2026-11-09", 3, 3, 0)])   # an empty day in between: neutral
        self.assertEqual(game.holiday_return(self.db, UID, "2026-11-30"), 7)
        self.add_days([("2026-11-09", 3, 2, 0)])   # the first day back not fully done
        self.assertEqual(game.holiday_return(self.db, UID, "2026-11-30"), 0)

    def test_weekend_warrior(self):
        self.add_days([("2026-11-07", 2, 2, 0), ("2026-11-08", 1, 0, 0),    # Sunday missed
                       ("2026-11-14", 2, 2, 0), ("2026-11-15", 1, 1, 0),    # a full weekend
                       ("2026-11-21", 0, 0, 1), ("2026-11-22", 1, 1, 0)])   # Saturday paused
        self.assertEqual(game.full_weekends(self.db, UID, "2026-11-30"), 1)

    def test_final_whistle_needs_the_deadline_day_and_a_big_project(self):
        pid, tasks = self.project(due="2026-12-09")   # Monday 7th: finished on Wednesday 9th
        self.finish_over_three_days(tasks)
        self.assertIn(("final_whistle", 1), self.badges())
        self.assertEqual(self.counts("2026-12-10")["final_whistle"], 1)
        self.db.execute("UPDATE quests SET due = '2026-12-10' WHERE id = ?", (pid,))
        self.assertEqual(self.counts("2026-12-10")["final_whistle"], 0)   # a day early is no final whistle

    def test_pet_birthday_and_archivist(self):
        game.event(self.db, UID, self.now, "event.pet_hatched", species="fox")
        self.db.execute("UPDATE events SET time = '2025-12-07T10:00' WHERE key = 'event.pet_hatched'")
        self.assertEqual(self.counts()["pet_birthday"], 1)
        pid, tasks = self.project(tasks=3)
        q = game.add_quest(self.db, UID, self.now, "A", "todo", 1)
        self.db.execute("UPDATE quests SET done_day = '2026-12-07' WHERE id IN (?, ?, ?)", (pid, q, tasks[0]))
        self.assertEqual(self.counts()["archivist"], 2)   # the task is part of the project, not one of its own

    def test_travellers_wheel_of_the_year_and_good_intentions(self):
        """Different encounters met (the same one twice counts once, a later day not yet), festivals visited for their
        gift (the same festival in two years counts once), resolutions won."""
        for key, day in (("bard", "2026-12-01"), ("bard", "2026-12-03"), ("trader", "2026-12-05"), ("fairy", "2026-12-09")):
            self.db.execute("INSERT INTO encounters (user_id, key, day) VALUES (?, ?, ?)", (UID, key, day))
        for festival in ("midsummer", "midsummer", "night_of_lights"):
            game.event(self.db, UID, self.now, "event.cal.festival", festival=festival)
        game.event(self.db, UID, self.now, "event.cal.resolution_won", days=30)
        c = self.counts()
        self.assertEqual((c["travellers"], c["wheel_of_year"], c["good_intentions"]), (2, 2, 1))
        self.assertTrue(game.achievement_step_ok("travellers", 21))   # "all" from a version with 21 encounters

    def test_badge_list_shows_only_earned_badges(self):
        game.give_badge(self.db, UID, self.now, "got_up")
        for step in (10, 25):
            game.grant(self.db, UID, self.now, "bosses", step, "2026-12-07")
        game.grant(self.db, UID, self.now, "anniversary", 7, "2026-12-07")
        badges = game.achievement_list(self.db, UID)
        self.assertEqual(badges["total"], len(items.ACHIEVEMENTS))   # only a number: no names of what is missing
        by_key = {e["key"]: e for e in badges["earned"]}
        self.assertEqual(set(by_key), {"got_up", "bosses", "anniversary"})   # one entry per badge
        self.assertEqual((by_key["bosses"]["step"], by_key["bosses"]["tier"], by_key["bosses"]["next"]), (25, 1, 50))
        self.assertEqual((by_key["got_up"]["tier"], by_key["got_up"]["next"]), (6, None))   # emerald, no next step
        self.assertEqual((by_key["anniversary"]["tier"], by_key["anniversary"]["next"]), (5, 8))   # amethyst from year 6

    def test_badge_tier_of_an_older_collector_step(self):
        self.assertEqual(game.achievement_tier("collector", items.ACHIEVEMENTS["collector"][-1] - 1), 2)   # an old "all": above gold's 20
        self.assertEqual(game.achievement_tier("level", 100), 5)

    def test_chronicle_entry_of_a_badge_knows_its_color(self):
        game.grant(self.db, UID, self.now, "streak", 75, "2026-12-07")
        e = game.state(self.db, UID, self.now)["events"][0]
        self.assertEqual((e["params"]["badge"], e["params"]["tier"]), ("streak", 1))

    def test_known_steps_for_backups(self):
        ok = items.achievement_step_ok
        self.assertTrue(ok("comeback", 7))
        self.assertFalse(ok("comeback", 1))
        self.assertTrue(ok("bosses", 25))
        self.assertFalse(ok("bosses", 26))
        self.assertTrue(ok("anniversary", 7))
        self.assertFalse(ok("anniversary", 0))
        self.assertFalse(ok("anniversary", True))
        self.assertFalse(ok("anniversary", "3"))
        self.assertTrue(ok("collector", items.ACHIEVEMENTS["collector"][-1] - 1))   # "all" of an older version with fewer items
        self.assertTrue(ok("collector", len(items.ITEMS)))   # the old "all" that counted seasonal goods too
        self.assertFalse(ok("collector", len(items.ITEMS) + 1))
        self.assertFalse(ok("nonsense", 1))
