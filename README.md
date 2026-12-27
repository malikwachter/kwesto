<div align="center">

<img src="docs/img/hero.png" width="114" height="114" alt="Kwesto's pixel hero">

# Kwesto

**Your to-do list as a pixel RPG.**<br>
Tick off quests by day, face the boss every evening. Self-hosted.

[![Release](https://img.shields.io/github/v/release/malikwachter/kwesto?style=flat-square&label=release&labelColor=2e1117&color=ffc53d)](https://github.com/malikwachter/kwesto/releases/latest)
[![Tests](https://img.shields.io/github/actions/workflow/status/malikwachter/kwesto/test.yml?branch=main&style=flat-square&label=tests&labelColor=2e1117)](https://github.com/malikwachter/kwesto/actions/workflows/test.yml)
[![License: AGPL v3](https://img.shields.io/badge/license-AGPL--3.0-ffc53d?style=flat-square&labelColor=2e1117)](LICENSE)
[![Python: standard library only](https://img.shields.io/badge/python-stdlib_only-3fcfae?style=flat-square&labelColor=2e1117)](docs/development.md)
[![Container: amd64 and arm64](https://img.shields.io/badge/container-amd64_%7C_arm64-ffc53d?style=flat-square&labelColor=2e1117)](https://github.com/malikwachter/kwesto/pkgs/container/kwesto)
[![Android app](https://img.shields.io/github/v/release/malikwachter/kwesto-android?style=flat-square&label=android%20app&labelColor=2e1117&color=3fcfae)](https://github.com/malikwachter/kwesto-android)

[Features](#features) · [Quick start](#quick-start) · [Android app](#android-app) · [Game rules](RULES.md) · [Hosting guide](docs/hosting.md)

<img src="docs/img/screens.png" width="830" alt="Kwesto on a wide screen, and on two phones: the quest page and the evening battle">

</div>

## Features

<table>
  <tr>
    <td align="center" valign="top" width="33%">
      <img src="docs/img/feature-quests.png" height="78" alt=""><br>
      <b>Quests</b><br>
      Dailies, to-dos, habits and projects, with rhythms, checklists and streaks.
    </td>
    <td align="center" valign="top" width="33%">
      <img src="docs/img/feature-battle.png" height="78" alt=""><br>
      <b>Evening battle</b><br>
      Every missed quest is a hit from the boss. Items and your pet fight on your side.
    </td>
    <td align="center" valign="top" width="33%">
      <img src="docs/img/feature-pet.png" height="78" alt=""><br>
      <b>Pet and loot</b><br>
      Hatch a pet from an egg, collect gear, and buy rewards with the gold you earned.
    </td>
  </tr>
  <tr>
    <td align="center" valign="top">
      <img src="docs/img/feature-encounters.png" height="78" alt=""><br>
      <b>Encounters</b><br>
      A merchant, a healer or a robber turns up now and then. Markets and festivals fill the calendar.
    </td>
    <td align="center" valign="top">
      <img src="docs/img/feature-yours.png" height="78" alt=""><br>
      <b>Yours</b><br>
      Self-hosted, several accounts, two-factor login, export and a calendar feed.
    </td>
    <td align="center" valign="top">
      <img src="docs/img/feature-small.png" height="78" alt=""><br>
      <b>Small</b><br>
      Python standard library and SQLite, nothing else. Starts offline, German and English, twelve color schemes.
    </td>
  </tr>
</table>

Everything else it can do: [all features](docs/features.md).

## Quick start

The recommended way is **Podman Quadlet**: Kwesto runs as a systemd service under your own user and updates itself.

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

Put a reverse proxy with HTTPS in front (Caddy, nginx, Traefik), then log in as `admin` with that password.
Compose, a plain container, all settings, updating and backup: [hosting guide](docs/hosting.md).

Only want a look first? This runs it on your own machine without HTTPS, and keeps nothing:

```bash
podman run --rm -p 127.0.0.1:8080:8080 -e KW_PASSWORD=test -e KW_COOKIE_SECURE=0 \
  ghcr.io/malikwachter/kwesto:latest
```

Then open http://localhost:8080 and log in as `admin` with `test`. Running it from source is one line too: [development](docs/development.md).

## Android app

**[Kwesto for Android](https://github.com/malikwachter/kwesto-android)** brings reminders, home screen widgets and offline ticks, without Google services. One APK of about 3 MB.

## More

[All features](docs/features.md) · [Game rules](RULES.md) · [Hosting guide](docs/hosting.md) · [Home Assistant](docs/home-assistant.md) · [Development](docs/development.md)

<sub>Kwesto is free software under the [GNU Affero General Public License v3.0 or later](LICENSE), all versions included, also the ones released before the license file was added.
You may use, change and share it. If you run a changed version for others, you have to offer them its source code.</sub>
