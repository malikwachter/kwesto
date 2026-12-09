// Translations. Every text the player sees lives here, under a key.
// The server only sends keys plus values (e.g. "msg.level_up" with {level: 3}),
// t() looks up the text in the current language and fills in the {blanks}.
//
// Adding a language: copy the "en" block, give it a new code (e.g. "fr"), translate the
// texts on the right. Missing keys fall back to English.

const STRINGS = {
  en: {
    "app.tagline": "Your adventure against procrastination.",
    "login.password": "Password",
    "login.go": "Let's go",
    "logout": "Log out",
    "cancel": "Cancel",
    "ok": "OK",
    "ask.info": "Question",
    "ask.warn": "Are you sure?",
    "ask.danger": "⚠ Cannot be undone",
    "ask.ok_danger": "Yes, for good",
    "hint.required": "Please fill this in.",
    "hint.too_short": "At least {min} characters.",
    "hint.too_small": "At least {min}.",
    "hint.invalid": "That doesn't look right.",
    "create": "Create",

    "tab.quests": "Quests",
    "tab.hero": "Hero",
    "tab.shop": "Shop",
    "tab.chronicle": "Chronicle",
    "tab.settings": "Settings",

    // Settings page
    "settings.language": "Language",
    "settings.language_hint": "Saved in this browser only.",
    "settings.account": "Account",
    "settings.logged_in_as": "Logged in as {name} ({role}).",
    "settings.accounts": "Accounts",
    "settings.admin_hint": "Tip: use this admin account only to manage and test. To really play, create your own user account. That way the dev tools never tempt you.",
    "settings.new_account": "New account",
    "settings.password_hint": "Password (at least 8 characters)",
    "settings.account_created": "Account created.",
    "settings.dev": "🧪 Dev mode",
    "settings.dev_hint": "For trying things out. Switching it on makes this account a test account for good (badge TEST). Every tool use lands in the chronicle.",
    "settings.dev_enable": "Switch on dev mode",
    "settings.dev_time": "Game time: {date} {time}",
    "dev.level": "Level +1",
    "dev.gold": "Gold +100",
    "dev.heal": "Full HP",
    "dev.item": "Give item",
    "dev.hour": "+1 hour",
    "dev.day": "+1 day",
    "dev.day_change": "To day change",
    "dev.time_hint": "Time only goes forward. Missed days are settled as usual.",
    "dev.reset": "Reset game",
    "confirm.dev_enable": "Make this account a test account for good? This cannot be undone. If you really play with this account, cancel.",
    "confirm.dev_reset": "Delete this account's whole game? Quests, hero, items and chronicle will be gone.",
    "badge.test": "TEST",
    "badge.admin": "ADMIN",
    "role.user": "User",
    "role.tester": "Tester",
    "role.admin": "Admin",
    "login.name": "Name",

    // Quests page
    "quests.battle_waiting": "⚔ Today's battle is waiting!",
    "quests.battle_deadline": "Fight yourself until {date} {time}, then the auto battle takes over.",
    "quests.to_battle": "To battle",
    "quests.dailies": "Dailies",
    "quests.no_dailies": "No dailies yet. Add one: start small!",
    "quests.todos": "To-dos",
    "quests.nothing_open": "Nothing open.",
    "quests.add": "+ Quest",
    "quests.day_closed": "Day closed. Continues at {hour}:00.",
    "quests.close_day": "Close day",
    "boss.flees_in": "flees in {days} day(s)",
    "quest.from": "from {date}",
    "quest.overdue_since": "overdue since {date}",
    "quest.due": "due {date}",
    "quest.no_date": "no date",
    "quest.delete": "Delete",
    "confirm.delete": "Delete quest? It still counts today.",
    "confirm.close_day": "Close the day now? Everything open counts as missed, then it's off to battle.",

    // Rhythm (text built from the parts the server sends)
    "rhythm.daily": "daily",
    "rhythm.on_days": "on day {days}",
    "rhythm.or": " or ",
    "rhythm.in_months": " in {months}",
    "rhythm.three_fields": "Please use exactly three fields: day month weekday, e.g. \"* * 1-5\".",
    "rhythm.only_numbers": "Only numbers, *, comma, dash and / are allowed.",
    "rhythm.step_min": "{field}: the step must be at least 1.",
    "rhythm.out_of_range": "{field}: {part} is not between {min} and {max}.",
    "field.day": "Day",
    "field.month": "Month",
    "field.weekday": "Weekday",

    // New quest dialog
    "new.title": "New quest",
    "new.what": "What needs to be done?",
    "kind.daily": "Daily",
    "kind.todo": "To-do",
    "weight.1": "easy ★",
    "weight.2": "medium ★★",
    "weight.3": "important ★★★",
    "new.rhythm": "Rhythm",
    "mode.daily": "Daily",
    "mode.week": "Weekdays",
    "mode.month": "Monthly",
    "mode.advanced": "⚙ Advanced",
    "new.which_days": "Which days of the month?",
    "new.which_months": "Which months?",
    "new.expression": "Day Month Weekday, e.g. * * 1-5",
    "new.cron_help": "Like cron: <code>*</code> every · <code>1,15</code> list · <code>1-5</code> range · " +
      "<code>*/2</code> every second. Weekday 1 = Mon … 7 = Sun. " +
      "Example <code>1 */3 *</code> = on the 1st of every third month.",
    "new.starts": "Starts",
    "start.today": "Today",
    "start.tomorrow": "Tomorrow",
    "start.date": "Date",
    "new.starts_hint": "From this day on the daily counts: if it stays open, the boss strikes.",
    "new.due": "Due on",
    "preview.next": "next: {dates}",
    "preview.none": "none within 2 years",

    // Hero page
    "hero.title": "Hero · Level {level}",
    "hero.stats": "⚔ Attack {attack} · 🛡 Protection {protection} % · 🔥 best streak {best}",
    "pet.title": "Pet",
    "pet.info": "({species}, level {level})",
    "pet.care": "Care {care} %",
    "pet.sad_until": "😢 sad until {date}",
    "pet.ready": "Ready for battle.",
    "pet.rename": "Rename",
    "pet.egg_hint": "Defeat your first boss. It drops an egg.",
    "prompt.pet_name": "What should your pet be called?",
    "inventory.title": "Inventory",
    "inventory.tap": "Tap an item.",
    "item.equip": "Equip",
    "item.unequip": "Unequip",
    "item.use": "Use",
    "item.durability": "Durability {durability} %.",
    "rarity.common": "common",
    "rarity.rare": "rare",
    "rarity.epic": "epic",

    // Shop page
    "shop.rewards": "Your rewards",
    "shop.rewards_empty": "What will you treat yourself to? An episode of a series, pizza, an hour of gaming …",
    "shop.reward_placeholder": "Reward",
    "shop.gold_placeholder": "Gold",
    "shop.merchant": "Merchant",
    "shop.not_for_sale": "Jokers and half shields are not for sale. You find them on level-ups, streaks and boss victories.",
    "shop.bought": "Bought!",
    "shop.treat": "🎉 Enjoy!",

    // Chronicle page
    "pause.title": "Pause (sick, holiday)",
    "pause.hint": "Only from tomorrow on, never in hindsight. On pause days the boss does not attack.",
    "pause.add": "Add pause",
    "chronicle.title": "Chronicle",

    // Battle screen
    "battle.title": "⚔ Battle for {date}",
    "battle.you": "You",
    "battle.tired": "(tired)",
    "battle.perfect": "Perfect day! The boss can't reach you. {turns} free hit(s).",
    "battle.intro": "The boss winds up {turns}×. Before every hit it's your turn: attack or use an item.",
    "battle.no_budget": " Without a completed quest you have no strength, only items help.",
    "battle.shield": "🛡 Active: {item}",
    "battle.strike": "Strike!",
    "battle.strike_info": "({left} left · up to {max})",
    "battle.continue": "Continue",
    "battle.use_item": "Use an item instead of striking:",
    "battle.later": "Keep fighting later",
    "battle.exact": " EXACT!",
    "battle.next": "Next battle",
    "battle.back": "Back",
    "result.victory": "Victory!",
    "result.death": "Fallen …",
    "result.normal": "Day survived",

    // Messages from the server
    "msg.level_up": "⬆ Level {level}! Full HP.",
    "msg.pet_level_up": "🐾 {pet} is now level {level}!",
    "msg.found": "🎁 Found: {item} ({rarity})",
    "msg.healed": "{item}: now {hp} HP.",
    "msg.repaired": "{item} repaired: {durability} %.",
    "msg.shield_on": "{item} active for the next boss attack.",
    "battle.you_hit": "You hit for {damage}.",
    "battle.no_strength": "Without a completed quest you lack the strength: 0 damage.",
    "battle.pet_bites": "{pet} bites: {damage}.",
    "battle.joker_blocks": "Joker! {boss} misses you ({quest}).",
    "battle.boss_hits": "{boss} strikes: “{quest}” missed. −{damage} HP.",
    "battle.broken": "💥 {item} broke!",
    "battle.boss_defeated": "🏆 {boss} is defeated! +{xp} XP, +{gold} gold.",
    "battle.egg_hatched": "🥚 The boss dropped an egg … a {species} hatches! It fights with you from now on.",
    "battle.you_died": "☠ You fell. Level {level}, half your gold gone, streak gone.",
    "battle.pet_sad": "😢 {pet} is sad for {days} day(s) and barely helps.",
    "battle.item_lost": "💔 Bad luck: {item} broke.",
    "battle.streak": "🔥 Streak: {days} day(s).",
    "battle.streak_broken": "Streak broken after {days} days.",
    "battle.joker_saved": "🃏 Your joker saved the streak ({days} days).",
    "msg.quest_done": "✓ +{xp} XP, +{gold} 🪙",
    "msg.streak_bonus": "🔥 Streak bonus ({days} days): +{xp} XP, +{gold} 🪙",
    "event.joker_saved": "🃏 Joker used: streak of {days} days saved.",
    "error.joker_passive": "Equip the joker instead: it saves your streak by itself.",
    "quest.streak": "🔥 {days}",
    "streak.hint": "Your streak grows on every day with at least {needed} quest(s) done ({percent} % of the due ones) or a beaten boss. An equipped joker saves it once if you survive the battle.",
    "battle.good_day": "Good day: +{hp} HP.",

    // Chronicle entries
    "event.welcome": "Welcome to Kwesto! Create your first quests.",
    "event.level_up": "Reached level {level}.",
    "event.found": "Found: {item}.",
    "event.boss_fled": "{boss} fled. No loot.",
    "event.dev_enabled": "🧪 Dev mode on: this is a test account now.",
    "event.dev_level": "🧪 Dev: level {level}.",
    "event.dev_gold": "🧪 Dev: +{gold} gold.",
    "event.dev_heal": "🧪 Dev: full HP.",
    "event.dev_item": "🧪 Dev: got {item}.",
    "event.dev_time": "🧪 Dev: time travel +{minutes} min.",
    "event.dev_reset": "🧪 Dev: game reset.",
    "event.broken": "{item} broke in battle.",
    "event.boss_defeated": "{boss} defeated.",
    "event.pet_hatched": "A {species} hatched.",
    "event.died": "Fell in battle.",
    "event.battle_over": "Battle for {day}: {result}",
    "event.auto_battle": "Auto battle for {day} (deadline missed).",
    "event.reward_bought": "Reward bought: {title} ({price} gold). Enjoy!",

    // Errors from the server
    "error.server_unreachable": "Server not reachable.",
    "error.http": "Error {status}",
    "error.item_not_found": "Item not found.",
    "error.cannot_equip": "You cannot equip that.",
    "error.cannot_use": "You cannot use that.",
    "error.title_missing": "The quest needs a title.",
    "error.bad_kind": "Kind must be daily or todo.",
    "error.bad_weight": "Weight must be 1, 2 or 3.",
    "error.start_in_past": "“Starts” cannot be in the past.",
    "error.quest_not_found": "Quest not found.",
    "error.day_closed": "The day is already closed. It continues at {hour}:00.",
    "error.not_due_today": "This daily is not due today.",
    "error.already_closed": "Today is already closed.",
    "error.no_battle": "There is no battle right now.",
    "error.no_turns_left": "You have no turns left.",
    "error.turns_left": "You still have turns left.",
    "error.unknown_action": "Unknown action.",
    "error.nothing_to_repair": "There is nothing to repair.",
    "error.only_in_battle": "{item} only works in battle.",
    "error.shield_active": "A shield is already active.",
    "error.unknown_effect": "Unknown effect.",
    "error.not_in_shop": "Not sold in the shop.",
    "error.not_enough_gold": "Not enough gold.",
    "error.reward_invalid": "Enter a title and a price (at least 1).",
    "error.reward_not_found": "Reward not found.",
    "error.name_missing": "Name missing.",
    "error.pause_tomorrow": "A pause is only possible from tomorrow on, not for today or in hindsight.",
    "error.pause_too_far": "At most {days} days in advance.",
    "error.no_open_quest": "No open quest “{title}” found.",
    "error.too_large": "Request too large.",
    "error.method_not_allowed": "Method not allowed.",
    "error.invalid_input": "Invalid input: {detail}",
    "error.internal": "Internal error, see the server log.",
    "error.json_only": "Please send JSON.",
    "error.login_required": "Please log in.",
    "error.bad_token": "Token missing or wrong.",
    "error.not_found": "Not found.",
    "error.wrong_password": "Wrong name or password.",
    "error.bad_account_name": "Name: 1 to 30 letters, digits, _ . or -.",
    "error.password_too_short": "The password needs at least {min} characters.",
    "error.bad_role": "Unknown role.",
    "error.account_exists": "This name is already taken.",
    "error.bad_language": "Unknown language.",
    "error.admin_only": "Only admins may do that.",
    "error.tester_only": "Only testers and admins may do that.",
    "error.dev_off": "Switch on the dev mode first.",
    "error.bad_dev_tool": "Unknown dev tool.",
    "error.ha_user_missing": "Home Assistant: there is no account “{name}” (see KW_HA_USER).",

    // Items: name and description. {value}, {attack}, {protection} come from app/items.py.
    "item.healing_potion.name": "Healing potion",
    "item.healing_potion.text": "Heals {value} HP. In battle it costs your turn.",
    "item.repair_kit.name": "Repair kit",
    "item.repair_kit.text": "Repairs your most damaged equipped armor piece by {value}.",
    "item.half_shield.name": "Half shield",
    "item.half_shield.text": "Battle only: the next boss attack deals only half damage.",
    "item.joker.name": "Joker",
    "item.joker.text": "Equip it: after a day below your streak goal (🔥) it saves your streak once, if you survive the battle.",
    "item.wooden_sword.name": "Wooden sword",
    "item.iron_sword.name": "Iron sword",
    "item.crystal_blade.name": "Crystal blade",
    "item.weapon.text": "+{attack} damage.",
    "item.leather_cap.name": "Leather cap",
    "item.iron_helmet.name": "Iron helmet",
    "item.dragon_helmet.name": "Dragon helmet",
    "item.leather_vest.name": "Leather vest",
    "item.chainmail.name": "Chainmail",
    "item.mithril_armor.name": "Mithril armor",
    "item.cloth_shoes.name": "Cloth shoes",
    "item.iron_boots.name": "Iron boots",
    "item.wind_boots.name": "Wind boots",
    "item.armor.text": "{protection} % protection.",
    "item.rubber_duck.name": "Rubber duck",
    "item.rubber_duck.text": "Squeaks. Nothing else.",
    "item.potted_plant.name": "Potted plant",
    "item.potted_plant.text": "Needs less care than your pet.",
    "item.cat_statue.name": "Cat statue",
    "item.cat_statue.text": "Stares at you reproachfully when you dawdle.",
    "item.pixel_crown.name": "Pixel crown",
    "item.pixel_crown.text": "For true everyday heroes.",

    // Bosses and pets
    "boss.shuffle_slime": "Shuffle Slime",
    "boss.laundry_golem": "Laundry Golem",
    "boss.dust_dragon": "Dust Dragon",
    "boss.sock_hydra": "Sock Hydra",
    "boss.grumble_ghost": "Grumble Ghost",
    "pet.fox": "Fox",
    "pet.owl": "Owl",
    "pet.baby_dragon": "Dragon",
    "pet.blob": "Blob",
  },

  de: {
    "app.tagline": "Dein Abenteuer gegen das Aufschieben.",
    "login.password": "Passwort",
    "login.go": "Los geht's",
    "logout": "Abmelden",
    "cancel": "Abbrechen",
    "ok": "OK",
    "ask.info": "Frage",
    "ask.warn": "Sicher?",
    "ask.danger": "⚠ Nicht rückgängig zu machen",
    "ask.ok_danger": "Ja, endgültig",
    "hint.required": "Bitte ausfüllen.",
    "hint.too_short": "Mindestens {min} Zeichen.",
    "hint.too_small": "Mindestens {min}.",
    "hint.invalid": "Das passt so nicht.",
    "create": "Anlegen",

    "tab.quests": "Quests",
    "tab.hero": "Held",
    "tab.shop": "Laden",
    "tab.chronicle": "Chronik",
    "tab.settings": "Optionen",

    "settings.language": "Sprache",
    "settings.language_hint": "Wird nur in diesem Browser gespeichert.",
    "settings.account": "Konto",
    "settings.logged_in_as": "Angemeldet als {name} ({role}).",
    "settings.accounts": "Konten",
    "settings.admin_hint": "Tipp: Nutze dieses Admin-Konto nur zum Verwalten und Testen. Zum echten Spielen leg dir ein eigenes User-Konto an. So verführen dich die Dev-Werkzeuge nie.",
    "settings.new_account": "Neues Konto",
    "settings.password_hint": "Passwort (mindestens 8 Zeichen)",
    "settings.account_created": "Konto angelegt.",
    "settings.dev": "🧪 Dev-Modus",
    "settings.dev_hint": "Zum Ausprobieren. Einschalten macht dieses Konto für immer zum Testkonto (Abzeichen TEST). Jeder Eingriff landet in der Chronik.",
    "settings.dev_enable": "Dev-Modus einschalten",
    "settings.dev_time": "Spielzeit: {date} {time}",
    "dev.level": "Level +1",
    "dev.gold": "Gold +100",
    "dev.heal": "Volle HP",
    "dev.item": "Item geben",
    "dev.hour": "+1 Stunde",
    "dev.day": "+1 Tag",
    "dev.day_change": "Bis Tageswechsel",
    "dev.time_hint": "Die Zeit läuft nur vorwärts. Versäumte Tage werden wie gewohnt abgerechnet.",
    "dev.reset": "Spielstand zurücksetzen",
    "confirm.dev_enable": "Dieses Konto für immer zum Testkonto machen? Das lässt sich nicht rückgängig machen. Spielst du mit diesem Konto echt, brich ab.",
    "confirm.dev_reset": "Den ganzen Spielstand dieses Kontos löschen? Quests, Held, Items und Chronik sind dann weg.",
    "badge.test": "TEST",
    "badge.admin": "ADMIN",
    "role.user": "User",
    "role.tester": "Tester",
    "role.admin": "Admin",
    "login.name": "Name",

    "quests.battle_waiting": "⚔ Der heutige Kampf wartet!",
    "quests.battle_deadline": "Kämpfe selbst bis {date} {time}, danach übernimmt der Auto-Kampf.",
    "quests.to_battle": "Zum Kampf",
    "quests.dailies": "Dailies",
    "quests.no_dailies": "Noch keine Dailies. Leg eins an: fang klein an!",
    "quests.todos": "To-dos",
    "quests.nothing_open": "Nichts offen.",
    "quests.add": "+ Quest",
    "quests.day_closed": "Tag abgeschlossen. Weiter um {hour}:00 Uhr.",
    "quests.close_day": "Tag abschließen",
    "boss.flees_in": "flieht in {days} Tag(en)",
    "quest.from": "ab {date}",
    "quest.overdue_since": "überfällig seit {date}",
    "quest.due": "fällig {date}",
    "quest.no_date": "ohne Datum",
    "quest.delete": "Löschen",
    "confirm.delete": "Quest löschen? Heute zählt sie noch.",
    "confirm.close_day": "Tag jetzt abschließen? Alles Offene gilt als versäumt, dann geht's in den Kampf.",

    "rhythm.daily": "täglich",
    "rhythm.on_days": "an Tag {days}",
    "rhythm.or": " oder ",
    "rhythm.in_months": " in {months}",
    "rhythm.three_fields": "Bitte genau drei Felder: Tag Monat Wochentag, z. B. „* * 1-5“.",
    "rhythm.only_numbers": "Nur Zahlen, *, Komma, Bindestrich und / sind erlaubt.",
    "rhythm.step_min": "{field}: Die Schrittweite muss mindestens 1 sein.",
    "rhythm.out_of_range": "{field}: {part} liegt nicht zwischen {min} und {max}.",
    "field.day": "Tag",
    "field.month": "Monat",
    "field.weekday": "Wochentag",

    "new.title": "Neue Quest",
    "new.what": "Was ist zu tun?",
    "kind.daily": "Daily",
    "kind.todo": "To-do",
    "weight.1": "leicht ★",
    "weight.2": "mittel ★★",
    "weight.3": "wichtig ★★★",
    "new.rhythm": "Rhythmus",
    "mode.daily": "Täglich",
    "mode.week": "Wochentage",
    "mode.month": "Monatlich",
    "mode.advanced": "⚙ Erweitert",
    "new.which_days": "An welchen Tagen im Monat?",
    "new.which_months": "In welchen Monaten?",
    "new.expression": "Tag Monat Wochentag, z. B. * * 1-5",
    "new.cron_help": "Wie cron: <code>*</code> jeder · <code>1,15</code> Liste · <code>1-5</code> Bereich · " +
      "<code>*/2</code> jeder zweite. Wochentag 1 = Mo … 7 = So. " +
      "Beispiel <code>1 */3 *</code> = am 1. jedes dritten Monats.",
    "new.starts": "Gilt ab",
    "start.today": "Heute",
    "start.tomorrow": "Morgen",
    "start.date": "Datum",
    "new.starts_hint": "Ab diesem Tag zählt das Daily: Bleibt es offen, schlägt der Boss zu.",
    "new.due": "Fällig am",
    "preview.next": "nächste: {dates}",
    "preview.none": "keine in den nächsten 2 Jahren",

    "hero.title": "Held · Level {level}",
    "hero.stats": "⚔ Angriff {attack} · 🛡 Schutz {protection} % · 🔥 beste Serie {best}",
    "pet.title": "Haustier",
    "pet.info": "({species}, Level {level})",
    "pet.care": "Pflege {care} %",
    "pet.sad_until": "😢 traurig bis {date}",
    "pet.ready": "Bereit zum Kampf.",
    "pet.rename": "Umbenennen",
    "pet.egg_hint": "Besiege deinen ersten Boss. Er lässt ein Ei fallen.",
    "prompt.pet_name": "Wie soll dein Haustier heißen?",
    "inventory.title": "Inventar",
    "inventory.tap": "Tippe auf ein Item.",
    "item.equip": "Anlegen",
    "item.unequip": "Ablegen",
    "item.use": "Benutzen",
    "item.durability": "Haltbarkeit {durability} %.",
    "rarity.common": "gewöhnlich",
    "rarity.rare": "selten",
    "rarity.epic": "episch",

    "shop.rewards": "Deine Belohnungen",
    "shop.rewards_empty": "Was gönnst du dir? Eine Serienfolge, Pizza, eine Stunde Zocken …",
    "shop.reward_placeholder": "Belohnung",
    "shop.gold_placeholder": "Gold",
    "shop.merchant": "Händler",
    "shop.not_for_sale": "Joker und Halbschilde gibt es nicht zu kaufen. Du findest sie bei Level-ups, Serien und Bosssiegen.",
    "shop.bought": "Gekauft!",
    "shop.treat": "🎉 Viel Spaß!",

    "pause.title": "Pause (krank, Urlaub)",
    "pause.hint": "Nur ab morgen, nie rückwirkend. An Pausentagen greift der Boss nicht an.",
    "pause.add": "Pause eintragen",
    "chronicle.title": "Chronik",

    "battle.title": "⚔ Kampf um den {date}",
    "battle.you": "Du",
    "battle.tired": "(müde)",
    "battle.perfect": "Perfekter Tag! Der Boss erreicht dich nicht. {turns} freie(r) Schlag/Schläge.",
    "battle.intro": "Der Boss holt {turns}× aus. Vor jedem Treffer bist du dran: angreifen oder ein Item benutzen.",
    "battle.no_budget": " Ohne erledigte Quest hast du keine Kraft, nur Items helfen.",
    "battle.shield": "🛡 Aktiv: {item}",
    "battle.strike": "Zuschlagen!",
    "battle.strike_info": "({left} übrig · bis {max})",
    "battle.continue": "Weiter",
    "battle.use_item": "Item statt Schlag benutzen:",
    "battle.later": "Später weiterkämpfen",
    "battle.exact": " GENAU!",
    "battle.next": "Nächster Kampf",
    "battle.back": "Zurück",
    "result.victory": "Sieg!",
    "result.death": "Gefallen …",
    "result.normal": "Tag überstanden",

    "msg.level_up": "⬆ Level {level}! Volle HP.",
    "msg.pet_level_up": "🐾 {pet} ist jetzt Level {level}!",
    "msg.found": "🎁 Gefunden: {item} ({rarity})",
    "msg.healed": "{item}: jetzt {hp} HP.",
    "msg.repaired": "{item} repariert: {durability} %.",
    "msg.shield_on": "{item} aktiv für den nächsten Bossangriff.",
    "battle.you_hit": "Du triffst mit {damage}.",
    "battle.no_strength": "Ohne erledigte Quest fehlt dir die Kraft: 0 Schaden.",
    "battle.pet_bites": "{pet} beißt: {damage}.",
    "battle.joker_blocks": "Joker! {boss} verfehlt dich ({quest}).",
    "battle.boss_hits": "{boss} schlägt zu: „{quest}“ versäumt. −{damage} HP.",
    "battle.broken": "💥 {item} ist zerbrochen!",
    "battle.boss_defeated": "🏆 {boss} ist besiegt! +{xp} XP, +{gold} Gold.",
    "battle.egg_hatched": "🥚 Der Boss hat ein Ei fallen lassen … ein(e) {species} schlüpft! Ab jetzt kämpft es mit dir.",
    "battle.you_died": "☠ Du bist gefallen. Level {level}, die Hälfte deines Golds und die Serie sind weg.",
    "battle.pet_sad": "😢 {pet} ist {days} Tag(e) traurig und hilft kaum.",
    "battle.item_lost": "💔 Pech: {item} ist zerbrochen.",
    "battle.streak": "🔥 Serie: {days} Tag(e).",
    "battle.streak_broken": "Serie nach {days} Tagen gerissen.",
    "battle.joker_saved": "🃏 Dein Joker hat die Serie gerettet ({days} Tage).",
    "msg.quest_done": "✓ +{xp} XP, +{gold} 🪙",
    "msg.streak_bonus": "🔥 Serien-Bonus ({days} Tage): +{xp} XP, +{gold} 🪙",
    "event.joker_saved": "🃏 Joker verbraucht: Serie von {days} Tagen gerettet.",
    "error.joker_passive": "Rüste den Joker lieber aus: Er rettet deine Serie von selbst.",
    "quest.streak": "🔥 {days}",
    "streak.hint": "Deine Serie wächst an jedem Tag mit mindestens {needed} erledigten Quest(s) ({percent} % der fälligen) oder besiegtem Boss. Ein ausgerüsteter Joker rettet sie einmal, wenn du den Kampf überlebst.",
    "battle.good_day": "Guter Tag: +{hp} HP.",

    "event.welcome": "Willkommen bei Kwesto! Leg deine ersten Quests an.",
    "event.level_up": "Level {level} erreicht.",
    "event.found": "Gefunden: {item}.",
    "event.boss_fled": "{boss} ist geflohen. Keine Beute.",
    "event.dev_enabled": "🧪 Dev-Modus an: Das ist jetzt ein Testkonto.",
    "event.dev_level": "🧪 Dev: Level {level}.",
    "event.dev_gold": "🧪 Dev: +{gold} Gold.",
    "event.dev_heal": "🧪 Dev: volle HP.",
    "event.dev_item": "🧪 Dev: {item} erhalten.",
    "event.dev_time": "🧪 Dev: Zeitreise +{minutes} Min.",
    "event.dev_reset": "🧪 Dev: Spielstand zurückgesetzt.",
    "event.broken": "{item} ist im Kampf zerbrochen.",
    "event.boss_defeated": "{boss} besiegt.",
    "event.pet_hatched": "Ein(e) {species} ist geschlüpft.",
    "event.died": "Im Kampf gefallen.",
    "event.battle_over": "Kampf um den {day}: {result}",
    "event.auto_battle": "Auto-Kampf um den {day} (Frist verpasst).",
    "event.reward_bought": "Belohnung gekauft: {title} ({price} Gold). Viel Spaß!",

    "error.server_unreachable": "Server nicht erreichbar.",
    "error.http": "Fehler {status}",
    "error.item_not_found": "Item nicht gefunden.",
    "error.cannot_equip": "Das kannst du nicht anlegen.",
    "error.cannot_use": "Das kannst du nicht benutzen.",
    "error.title_missing": "Die Quest braucht einen Titel.",
    "error.bad_kind": "Art muss daily oder todo sein.",
    "error.bad_weight": "Gewicht muss 1, 2 oder 3 sein.",
    "error.start_in_past": "„Gilt ab“ darf nicht in der Vergangenheit liegen.",
    "error.quest_not_found": "Quest nicht gefunden.",
    "error.day_closed": "Der Tag ist schon abgeschlossen. Weiter um {hour}:00 Uhr.",
    "error.not_due_today": "Dieses Daily ist heute nicht fällig.",
    "error.already_closed": "Heute ist schon abgeschlossen.",
    "error.no_battle": "Gerade gibt es keinen Kampf.",
    "error.no_turns_left": "Du hast keine Züge mehr.",
    "error.turns_left": "Du hast noch Züge übrig.",
    "error.unknown_action": "Unbekannte Aktion.",
    "error.nothing_to_repair": "Es gibt nichts zu reparieren.",
    "error.only_in_battle": "{item} wirkt nur im Kampf.",
    "error.shield_active": "Es ist schon ein Schild aktiv.",
    "error.unknown_effect": "Unbekannte Wirkung.",
    "error.not_in_shop": "Gibt es nicht im Laden.",
    "error.not_enough_gold": "Nicht genug Gold.",
    "error.reward_invalid": "Gib einen Titel und einen Preis (mindestens 1) ein.",
    "error.reward_not_found": "Belohnung nicht gefunden.",
    "error.name_missing": "Name fehlt.",
    "error.pause_tomorrow": "Eine Pause geht nur ab morgen, nicht für heute oder rückwirkend.",
    "error.pause_too_far": "Höchstens {days} Tage im Voraus.",
    "error.no_open_quest": "Keine offene Quest „{title}“ gefunden.",
    "error.too_large": "Anfrage zu groß.",
    "error.method_not_allowed": "Methode nicht erlaubt.",
    "error.invalid_input": "Ungültige Eingabe: {detail}",
    "error.internal": "Interner Fehler, siehe Server-Log.",
    "error.json_only": "Bitte JSON senden.",
    "error.login_required": "Bitte anmelden.",
    "error.bad_token": "Token fehlt oder ist falsch.",
    "error.not_found": "Nicht gefunden.",
    "error.wrong_password": "Name oder Passwort falsch.",
    "error.bad_account_name": "Name: 1 bis 30 Buchstaben, Ziffern, _ . oder -.",
    "error.password_too_short": "Das Passwort braucht mindestens {min} Zeichen.",
    "error.bad_role": "Unbekannte Rolle.",
    "error.account_exists": "Dieser Name ist schon vergeben.",
    "error.bad_language": "Unbekannte Sprache.",
    "error.admin_only": "Das dürfen nur Admins.",
    "error.tester_only": "Das dürfen nur Tester und Admins.",
    "error.dev_off": "Schalte zuerst den Dev-Modus ein.",
    "error.bad_dev_tool": "Unbekanntes Dev-Werkzeug.",
    "error.ha_user_missing": "Home Assistant: Es gibt kein Konto „{name}“ (siehe KW_HA_USER).",

    "item.healing_potion.name": "Heiltrank",
    "item.healing_potion.text": "Heilt {value} HP. Im Kampf kostet er deinen Zug.",
    "item.repair_kit.name": "Reparaturset",
    "item.repair_kit.text": "Repariert dein am stärksten beschädigtes angelegtes Rüstungsteil um {value}.",
    "item.half_shield.name": "Halbschild",
    "item.half_shield.text": "Nur im Kampf: Der nächste Bossangriff macht nur halben Schaden.",
    "item.joker.name": "Joker",
    "item.joker.text": "Ausrüsten: Nach einem Tag unter deinem Serien-Ziel (🔥) rettet er einmal deine Serie, wenn du den Kampf überlebst.",
    "item.wooden_sword.name": "Holzschwert",
    "item.iron_sword.name": "Eisenschwert",
    "item.crystal_blade.name": "Kristallklinge",
    "item.weapon.text": "+{attack} Schaden.",
    "item.leather_cap.name": "Lederkappe",
    "item.iron_helmet.name": "Eisenhelm",
    "item.dragon_helmet.name": "Drachenhelm",
    "item.leather_vest.name": "Lederweste",
    "item.chainmail.name": "Kettenhemd",
    "item.mithril_armor.name": "Mithrilrüstung",
    "item.cloth_shoes.name": "Stoffschuhe",
    "item.iron_boots.name": "Eisenstiefel",
    "item.wind_boots.name": "Windstiefel",
    "item.armor.text": "{protection} % Schutz.",
    "item.rubber_duck.name": "Quietscheente",
    "item.rubber_duck.text": "Quietscht. Sonst nichts.",
    "item.potted_plant.name": "Topfpflanze",
    "item.potted_plant.text": "Braucht weniger Pflege als dein Haustier.",
    "item.cat_statue.name": "Katzenstatue",
    "item.cat_statue.text": "Starrt dich vorwurfsvoll an, wenn du trödelst.",
    "item.pixel_crown.name": "Pixelkrone",
    "item.pixel_crown.text": "Für echte Alltagshelden.",

    "boss.shuffle_slime": "Schlurfschleim",
    "boss.laundry_golem": "Wäschegolem",
    "boss.dust_dragon": "Staubdrache",
    "boss.sock_hydra": "Sockenhydra",
    "boss.grumble_ghost": "Grummelgeist",
    "pet.fox": "Fuchs",
    "pet.owl": "Eule",
    "pet.baby_dragon": "Drache",
    "pet.blob": "Blob",
  },
};

