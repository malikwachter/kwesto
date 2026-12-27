# Kwesto

A gamified to-do app to host yourself: complete quests, fight a boss every evening, with a pet, loot and real consequences.
Runs as an installable web app (PWA) on phone and desktop.

[![Tests](https://github.com/malikwachter/kwesto/actions/workflows/test.yml/badge.svg)](https://github.com/malikwachter/kwesto/actions/workflows/test.yml)
[![License: AGPL v3](https://img.shields.io/badge/license-AGPL--3.0-blue)](LICENSE)

## Features

- Dailies, to-dos and good or bad habits, with checklists, notes, rhythms (weekdays, dates, every X days) and streaks
- Weekly goals for good habits, weekly limits for bad ones; projects with milestones, shown as a raid boss
- Projects: many to-dos with a deadline, a bonus and a critical hit at the end; made from an online course with one task per lesson
- A week preview of what comes next and a search through all quests and notes
- Every list sorted and filtered on its own: importance, age, urgency, streak, progress, time; stars, today, checklist, note, overdue
- An evening battle: every missed quest is a hit from the boss, items and a pet help you
- Random travellers turn up now and then (a merchant, a healer, a robber, a treasure map …) with an offer or a challenge, and a calendar with moon phases, a weekend market, four festivals with seasonal goods and a New Year's resolution
- Rewards you buy with your own gold, with an estimate of how many days you still need from your real savings rate, and one reward as your goal
- Statistics and logbooks; a chronicle with an archive of everything done
- Accounts made by the admin, or open sign-up: switched on in ⚙, anyone who reaches the server creates their own
- Optional two-factor login with any authenticator app (6-digit code, QR code to scan, recovery codes)
- Badges for milestones and on-time projects, as wax seals: only the ones you found are shown
- German and English, twelve color schemes with their own shapes, bars or heart and gem symbols, your own CSS
- Installable as a web app with shortcuts (new quest, today, battle) that also starts offline; an [Android app](https://github.com/malikwachter/kwesto-android) with reminders and widgets without Google
- Your deadlines in any calendar app: a private link to subscribe to, read only
- Export and import of your game, optional [Home Assistant](docs/home-assistant.md) connection
- Small and simple: Python standard library and SQLite, no other dependencies

Game rules: [RULES.md](RULES.md)

## Hosting

Kwesto runs as a container (`ghcr.io/malikwachter/kwesto`, for amd64 and arm64).
It needs **HTTPS in front** (a reverse proxy such as Caddy, nginx or Traefik), because the login cookie is only sent over HTTPS.
The proxy has to pass on the original `Host` header (most do by default).
Don't publish Kwesto's own port to the internet: the proxy's limits (connections, request size, timeouts) protect it too. The examples below publish it on `127.0.0.1` only.

After the first start, log in with the name `admin` and the password from `KW_PASSWORD`.
Running it for others? The admin can switch on open sign-up and add an imprint and a privacy notice in ⚙; [docs/privacy-template.md](docs/privacy-template.md) lists what Kwesto stores.

### Podman Quadlet (recommended)

Runs as a systemd service and updates itself.
Everything is rootless: Podman runs under your own user, and so does Kwesto inside the container (never as root), with a read-only file system and no extra rights.

```bash
mkdir -p ~/.local/share/kwesto/data ~/.config/containers/systemd
printf 'your-password' | podman secret create kwesto_password -
curl -L -o ~/.config/containers/systemd/kwesto.container \
  https://github.com/malikwachter/kwesto/releases/latest/download/kwesto.container
systemctl --user daemon-reload
systemctl --user start kwesto
systemctl --user enable --now podman-auto-update.timer   # daily updates
loginctl enable-linger                                   # keep running after logout
```

### Podman Compose / Docker Compose

```bash
curl -L -O https://github.com/malikwachter/kwesto/releases/latest/download/compose.yaml
echo 'KW_PASSWORD=your-password' > .env
podman compose up -d        # or: docker compose up -d
```

### Plain container

```bash
podman run -d --name kwesto --restart unless-stopped \
  -p 127.0.0.1:8080:8080 -v kwesto-data:/data \
  --read-only --tmpfs /tmp --cap-drop all --security-opt no-new-privileges \
  -e KW_PASSWORD=your-password -e KW_TRUST_PROXY=1 \
  ghcr.io/malikwachter/kwesto:latest
```

`docker` works the same way. The third line is hardening: Kwesto only writes to `/data` and needs no extra rights.

## Configuration

| Variable | Meaning | Default |
|---|---|---|
| `KW_PASSWORD` | password of the first account `admin`, only read on the very first start | – |
| `KW_COOKIE_SECURE` | `0` = allow login over plain HTTP (only for a quick local test) | `1` |
| `KW_SOURCE_URL` | where the page's "Source code" link points. Kwesto is under the AGPL: if you run a changed version, point it to your changed code | this repository |
| `KW_TRUST_PROXY` | `1` = take the client address for the log and the login lock from `X-Forwarded-For`. Only behind a proxy, otherwise it can be faked | `0` |
| `KW_HA_TOKEN` | shared Home Assistant token (accounts can also make their own in the settings). At least 32 characters, a shorter one is not used | off |
| `KW_HA_USER` | whose game Home Assistant plays with `KW_HA_TOKEN` | `admin` |
| `KW_PORT` | port inside the container | `8080` |
| `KW_DATA` | folder for the database | `/data` |

## Updating and backup

- **Update:** Quadlet updates itself (`podman auto-update`). Compose: `podman compose pull && podman compose up -d`. Plain container: pull the image, remove and start the container again.
- **Before an update** read the release notes: under "Upgrade notes" they say if anything needs doing.
- **Backup:** back up the folder `/data`. Kwesto writes a consistent copy of its database there every night (`backups/kwesto-YYYY-MM-DD.db`, the last 7 days), so a backup taken while it runs is safe. The first start of a new version first copies the database to `pre-upgrade-vX.Y.Z.db` (the last 3 are kept), because an update may change the tables at once. Each player can also export their game in the settings. All these copies lie on the same disk as the game, so keep a copy of `/data` somewhere else too.
- **Restore:** stop Kwesto, replace `kwesto.db` in `/data` with one of the copies, delete `kwesto.db-wal` and `kwesto.db-shm` next to it, start Kwesto again. With a copy from before an upgrade, also go back to that version's image (`ghcr.io/malikwachter/kwesto:X.Y.Z` instead of `:latest`), otherwise the update runs again. The copy also brings back that day's passwords, logins, Home Assistant tokens and calendar links: what was changed or deleted since then for a reason has to be changed or deleted again. To update only by hand, use such a version tag and drop `AutoUpdate`.
- **If a copy fails or the database is damaged,** the admin sees a banner; ⚙ → Server says when the last copy was made and what is wrong. While the database is damaged, no copy is made and none is deleted, so the last good ones stay. Then restore one of them as above, and check the disk. `/health` answers 503 instead of 200 while the database can't be read or written or is damaged.
- **If the disk is full,** the players can still look at everything, but nothing is saved until there is room again. The page says so.
- **If the server was off:** a day on which it was off for 12 hours or more is an outage day: nobody is attacked and no streak breaks. If Kwesto runs on a PC that is off every night, every day may be one and the boss never attacks: then switch off "Protect outage days" in ⚙ → Server. After restoring an older copy, the days since then are outage days, too. If the server ran but nobody could reach it, mark the days there, up to 7 days back.
- **Phone:** open the page in the browser, then menu → "Install app".

## Contributing

How to run it locally, the file layout and how releases work: [docs/development.md](docs/development.md).

## License

Kwesto is free software under the [GNU Affero General Public License v3.0 or later](LICENSE).
You may use, change and share it. If you run a changed version for others, you have to offer them its source code.
The license applies to all versions, including the ones released before the license file was added.
