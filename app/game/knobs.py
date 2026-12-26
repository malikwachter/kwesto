"""Tuning knobs: every number that makes the game easier or harder, in one place.
The other modules import what they need from here.
"""

# ---------------------------------------------------------------------------
# Tuning knobs: make the game easier or harder here.
# ---------------------------------------------------------------------------
DAY_CHANGE_HOUR = 4             # the game day ends at 4:00 at night (default, each account can pick its own …)
DAY_CHANGE_HOURS = range(0, 7)  # … between midnight and 6:00; later would leave too little time before the battle deadline
BATTLE_DEADLINE_HOUR = 12       # fight yourself until 12:00 the next day, otherwise auto battle (default, each account can pick …)
BATTLE_DEADLINE_HOURS = range(8, 24)   # … 8:00 to 23:00: always after the latest day change (6:00), always before the next battle
# Difficulty, chosen per account, valid from the next game day on (so nobody switches to "easy" before a bad day).
# damage: boss hits on the hero, pay: XP and gold. Easier means less pay, so "easy" is never simply the smart choice.
# heal: a day without misses heals HEAL_GOOD_DAY. item_loss: times DEATH_ITEM_LOSS_CHANCE when you die.
DIFFICULTIES = {
    "easy":     {"damage": 0.5, "pay": 0.75, "heal": True,  "item_loss": 1},
    "normal":   {"damage": 1.0, "pay": 1.0,  "heal": True,  "item_loss": 1},
    "hard":     {"damage": 1.5, "pay": 1.25, "heal": True,  "item_loss": 1},
    "hardcore": {"damage": 2.0, "pay": 1.5,  "heal": False, "item_loss": 2},   # a fully missed day kills
}
DIFFICULTY_DEFAULT = "normal"
HP_MAX = 100
DAMAGE_FULL_MISSED_DAY = 0.6    # a completely missed day costs 60 % HP
FATIGUE_MAX = 0.3               # at 0 HP you deal 30 % less damage
AUTO_BATTLE_HIT = 0.15          # the auto battle only hits with 15 %
DEATH_ITEM_LOSS_CHANCE = 0.3    # 30 % chance to lose an item when you die (a random kind, then one piece of it)
# Gold for selling one piece, by rarity. Never more than half of what the shop or the merchant asks
# (shop.sell_price), so buying and selling again never pays.
SELL_PRICE = {"common": 10, "rare": 25, "epic": 60}
# Practice fight against a training dummy (game/practice.py): a made-up day of PRACTICE_QUESTS dailies
# of 2 stars, PRACTICE_MISSED of them missed. Missed ones attack, so that is also the number of rounds.
# The dummy has PRACTICE_DUMMY_HP times the damage of the rounds at full strength: good hits beat it.
PRACTICE_QUESTS = 6
PRACTICE_MISSED = 3
PRACTICE_DUMMY_HP = 0.75
WEAR_SHARE = 0.5                # armor loses half as much durability as you lose HP
HEAL_GOOD_DAY = 10              # a day without missed quests heals 10 HP
SAD_FACTOR = 0.2                # a sad pet only deals 20 % damage
PET_BITE_BASE = 5               # one full pet bite = (5 + 2.5 × pet level) × care
PET_BITE_PER_LEVEL = 2.5
PET_BITES_PER_BATTLE = 3        # the pet's budget: 3 full bites per battle, spread over the turns
PET_LONELY_DAYS = 3             # this many days in a row with something planned and nothing done: the pet is lonely
PET_JOY_DAYS = 5                # back after that: overjoyed in that day's battle and this many days more …
PET_JOY_BITE = 1.5              # … and bites this much harder than with 100 % care, whatever its care is
PET_AGES = {"baby": 1, "grown": 5, "old": 30}   # how the pet looks from this level on. Only a look, it bites by its level
TALENT_OLD = 1.5                # a talent (TALENTS in items.py) works from "grown" on, an old master's this much stronger. Then ×:
TALENT_FOOD = 1.5               # finder: this much more often food (1.5 = 2.5 times as often) …
TALENT_COINS = (0.1, 10)        # … and coins: chance in the morning × its care, how many
TALENT_ZONE = 0.1               # lookout: the good zone on the battle's bar is this much wider
TALENT_BITE = 0.25              # fighter: bites this much harder
TALENT_CATCH = 4                # guardian: catches the first HP of damage in every battle. A fixed number per battle,
                                # not per hit, else it would help most whoever misses most