// Language names, each written in its own language, for the buttons on the settings page.
const LANGUAGES = { de: "Deutsch", en: "English" };
const LANG_STORAGE = "kw-lang";   // key in localStorage

// The current language: the saved choice, else the browser language, else English.
// `let` because setLanguage() changes it later.
let LANG = pickLanguage();

function pickLanguage() {
  let saved = null;
  try { saved = localStorage.getItem(LANG_STORAGE); } catch { /* storage blocked: just don't remember */ }
  if (STRINGS[saved]) return saved;
  const browser = (navigator.language || "en").slice(0, 2);   // "de-DE" → "de"
  return STRINGS[browser] ? browser : "en";
}

// Switches the language and remembers it in this browser. Redrawing is up to the caller (app.js).
function setLanguage(lang) {
  if (!STRINGS[lang]) return;
  LANG = lang;
  try { localStorage.setItem(LANG_STORAGE, lang); } catch { /* see above */ }
  translatePage();
}

// Looks up a text and fills in the {blanks}. Some values are keys themselves
// and get translated first: item, boss, species, rarity, field, result, day (a date).
function t(key, params = {}) {
  const p = { ...params };
  if (p.item) p.item = itemName(p.item);
  if (p.boss) p.boss = t("boss." + p.boss);
  if (p.species) {
    p.species = t("pet." + p.species);
    p.pet = p.pet_name || p.species;   // without its own name the pet is called like its species
  }
  if (p.rarity) p.rarity = t("rarity." + p.rarity);
  if (p.field) p.field = t("field." + p.field);
  if (p.result) p.result = t("result." + p.result);
  if (p.day) p.day = fmtDate(p.day);
  const text = STRINGS[LANG]?.[key] ?? STRINGS.en[key] ?? key;
  return text.replace(/\{(\w+)\}/g, (all, name) => (p[name] ?? all));
}

