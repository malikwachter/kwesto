"""The in-app help: the numbers its texts need, the player's own where there are some.

The texts themselves live in the language files (static/i18n-*.js, keys "help.*"), like every text.
The numbers come from here, so the help tells what the server really does: if a number in knobs.py
changes, the help changes with it, and someone who plays on "hard" or ends the day at 6:00 reads
their own values. Nothing here changes the game.
"""
from items import ITEMS, STREAK_MILESTONES

from .knobs import (AUTO_BATTLE_HIT, BOSS_DAYS, BOSS_WIN_GOLD, BOSS_WIN_XP, DAMAGE_FULL_MISSED_DAY,
                    DEATH_ITEM_LOSS_CHANCE, DIFFICULTIES, GOLD_PER_WEIGHT, HABIT_BAD_MAX_ATTACKS,
                    HABIT_REWARDED_TAPS, HEAL_GOOD_DAY, PAUSE_MAX_DAYS_AHEAD, PAUSE_RANGE_MAX_DAYS,
                    PAUSE_SPONTANEOUS_MAX, PAUSE_SPONTANEOUS_WINDOW, PET_BITES_PER_BATTLE, PHASE_DAYS,
                    PHASE_SPACING, PHASES, QUEST_STREAK_BONUS, QUEST_STREAK_BONUS_MAX, QUICK_ADD_MAX,
                    SAD_FACTOR, STREAK_MIN_SHARE, TURNS_PERFECT_DAY, WEEK_GOAL_MAX, WEEK_GOAL_MAX_ATTACKS,
                    WEEK_LIMIT_MAX, XP_LEVEL_STEP, XP_PER_WEIGHT)
from .core import battle_deadline_hour, day_change_hour, difficulty_on, today_of, xp_needed
from .day import pause_quota
from .mood import mood_settings


def pct(share):
    """0.35 → 35: the help shows whole percent."""
    return round(share * 100)


def help_view(db, uid, now):
    """Everything the help texts fill in. Own values: day change, battle deadline, difficulty (and
    what it does to boss damage and pay), spontaneous pause days left, whether the mood logbook is on."""
    today = today_of(db, uid, now).isoformat()
    difficulty = difficulty_on(db, uid, today)
    rules = DIFFICULTIES[difficulty]
    potion = ITEMS["healing_potion"]
    return {
        "day_change": day_change_hour(db, uid),
        "deadline": battle_deadline_hour(db, uid),
        "difficulty": difficulty,
        "damage": pct(rules["damage"]),             # boss damage in percent of "normal"
        "pay": pct(rules["pay"]),                   # XP and gold in percent of "normal"
        "full_miss": pct(DAMAGE_FULL_MISSED_DAY * rules["damage"]),   # 100 or more: a missed day kills
        "heal": HEAL_GOOD_DAY if rules["heal"] else 0,
        "auto_hit": pct(AUTO_BATTLE_HIT),
        "perfect_share": pct(TURNS_PERFECT_DAY),
        "xp_star": XP_PER_WEIGHT,
        "gold_star": GOLD_PER_WEIGHT,
        "quick_max": QUICK_ADD_MAX,
        "quest_bonus": pct(QUEST_STREAK_BONUS),
        "quest_bonus_max": pct(QUEST_STREAK_BONUS_MAX),
        "habit_taps": HABIT_REWARDED_TAPS,
        "habit_bad_max": HABIT_BAD_MAX_ATTACKS,
        "week_goal_max": WEEK_GOAL_MAX,
        "week_goal_attacks": WEEK_GOAL_MAX_ATTACKS,
        "week_limit_max": WEEK_LIMIT_MAX,
        "boss_days": BOSS_DAYS,
        "boss_xp": BOSS_WIN_XP,
        "boss_gold": BOSS_WIN_GOLD,
        "pet_bites": PET_BITES_PER_BATTLE,
        "pet_sad": pct(SAD_FACTOR),
        "item_loss": pct(min(1, DEATH_ITEM_LOSS_CHANCE * rules["item_loss"])),
        "streak_share": pct(STREAK_MIN_SHARE),
        "streak_finds": ", ".join(map(str, STREAK_MILESTONES)),
        "level_first": xp_needed(1),
        "level_step": XP_LEVEL_STEP,
        "potion_hp": potion["value"],
        "potion_price": potion["price"],
        "pause_ahead": PAUSE_MAX_DAYS_AHEAD,
        "pause_range": PAUSE_RANGE_MAX_DAYS,
        "pause_spont": PAUSE_SPONTANEOUS_MAX,
        "pause_window": PAUSE_SPONTANEOUS_WINDOW,
        "pause_left": pause_quota(db, uid, today)["left"],
        "phase_days": PHASE_DAYS,
        "phase_spacing": PHASE_SPACING,
        "rest_damage": pct(1 - PHASES["rest"]["damage"]),
        "rest_pay": pct(1 - PHASES["rest"]["pay"]),
        "boost_damage": pct(PHASES["boost"]["damage"] - 1),
        "boost_pay": pct(PHASES["boost"]["pay"] - 1),
        "mood": mood_settings(db, uid)["on"],
    }
