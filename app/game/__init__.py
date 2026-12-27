"""The game rules of Kwesto.

Everything that is "game" lives in this package: checking off quests, XP and levels, the daily
settlement, boss battles, the pet, items. The web server (server.py) only calls
these functions.

One module per theme. Each one only imports from the ones above it in this list, so there are
no import cycles (a module half loaded while another one needs it):

    knobs       every tuning number
    core        errors, messages, game day and week, player, equipment, XP, drops, input basics
    projects    projects, milestones, deadlines
    series      projects that follow one another, a project's finish and look back
    sections    a project's tasks in named groups (order only, no game effect)
    badges      achievements and the news of new ones
    labels      the player's own labels on quests (order only, no game effect)
    habits      taps of a habit, weekly goals and limits
    wishes      the pet's wishes, the hearts and the friendship from them
    quests      creating, editing, checking off quests; checklists
    balance     what was due on a day and what got done, the streak's share
    calendar    moon, seasons, festivals, New Year's resolution, anniversary, seasonal goods
    pets        the pet: care, mood, bite, food, name
    shop        using items, shop, rewards
    history     what the statistics page tells about the whole game: quests, battles, journey, records, gold, pet
    statistics  statistics page
    ideas       ideas: noted but not promised, planning them, a to-do going back to one
    chronicle   what left the quest list: the archive, erasing for good
    trash       the trash bin: moving things in and out, emptying it
    battle      boss, the battle
    practice    practice fight against a training dummy
    encounters  random encounters: who comes in the morning, answers, effects that run for days
    outage      outage days: the server was off, so there is no battle
    day         the daily settlement, pause days
    give_back   outage days the admin marks afterwards: what their battles took comes back
    clock       the server's clock had jumped ahead and is right again: the days it settled are taken back
    phases      Schonzeit and Schwungzeit (rest and boost), started by the player
    mood        mood logbook, suggestions of Schonzeit or Schwungzeit from it, its statistics card
    help        the numbers of the help page
    dev         dev mode
    views       the state for the page, week preview, Home Assistant
    widget      reminders and widgets of the Android app
    feed        what the calendar feed shows

Every function gets `db` (the database), `uid` (whose game: the account id) and
`now` (the current time) passed in. That way the tests (tests/test_*.py) can
simply use a different time, and every query only touches that account's rows.
Important: a query by id (quest, item, reward) always checks `user_id` too, otherwise
one player could use another player's items.

The server never sends finished sentences. Messages and errors are a key plus
values, e.g. {"key": "msg.level_up", "params": {"level": 3}}. The app looks the key
up in static/i18n-<language>.js and shows the text in the player's language.

The rules in words are in RULES.md.
"""
# Everything is handed on here, so other files keep writing `import game` and
# `game.add_quest(...)` as before. A test that changes a number for a while patches the module
# that uses it (e.g. game.battle.DEATH_ITEM_LOSS_CHANCE): changing game.X would not reach it.
from .knobs import *  # noqa: F401,F403
from .core import *  # noqa: F401,F403
from .projects import *  # noqa: F401,F403
from .sections import *  # noqa: F401,F403
from .badges import *  # noqa: F401,F403
from .labels import *  # noqa: F401,F403
from .habits import *  # noqa: F401,F403
from .wishes import *  # noqa: F401,F403
from .quests import *  # noqa: F401,F403
from .ideas import *  # noqa: F401,F403
from .several import *  # noqa: F401,F403
from .balance import *  # noqa: F401,F403
from .calendar import *  # noqa: F401,F403
from .pets import *  # noqa: F401,F403
from .shop import *  # noqa: F401,F403
from .history import *  # noqa: F401,F403
from .statistics import *  # noqa: F401,F403
from .chronicle import *  # noqa: F401,F403
from .series import *  # noqa: F401,F403
from .trash import *  # noqa: F401,F403
from .note_links import *  # noqa: F401,F403
from .battle import *  # noqa: F401,F403
from .practice import *  # noqa: F401,F403
from .encounters import *  # noqa: F401,F403
from .outage import *  # noqa: F401,F403
from .day import *  # noqa: F401,F403
from .give_back import *  # noqa: F401,F403
from .clock import *  # noqa: F401,F403
from .phases import *  # noqa: F401,F403
from .mood import *  # noqa: F401,F403
from .help import *  # noqa: F401,F403
from .dev import *  # noqa: F401,F403
from .views import *  # noqa: F401,F403
from .widget import *  # noqa: F401,F403
from .feed import *  # noqa: F401,F403