// A message from the server ({key, params}) as text.
const tm = (m) => t(m.key, m.params);

function itemName(key) {
  return t(`item.${key}.name`);
}

// Weapons and armor share one description each; the numbers come from items.py.
function itemText(key, info) {
  if (info.type === "weapon") return t("item.weapon.text", info);
  if (info.type === "armor") return t("item.armor.text", info);
  return t(`item.${key}.text`, info);
}

// Dates and names of weekdays/months come from the browser (Intl), in the chosen language.
function fmtDate(iso) {
  return new Date(iso.slice(0, 10) + "T12:00:00").toLocaleDateString(LANG, { day: "numeric", month: "numeric" });
}
function fmtTime(iso) {
  return iso.slice(11, 16);
}
// 1 = Monday … 7 = Sunday. 2024-01-01 was a Monday, so day n of that week is weekday n.
function weekdayName(n) {
  return new Date(2024, 0, n).toLocaleDateString(LANG, { weekday: "short" });
}
function monthName(n) {
  return new Date(2024, n - 1, 1).toLocaleDateString(LANG, { month: "short" });
}

// The short text for a rhythm, e.g. "Mon, Wed, Fri" or "on day 1, 15 in Jan, Jul".
function rhythmText(parts) {
  if (!parts) return "";
  const texts = [];
  if (parts.days.length) texts.push(t("rhythm.on_days", { days: parts.days.join(", ") }));
  if (parts.weekdays.length && parts.weekdays.length < 7) texts.push(parts.weekdays.map(weekdayName).join(", "));
  let text = texts.join(t("rhythm.or")) || t("rhythm.daily");
  if (parts.months.length) text += t("rhythm.in_months", { months: parts.months.map(monthName).join(", ") });
  return text;
}

// Fills the fixed texts in index.html: data-i18n="key" sets the text,
// data-i18n-html the HTML, data-i18n-placeholder the placeholder.
function translatePage() {
  document.documentElement.lang = LANG;
  document.querySelectorAll("[data-i18n]").forEach((el) => (el.textContent = t(el.dataset.i18n)));
  document.querySelectorAll("[data-i18n-html]").forEach((el) => (el.innerHTML = t(el.dataset.i18nHtml)));
  document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => (el.placeholder = t(el.dataset.i18nPlaceholder)));
}
