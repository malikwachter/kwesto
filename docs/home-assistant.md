# Kwesto and Home Assistant

Home Assistant talks to Kwesto via three addresses, with the header `Authorization: Bearer <token>`. There are two kinds of token:

- **Per account (recommended):** in Kwesto under ⚙ Settings → Home Assistant → "Create token". It needs your password (with two-factor login also a code), starts with `kw_` and is shown only once. Home Assistant then plays the game of exactly that account. A new password deletes the token, so you have to make a new one.
- **Shared fallback:** the environment variable `KW_HA_TOKEN` on the server. Home Assistant then plays the game of the account named in `KW_HA_USER` (default `admin`). It must have at least 32 characters, a shorter one is not used (the server logs an error at the start). Leave it empty if you only use per-account tokens.

| Address | Method | Purpose |
|---|---|---|
| `/api/ha/status` | GET | all values for sensors |
| `/api/ha/quest` | POST | create a quest: `{"title": "…", "kind": "todo" or "daily", "weight": 1–3, "due": "YYYY-MM-DD"}`; dailies additionally `"rhythm": "* * 1-5"` (or `"every 3 YYYY-MM-DD"`: every 3 days from that date, at most 2 days after the start) and `"start": "YYYY-MM-DD"` (default: today) and `"catch_up": true` ("Catch up later if missed": it comes back until done, not for every day; from v0.13 on); a good habit (`"kind": "habit"`) optionally `"week_goal": 1–6` (from next Monday); a bad habit (`"bad": true`) optionally `"week_goal": 1–20`, its weekly limit of free taps. A project: `"kind": "project"`, optional `"due"` (deadline) and `"milestones": 1–12`. A task in a project: `"project": "Project title"` (no `kind` or `due` needed, a task has neither). Every quest can carry a `"note"` (Markdown, up to 2000 characters). Answers `{"id": 42}`, the new quest's id |
| `/api/ha/complete` | POST | check off a quest: `{"id": 42}` or `{"title": "…"}`. By id, checking it off twice does no harm. By title, the first open quest of that name is checked off: with two open quests of the same name (a copy, say), a second call checks off the other one too. Habits, projects and "keep working on" dailies can't be checked off (by title they are skipped). On a day paused in the game today ("pause today"), it is refused with `error.day_paused`: that pause closes the day |

**Which id?** In the app, the edit form of a quest shows it at the top right ("ID 42"), as long as Home Assistant can play this account's game (its own token, or `KW_HA_USER` of the shared one). For a to-do that Home Assistant creates itself, it can remember the answer's id (see "Remembering the id" below).

Values of `/api/ha/status`:

| Field | Meaning |
|---|---|
| `level`, `xp`, `xp_needed`, `gold`, `hp`, `hp_max` | hero values (`gold` is below 0 while in debt: a check taken back after the gold was spent) |
| `streak`, `best_streak` | days in a row without a hit |
| `open_today`, `open_titles` | dailies and due to-dos still open today (count, list) |
| `overdue` | number of overdue quests: to-dos and projects past their date, and missed dailies that came back ("Catch up later if missed") |
| `day_closed`, `battle_open` | day already settled, battle waiting |
| `died_today` | fell in battle today (for "hard" consequences) |
| `pause_today` | today is a pause day |
| `outage_today` | today is an outage day (the server was off for 12 hours or more, or the admin marked it): nothing attacks tonight, but ticking still pays. Not there before v0.16 |
| `boss`, `boss_hp`, `boss_hp_max` | current boss (`boss` is its key, e.g. `dust_dragon`). All three are `null` after a win, until the next boss comes, and on a new game's first day |
| `pet`, `pet_sad`, `care` | pet (care in %) |
| `limits` | bad habits with a weekly limit: `[{"title", "taps", "limit", "free_left"}]` (taps this week, free taps left) |
| `projects` | open projects: `[{"id", "title", "hp", "hp_max", "deadline", "deadline_days", "next_check", "overdue_tasks"}]`, see below |
| `badges` | earned badges only, like the hero page: `{"found", "total", "steps", "last"}`. `found`/`total` = "12/35", `steps` counts every seal (each new badge or step adds 1), `last` = `{"key", "step", "day"}` of the newest or `null`. Not there on servers before v0.8 |
| `encounter` | the random traveller waiting for an answer, as its key (e.g. `trader`), `null` when nobody waits. Answered in the app. Not there before v0.10 |
| `calendar` | what is special today: `{"moon", "events", "season"}`. `moon` is `"full"` (the pet bites harder in tonight's battle) or `"new"` (more shooting stars), else `null`; `events` lists a festival (`spring_festival`, `midsummer`, `harvest_festival`, `night_of_lights`), `"market"` (weekend), `"resolution"` (the New Year's resolution runs), `"anniversary"`; `season` is `spring`, `summer`, `autumn` or `winter`. Not there before v0.10 |
| `goal` | the reward you save for: `{"id", "title", "cost", "gold", "days_estimate", "rough", "never"}`, `days_estimate` 0 = enough gold now, `null` when not known yet; `null` without a goal. Not there before v0.10 |

