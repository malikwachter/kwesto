"""Creates a demo account with a lived-in game: about three months of play, day by day.

    env KW_PASSWORD=test python3 tools/demo.py                    # account "demo", 90 days, English titles
    env KW_PASSWORD=test python3 tools/demo.py --lang de --days 60 --name demo2
    env KW_PASSWORD=test KW_DATA=/tmp/long python3 tools/demo.py --days 730   # long-term test, own database

Stop the server first: the script writes the database itself (KW_DATA, default data/kwesto.db).
The password comes from KW_PASSWORD like the first admin's. An existing account is never touched:
pick another --name, or delete the old one in the admin area.

Nothing here is invented around the rules: every step calls the same functions as the page
(game.add_quest, check_quest, tap_habit, battle_turn, …) with the clock of that day, so the
history, battles, streaks, drops and statistics are what a real player would have. Like a real
player it misses things now and then (a bit more at weekends), and today is left half done.
Same --seed, same game (random.Random, no chance from the clock).
"""
import argparse
import json
import os
import random
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))

import accounts  # noqa: E402  (after the path is set)
import db as database  # noqa: E402
import game  # noqa: E402
from game import GameError  # noqa: E402

# ---------------------------------------------------------------------------
# What the demo player does. Titles as (English, German). "day" = days after the start when it
# is created, so the list grows like a real one. "p" = how likely it is done on a day it is due.
# ---------------------------------------------------------------------------
DAILIES = [
    # title, rhythm ("every N" gets its anchor), weight, reminder time, p, day
    (("Brush teeth", "Zähne putzen"), "* * *", 1, "21:30", 0.96, 0),
    (("Take vitamins", "Vitamine nehmen"), "* * *", 1, "08:00", 0.9, 0),
    (("Drink 2 litres of water", "2 Liter Wasser trinken"), "* * *", 1, "15:00", 0.8, 0),
    (("Make the bed", "Bett machen"), "* * 1-5", 1, None, 0.85, 0),
    (("Workout", "Sport"), "* * 1,3,5", 3, "18:00", 0.7, 0),
    (("Water the plants", "Pflanzen gießen"), "every 3", 1, None, 0.85, 0),
    (("Vacuum the flat", "Staubsaugen"), "* * 6", 2, None, 0.8, 2),
    (("Do the laundry", "Wäsche waschen"), "* * 3,7", 2, None, 0.8, 2),
    (("Check the bank account", "Kontostand prüfen"), "1,15 * *", 2, "19:00", 0.95, 3),
    (("Change the bed sheets", "Bettwäsche wechseln"), "every 14", 2, None, 0.85, 5),
    (("Weekly planning", "Wochenplanung"), "* * 7", 3, "19:30", 0.85, 7),
    (("Language lesson", "Sprachkurs"), "* * 1-5", 2, "20:00", 0.7, 14),
    (("Evening walk", "Abendspaziergang"), "every 2", 2, "19:00", 0.65, 21),
    (("Meditate 10 minutes", "10 Minuten meditieren"), "* * *", 2, "07:30", 0.6, 35),
    (("Back up the phone", "Handy sichern"), "1 * *", 2, None, 0.9, 10),
    (("Clean the bathroom", "Bad putzen"), "* * 6", 2, None, 0.75, 28),
    (("Call grandma", "Oma anrufen"), "* * 7", 2, "17:00", 0.8, 42),
    (("Empty the dishwasher", "Spülmaschine ausräumen"), "* * *", 1, None, 0.85, 56),
]
DAILY_CHECKLISTS = {   # by the English title
    "Weekly planning": (["Empty the inbox", "Look at the calendar", "Pick 3 goals"],
                        ["Posteingang leeren", "Kalender ansehen", "3 Ziele wählen"]),
}

