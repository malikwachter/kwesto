# Kwesto

A gamified to-do app to host yourself: complete quests, fight a boss every evening, with a pet, loot and real consequences.
Runs as a PWA on your phone, with an optional Home Assistant connection.

- Game rules: [RULES.md](RULES.md)
- Home Assistant: [docs/home-assistant.md](docs/home-assistant.md)
- Own CSS: [app/static/custom-css.html](app/static/custom-css.html) (for people, German: [custom-css.de.html](app/static/custom-css.de.html)), [app/static/custom-css.md](app/static/custom-css.md) (prompt for an AI)

## Structure

No packages, no build step. Python standard library on the server, plain HTML/CSS/JS in the browser.

| File | What's inside | Change it for … |
|---|---|---|
| `app/items.py` | all items, bosses, pets, drop chances | new items, bosses, values |
| `app/game.py` | **all game rules**; tuning knobs at the top | difficulty, new mechanics |
| `app/db.py` | database tables (SQLite), upgrades of older databases | new columns/tables |
| `app/accounts.py` | accounts, roles, password hashes, settings | roles, account rules |
| `app/backup.py` | export and import of one account's game (signed file) | what a backup holds, file format |
| `app/rhythm.py` | cron-style rhythm of dailies | new kinds of rhythm |
| `app/server.py` | web server, login, list of all API addresses (`ROUTES`, with who may call them) | new API addresses |
| `app/static/i18n.js` | **all visible texts**, one block per language | wording, new languages |
| `app/static/app.js` | interface: quests, hero, shop, chronicle, settings | look and controls |
| `app/static/battle.js` | battle screen and slider | battle feel, animations |
| `app/static/sprites.js` | pixel images as text | draw your own monsters |
| `app/static/style.css` | colors (at the top in `:root`, one block per color scheme) and layout | look, new color schemes |
| `app/static/theme.js` | puts on colors, text size and the own CSS before the page is drawn (no flash) | – |
| `app/static/custom-css.md`, `custom-css.html`, `custom-css.de.html` | guides to the page's CSS: with a ready AI prompt / as a page for people in English and German (color boxes show the current scheme) | after renaming classes or variables, in all three (`test_custom_css_doc.py` notices) |
| `app/static/sw.js` | service worker (offline, installable) | bump `VERSION` after changes |
| `tests/` | automated tests (`test_i18n.py` checks that every language has every text) | new tests for new rules |
| `tools/icons.py` | creates the app icons | change the icon |
| `Containerfile`, `deploy/` | container and Quadlet for the server | deployment |

How it fits together:

```
Phone/browser ──► app.js ──fetch──► server.py ──► game.py ──► SQLite (data/kwesto.db)
Home Assistant ──token──► /api/ha/… ─┘
```

The server never sends finished sentences, only keys plus values (e.g. `msg.level_up` with `{"level": 3}`).
The browser looks the key up in `app/static/i18n.js`. A new item, boss or message therefore needs an entry there too.

## Try it locally

In the project folder:

```bash
KW_PASSWORD=test KW_COOKIE_SECURE=0 python3 app/server.py
```

Then open http://localhost:8080, name `admin`, password `test`. Stop with Ctrl+C. The data ends up in `data/` (delete it to start over).

Run the tests:

```bash
python3 -m unittest discover tests
```

Tip for trying things out: press "Close day" in the app and a battle starts right away.

## Settings

| Environment variable | Meaning |
|---|---|
| `KW_PASSWORD` | password of the first account `admin`. Only used on the very first start, while there is no account yet |
| `KW_HA_TOKEN` | shared token for Home Assistant, fallback for the per-account tokens from ⚙ Settings (empty = off) |
| `KW_HA_USER` | whose game Home Assistant plays with `KW_HA_TOKEN` (account name, default `admin`) |
| `KW_DATA` | folder for the database (default `data`) |
| `KW_PORT` | port (default `8080`) |
| `KW_COOKIE_SECURE` | `1` = login cookie only over HTTPS (default, also sends HSTS), `0` for local tests |
| `KW_TRUST_PROXY` | `1` = behind a reverse proxy: take the client address for the log from `X-Forwarded-For` (default `0`). Only set it when a proxy really is in front, otherwise anyone can fake the address |

## Security and log

- Every answer carries a Content-Security-Policy (only scripts from this server, no embedding in foreign pages). Game data is sent with `Cache-Control: no-store`.
- POST requests from a browser must come from the app itself (`Origin` = `Host`). A reverse proxy therefore has to pass the original `Host` header on (nginx: `proxy_set_header Host $host;`, most proxies do it by default).
- After 5 wrong passwords in a row a name is locked for 5 minutes.
- The log (terminal or `journalctl --user -u kwesto`) has one line per event: logins, failed and locked logins, account changes, refused requests, API errors with the client address, and a full traceback for internal errors. Passwords, tokens, cookies and quest titles never go into the log.

## Running it on a server (Podman, example)

| Step | What |
|---|---|
| 1 | Copy the source code to the server (without `data/`) |
| 2 | Build the image: `podman build -t localhost/kwesto:latest .` |
| 3 | Create the secrets: `kwesto_password` (your choice), `kwesto_ha_token` (random, optional: each account can also make its own token in ⚙ Settings) |
| 4 | Create the data folder (path as in `deploy/kwesto.container`), copy the Quadlet to `~/.config/containers/systemd/`, `systemctl --user daemon-reload`, start it |
| 5 | Put a reverse proxy with HTTPS in front (e.g. Caddy, nginx), health check at `/health` |
| 6 | Backup: save the SQLite file in `data/` (preferably with the container stopped) |
| 7 | Phone: open the page in the browser → menu → "Install app" |
| 8 | Optional Home Assistant: `docs/home-assistant.md` |

Updates later: repeat steps 1 and 2, then `systemctl --user restart kwesto.service`.

## Versions

Versions follow [Semantic Versioning](https://semver.org/) (`vMAJOR.MINOR.PATCH`). What changed and what to watch out for when updating is in the respective Git tag or release. Before `1.0.0` anything may still change.
