"""All items, bosses and pets of Kwesto.

Safe to play around with: add new items, change values.
Every item needs a unique key (e.g. "healing_potion"). Names and descriptions
are not stored here but in static/i18n-<language>.js (one file per language), so the app
can show them in every language.

Fields:
  type        "consumable" (single use), "weapon", "armor", "pet_gear" (worn by the pet) or "decor"
  rarity      "common", "rare" or "epic" (decides the drop chance)
  effect      consumables only: heal, joker, half, repair, jester, deadline, gold (more gold for some days),
              warmth (HP every morning for some days), feed (the pet goes up a level)
  value       strength of the effect (HP when healing, durability when repairing)
  price       if set, the shop sells the item for this much gold
  source      "pet": only from your pet (it finds it, its birthday, a festival's gift), never in the shop or a drop
  season      seasonal goods only: spring, summer, autumn or winter. Never in the shop or a drop: the
              merchant sells them in their season for season_price, the season's festival at half price
  slot        weapons/armor/pet gear only: weapon, head, body, feet, pet
  attack_percent  bonus damage in percent of the base damage (weapon)
  protection  percent less boss damage (armor, as long as it is not broken)
  image       name of the pixel image in static/sprites.js (bosses and pets: static/creatures.js)
"""

ITEMS = {
    # --- Consumables ---
    "healing_potion": dict(type="consumable", rarity="common", effect="heal", value=35, price=30,
                           image="potion"),
    "repair_kit": dict(type="consumable", rarity="common", effect="repair", value=50, price=40,
                       image="hammer"),
    "half_shield": dict(type="consumable", rarity="rare", effect="half", image="half_shield"),
    "joker": dict(type="consumable", rarity="rare", effect="joker", image="joker"),
    # Battle only, costs your turn: blocks the next attack and gives that quest its streak back.
    "jester": dict(type="consumable", rarity="rare", effect="jester", image="jester"),
    # Used when editing a project: moves its deadline up to 7 days later without penalty (see game/projects.py).
    "hourglass": dict(type="consumable", rarity="rare", effect="deadline", image="hourglass"),
    # Seasonal goods (game/calendar.py). The parasol works in battle like the half shield;
    # basket and bottle run for days (CAL_HARVEST, CAL_WARMTH in game/knobs.py).
    "spring_herbs": dict(type="consumable", rarity="common", effect="heal", value=50, season="spring",
                         season_price=35, image="spring_herbs"),
    "parasol": dict(type="consumable", rarity="rare", effect="half", season="summer", season_price=80,
                    image="parasol"),
    "harvest_basket": dict(type="consumable", rarity="common", effect="gold", season="autumn", season_price=60,
                           image="harvest_basket"),
    "hot_water_bottle": dict(type="consumable", rarity="common", effect="warmth", season="winter",
                             season_price=50, image="hot_water_bottle"),

    # The pet's food (game/pets.py)
    "pet_food": dict(type="consumable", rarity="rare", effect="feed", source="pet", image="bowl"),

    # --- Pet gear (the pet wears it) ---
    # With it the pet gives hints which quest attacks next (better hit = clearer hint).
    "xray_glasses": dict(type="pet_gear", slot="pet", rarity="epic", image="glasses"),

    # --- Weapons ---
    "wooden_sword": dict(type="weapon", slot="weapon", attack_percent=5, rarity="common", image="wooden_sword"),
    "iron_sword": dict(type="weapon", slot="weapon", attack_percent=12, rarity="rare", image="iron_sword"),
    "crystal_blade": dict(type="weapon", slot="weapon", attack_percent=20, rarity="epic", image="crystal_blade"),

    # --- Armor (wears down when you get hit) ---
    "leather_cap": dict(type="armor", slot="head", protection=3, rarity="common", image="leather_cap"),
    "iron_helmet": dict(type="armor", slot="head", protection=6, rarity="rare", image="iron_helmet"),
    "dragon_helmet": dict(type="armor", slot="head", protection=10, rarity="epic", image="dragon_helmet"),
    "leather_vest": dict(type="armor", slot="body", protection=4, rarity="common", image="leather_vest"),
    "chainmail": dict(type="armor", slot="body", protection=8, rarity="rare", image="chainmail"),
    "mithril_armor": dict(type="armor", slot="body", protection=12, rarity="epic", image="mithril_armor"),
    "cloth_shoes": dict(type="armor", slot="feet", protection=2, rarity="common", image="cloth_shoes"),
    "iron_boots": dict(type="armor", slot="feet", protection=4, rarity="rare", image="iron_boots"),
    "wind_boots": dict(type="armor", slot="feet", protection=7, rarity="epic", image="wind_boots"),

    # --- Decor (only for collecting and showing off) ---
    "rubber_duck": dict(type="decor", rarity="common", image="duck"),
    "potted_plant": dict(type="decor", rarity="common", image="plant"),
    "cat_statue": dict(type="decor", rarity="rare", image="cat_statue"),
    "pixel_crown": dict(type="decor", rarity="epic", image="crown"),
}