HABITS = [
    # title, bad, week goal (good) or limit (bad), weight, taps on an average day, day
    (("Read", "Lesen"), False, 4, 2, 0.6, 0),
    (("Stairs instead of the lift", "Treppe statt Aufzug"), False, None, 1, 0.9, 0),
    (("Cook fresh", "Frisch kochen"), False, 3, 2, 0.45, 7),
    (("Stretch", "Dehnen"), False, None, 1, 0.5, 20),
    (("Doomscrolling", "Doomscrolling"), True, 5, 2, 0.35, 0),
    (("Late-night snack", "Nachts naschen"), True, None, 1, 0.25, 10),
    (("Energy drink", "Energydrink"), True, 3, 2, 0.15, 30),
]
READ_PLAN = "* * 2,4"   # "Read" gets a firm plan on Tuesdays and Thursdays

TODOS = [
    # title, days until due (None = none), weight, checklist
    (("Book the dentist", "Zahnarzt-Termin machen"), 3, 2, None),
    (("Return the parcel", "Paket zurückschicken"), 2, 1, None),
    (("Renew the passport", "Reisepass verlängern"), 14, 3, (["Take photos", "Fill in the form", "Book an appointment"],
                                                             ["Fotos machen", "Formular ausfüllen", "Termin buchen"])),
    (("Buy a birthday present", "Geburtstagsgeschenk kaufen"), 5, 2, None),
    (("Cancel the old phone contract", "Alten Handyvertrag kündigen"), 7, 2, None),
    (("Fix the bike light", "Fahrradlicht reparieren"), None, 1, None),
    (("Sort old photos", "Alte Fotos sortieren"), None, 2, None),
    (("Pay the electricity bill", "Stromrechnung bezahlen"), 4, 2, None),
    (("Write a thank-you card", "Dankeskarte schreiben"), 3, 1, None),
    (("Hang up the shelf", "Regal aufhängen"), None, 2, (["Buy dowels", "Drill", "Hang it"],
                                                         ["Dübel kaufen", "Bohren", "Aufhängen"])),
    (("Clean out the fridge", "Kühlschrank ausmisten"), 2, 1, None),
    (("Get the winter tyres on", "Winterreifen wechseln"), 10, 3, None),
    (("Answer the landlord's email", "Mail vom Vermieter beantworten"), 1, 1, None),
    (("Donate old clothes", "Alte Kleidung spenden"), None, 2, None),
    (("Make a doctor's appointment", "Arzttermin vereinbaren"), 2, 2, None),
    (("Print the train tickets", "Zugtickets ausdrucken"), 1, 1, None),
    (("Plan the weekend trip", "Wochenendausflug planen"), 6, 2, (["Pick a place", "Book a room", "Pack"],
                                                                  ["Ziel aussuchen", "Zimmer buchen", "Packen"])),
    (("Descale the kettle", "Wasserkocher entkalken"), None, 1, None),
    (("Order new glasses", "Neue Brille bestellen"), 12, 2, None),
    (("Update the CV", "Lebenslauf aktualisieren"), 9, 3, None),
    (("Return library books", "Bücher zur Bibliothek bringen"), 4, 1, None),
    (("Clear the downloads folder", "Downloads-Ordner aufräumen"), None, 1, None),
    (("Send the insurance form", "Versicherungsformular abschicken"), 5, 2, None),
    (("Buy a new toothbrush", "Neue Zahnbürste kaufen"), 3, 1, None),
]

