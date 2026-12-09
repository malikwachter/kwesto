# Kwesto

A gamified to-do app to host yourself: complete quests, fight a boss every evening, with a pet, loot and real consequences.
Runs as a PWA on your phone, with an optional Home Assistant connection.

- Game rules: [RULES.md](RULES.md)
- Home Assistant: [docs/home-assistant.md](docs/home-assistant.md)

## Structure

No packages, no build step. Python standard library on the server, plain HTML/CSS/JS in the browser.

| File | What's inside | Change it for … |
|---|---|---|
| `app/items.py` | all items, bosses, pets, drop chances | new items, bosses, values |
| `app/game.py` | **all game rules**; tuning knobs at the top | difficulty, new mechanics |
| `app/db.py` | database tables (SQLite), upgrades of older databases | new columns/tables |
| `app/accounts.py` | accounts, roles, password hashes, settings | roles, account rules |
| `app/rhythm.py` | cron-style rhythm of dailies | new kinds of rhythm |
| `app/server.py` | web server, login, list of all API addresses (`ROUTES`, with who may call them) | new API addresses |
| `app/static/i18n.js` | **all visible texts**, one block per language | wording, new languages |
| `app/static/app.js` | interface: quests, hero, shop, chronicle, settings | look and controls |
| `app/static/battle.js` | battle screen and slider | battle feel, animations |
| `app/static/sprites.js` | pixel images as text | draw your own monsters |
| `app/static/style.css` | colors (at the top in `:root`) and layout | look |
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
| `KW_HA_TOKEN` | token for Home Assistant (empty = HA API off) |
| `KW_HA_USER` | whose game Home Assistant sees and changes (account name, default `admin`) |
| `KW_DATA` | folder for the database (default `data`) |
| `KW_PORT` | port (default `8080`) |
| `KW_COOKIE_SECURE` | `1` = login cookie only over HTTPS (default), `0` for local tests |

## Running it on a server (Podman, example)

| Step | What |
|---|---|
| 1 | Copy the source code to the server (without `data/`) |
| 2 | Build the image: `podman build -t localhost/kwesto:latest .` |
| 3 | Create the secrets: `kwesto_password` (your choice), `kwesto_ha_token` (random, only for Home Assistant) |
| 4 | Create the data folder (path as in `deploy/kwesto.container`), copy the Quadlet to `~/.config/containers/systemd/`, `systemctl --user daemon-reload`, start it |
| 5 | Put a reverse proxy with HTTPS in front (e.g. Caddy, nginx), health check at `/health` |
| 6 | Backup: save the SQLite file in `data/` (preferably with the container stopped) |
| 7 | Phone: open the page in the browser → menu → "Install app" |
| 8 | Optional Home Assistant: `docs/home-assistant.md` |

Updates later: repeat steps 1 and 2, then `systemctl --user restart kwesto.service`.

## Versions

Versions follow [Semantic Versioning](https://semver.org/) (`vMAJOR.MINOR.PATCH`). What changed and what to watch out for when updating is in the respective Git tag or release. Before `1.0.0` anything may still change.
