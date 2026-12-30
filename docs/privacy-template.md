# Imprint and privacy notice: a starting point

If you run Kwesto for other people, the law where you live may ask you for an imprint (who runs the
site) and a privacy notice (what happens with the data). In Germany for example, that is the
"Impressum" and the "Datenschutzerklärung".

The admin fills both in under ⚙ Settings → *Testing & admin* → *Imprint & privacy*, in Markdown. A filled-in text
gets a link on the login page and at the bottom of ⚙; anybody can read it without logging in.
An empty text has no link. Direct links: `https://your-server/#imprint` and `https://your-server/#privacy`.

> **This is not legal advice.** It only lists what Kwesto itself stores, so you don't have to
> dig through the code. What you have to write, and in which language, depends on your country and
> on how you run the server (reverse proxy, hosting provider, backups, server logs outside Kwesto).
> Check it yourself or ask someone who knows the law.

## What Kwesto stores

All of it in one SQLite file on the server (the `data/` folder). Nothing is sent to other services,
and the page loads nothing from other servers (no fonts, no analytics, no ads).

| What | Why | How long |
|---|---|---|
| Account name and role | logging in, admin rights | until the account is deleted |
| When the account was last active (any device, to within about 10 minutes), visible to admins in their account list | managing accounts, e.g. noticing ones nobody uses any more | until the account is deleted |
| Password, only as a salted hash (scrypt) | logging in; the password itself is never stored | until it is changed or the account is deleted |
| The game: quests and ideas with their notes, checklists, reminder times, completions, rewards with their notes, pauses, hero, pet, items, badges, battles, chronicle | the app itself | until the account is deleted |
| Settings: language, time zone, day change, display settings, notification switches and hours, own CSS, the last version whose news the player has seen | the app itself, the same on every device | until the account is deleted |
| Logins, one per device: a rough device name guessed from the browser ("Firefox · Linux", the player may rename it), when it was made and last active, and a hash of the cookie's key. Not the full browser string, not the IP address | the list of logged-in devices in ⚙, logging out one device | until logout, 90 days, a new password or the account is deleted |
| Home Assistant token, only as a hash, and when it was last used | if the player made one in ⚙ | until it is deleted |
| Calendar link, only as a hash, and when it was last fetched. Whoever has the link can read the player's deadlines, dated to-dos and pause days (which of them, and whether with titles, is the player's choice) | if the player made one in ⚙ | until it is deleted, a new password or the account is deleted |
| Two-factor login: the secret shared with the player's authenticator app, the time step of the last code used, the recovery codes only as hashes | if the player switched it on in ⚙ | until it is switched off or the account is deleted |
| Mood logbook, only if the player switches it on in ⚙: one of six levels per day (no notes), and which suggestions are switched off. Never in Home Assistant, the Android widget or the account list | the player's own statistics and suggestions of rest or boost time | until the player deletes it in ⚙ or the account is deleted |

A player can delete their own account in ⚙; the game is deleted with it and the database overwrites
the deleted rows with zeros. Kwesto's own copies of the database still hold it until they are
replaced: the nightly copies for at most 7 days, a copy made before a version update until three
newer updates have run. The same holds for mood data a player deletes in ⚙. Backups you make of the server yourself keep it as long as you keep them. A player can also export their game as a file (⚙ → Backup). That file is not encrypted: it holds the whole game, with the mood logbook if it is on, and it is kept wherever the player saves it (the Android app's backup folder too, which another app may sync).

A quest in the **trash bin** (📜, below the archive) can be **erased for good**: its title, note and checklist are
gone, also from old battles and the chronicle (unless another quest or a reward has the same title), but its numbers stay (done days, streaks, weight, battles).
This happens by itself after 30 days in the bin; the player can choose 7, 90 or 365 days or never, or empty it at any time.
The archive keeps finished and archived quests until the player moves them into the trash bin. Backups the player made before still hold the text.

**Course import:** when a player creates a project from an online course, the server loads the
course page they pasted (and, for pages built in the browser, its data file) once, at that moment.
That site sees the server's IP address, not the player's. Only the lessons the player keeps are
stored, as tasks; addresses in your own network are never loaded.

**Android app reminders:** the Kwesto Android app asks this server every few hours for the coming
reminders (times, counts and quest titles) and shows them on the phone; no push service is involved.
On the lock screen it shows only numbers. The server stores nothing extra for this.

## Cookie and browser storage

- `kw_session`: the login cookie. Technically necessary (no login without it), `HttpOnly`, valid for
  90 days, deleted on logout (the login on the server ends too).
- The browser's local storage keeps a copy of the language, the display settings and the own CSS,
  so the page looks right before it has loaded. The service worker keeps the app's files for offline use.
  Neither is used for tracking.

## Server log

Kwesto writes a log line (to standard output, so it ends up wherever your container or service
manager keeps logs) for: logins, failed and locked logins, logouts, account changes, sign-ups (if
open sign-up is on), refused or broken requests and errors. These lines contain the **account name** and a **shortened IP address** (IPv4 without its last part, IPv6 only its /64 network): enough to see that many tries come from one place, not enough to name one device.
Passwords, tokens, calendar links, cookies, quest titles and notes are never logged. How long the lines are kept is
up to your setup (for example the journal's or the container runtime's retention).

To limit wrong passwords, the server remembers the full IP address of failed logins for a few minutes,
in memory only (not in the database, not in the log). With open sign-up switched on, it also remembers the
address of each sign-up try for one hour, in the same way, to limit how many accounts one address can create.

A reverse proxy in front of Kwesto usually keeps its own access log with IP addresses; mention it too.
It also holds the addresses of calendar links, and with them the links' keys: leave `/api/calendar/` out of that log, or keep it short.

## Example (fill in and adapt)

```markdown
## Who runs this server
Jane Doe, Main Street 1, 12345 Sometown
Email: jane@example.org

## What is stored
Your account name, a hash of your password, your game and your settings, in a database on this
server. If you switch on the mood logbook: one mood level per day, only for you. For each device you are logged in on: a rough device name (like "Firefox · Linux") and when
it was last active, so you can log it out in the settings. Nothing is passed on to others, and other players on this server don't see your game.

## Log files
For security the server logs logins and errors with your account name and a shortened IP address.
These logs are deleted after … days.

## Cookies
Only one cookie, needed for logging in. No tracking, no ads.

## Your rights
You can export your game and delete your account yourself in the settings. For anything else,
write to the address above.
```