WISH_CHANCE = 0.3               # so often the pet wishes for a quest in the morning: about twice a week
FRIEND_HEARTS = 10              # so many wishes that came true are one level of friendship
PET_LEVEL_STEP = 100            # each pet level needs 100 XP more than the one before (100, 200, 300 …) …
PET_LEVEL_STEP_UNTIL = 20       # … up to level 20; from there every level needs the same 2,000 XP
FEED_CARE = 75                  # the pet eats from this much care (percent) on, once a day; the animal friend comes from there too
                                # (sent to the Android app as feed_care; it only has 75 of its own for older servers)
FOOD_FIND = 0.02                # the pet finds food in the morning with this chance × its care
XP_PER_WEIGHT = 10
XP_LEVEL_STEP = 40              # each level needs 40 XP more than the one before (100, 140, 180 …);
                                # was 50 before v0.10: level-ups heal fully, so they must not get too rare
XP_LEVEL_STEP_UNTIL = 100       # … up to level 100; from there every level needs the same 4,060 XP (≈ 6 weeks at 80 %)
GOLD_PER_WEIGHT = 4
BOSS_DAYS = 7                   # a boss stays 7 game days (its first included), then it flees without loot
BOSS_REST = 2                   # a beaten boss sits out the next 2 rolls, so the same one never comes again right away
BOSS_SIZE_DAYS = 14             # a new boss is at least as big as what you really hit on average in the last 14 battles …
BOSS_SIZE_MIN_DAYS = 7          # … once there are at least 7 of them (fewer: the dailies alone decide)
BOSS_WIN_XP = 60                # a win never pays less …
BOSS_WIN_BONUS = 0.5            # … and up to half more for how the days with this boss went (battle.win_score)
BOSS_WIN_GOOD = 0.85            # the bonus starts above this score (0 to 1) and is full at 1
BOSS_WIN_HITS = 0.2             # so much of the score is how well you hit, the rest how much of your quests you did
BOSS_WIN_PERFECT_HIT = 0.9      # an average hit this good counts as perfect: nobody hits the middle every time
BOSS_MEDALS = {"gold": 0.9, "silver": 0.75, "bronze": 0}   # the score a win's medal needs, best first: silver before any bonus XP
BOSS_WIN_DAYS = 4               # beaten after fewer days, the bonus counts only in part: one perfect day is easy
BOSS_WIN_GOLD = 40
PAUSE_MAX_DAYS_AHEAD = 30       # a planned pause starts at most 30 days ahead …
PAUSE_RANGE_MAX_DAYS = 30       # … and is at most 30 days long (one range; more ranges are fine)
PAUSE_SPONTANEOUS_MAX = 3       # pausing today (sick in the morning): at most 3 days …
PAUSE_SPONTANEOUS_WINDOW = 30   # … in any 30 days. Unused days lapse, nothing can be saved up
# Schonzeit ("rest") and Schwungzeit ("boost"), started by the player (game/phases.py). Both are a trade:
# rest = less risk for less pay (bad phases), boost = more pay for more risk (good phases). They act at once,
# even on tonight's battle, so they are short and rare. They multiply with the difficulty (no cap, decided 2026-12-20).
PHASES = {
    "rest":  {"damage": 0.75, "pay": 0.85},
    "boost": {"damage": 1.15, "pay": 1.15},
}
PHASE_DAYS = 7                  # a phase lasts 7 game days, the start day included; it can't be ended early
PHASE_SPACING = 30              # the same kind again at the earliest 30 days after its last start
# Mood logbook (game/mood.py): six levels, 1 = very bad … 6 = very good, no middle. Only patterns lead to a
# suggestion, never a single day, and a suggestion only offers what can be started by hand anyway.
MOOD_LEVELS = 6
MOOD_BAD_MAX = 3                # 1-3 = "rather bad or worse", 4-6 = "rather good or better"
SUGGEST_REST = (9, 14)          # Schonzeit: at least 9 of the last 14 days rather bad or worse
SUGGEST_BOOST = (6, 7)          # Schwungzeit: at least 6 of the last 7 days rather good or better …
SUGGEST_BOOST_DONE = 0.9        # … and at least 90 % of the due stars of those 7 days done (the mood counts most)
SUGGEST_QUIET_DAYS = 7          # after an answer ("start", "not now", "never") no suggestion for 7 days
MOOD_STATS_WEEKS = 4            # the mood calendar on the statistics page
MOOD_STATS_DAYS = 90            # done rate per mood and the facts look this far back …
MOOD_FACTS_MIN = 14             # … and say something only from 14 entries on (else chance is too big)
LATE_CHECK_MAX_DAYS = 3         # a check-off the Android app queued offline counts for its own day up to 3 days back
OUTAGE_HOURS = 12               # so many hours of a game day without a server make it an outage day (no battle)
OUTAGE_MARK_DAYS = 7            # the admin can mark outage days up to 7 days back
LATE_OUTAGE_MAX_DAYS = 7        # queued check-offs for an outage day count up to 7 days after the server came back
TAP_IDS_DAYS = 60               # how long the ids of queued taps are remembered (they only have to outlive the app's queue)
CHECKLIST_MAX_ITEMS = 30        # a quest's checklist: at most 30 items …
CHECKLIST_TEXT_MAX = 80         # … of at most 80 characters
TITLE_MAX = 100                 # longest quest title (the form stops typing there too)
QUICK_ADD_MAX = 50              # "several at once": at most this many quests per call (one per line)
NOTE_MAX = 2000                 # longest note on a quest (links, details); line breaks count as one character
PROJECT_NOTE_MAX = 10_000       # … on a project: room for its goal, decisions and open questions
SEVERAL_MAX = 200               # open tasks changed in one go at most (game/several.py)
REWARD_TITLE_MAX = 60
IDEAS_MAX = 500                 # ideas per account that are still in a list (game/ideas.py)
IDEA_NOTE_SHOWN = 200           # characters of an idea's note in the state, the page fetches the rest once
LABELS_MAX = 20                 # own labels per account (pure order, no game effect) …
LABELS_PER_QUEST = 3            # … and on one quest, so the cards stay calm
LABEL_NAME_MAX = 20
SERIES_SHOWN = 5                # parts of a series on the project's page, the earlier ones as "+3"
LOOK_BACK_MAX = 500             # characters per answer of a finished project's look back
SECTIONS_MAX = 12               # sections per project (order only) …
SECTION_NAME_MAX = 40           # … and characters of a section's name
LABEL_COLORS = 8                # colors 1-8; each color scheme says what they look like (--label1 … in style.css)
REWARD_PRICE_MAX = 100_000
SAVINGS_DAYS = 21               # reward calculator: the savings rate is the gold gained over the last 21 days …
SAVINGS_SURE_DAYS = 14          # … with fewer than 14 days known, the estimate is marked "rough" …
SAVINGS_MIN_DAYS = 3            # … and with fewer than 3 there is none
PET_NAME_MAX = 30
RHYTHM_MAX = 100                # a rhythm expression is short ("1-5 * *"); more is never needed
ARCHIVE_SIZE = 15               # chronicle: archive entries per page ("load more" fetches the next ones)
TRASH_DAYS = (30, 7, 90, 365, 0)   # trash bin: erased by itself after so many days (0 = never); the first one is the default
ARCHIVE_SEARCH_MAX = 100        # longest search text for the archive (like the 🔍 search field)
PREVIEW_DAYS = 7                # week preview: the next 7 days from tomorrow on (today is in the quest list already)
REMIND_AHEAD_HOURS = 36         # reminders (Android app): the times of the next 36 hours; the app asks again every few hours
REMIND_BATTLE_BEFORE = 2        # "battle waiting": 2 hours before its deadline (earliest 6:00, the deadline is 8:00 at the earliest)
REMIND_RESULT_AFTER = 5         # "battle result": the app looks 5 minutes after the deadline (its request runs the auto battle)
REMIND_LATE_MINUTES = 15        # times up to 15 minutes ago stay in the answer: the app asks again when its alarm
                                # goes off (often a few minutes late) and shows a reminder only if it is still there