PROJECTS = [
    # title, day (below 0: counted back from today), days until due (None = none), milestones, tasks,
    # a "keep working" daily
    (("Tax return", "Steuererklärung"), 4, 30, 3,
     (["Collect the receipts", "Download the forms", "Fill in income", "Fill in expenses", "Send it off"],
      ["Belege sammeln", "Formulare laden", "Einnahmen eintragen", "Ausgaben eintragen", "Abschicken"]), False),
    (("Balcony garden", "Balkongarten"), 20, 40, 2,
     (["Measure the balcony", "Buy pots", "Buy soil", "Sow herbs", "Build the shelf", "Water system"],
      ["Balkon ausmessen", "Töpfe kaufen", "Erde kaufen", "Kräuter säen", "Regal bauen", "Bewässerung"]), True),
    (("Learn guitar basics", "Gitarre lernen: Grundlagen"), 45, None, 1,
     (["Tune the guitar", "Learn C, G, D", "Learn A minor and E minor", "First song", "Strumming patterns"],
      ["Gitarre stimmen", "C, G, D lernen", "a-Moll und e-Moll lernen", "Erstes Lied", "Schlagmuster"]), False),
    (("Move the home office", "Arbeitszimmer umräumen"), -9, 21, 3,   # still running today
     (["Clear the desk", "Sell the old chair", "Buy a lamp", "Lay the cables", "Hang pictures", "Sort the drawers"],
      ["Schreibtisch leeren", "Alten Stuhl verkaufen", "Lampe kaufen", "Kabel verlegen", "Bilder aufhängen", "Schubladen sortieren"]), True),
]

REWARDS = [(("Cinema night", "Kinoabend"), 120), (("A new book", "Ein neues Buch"), 80),
           (("Take-away dinner", "Essen bestellen"), 60), (("Lazy Sunday", "Fauler Sonntag"), 150)]

HOLIDAY = (50, 3)   # a short holiday: paused days, starting this many days after the start

# The times of a demo day. The day change is at 4:00 by default, the battle can be fought until 12:00.
MORNING, NOON, EVENING = time(8, 10), time(12, 30), time(20, 15)


