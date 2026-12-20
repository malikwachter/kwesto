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
DEATH_ITEM_LOSS_CHANCE = 0.3    # 30 % chance to lose an item when you die
WEAR_SHARE = 0.5                # armor loses half as much durability as you lose HP
HEAL_GOOD_DAY = 10              # a day without missed quests heals 10 HP
SAD_FACTOR = 0.2                # a sad pet only deals 20 % damage
PET_BITE_BASE = 5               # one full pet bite = (5 + 2.5 × pet level) × care
PET_BITE_PER_LEVEL = 2.5
PET_BITES_PER_BATTLE = 3        # the pet's budget: 3 full bites per battle, spread over the turns
XP_PER_WEIGHT = 10
XP_LEVEL_STEP = 40              # each level needs 40 XP more than the one before (100, 140, 180 …);
                                # was 50 before v0.10: level-ups heal fully, so they must not get too rare
XP_LEVEL_STEP_UNTIL = 100       # … up to level 100; from there every level needs the same 4,060 XP (≈ 6 weeks at 80 %)
GOLD_PER_WEIGHT = 4
BOSS_WIN_XP = 60
BOSS_WIN_GOLD = 40
PAUSE_MAX_DAYS_AHEAD = 30       # a planned pause starts at most 30 days ahead …
PAUSE_RANGE_MAX_DAYS = 30       # … and is at most 30 days long (one range; more ranges are fine)
PAUSE_SPONTANEOUS_MAX = 3       # pausing today (sick in the morning): at most 3 days …
PAUSE_SPONTANEOUS_WINDOW = 30   # … in any 30 days. Unused days lapse, nothing can be saved up
LATE_CHECK_MAX_DAYS = 3         # a check-off the Android app queued offline counts for its own day up to 3 days back
CHECKLIST_MAX_ITEMS = 30        # a quest's checklist: at most 30 items …
CHECKLIST_TEXT_MAX = 80         # … of at most 80 characters
TITLE_MAX = 100                 # longest quest title (the form stops typing there too)
NOTE_MAX = 2000                 # longest note on a quest (links, details); line breaks count as one character
REWARD_TITLE_MAX = 60
REWARD_PRICE_MAX = 100_000
SAVINGS_DAYS = 21               # reward calculator: the savings rate is the gold gained over the last 21 days …
SAVINGS_SURE_DAYS = 14          # … with fewer than 14 days known, the estimate is marked "rough" …
SAVINGS_MIN_DAYS = 3            # … and with fewer than 3 there is none
PET_NAME_MAX = 30
RHYTHM_MAX = 100                # a rhythm expression is short ("1-5 * *"); more is never needed
HEATMAP_WEEKS = 53              # statistics: the activity map shows the last 53 weeks (one year)
STATS_TOP_STREAKS = 5           # statistics: the quests with the longest streaks
ARCHIVE_SIZE = 15               # chronicle: archive entries per page ("load more" fetches the next ones)
ARCHIVE_SEARCH_MAX = 100        # longest search text for the archive (like the 🔍 search field)
PREVIEW_DAYS = 7                # week preview: the next 7 days from tomorrow on (today is in the quest list already)
REMIND_AHEAD_HOURS = 36         # reminders (Android app): the times of the next 36 hours; the app asks again every few hours
REMIND_BATTLE_BEFORE = 2        # "battle waiting": 2 hours before its deadline (earliest 6:00, the deadline is 8:00 at the earliest)
REMIND_RESULT_AFTER = 5         # "battle result": the app looks 5 minutes after the deadline (its request runs the auto battle)
REMIND_LATE_MINUTES = 15        # times up to 15 minutes ago stay in the answer: the app asks again when its alarm
                                # goes off (often a few minutes late) and shows a reminder only if it is still there
REMIND_EVENING_HOURS = (21, 18, 19, 20, 22, 23)   # "close the day?": the account picks the hour, the first is the default
REMIND_MORNING_HOURS = (8, 6, 7, 9, 10, 11)       # morning overview, HP low, project overdue: after every day change (6:00 at most)
REMIND_WEEK_GOAL_HOUR = 16      # "weekly goal tight": at 16:00 …
REMIND_WEEK_GOAL_DAYS = 2       # … 2 days before the week's last day, only if every day left is needed
REMIND_REVIEW_HOUR = 18         # week review: on the week's last day at 18:00
REMIND_HP_LOW = 30              # "HP low": in the morning below 30 of HP_MAX
REMIND_OVERDUE_DAYS = 3         # an overdue project: after 3 days without a done task, then every 3 days
REMIND_TIME_STEP = 15           # a daily's reminder time: in steps of 15 minutes (the phone is a few minutes off anyway)
REMIND_BEFORE_HOURS = (0, 1, 2, 4, 24, 48, 72, 168)   # a to-do's or project's reminder: hours before the evening hour
STICKY_AHEAD_HOURS = 3          # "right now" (lasting notification): dailies whose time comes within 3 hours
STICKY_SLOTS = {"overdue": 3, "time": 3, "due": 2, "anytime": 1}   # places per group, in order of rank
STICKY_MAX = 9                  # at most 9 entries: places a group leaves free go to the others by rank
STICKY_HOME_MAX = 20            # the home screen widget: as many as fit its size (scrolls), same groups and order
#                                 of its due day (0 = at that hour, 24 = the evening before, 168 = a week before)
LEADERBOARD_RATE_DAYS = 30      # leaderboard: completion rate over the last 30 days
BADGE_NEWS_MAX = 5              # new badges not shown yet: the newest 5 by name (toast, notification), the rest only counted
REVIEW_PERIODS = {"week": 7, "month": 30, "half_year": 182, "year": 365}   # statistics: look-backs in days
STATS_WEEKS = 52                # statistics: one bar per week for the last 52 weeks
STATS_WEEKDAY_MIN_DAYS = 3      # best weekday: only weekdays with at least 3 settled days take part
ID_MAX = 2**63 - 1              # biggest number SQLite can store; a bigger "id" cannot exist
DEV_GOLD = 100                  # dev mode: gold per click
TURNS_PERFECT_DAY = 0.1         # perfect day: 10 % of the quests as turns, rounded up
STREAK_MIN_SHARE = 0.35         # streak: a day counts with 35 % of the due quests done (by count, rounded up, at least 1)
QUEST_STREAK_BONUS = 0.05       # a daily's own streak: +5 % XP and gold per day …
QUEST_STREAK_BONUS_MAX = 0.5    # … up to +50 %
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