REMIND_EVENING_HOURS = (21, 18, 19, 20, 22, 23)   # "close the day?": the account picks the hour, the first is the default
REMIND_MORNING_HOURS = (8, 6, 7, 9, 10, 11)       # morning overview, HP low, project overdue: after every day change (6:00 at most)
REMIND_LONELY_DAYS = (1, 11)     # "your pet misses you": the morning after it got lonely, once more 10 days later, then never again
REMIND_WEEK_GOAL_HOUR = 16      # "weekly goal tight": at 16:00 …
REMIND_WEEK_GOAL_DAYS = 2       # … 2 days before the week's last day, only if every day left is needed
REMIND_HP_LOW = 30              # "HP low": in the morning below 30 of HP_MAX
REMIND_OVERDUE_DAYS = 3         # an overdue project: after 3 days without a done task, then every 3 days
REMIND_BEFORE_HOURS = (0, 1, 2, 4, 24, 48, 72, 168)   # a to-do's or project's reminder: hours before the evening hour
STICKY_AHEAD_HOURS = 3          # "right now" (lasting notification): dailies whose time comes within 3 hours
STICKY_SLOTS = {"overdue": 3, "time": 3, "due": 2, "anytime": 1}   # places per group, in order of rank
STICKY_MAX = 9                  # at most 9 entries: places a group leaves free go to the others by rank
STICKY_HOME_MAX = 20            # the home screen widget: as many as fit its size (scrolls), same groups and order
#                                 of its due day (0 = at that hour, 24 = the evening before, 168 = a week before)
BADGE_NEWS_MAX = 5              # new badges not shown yet: the newest 5 by name (toast, notification), the rest only counted
REVIEW_PERIODS = {"week": 7, "month": 30, "half_year": 182, "year": 365, "all": None}   # statistics: look back over so many days
STATS_WEEKS = 52                # statistics: one bar per week for the last 52 weeks
STATS_WEEKDAY_MIN_DAYS = 3      # best weekday: only weekdays with at least 3 settled days take part
QUEST_RATE_DAYS = 90            # statistics: how a daily goes, over its dates of the last 90 days …
QUEST_LAST_DATES = 14           # … with its last 14 dates one by one
QUEST_MIN_DATES = 10            # "rarely fits, fewer days?": only a daily with 10 dates in that time …
QUEST_RARE = 60                 # … and less than 60 % of them done
QUEST_CALENDAR_WEEKS = 26       # one quest's popup: the calendar of the last 26 weeks
LABEL_STARS_DAYS = 30           # stars by label: the last 30 days
RECORDS_FROM_DAY = 7            # records: from the 7th day on, before that every day is one …
RECORD_NEW_DAYS = 7             # … marked as new for 7 days
RECORD_WEEK_MIN_DAYS = 4        # best week: only weeks with 4 days that counted
# The pet's facts on the statistics page wait for this much (times, percent, stars, days …); week: so many points better
FACT_MIN = {"quest": 10, "habit": 10, "weekday": 60, "bosses": 3, "bites": 100, "streak": 7, "stars": 100, "meals": 5,
            "hearts": 5, "together": 14, "best_day": 5, "week": 5, "reward": 3}