class Player:
    """The demo player: one account, a seeded dice and the clock of the day being played."""

    def __init__(self, db, uid, lang, seed, today):
        self.db, self.uid, self.lang = db, uid, lang
        self.dice = random.Random(seed)
        self.today = today            # the real today: the last day, played only up to the real time
        self.real_now = datetime.now()

    def text(self, pair):
        return pair[1] if self.lang == "de" else pair[0]

    def at(self, day, clock):
        return datetime.combine(day, clock)

    def act(self, now, fn, *args, **kwargs):
        """One action like a request to the server: the past days are settled first. A refusal
        (the day is closed, not enough gold, …) is simply skipped, like a player who tries again."""
        if now > self.real_now:
            return None
        try:
            game.settle(self.db, self.uid, now)
            return fn(self.db, self.uid, now, *args, **kwargs)
        except GameError:
            self.db.rollback()
            return None

    def quests(self):
        return self.db.execute("SELECT * FROM quests WHERE user_id = ? AND deleted_from IS NULL", (self.uid,)).fetchall()

    # --- creating ---------------------------------------------------------------------------

    def create(self, d, day, now):
        iso = day.isoformat()
        for title, rhythm_expr, weight, remind, _, when in DAILIES:
            if when == d:
                rhythm_expr = f"every {rhythm_expr.split()[1]} {iso}" if rhythm_expr.startswith("every") else rhythm_expr
                steps = DAILY_CHECKLISTS.get(title[0])
                checklist = [{"text": t} for t in self.text(steps)] if steps else None
                reminder = {"remind_time": remind, "remind_on": True} if remind else None
                self.act(now, game.add_quest, self.text(title), "daily", weight, rhythm_expr,
                         checklist=checklist, reminder=reminder)
        for title, bad, goal, weight, _, when in HABITS:
            if when == d:
                hid = self.act(now, game.add_quest, self.text(title), "habit", weight, bad=bad, week_goal=goal)
                if hid and title == HABITS[0][0]:
                    self.act(now, game.add_quest, "", "daily", 2, READ_PLAN, habit_id=hid)
        # The to-dos come in rounds of about 90 days (one round for a short demo), each round spread
        # evenly, so a long game keeps getting new ones like a real list. The last come shortly before today.
        rounds = max(1, self.days // 90)
        span = (self.days - 4) / rounds
        for i, (title, until, weight, steps) in enumerate(TODOS):
            if any(round(r * span + i * span / len(TODOS)) == d for r in range(rounds)):
                due = (day + timedelta(days=until)).isoformat() if until is not None else None
                checklist = [{"text": t} for t in self.text(steps)] if steps else None
                reminder = {"remind_before": 24} if until else None
                self.act(now, game.add_quest, self.text(title), "todo", weight, due=due, checklist=checklist,
                         reminder=reminder)
        for title, when, until, milestones, tasks, work in PROJECTS:
            if (self.days + when if when < 0 else when) != d:
                continue
            due = (day + timedelta(days=until)).isoformat() if until is not None else None
            pid = self.act(now, game.add_quest, self.text(title), "project", 3, due=due, milestones=milestones)
            if not pid:
                continue
            for task in self.text(tasks):
                self.act(now, game.add_quest, task, "todo", 2, project_id=pid)
            if work:
                self.act(now, game.add_quest, "", "daily", 2, "* * *", work_of=pid)
        if d == 1:
            for title, price in REWARDS:
                game.add_reward(self.db, self.uid, self.text(title), price)

    # --- playing ----------------------------------------------------------------------------

    def fight(self, now):
        """Yesterday's battle in the morning, with a good but not perfect hand. Sometimes not at all:
        then the auto battle runs after the deadline, like for a real player."""
        if self.dice.random() < 0.15 or now > self.real_now:
            return
        game.settle(self.db, self.uid, now)   # the night's battle is only there once the day is settled
        for _ in range(60):   # a battle has a few turns, this is only a safety stop
            b = game.open_battle(self.db, self.uid)
            if not b or now.isoformat() >= b["deadline"]:
                return
            st, plan = json.loads(b["state"]), game.read_plan(b)
            action = "attack" if st["turn_i"] < plan["turns"] else "continue"
            result = self.act(now, game.battle_turn, action, self.dice.uniform(0.55, 1.0))
            if not result or result.get("over"):
                return

    def look_after_pet(self, now):
        """Two moments of the pet wait for a tap: its egg (the first beaten boss drops it) has to be opened, and
        when it is old enough it grows up while you watch. Without them the egg would lie there for the whole game."""
        if now > self.real_now:
            return
        pet = game.any_pet(self.db, self.uid)
        if pet and not pet["met"]:
            game.meet_pet(self.db, self.uid, "", now)   # without a name: it is called by its species until it gets one
        self.act(now, game.grow_pet)

    def work(self, day, now, share):
        """Checks things off. [share]: how much of the day's chance this round uses (noon some,
        evening the rest). Weekends are a little lazier, the last day lazier still."""
        iso = day.isoformat()
        lazy = 0.9 if day.weekday() >= 5 else 1.0
        if day == self.today:
            lazy *= 0.3   # today stays mostly open: the lists have something to show
        for q in self.quests():
            if q["kind"] == "daily" and q["project_id"] is None and game.scheduled_on(q, iso) \
                    and not game.is_done(self.db, q, iso):
                chance = next((e[4] for e in DAILIES if q["title"] in e[0]), 0.7)
                if self.dice.random() < chance * lazy * share:
                    for item in self.items(q["id"]):
                        self.act(now, game.check_item, item)
                    self.act(now, game.check_quest, q["id"], True)
            elif q["kind"] == "habit":
                chance = next((e[4] for e in HABITS if q["title"] in e[0]), 0.4)
                if self.dice.random() < chance * share * (1.2 if q["bad"] and day.weekday() >= 5 else 1.0):
                    self.act(now, game.tap_habit, q["id"])
            elif q["kind"] == "todo" and q["done_day"] is None:
                if q["project_id"] is not None:
                    chance = 0.22
                elif q["due"]:
                    left = (date.fromisoformat(q["due"]) - day).days
                    chance = 0.5 if left <= 0 else 0.25 if left <= 2 else 0.08
                else:
                    chance = 0.04
                if self.dice.random() < chance * lazy * share:
                    for item in self.items(q["id"]):
                        self.act(now, game.check_item, item)
                    self.act(now, game.check_quest, q["id"], True)

    def items(self, quest_id):
        return [r["id"] for r in self.db.execute(
            "SELECT id FROM checklist WHERE quest_id = ? AND done_day IS NULL ORDER BY position", (quest_id,))]

    def shop(self, now):
        """Now and then a potion when hurt, and a reward when the purse is full."""
        p = game.player(self.db, self.uid)
        if p["hp"] < game.HP_MAX * 0.5 and p["gold"] >= 60:
            self.act(now, game.buy, "healing_potion")
        # ... and drinks it (or one it found) while hurt: a real list doesn't keep hundreds of potions
        while game.player(self.db, self.uid)["hp"] < game.HP_MAX * 0.5:
            potion = self.db.execute("SELECT id FROM inventory WHERE user_id = ? AND item = 'healing_potion' LIMIT 1",
                                     (self.uid,)).fetchone()
            if not potion or self.act(now, game.use_item, potion["id"]) is None and \
                    self.db.execute("SELECT 1 FROM inventory WHERE id = ?", (potion["id"],)).fetchone():
                break
        rewards = self.db.execute("SELECT * FROM rewards WHERE user_id = ?", (self.uid,)).fetchall()
        # the fuller the purse, the likelier a treat: the gold stays at a few hundred
        if rewards and p["gold"] > 150 and self.dice.random() < min(0.6, p["gold"] / 1500):
            self.act(now, game.buy_reward, self.dice.choice(rewards)["id"])

    def play(self, days):
        self.days = days
        start = self.today - timedelta(days=days)
        holiday = start + timedelta(days=HOLIDAY[0])
        for d in range(days + 1):
            day = start + timedelta(days=d)
            morning = self.at(day, MORNING)
            self.create(d, day, morning)
            self.fight(morning)
            self.look_after_pet(morning)
            if day == holiday - timedelta(days=1):   # a pause is planned ahead, never in hindsight
                for i in range(HOLIDAY[1]):
                    self.act(morning, game.set_pause, (holiday + timedelta(days=i)).isoformat())
            if holiday <= day < holiday + timedelta(days=HOLIDAY[1]):
                continue   # on holiday: nothing to do, the pause keeps the boss away
            self.work(day, self.at(day, NOON), 0.45)
            self.work(day, self.at(day, EVENING), 1.0)
            self.shop(self.at(day, EVENING))
        game.settle(self.db, self.uid, self.real_now)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Create a demo account with a lived-in game.")
    parser.add_argument("--name", default="demo", help="the new account's name (default: demo)")
    parser.add_argument("--days", type=int, default=90, help="days of history (default: 90)")
    parser.add_argument("--lang", choices=["en", "de"], default="en", help="language of the titles and the account")
    parser.add_argument("--seed", type=int, default=7, help="the same seed plays the same game")
    parser.add_argument("--data", default=os.environ.get("KW_DATA", str(ROOT / "data")), help="folder of kwesto.db")
    args = parser.parse_args(argv)
    password = os.environ.get("KW_PASSWORD")
    if not password:
        sys.exit("Set the password for the new account in KW_PASSWORD.")
    if not 7 <= args.days <= 730:
        sys.exit("--days must be between 7 and 730.")   # up to two years: the long-term test
    Path(args.data).mkdir(parents=True, exist_ok=True)
    db = database.connect(Path(args.data) / "kwesto.db")
    try:
        if accounts.find(db, args.name):
            sys.exit(f"The account {args.name!r} exists already: pick another --name.")
        uid = accounts.create(db, args.name, password, check_password=False)
        db.execute("UPDATE accounts SET language = ? WHERE id = ?", (args.lang, uid))
        db.commit()
        player = Player(db, uid, args.lang, args.seed, datetime.now().date())
        # The game begins on the first day of the history, not today.
        game.create_if_new(db, uid, player.at(player.today - timedelta(days=args.days), MORNING))
        player.play(args.days)
        p = game.player(db, uid)
        print(f"{args.name}: level {p['level']}, {p['gold']} gold, {p['hp']} HP, "
              f"{len(player.quests())} quests over {args.days} days.")
    finally:
        db.close()   # also when it stops early (the name exists already)


if __name__ == "__main__":
    main()
