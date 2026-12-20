# Development

No packages, no build step: Python standard library on the server, plain HTML/CSS/JS in the browser.

## Run it locally

```bash
KW_PASSWORD=test KW_COOKIE_SECURE=0 python3 app/server.py
```

Open http://localhost:8080, name `admin`, password `test`. The data ends up in `data/` (delete it to start over).
Tip: press "Close day" in the app and a battle starts right away.

Tests and lint (both also run on GitHub for every push):

```bash
python3 -m unittest discover tests
deno lint --rules-exclude=no-unused-vars,no-undef,no-window app/static/*.js
```

## How it fits together

```
Phone/browser ──► core.js ──fetch──► server.py ──► api.py ──► game/ ──► SQLite (data/kwesto.db)
Home Assistant ──token──► /api/ha/… ─┘
```

The server never sends finished sentences, only keys plus values (e.g. `msg.level_up` with `{"level": 3}`).
The browser looks the key up in `app/static/i18n-<language>.js`, so a new item, boss or message needs an entry there too (in every language). Texts use no emoji: `{i:fire}` in a text becomes the pixel icon `fire` from `ICONS` in `sprites.js` (`esc(t(…))` shows it, `tPlain()` drops it for tooltips and placeholders); in code it is `icon("fire")`.

## Files

The page's scripts are classic scripts, no modules: `index.html` loads them in a fixed order and they share one global scope,
so a function from `core.js` works in `quests.js`. Code that runs while a file loads (not inside a function) may only use names
from files above it. Lint checks each file alone, so a `let` that another file changes needs `// deno-lint-ignore prefer-const`.