ID_MAX = 2**63 - 1              # biggest number SQLite can store; a bigger "id" cannot exist
DEV_GOLD = 100                  # dev mode: gold per click
DEV_JUMP_MAX_DAYS = 400         # dev mode: the time jump reaches at most this far ahead (a year and a bit: Jan 1, Feb 29)
TURNS_PERFECT_DAY = 0.1         # perfect day: 10 % of the quests as turns, rounded up
STREAK_MIN_SHARE = 0.35         # streak: a day counts with 35 % of the due quests done (by count, rounded up, at least 1)
QUEST_STREAK_BONUS = 0.05       # a daily's own streak: +5 % XP and gold per day …
QUEST_STREAK_BONUS_MAX = 0.5    # … up to +50 %
CATCH_UP_PAY = 0.75             # a missed daily done later pays 75 % (no streak bonus): worth it, but less than on time
HABIT_REWARDED_TAPS = 3         # a good habit pays XP and gold for the first 3 taps a day (no farming)
HABIT_BAD_MAX_ATTACKS = 3       # a bad habit attacks once per tap in the evening battle, at most 3 times a day
WEEK_GOAL_MAX = 6               # a good habit's weekly goal: 1 to 6 days a week (every day = plan it as a daily)
WEEK_GOAL_MAX_ATTACKS = 3       # a missed weekly goal: one attack per missing day, at most 3
WEEK_GOAL_BONUS = 0.5           # goal reached: half a tap's XP and gold extra for every goal day
WEEK_LIMIT_MAX = 20             # a bad habit's weekly limit: 1 to 20 free taps a week, every tap above it attacks
WEEK_STARTS = (0, 6)            # weeks start on Monday (0) or Sunday (6), Python's weekday numbers
PROJECT_MAX_ATTACKS = 3         # a project's check day: one attack per missing task, at most 3; after the deadline 1 a day
PROJECT_MILESTONES_MAX = 12     # the time until the deadline in 1 to 12 equal parts; at part k, k/N of the tasks are due
PROJECT_DELETED_DAYS = 7        # a deleted task still counts for the goal of its section, but at most 7 days long
PROJECT_BONUS = 0.5             # finishing a project pays half of what all its tasks paid once more
PROJECT_EARLY_MAX = 0.5         # early boost: + the share of the time that was left, at most +50 %
PROJECT_EARLY_PACE = 1.0        # … in full only with at least 1 star of tasks per day up to the first deadline; a looser deadline
                                # gets that share of it (20 stars in 60 days: a third), else the loosest deadline paid best