# How likely each rarity is, depending on where the drop comes from (weights, no percentages needed).
# What a drop can hand out (game.drop): seasonal goods are only ever bought, food comes from the pet. The
# collector's "all" counts these.
LOOT = [k for k, v in ITEMS.items() if not v.get("season") and not v.get("source")]

DROP_TABLES = {
    "level": {"common": 55, "rare": 35, "epic": 10},
    "streak": {"common": 45, "rare": 40, "epic": 15},
    "boss": {"common": 30, "rare": 50, "epic": 20},
    "star": {"rare": 60, "epic": 40},   # the shooting star, the rarest encounter: nothing common
}

# A drop at these streak lengths.
STREAK_MILESTONES = [3, 7, 14, 21, 30, 50, 75, 100, 150, 200, 365]

def achievement_step_ok(key, step):
    """Is (key, step) a badge this version can give? For restoring a backup. Two keys are open:
    the anniversary counts on forever, and "all" of the collector and the travellers grows with every new
    item or encounter, so a backup from a version with fewer keeps its old "all" (any step above the one before)."""
    if key not in ACHIEVEMENTS or not isinstance(step, int) or isinstance(step, bool):
        return False
    steps = ACHIEVEMENTS[key]
    if steps is None:
        return 1 <= step <= 1000   # a year count: an upper bound only against made-up numbers
    # The collector's "all" once counted the seasonal goods too (they can't drop): that step stays readable.
    highest = len(ITEMS) if key == "collector" else steps[-1]
    return step in steps or (key in ("collector", "travellers") and steps[-2] < step <= highest)

# Starting equipment for new players: (item, equipped?)
START_ITEMS = [("wooden_sword", True), ("leather_vest", True), ("healing_potion", False)]

# Bosses: key, pixel image, strength (factor on the damage).
BOSSES = {
    "shuffle_slime": dict(image="slime", strength=0.9),
    "laundry_golem": dict(image="golem", strength=1.0),
    "dust_dragon": dict(image="dragon", strength=1.1),
    "sock_hydra": dict(image="hydra", strength=1.0),
    "dish_kraken": dict(image="kraken", strength=1.05),
    "snooze_clock": dict(image="snooze_clock", strength=0.9),
    "cable_spider": dict(image="cable_spider", strength=1.1),
    "bin_troll": dict(image="bin_troll", strength=1.0),
    "couch_ogre": dict(image="couch_ogre", strength=1.05),
    "mail_mimic": dict(image="mail_mimic", strength=1.0),
    "crumb_king": dict(image="crumb_king", strength=0.95),
    "doomscroll_eye": dict(image="doomscroll_eye", strength=1.15),
    "thirsty_plant": dict(image="thirsty_plant", strength=1.0),
}
# Bosses of older versions: none comes any more, but the ones you met still count (wins, chronicle, backups).
# One that is still there when the update comes changes into another boss (replace_old_boss in db.py).
OLD_BOSSES = {"grumble_ghost"}

# Pets that can hatch from the egg. The key is also the name of the pixel image.
PETS = ["fox", "owl", "baby_dragon", "blob", "cat", "hedgehog", "frog", "axolotl", "bat", "turtle", "mushling",
        "ember_chick"]
# What each kind is good at (game/pets.py talent_strength). Chance decides which kind hatches, so the four are about
# equally good; their numbers (TALENT_… in game/knobs.py) come from a simulation.
TALENTS = {"finder": ("fox", "cat", "mushling"), "lookout": ("owl", "bat", "frog"),
           "fighter": ("baby_dragon", "ember_chick", "hedgehog"), "guardian": ("turtle", "blob", "axolotl")}

# Random encounters (game/encounters.py): key -> kind and pixel image. kind decides how often the
# difficulty lets it come (help rarer the harder, challenge more often) and how the card asks:
# help, pet, bonus and task are taken, trade is bought or declined, challenge is faced or declined.
# person: drawn on the hero's body, with a skin tone rolled for every visit (data["skin"]).
ENCOUNTERS = {
    "fairy": dict(kind="help", image="enc_fairy"),
    "witch": dict(kind="help", image="enc_witch", person=True),
    "spring": dict(kind="help", image="enc_spring"),
    "smith": dict(kind="help", image="enc_smith", person=True),
    "veteran": dict(kind="help", image="enc_veteran", person=True),
    "playmate": dict(kind="pet", image="enc_playmate"),
    "dig": dict(kind="pet", image="enc_dig"),
    "friend": dict(kind="bonus", image="enc_friend", person=True),   # feeds the pet: rewards good care, so also in hardcore
    "healer": dict(kind="trade", image="enc_healer", person=True),
    "trader": dict(kind="trade", image="enc_trader", person=True),
    "trainer": dict(kind="trade", image="enc_trainer", person=True),
    "apprentice": dict(kind="trade", image="enc_apprentice", person=True),
    "map": dict(kind="task", image="enc_map"),
    "bounty": dict(kind="task", image="enc_bounty"),
    "bard": dict(kind="bonus", image="enc_bard", person=True),
    "star": dict(kind="bonus", image="enc_star"),
    "letter": dict(kind="bonus", image="enc_letter"),
    "kobold": dict(kind="bonus", image="enc_kobold"),   # these two reward doing well: no "help", so also in hardcore
    "librarian": dict(kind="bonus", image="enc_librarian", person=True),
    "cauldron": dict(kind="challenge", image="enc_cauldron"),
    "robber": dict(kind="challenge", image="enc_robber", person=True),
    "rival": dict(kind="challenge", image="enc_rival", person=True),
    "goblin": dict(kind="challenge", image="enc_goblin"),
}
# The four festivals of the calendar (game/calendar.py): (month, day, season). Texts: "festival.<key>".
FESTIVALS = {
    "spring_festival": (3, 20, "spring"),
    "midsummer": (6, 21, "summer"),
    "harvest_festival": (9, 22, "autumn"),
    "night_of_lights": (12, 21, "winter"),
}