| File | What's inside | Change it for … |
|---|---|---|
| `app/items.py` | all items, bosses, pets, drop chances | new items, bosses, values |
| `app/game/` | **all game rules**, one module per theme (list and import order in `__init__.py`, which hands every name on: `game.add_quest(...)` works as before) | new mechanics: in the module of its theme |
| `app/game/knobs.py` | every tuning number | difficulty, balance |
| `app/game/core.py` | errors and messages, game day and week, player, equipment, XP, gold, drops, checking text and numbers | – |
| `app/game/quests.py`, `projects.py` | quests, habits, checklists; projects, milestones, deadlines | quest rules |
| `app/game/day.py`, `battle.py` | the daily settlement and pause days; boss, pet and the battle | battle rules |
| `app/game/encounters.py` | random encounters: who may come (`RULES`), the morning roll, the answers and their effects (table `encounters`) | new travellers, their chances |
| `app/game/calendar.py` | the calendar: moon, seasons, festivals, New Year's resolution, anniversary, seasonal goods that run for days (table `calendar`) | special days |
| `app/game/badges.py`, `shop.py` | achievements; items, shop, rewards | new badges, items in use |
| `app/game/statistics.py`, `chronicle.py`, `views.py` | read only: statistics and leaderboard, the archive, the state for the page and Home Assistant | new numbers to show |
| `app/game/widget.py`, `dev.py` | reminders and widgets of the Android app (`GET /api/widget`); dev mode | – |
| `app/db.py` | database tables (SQLite), upgrades of older databases | new columns/tables |
| `app/accounts.py` | accounts, roles, password hashes, two-factor login, settings | roles, account rules |
| `app/totp.py` | two-factor codes (TOTP, RFC 6238) and recovery codes: only the math | – |
| `app/qr.py` | QR codes for the two-factor setup, standard library only (byte mode, level M, versions 1-20) | – |
| `app/backup.py` | export and import of one account's game (signed file) | what a backup holds, file format |
| `app/courses.py` | course import: fetches a course page (public addresses only) and finds its lessons: schema.org data, links one level below, or the `page-data.json` of an empty page built by JavaScript (Gatsby), grouped by module or folder | how lessons are found, limits |
| `app/rhythm.py` | rhythm of dailies: cron-style or "every X days" from an anchor date | new kinds of rhythm |
| `app/changes.py` | the running version and the release notes (from `app/changes.json`, made at release time), which ones a player hasn't seen | – |
| `app/sessions.py` | logins, one per device (table `sessions`, not in any backup): cookie key as hash, rough device name, last active, logging out | how long a login lasts, how often "last active" is written |
| `app/legal.py` | the server's imprint and privacy notice (table `site`, not in any backup); empty = no link | – |
| `app/server.py` | web server: static files, login and its limits, cookies, security headers; calls the API | how requests are handled |
| `app/api.py` | one function per API address and their list (`ROUTES`, with who may call them) | new API addresses |
| `app/config.py` | settings from environment variables (`KW_…`) and the key that signs login cookies | new settings |
| `app/static/i18n.js` | looking up texts (`t()`), language choice, dates and times; `LANGUAGES` lists the languages | new languages (steps at the top of the file) |
| `app/static/i18n-en.js`, `i18n-de.js` | **all visible texts**, one file per language (English is the reference) | wording |
| `app/static/core.js` | interface, what every page needs: talking to the server (`api()`, `run()`, `load()`), helpers (`esc()`, `toast()`, `ask()`, bars), unsaved drafts (`DRAFTS`), display settings (`prefs`), `draw()` and the header | shared helpers, a new draft field, a new display setting |
| `app/static/quests.js` | the quest list: dailies, to-dos, habits, projects, order and filter, checklist, note, search, week preview | how quests are shown |
| `app/static/quest-form.js` | the quest form (new and edit, rhythm, reminders, checklist) and the project from a course | new fields of a quest |
| `app/static/hero.js` | hero (inventory, badges), shop, chronicle and archive | those pages |
| `app/static/calendar.js` | the calendar's cards on the quest page, the festival banner and card, chronicle pictures | how special days look |
| `app/static/encounters.js` | random encounters: the banner, the card with its offer and the slider of the two fights, running effects on the quest page | how an encounter looks |
| `app/static/stats.js` | the statistics page | new numbers or charts |
| `app/static/settings.js` | the settings page (⚙): game, display, reminders, the Android app, account, devices, two-factor login, backup, Home Assistant, dev mode, admin; from 720 px a menu of the groups with only the open one shown (`openSettingsGroup()`) | new settings |
| `app/static/about.js` | version and release notes, the Android app (`kwestoApp`, `tellApp()`), vibration, imprint and privacy notice | – |
| `app/static/app.js` | loaded last: login, jumps (`/#go=…`), what a click, input or form does (`data-action="…"`), the start | new buttons and forms |
| `app/static/markdown.js` | small Markdown reader for quest notes (escapes first, only http(s) links) and the toolbar above the note field | new Markdown features, toolbar buttons |
| `app/static/battle.js` | battle screen and slider | battle feel |
| `app/static/battle-fx.js` | battle animations (hits by tier, boss attacks, shields, items, pet bite, x-ray ray) | how a moment of the battle looks |
| `app/static/sprites.js` | pixel images as text (the hero's letters are body parts with their own colors in `HERO_COLORS`, so the look can change later); badge seals (frame + 5×5 symbol per badge, `seal()`); small icons for texts and buttons (`ICONS`, `icon()`) | draw your own monsters; a new badge needs a symbol in `BADGE_SYMBOLS`; a new icon goes in `ICONS` |
| `app/static/style.css` | layout and the default colors (at the top in `:root`) | look |
| `app/static/themes.css` | the other color schemes: one block of colors each (top), then the shapes that belong to one scheme only. Loaded after `style.css`, so a scheme wins over the defaults | new color schemes |
| `app/static/theme.js` | puts on colors, text size and the own CSS before the page is drawn (no flash) | – |
| `app/static/custom-css.*` | guides to the page's CSS: AI prompt (`.md`), page for people (`.html`, `.de.html`) | after renaming classes or variables, in all three (`test_custom_css_doc.py` notices) |
| `app/static/sw.js` | service worker (offline, installable) | bump `VERSION` after changes |
| `tests/` | automated tests, one file per theme (`game_base.py` = what the game tests share; `test_i18n.py` checks that every language has every text and is known everywhere) | new tests for new rules |
| `tools/icons.py` | creates the app icons | change the icon |
| `tools/demo.py` | creates a demo account that played for a while (default 90 days), through the game's own functions; server stopped, password from `KW_PASSWORD` | try the page or the app with a full game, screenshots |
| `tools/changes.py` | writes all version tags' texts into `app/changes.json` (not in git) | run it locally to see the version and the news popup; delete the file to be back on "dev" |
| `Containerfile`, `deploy/` | container image, Quadlet and compose file | deployment |
| `.github/workflows/` | tests on every push, release on every version tag | CI and releases |

## Android app

The Android app shows this page in a WebView and talks to it in two ways (in a browser neither exists):

- Before the page's scripts run, the app puts `globalThis.kwestoApp` into it: `{ version, news, changes, vibrate }`, each entry `{ version, text: { en, de } }`, newest first. `about.js` shows `news` in the same "New in …" popup as the server's (one popup for both) and the app's version with its history in ⚙. `vibrate: true` means the app has the permission to vibrate: only then does the page use `navigator.vibrate()` inside the app (`buzz()` in `about.js`; in a phone's browser it always may) and shows the "Vibrate" switch in ⚙.
- The app's native login also offers a new account when `/api/logged-in` says `"signup": true` (it calls `/api/signup` like the page does), and asks for the two-factor code when `/api/login` answers `error.code_required`.
- `GET /api/widget` gives the app its reminders, worked out by `game.reminders()` (class `Reminders`, one method per group of kinds): `{"today": {"day", "until"} (always: the game day and seconds to its change, so the app ends the day offline too), "reminders": [{"kind", "day", "at", "in", "until", "count", "titles", "ids", "check", "info"}], "last_auto_battle", "sticky"}` for the next `REMIND_AHEAD_HOURS`. One entry per kind and time: `battle`, `result` (look for the auto battle's result just after the deadline), `evening` (`info` has the streak if it is at risk), `daily` (a daily's own `remind_time`; a time before the day change is that game day's night), `due` and `milestone` (`remind_before` hours before the evening hour), `week_goal`, `hp`, `overdue`, `morning` (left out when nothing waits that day), `review`. Only the kinds switched on in the account's prefs (`remind_*`, milestones go with `remind_due`). `last_auto_battle` (`event` id, `day`, `result`) and `sticky` are `null` when switched off. `sticky` ("right now", `Reminders.sticky()`): `count` open today, `day` = its game day (the app's window sends it when checking off, like the "done" button), `until` = seconds to the day change (the app asks again), `items` (at most `STICKY_MAX`, groups and places in `STICKY_SLOTS`, the common pot in `fill_slots()`; each `{"id", "title", "kind", "weight", "group", "reason": "time|deadline|milestone|null", "in": seconds to a daily's time (below 0 = missed), "days": days past the deadline, "check"}`), `more` (open without a place), `next` (the next timed daily after `STICKY_AHEAD_HOURS`, same shape), `battle` (`day`, `until` = seconds to its deadline, or `null`), `done` (only with nothing open or the day closed: `quests`, `of`, `xp`, `gold` from `earned_today()`, `taps`, `streak`, `perfect`, `boss` `{hp, hp_max}`, `closed`; `null` on a pause day), `pause` (`true` on a pause day, planned or today: the app says "paused today" instead of "nothing open"), `promote` (the pref `remind_promote`, so the app knows it in the background). `GET /api/widget?home=1` (the app has a home screen widget "right now") adds `home`: the same as `sticky` with up to `STICKY_HOME_MAX` items, whatever `remind_sticky` says; without it `home` is `null`. Its own key, so an older app never shows a notification the player switched off. `GET /api/widget?hero=1` (a home screen widget "hero") adds `hero` from `game.hero_card()`: `level`, `xp`, `xp_needed`, `hp`, `hp_max`, `gold` (below 0 = debt) and `pet` (`species`, `name`, `level`, `sad`; `null` before the first boss); without it `null`. `GET /api/widget?boss=1` (a home screen widget "boss & encounter") adds `boss` from `game.boss_card()`: `key`, `hp`, `hp_max`, `threatened_hits` (the quests still open today that would attack in tonight's battle) and `battle_until` (seconds to that battle, the day change); on a pause day and once today is closed `threatened_hits` is 0 and `battle_until` `null`; `boss` is `null` before the game made the first boss or without the flag. They may all come together (`?home=1&hero=1&boss=1`). `goal` (always, `game.goal_view()` in `shop.py`): the reward the player saves for, `{"id", "title", "cost", "gold", "days_estimate", "rough", "never"}` (`days_estimate` 0 = affordable, `null` = not known yet or, with `never`, the gold shrank; `rough` = fewer than `SAVINGS_SURE_DAYS` known), `null` without a goal; set with `POST /api/rewards/<id>/goal` (again = none). `encounter` (always, `encounter_card()`): the random encounter waiting for an answer, `{"id", "key", "kind", "until"}` (its name is the text `encounter.<key>`; `until` = seconds to the day change after which it moves on unanswered, pause days in between move that on, so the app asks again), `null` when nobody waits; it is answered in the page (`/#go=encounter`). `calendar` (always, `calendar_card()`): what is special today, `{"day", "moon", "events", "season"}`: `moon` is `"new"` or `"full"` only on days it changes the game, else `null`; `events` lists a festival's key, `"market"` (weekend), `"resolution"` (running and unbroken), `"anniversary"` (texts `festival.<key>`, `cal.<key>`); `season` is `spring`, `summer`, `autumn` or `winter`. The festival is visited in the page (`POST /api/festival` with `{"action": "gift"|"buy"}`). The wait comes from `savings_rate()`: gold now minus the gold of the oldest `days` row of the last `SAVINGS_DAYS` (`days.gold`, written by `prepare_day`, `NULL` before v0.10). `badges` (pref `remind_badge`, else `null`) is `game.badge_news()`: badges the player was not shown yet, `{"steps", "count", "new": [{"key", "step", "day", "tier"}]}` (newest first, at most `BADGE_NEWS_MAX`), `null` when there are none. The marker is `player.badges_seen` (a count of `achievements` rows): the page shows the news as toasts at every `/api/state` (`badge_news`, same shape) and the app as a notification, whoever comes first posts `{"steps"}` to `/api/badges/seen`, so a badge never shows twice. A battle the player fights (`game.player_battle_turn`) shows its badges itself and marks them; an auto battle doesn't. Imported files and upgraded databases start with everything seen. `kwestoApp.share_badge` = the app can share a badge as a picture: the profile shows "Share" and posts `{"type": "share-badge", "key", "step", "tier", "day"}`. The pref `remind_promote` is shown in ⚙ only if `kwestoApp.promote` is true. `at` is the account's clock, `in` the seconds from now: the app plans with `in`, so another time zone on the phone or dev mode's time travel does no harm. Times up to `REMIND_LATE_MINUTES` ago stay in the list (`in` below 0): when its alarm goes off, the app asks again and shows the reminder only if it is still there (the quest may be done by now). Quiet hours are left to Android's "do not disturb". For the notification buttons: `ids` are the quests behind `titles` (empty for kinds about many quests), `check` the one quest the notification can check off as it is (a daily or to-do alone, else `null`; the server decides, the app knows no kinds), `until` the seconds from now after which the reminder no longer makes sense (the battle's deadline, otherwise the end of its game day), so the app offers "later" only before it. The "done" button posts `{"done": true, "day": <the entry's day>}` to `/api/quests/<id>/check`: it only ever checks off, and the server refuses it (`error.day_over`) once that game day is over, or (`error.day_paused`) once today was paused in the game. A click the app queued offline adds `"queued": true`: then a past `day` counts too (`game.check_late` in `day.py`, up to `LATE_CHECK_MAX_DAYS` back, plain dailies and to-dos only, errors `error.late_too_old`, `error.late_kind`, `error.late_not_due`, `error.day_paused`). It pays for that day, gives a daily its streak back and resettles every day from then on (`resettle_day`: statistics always, the battle only while untouched). The first message is `msg.late_spared` (an attack left the battle) or `msg.late_counted`; sent twice it returns no messages.
- `KwestoApp.postMessage()` sends `app-news-seen` to the app when the popup with its news was closed, and `app-about` when "About the app" is tapped in ⚙ (the app shows its license, source code and libraries), and `keep-awake` (`on: true` when a battle opens and at every turn, `on: false` when it closes; the app keeps the screen on for a while after each). The app also listens for the page's own login, color scheme (`html[data-theme]`, so its own screens match; keep that attribute and its ids) and file export.
- Capabilities: `kwestoApp` is set once per page load, but permissions and widgets change while the page is open. So the page asks with `{"type": "capabilities"}` (at load and whenever it becomes visible, `askAppCapabilities()` in `about.js`) and the app answers by calling `globalThis.kwestoAppCapabilities({...})`, also unasked when it comes back to the front: `{ "notify": bool, "exact": bool or null (no such permission below Android 12), "widgets": [{ "key": "right_now" | "hero" | "boss", "placed": bool, "add": bool (the launcher can pin it) }] }`. With an answer ⚙ shows the group "App" (`drawAppGroup()` in `settings.js`, only that group is redrawn): each permission with "Change" (`{"type": "app-permission", "which": "notify" | "exact"}`, the app opens Android's page or its permission dialog), each widget with a small preview and "Add" (`{"type": "app-widget", "key"}`, the app asks the launcher to pin it). Unknown widget keys are left out. No answer (browser, app before 0.3.0): no group. Nothing of it is stored on the server.
- `theme.js` sets `html.in-app` inside the app (`kwestoApp` or `KwestoAndroid/` in the User-Agent): the Handheld case (desktop only, CSS) stays out of the app.
- Offline ticks: with `kwestoApp.offline_queue === true` a tick (not an untick) whose fetch gets no answer at all (a `TypeError`, not a server error) goes to the app: `{"type": "queue-check", "id", "day": S.today}` (`checkQuest()` in `quests.js`). The quest shows ticked with a dashed box and "waiting for sync" (`waitingSync`, only in the page, gone after a reload). After a cold start without a network the page still comes up: `sw.js` answers `GET` `/api/logged-in` (only `"logged_in": true` is stored; `false` empties the cache), `/api/state`, `/api/stats`, `/api/week`, `/api/widget` and `/api/archive(/<id>)` network-first and, with no network, from its stored copy in the cache `kw-api`, which carries the header `X-Kwesto-Stored` (ms since 1970 when stored; live answers never have it). The cache is emptied on log out (before the POST), on log in and on any 401 (`forgetStored()` in `core.js`, and `sw.js` itself), and on a `VERSION` bump. The app sends it later with `"queued": true` (see `/api/widget` above) and answers `globalThis.kwestoQueueDone({id, day, ok, error, params})` (the server's error key and its params); the page then loads again. Older app: the normal error.
- Back: `globalThis.kwestoBack()` (in `app.js`) closes the topmost open dialog, else the ☰ popover, else the battle, and returns `true`; `false` when nothing was open, then the app goes back itself.
- Jumps: `/#go=new` (with `&title=…&note=…`), `/#go=today`, `/#go=battle`, `/#go=close`, `/#go=hero`, `/#go=shop`, `/#go=encounter` open the quest form (only filled in, the player taps "Create"), the quest list, the battle, the question "close the day?" (nothing without a yes), the hero page with the badges (the app's notification "new badge") or the shop with the rewards (the app's notification "enough gold for your goal") or the card of the waiting random encounter (the quest list if it is gone) (`jump()` in `app.js`, also after the login). The installed web app's shortcuts (manifest) use them, and so do the app's shortcuts and "share to Kwesto". `globalThis.kwestoJumps` lists the ones this page knows; an app that finds it missing (older server) offers none. Behind the `#`, so shared text never reaches the server's log.

The app sends its WebView's User-Agent plus `KwestoAndroid/<version>`, from app v0.3.0 followed by the phone's model in parentheses (`KwestoAndroid/0.3.0 (Pixel 8)`); `sessions.py` names such a login "Kwesto App · Pixel 8", without a model (or with odd characters) "Kwesto App · Android".

## Security and log

- Kwesto is under the AGPL: the login page and ⚙ link to the source code (`KW_SOURCE_URL`, default this repository). Whoever runs a changed version must point it to their code.
- Every answer carries a Content-Security-Policy (only scripts from this server, no embedding in foreign pages). Game data is sent with `Cache-Control: no-store`.
- POST requests from a browser must come from the app itself (`Origin` = `Host`) and send exactly `Content-Type: application/json`.
- GET requests get the values after `?` as texts in `data` (at most 10, like `/api/archive?show=todo&q=…&before=…`). Check them like any input (`clean_int`, `clean_text`).
- What is in the archive is decided in one place, `game.archive_query` (list, copy and erase use it). An erased quest (`quests.purged` set, title `""`) is never in the archive and never editable (`own_quest`).
- Every API address needs a login, except the few marked `"public"` in `ROUTES` (imprint and privacy notice). Those may only be GET; `api.py` refuses to start otherwise, and `test_server.py` tries every address without a login.
- Open sign-up is off until an admin switches it on in ⚙ (with the admin's own password; stored in the table `site`). `POST /api/signup` then creates a "user" account with the same rules as an admin's new account and logs it in. Every try counts per client, at most 10 an hour (`SIGNUP_MAX`), and at most 50 an hour from all clients together (`SIGNUP_MAX_ALL`), so nobody fills the server with accounts or tests many names.
- Two-factor login (optional per account, ⚙ → Account): the password and the 6-digit code go in the same `POST /api/login` (`"code"`). Right password without code: `401 error.code_required`, no cookie. A code works only once (the used time step is stored), the code before and after the current one are accepted too (a clock 30 s off). 10 recovery codes, stored as hashes, each works once. A wrong code counts like a wrong password, so guessing codes locks the name as well; on top, 5 wrong codes in a row lock the code check of that account for 5 minutes from every address (`FAILED_CODES`). An admin can switch it off for an account (lost phone), with the admin's own password.
- After 5 wrong passwords in a row a name is locked for 5 minutes, counted per name **and** client (so a stranger can't lock you out). A client is an IPv4 address or a whole IPv6 /64 network (`client_group`): one machine has a whole /64 to pick addresses from. Behind a reverse proxy set `KW_TRUST_PROXY=1`, otherwise every request seems to come from the proxy. The slow password hash runs outside the database lock, so a flood of logins doesn't stall the app.
- Actions that ask for the password again (import, Home Assistant token, password change, deleting, logging out other devices, and an admin's changes to accounts) lock the same way, per account.
- Big requests (an import, up to 10 MB) are only read after the login cookie's signature fits. Every other request is at most 100 KB.
- An imported file is checked before it touches the game: numbers within ±10⁹, whole numbers in whole-number columns, a hero and pet that a real game could have. Anything else is refused as a broken file.
- `data/session_key` (signs the login cookies) is created readable for its owner only.
- The built-in web server (`ThreadingHTTPServer`) starts one thread per connection without a limit and waits 30 seconds for a slow client. Open to the internet, run it behind a reverse proxy (it buffers slow clients and can limit connections); the app itself is meant for a few players.
- The log has one line per event: logins, failed and locked logins, account changes, refused requests, API errors with the client address, and a full traceback for internal errors. Passwords, tokens, cookies and quest titles never go into the log.

## Branches and releases

- `main` holds only released versions. Work happens in a branch per version, e.g. `release/v0.3`.
- When a version is done: pull request into `main`, merge, then tag `main` with an annotated tag (`git tag -a v0.3.0`). The tag's text becomes the release notes.
- The tag starts `.github/workflows/release.yml`: tests, image on ghcr.io, GitHub release with `deploy/kwesto.container` and `deploy/compose.yaml`.
- The tag's text is also what players see in the app: once as "New in …" after the update, and in the history behind the version in ⚙. Write it for players, in English, as plain text: a short line followed by a `- ` list becomes a section title ("New", "Fixed", "Upgrade notes"). No lines starting with `#` (git drops them). An image built from the source folder has no notes and shows the version "dev", unless `python3 tools/changes.py` ran in a git clone (with the tags) before building.
- Bug fix for a released version: branch `fix/v0.3.1` from `main`, same way back, then merge it into the running version branch too.
- Versions follow [Semantic Versioning](https://semver.org/). Before `1.0.0` anything may still change; what to watch out for when updating is in the release notes.