Fields of a project (only ids, titles, numbers and dates, never notes):

| Field | Meaning |
|---|---|
| `id`, `title` | the project (two projects may share a title, the id never) |
| `hp`, `hp_max` | its raid boss: stars of the open tasks / of all tasks |
| `deadline` | the deadline (`YYYY-MM-DD`) as the app shows it, moved past pause days; `null` without one |
| `deadline_days` | game days until the deadline (0 = today, negative = past); `null` without one |
| `next_check` | the next milestone, the deadline being the last one: `{"day", "days_left", "k", "n", "missing", "is_deadline"}` (check k of n, `missing` = tasks still to do for it as of today); `null` without a deadline, when finished or past the deadline |
| `overdue_tasks` | open tasks past the deadline (each day one attack until done), otherwise 0 |

The days count in game days: the day change hour and pause days are already taken into account, so Home Assistant doesn't count itself. Older Kwesto versions send only `title`, `hp` and `hp_max`: use `| default(…)` in templates, as below.

Every call to `/api/ha/status` also settles past days and starts due auto battles. If HA asks every 5 minutes, the auto battle happens shortly after 12:00 even if the app is closed.

## Configuration (example)

`secrets.yaml` in HA (the token only lives there; the server keeps only its hash, or `KW_HA_TOKEN`):

```yaml
kwesto_auth: "Bearer YOUR_TOKEN_HERE"
```

`configuration.yaml`:

```yaml
rest:
  - resource: https://YOUR-ADDRESS/api/ha/status
    headers:
      Authorization: !secret kwesto_auth
    scan_interval: 300
    sensor:
      - name: Kwesto HP
        value_template: "{{ value_json.hp }}"
        unit_of_measurement: HP
      - name: Kwesto Level
        value_template: "{{ value_json.level }}"
      - name: Kwesto Gold
        value_template: "{{ value_json.gold }}"
      - name: Kwesto Streak
        value_template: "{{ value_json.streak }}"
        unit_of_measurement: days
      - name: Kwesto open today
        value_template: "{{ value_json.open_today }}"
        json_attributes:
          - open_titles
      - name: Kwesto overdue
        value_template: "{{ value_json.overdue }}"
      - name: Kwesto care
        value_template: "{{ value_json.care }}"
        unit_of_measurement: "%"
      - name: Kwesto projects
        value_template: "{{ value_json.projects | count }}"
        json_attributes:
          - projects
    binary_sensor:
      - name: Kwesto battle open
        value_template: "{{ value_json.battle_open }}"
      - name: Kwesto died today
        value_template: "{{ value_json.died_today }}"
      - name: Kwesto pause
        value_template: "{{ value_json.pause_today }}"

rest_command:
  kwesto_quest:
    url: https://YOUR-ADDRESS/api/ha/quest
    method: POST
    headers:
      Authorization: !secret kwesto_auth
    content_type: application/json
    payload: '{"title": "{{ title }}", "kind": "{{ kind | default(''todo'') }}", "weight": {{ weight | default(2) }}}'
  kwesto_task:
    url: https://YOUR-ADDRESS/api/ha/quest
    method: POST
    headers:
      Authorization: !secret kwesto_auth
    content_type: application/json
    payload: '{"title": "{{ title }}", "project": "{{ project }}", "weight": {{ weight | default(2) }}}'
  kwesto_complete:
    url: https://YOUR-ADDRESS/api/ha/complete
    method: POST
    headers:
      Authorization: !secret kwesto_auth
    content_type: application/json
    payload: '{"title": "{{ title }}"}'
  kwesto_complete_id:
    url: https://YOUR-ADDRESS/api/ha/complete
    method: POST
    headers:
      Authorization: !secret kwesto_auth
    content_type: application/json
    payload: '{"id": {{ id | int }}}'
```

## Remembering the id

A to-do that Home Assistant creates can be checked off later by its id, so a quest with the same title can't get in the way. A helper keeps the id in between (`configuration.yaml`):