PROJECT_LATE_PER_DAY = 5        # delay penalty: every overdue day -5 % on bonus and critical hit …
PROJECT_EXTEND = ((30, 5), (7, 10), (None, 25))   # … and moving the deadline later: more than 30 days left -5 %,
                                                  # more than 7 days -10 %, otherwise -25 % plus one attack
PROJECT_EXTEND_ATTACK_DAYS = 7  # (the "plus one attack" for the last 7 days: else free with the bonus at 0)
HOURGLASS_DAYS = 7              # an hourglass (found only) moves a deadline up to 7 days later without penalty or attack
CRIT_MIN_ACTIVE_DAYS = 3        # critical hit: only for projects worked on on at least 3 different days
ON_TIME_MIN_TASKS = 5           # on-time badges: only projects with 5 done tasks (and CRIT_MIN_ACTIVE_DAYS),
                                # so splitting work into many tiny projects earns nothing
BIG_PROJECT_MIN_ACTIVE_DAYS = 5 # "big project" badge: only projects worked on on 5 different days …
BIG_PROJECT_TASKS_PER_DAY = 5   # … and at most 5 tasks a day count, so splitting one evening's work earns nothing
WEEK_GOALS_MIN_GOAL = 3         # "week goal hero" badge: only weekly goals of 3 days or more (1 tap a week is too easy)
PERFECT_WEEK_MIN_DAYS = 5       # "perfect week": at least 5 days of the week had something due (pause/empty days are neutral)
CLOSE_CALL_HP = 5               # "close call" badge: hit in a battle and left with 1 to 5 HP
FULL_GEAR = ("weapon", "head", "body", "feet")   # "fully equipped": these slots (the pet's glasses don't count)
CRIT_BASE = 1.2                 # critical hit = highest damage of a turn × (1.2 …
CRIT_PER_WEIGHT = 0.02          # … + 0.02 per weight point of the done tasks …
CRIT_PER_DAY = 0.05             # … + 0.05 per active day), …
CRIT_MAX = 3.0                  # … at most × 3, also with the early boost
# Hint about the next boss attack (pet with x-ray glasses). Hit quality for hint level 3, 2, 1:
# A miss still gives level 1; a hit from this quality on one level more each (green, gold middle).
HINT_STEPS = (0.6, 0.9)
HINT_CANDIDATES = {1: 3, 2: 2, 3: 1}   # level -> how many quests are shown as possible attackers
HINT_CARDS = ("weight", "streak")       # level 1 shows the first card, level 2 both
HINT_CARE_MIN = 0.5                     # below 50 % care the pet sees one level worse (never below 1)
HINT_FIRST_QUALITY = 0.6                # before the first attack you haven't hit yet: counts as a green hit
HINT_SAD_FORGET = 0.7                   # a sad pet forgets the glasses 70 % of the time
# Battle animations: how strong your hit looks (1 graze, 2 in the zone, 3 gold middle).
# From 0.6 (edge of the zone) it is tier 2, only a perfect 1.0 is tier 3. The boss's tier is
# the stars of the missed quest (1–3): a heavy quest attacks wildly even if armor catches most of it.
HIT_TIERS = (0.6, 1.0)
# ---------------------------------------------------------------------------
# Random encounters (game/encounters.py). Rolled once every morning for the new day.
# ---------------------------------------------------------------------------
ENC_START_DAYS = 7              # nothing in the first week (settled days)
ENC_CHANCE = (0.03, 0.30)       # chance per day, from low to high levels: the longer a level takes, the more
ENC_LEVEL_DAYS = (4, 41)        # often someone comes. In days per level: 41 = level 100, where the XP curve ends
ENC_REF_PACE = 100              # … at this fixed pace (XP a day), the same for everyone. Never the player's own
                                # pace: then doing little would bring more encounters, a reward for missing