# Achievements (badges): key -> the counts that earn one, lowest first. One count = a single badge,
# six = bronze, silver, gold, ruby, sapphire, amethyst (the gaps grow: the last steps take years).
# None = no fixed list: every whole number from 1 up (the anniversary, one badge per year).
# Only a badge and a chronicle entry, never gold or items: they mark progress, they must not become
# a reason to play differently. What each key counts: game.achievement_counts.
ACHIEVEMENTS = {
    "bosses": [10, 25, 50, 100, 250, 500],            # bosses defeated
    "streak": [30, 75, 150, 365, 730, 1461],          # best profile streak
    "level": [10, 20, 35, 50, 75, 100],               # highest level reached
    "on_time": [1, 3, 10, 25, 50, 100],               # "bullseye": projects finished without delay or missed milestone
    "first_pet": [1],                                 # a pet hatched
    "first_project": [1],                             # a project finished
    "on_time_row": [3, 5, 10, 15, 25, 40],            # projects in a row on time
    "keep_going": [30, 60, 100, 200, 365, 730],       # a project's "keep working on" daily held for so many days
    "week_goals": [4, 12, 26, 52, 104, 208],          # weeks in a row a good habit's weekly goal (3+ days) was reached
    "unbreakable": [30, 100, 200, 365, 730, 1461],    # game days without a death (pause days don't count)
    "companion": [5, 10, 20, 30, 45, 60],             # the pet's level
    "collector": [10, 15, 20, len(LOOT)],             # different items found as loot (not bought, not the start kit)
    "travellers": [5, 10, 15, len(ENCOUNTERS)],       # different random encounters met (they turned up, answered or not)
    "monsters": [1, 5, 10, 25, 50, 100],              # every kind of boss defeated at least so often
    "big_project": [20, 40, 75, 125, 200, 300],       # tasks of one finished project (at most 5 count per day)
    "perfect_week": [1, 4, 12, 26, 52, 104],          # game weeks with every due day fully done
    "anniversary": None,                              # full years since the first game day
    # Single badges (emerald). The one count is the real number needed, so it lives here too.
    "first_win": [1],                                 # first boss defeated
    "rewarded": [1],                                  # first own reward bought
    "namer": [1],                                     # the pet got a name
    "fully_equipped": [1],                            # weapon, head, body and feet equipped at once
    "xray": [1],                                      # the pet gave its first hint with the x-ray glasses (in battle)
    "close_call": [1],                                # hit in a battle and left with 1–5 HP (CLOSE_CALL_HP)
    "saver": [1000],                                  # gold saved up at a day change
    "stylish": [1],                                   # own CSS saved and switched on (when saving the settings)
    "comeback": [7],                                  # a streak this long after a death
    "wheel_of_year": [len(FESTIVALS)],                # the gift taken at every festival (over any years)
    "good_intentions": [1],                           # a New Year's resolution won
    # Secret badges: for fun, nothing hints at what earns them (the profile hides every badge not earned yet).
    "bullseye": [5],                                  # gold middle hits in a row, across battles
    "undecided": [5],                                 # one quest unchecked and checked again so often on one day
    "identity_crisis": [5],                           # the pet renamed so often (its first name doesn't count)
    "regular": [10],                                  # the same own reward bought so often
    "back_from_holiday": [7],                         # pause days in a row, then the first day with something due fully done
    "final_whistle": [1],                             # a project finished exactly on its deadline (big enough, like bullseye)
    "got_up": [1],                                    # the streak broke, the very next day everything done
    "weekend_warrior": [1],                           # Saturday and Sunday of one weekend fully done
    "pet_birthday": [1],                              # the pet turned one year old
    "lucky_day": [1],                                 # nothing done all day, and the pet still beat the boss alone
    "archivist": [100],                               # to-dos and projects done
}
SKIN_TONES = 5   # the hero's skin palette (sprites.js SKIN_TONES): a visiting person gets one of them by chance