```yaml
input_number:
  kwesto_laundry_id:
    name: Kwesto laundry quest
    min: 0
    max: 1000000000
    mode: box
```

Creating it (e.g. washing machine done): `response_variable` catches the answer `{"id": 42}`.

```yaml
- action: rest_command.kwesto_quest
  data:
    title: Hang up laundry
  response_variable: answer
- action: input_number.set_value
  target:
    entity_id: input_number.kwesto_laundry_id
  data:
    value: "{{ answer.content.id }}"
```

Checking it off (e.g. dryer started):

```yaml
- action: rest_command.kwesto_complete_id
  data:
    id: "{{ states('input_number.kwesto_laundry_id') }}"
```

A laundry **daily** with a fixed day needs no helper: created once in the app (or with `"catch_up": true`), it comes back by itself when missed and stays open until it is checked off by title.

## Projects: next milestone

A template sensor with the next check of all projects (`configuration.yaml`). Its state is the days left, the attributes say which project and how many tasks are missing:

```yaml
template:
  - sensor:
      - name: Kwesto next milestone
        unit_of_measurement: days
        state: >
          {% set checks = state_attr('sensor.kwesto_projects', 'projects') | default([], true)
                          | selectattr('next_check', 'defined') | rejectattr('next_check', 'none')
                          | sort(attribute='next_check.days_left') | list %}
          {{ checks[0].next_check.days_left if checks else 'unknown' }}
        attributes:
          project: >
            {% set checks = state_attr('sensor.kwesto_projects', 'projects') | default([], true)
                            | selectattr('next_check', 'defined') | rejectattr('next_check', 'none')
                            | sort(attribute='next_check.days_left') | list %}
            {{ checks[0].title if checks else '' }}
          missing: >
            {% set checks = state_attr('sensor.kwesto_projects', 'projects') | default([], true)
                            | selectattr('next_check', 'defined') | rejectattr('next_check', 'none')
                            | sort(attribute='next_check.days_left') | list %}
            {{ checks[0].next_check.missing if checks else 0 }}
```

An automation "milestone tomorrow, X still open": every evening one message per project whose check is tomorrow and still lacks tasks (`notify.mobile_app_phone` is your phone's notify action):

```yaml
automation:
  - alias: Kwesto milestone tomorrow
    triggers:
      - trigger: time
        at: "19:00:00"
    actions:
      - repeat:
          for_each: >
            {{ state_attr('sensor.kwesto_projects', 'projects') | default([], true)
               | selectattr('next_check', 'defined') | rejectattr('next_check', 'none')
               | selectattr('next_check.days_left', 'eq', 1)
               | selectattr('next_check.missing', 'gt', 0) | list }}
          sequence:
            - action: notify.mobile_app_phone
              data:
                title: "Kwesto: {{ repeat.item.title }}"
                message: >
                  {{ 'Deadline' if repeat.item.next_check.is_deadline else 'Milestone' }} tomorrow,
                  {{ repeat.item.next_check.missing }} task(s) still open.
```

## Ideas for automations

| Trigger | Action |
|---|---|
| Washing machine done (power measurement) | `rest_command.kwesto_quest` with `title: Hang up laundry`, `weight: 2` |
| Plant sensor reports dry soil | `rest_command.kwesto_task` with `title: Water the tomatoes`, `project: Garden` (a task in the open project "Garden") |
| NFC tag scanned | `rest_command.kwesto_complete` with `title: Get up` |
| Dishwasher finished | `rest_command.kwesto_complete` with `title: Dishwasher` |
| 20:00, `open_today` > 0, `outage_today` off, at home | push to the phone with the open titles, repeat every 30 min |
| `battle_open` turns on, in the morning | push "Today's battle is waiting!" with a link to the app |
| `died_today` on | a hard consequence, e.g. no streaming today |
| Light for overdue to-dos | living room light briefly red when `overdue` > 0 |
| Project past its deadline | a project's `overdue_tasks` > 0: daily reminder, it attacks every day |
| New badge | `badges.steps` goes up (template sensor): light glows gold for a moment |
| A traveller waits | `encounter` is not `null`: a notification to open the app |
| Festival or full moon | `calendar.events` has a festival, or `calendar.moon` is `full`: a coloured light in the evening |
| Enough gold for the goal | `goal.days_estimate` turns 0: a short sound or notification |

Without Home Assistant, the Kwesto Android app can send reminders itself (switches under ⚙ Notifications).

Tip: the titles must match the quest in the app exactly (upper and lower case don't matter). If two quests share a title, use the id.