ENC_CURVE = 0.5                 # exponent of the curve (a square root): the middle levels get enough, too
ENC_NEED_CHANCE = 0.10          # + 10 % when things go really badly (HP below 35 or died in the last 3 days)
ENC_NEED_HP = 35
ENC_MAX_PER_WEEK = 2            # at most 2 in 7 days …
ENC_MIN_GAP = 2                 # … and at least 2 days apart
ENC_STAY_DAYS = 4               # an unanswered encounter moves on after 4 days (pause days stop the clock) …
ENC_REPLACE_AFTER = 2           # … or a new one may take its place from its 2nd waiting day on
ENC_AVERAGE_DAYS = 14           # gold per day (the income): average of the last 14 settled days
# Difficulty: help comes less often the harder the game (never in hardcore), challenges more often,
# and what a challenge can cost grows with it. need_chance: the extra chance when things go badly.
ENC_DIFFICULTY = {
    "easy":     dict(help=1.5, challenge=0.5, stake=0.75, need_chance=True),
    "normal":   dict(help=1.0, challenge=1.0, stake=1.0, need_chance=True),
    "hard":     dict(help=0.6, challenge=1.3, stake=1.25, need_chance=True),
    "hardcore": dict(help=0.0, challenge=1.5, stake=1.5, need_chance=False),
}
ENC_FAIRY_HP = (30, 40, 20)     # fairy: +30 HP, +40 below 20 HP
ENC_SPRING_HP = 25
ENC_HEALER_PRICE = (25, 40)     # wandering healer: full HP for 25 gold (hardcore 40)
ENC_VETERAN_SHARE = 0.3         # gives back 30 % of the gold lost at the last death
ENC_TRADER_POTION = 20          # potions for 20 (shop 30), up to 3
ENC_TRADER_POTIONS = 3
ENC_TRADER_RARE = {"half_shield": 120, "jester": 150, "joker": 180}   # the only way to buy a joker or half shield
ENC_TRADER_EPIC = {"xray_glasses": 600, "crystal_blade": 900, "mithril_armor": 900, "dragon_helmet": 800,
                   "wind_boots": 700}
ENC_TRADER_CHANCE = (0.08, 0.32)   # 8 % an epic offer, else 32 % a rare one
ENC_TRAINER_PRICE = (60, 3)     # weapons master: a quarter level of XP for 60 + 3 × level gold
ENC_TRAINER_LEVEL_MAX = 100     # … up to this level: from there his XP stay the same, so the price does too (360)
ENC_TRAINER_STUCK = (7, 0.7, 7, 1.5)   # he only comes to the stuck: last level-up at least 7 played days ago, at
                                # least 70 % done in the last 7 days; full weight 1.5 is reached within 7 × 1.5 more days
ENC_TRAINER_SHARE = 0.25
ENC_UPGRADES = {"wooden_sword": ("iron_sword", 200), "iron_sword": ("crystal_blade", 650),
                "leather_cap": ("iron_helmet", 150), "iron_helmet": ("dragon_helmet", 550),
                "leather_vest": ("chainmail", 180), "chainmail": ("mithril_armor", 650),
                "cloth_shoes": ("iron_boots", 120), "iron_boots": ("wind_boots", 500)}
ENC_BUY_RESERVE = 100           # trainer and apprentice only come when 100 gold stay after paying
ENC_DIG = (0.3, 15, 40)         # the pet digs: 30 % a common item, else 15–40 gold
ENC_PLAYMATE = (1.5, 3)         # a happy pet bites 50 % harder for 3 days
ENC_BARD = (0.15, 3)            # +15 % XP for 3 days
ENC_LIBRARIAN = (0.10, 7, 2)    # +10 % XP for 7 days, on quests of weight 2 and 3
ENC_CAULDRON_DAYS = 3           # cursed cauldron: 3 days of double boss damage for double gold
ENC_MAP = (3, 0.75, 40)         # treasure map: 3 days with at least 75 % done → a boss find + 40 gold
ENC_LETTER = (90, 7, 0.3)       # letter from your past self: after 90 days, once; beat your 4-week rate
ENC_LETTER_TARGET_MAX = 95      # … but at most this rate, else a perfect past (100 %) could never be beaten
                                # within 7 days → 30 % of a level's XP
ENC_BOUNTY = 1.0                # bounty: the overdue to-do pays once more (double) on the day you take it
ENC_HIT = 0.6                   # robber and rival: a slider hit from 0.6 (the edge of the zone) counts
ENC_ROBBER = (0.10, 10, 300, 14)   # robber takes 10 % of the gold, at most 10 days of income; comes from
                                   # max(300, 14 days of income) gold on
ENC_RIVAL = (3, 15, 30)         # challenger: 3 hits; losing costs 15 HP, never below 30
ENC_GOBLIN = (0.10, 5, 0.45)    # dice goblin: bet 10 % of the gold, at most 5 days of income, 45 % to win
ENC_GOBLIN_CHEAT = (10, 0.005, 0.25)   # comes from 10 days of income on; each day more costs 0.5 % of the chance, never below 25 %
ENC_STAR_NEW_MOON = 5           # shooting stars are 5 times as likely at new moon
ENC_TRADER_WEEKEND = 1.5        # the merchant comes more often on weekends

# Calendar (game/calendar.py): moon, festivals, New Year's resolution, seasonal goods.
CAL_FULL_MOON_BITE = 1.5        # the pet bites 50 % harder in a full moon's battle (not on top of the playmate)
CAL_FESTIVAL_PRICE = 0.5        # seasonal goods at half price on their festival …
CAL_FESTIVAL_BUY = 2            # … at most 2
CAL_RESOLUTION = (30, 20)       # New Year's resolution: keep the streak from 1 to 30 January, at least 20
                                # of those days not paused → a boss find
CAL_HARVEST = (0.2, 3)          # harvest basket: +20 % gold for 3 days (the day it is used and 2 more)
CAL_WARMTH = (5, 7)             # hot water bottle: +5 HP on each of the next 7 mornings
