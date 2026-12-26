# Kwesto: writing custom CSS

You are helping a player of **Kwesto** (a gamified to-do app in pixel-adventure style) write *custom CSS*.
They paste your CSS into ⚙ Settings → Own CSS. This file describes the page so you don't need to see it.
Their wish is at the end of this file.

## Rules for your answer

- Answer with **one CSS block** only, ready to paste, with short comments. At most 20 000 characters.
- Prefer changing the **variables** below: one line then recolors the whole app, in every view.
- Only plain CSS. No JavaScript, no HTML. `@import` and `url()` to other servers are blocked by the app's
  security policy (Content-Security-Policy): no web fonts, no images from the internet. `data:` images work.
- Use only the selectors listed here. Other class names may change in a later version.
- The layout is responsive: check that your CSS also works on a phone (narrow) and on a desktop (wide).
- Tell the player: if the page breaks, open the address with `#nocss` at the end, then fix the CSS.

## How the styles work

- Your CSS is loaded **after** the app's own stylesheet, so with the same specificity your rule wins.
- All colors are CSS variables on `html`. A color scheme (⚙ Display) sets `html[data-theme="…"]`
  (`glut` = the default, `dark` = Night, `light`, `contrast`, `forest`, `ocean`, `rubin`, `verlies`, `arcade`,
  `handheld`, `siegel`, `kohle`; "auto" becomes `light` or `glut`).
  To override a variable in every scheme, write `html[data-theme] { --gold: #ffd700; }`.
  For one scheme only: `html[data-theme="light"] { … }`.
- Text size: `html[data-font="small" | "normal" | "large"]`. Fewer animations: `html.calm`.
  Inside the Android app: `html.in-app`.
- The look: thick borders, hard offset shadows (no blur), square corners, a monospace font, pixel images.

## Variables

| Variable | Used for |
|---|---|
| `--night` | page background, input fields |
| `--panel` | cards |
| `--panel-light` | quest rows, grey buttons |
| `--border` | borders and shadows |
| `--text` | normal text |
| `--muted` | secondary text |
| `--green` | main color: buttons, XP, done, check marks |
| `--xp` | XP bar, if a scheme sets its own (otherwise `--green`) |
| `--gold` | accent: headings, gold, focus outline |
| `--red` | HP, danger, overdue |
| `--red-dark` | second color of the warning stripes on danger buttons (only some schemes set it) |
| `--frame` | frame of cards and buttons in the schemes that have their own (Verlies, Arcade) |
| `--px-tones` | four colors, darkest first (e.g. `#2a0e10 #6e1f25 #c4503f #f3d6c1`): all pixel pictures use only these, by brightness (Handheld) |
| `--blue`, `--purple` | extra colors (boss HP bar is purple) |
| `--boss` | boss HP bar, if a scheme sets its own (otherwise `--purple`) |
| `--ink` | text on bright buttons (green, gold) |
| `--light` | text on red buttons and on bars |
| `--line` | thin dividers |
| `--dots` | dotted page background pattern |
| `--rare`, `--epic` | item rarity backgrounds |
| `--scene`, `--sky`, `--ground` | battle scene |
| `--heat0` … `--heat3` | activity calendar, empty to busy (busiest = `--green`) |
| `--medal-gold`, `--medal-silver`, `--medal-bronze` | the boss wall on the statistics page, one color per medal |
| `--scheme` | `dark` or `light`: how the browser draws scrollbars and form parts |
| `--pixel` | border width (3px) |
| `--shadow` | card shadow (`4px 4px 0 var(--border)`) |
| `--font` | the font family |

## Page structure

```
body
├── #login                  login page (own CSS is never used here)
├── #app
│   ├── #sidebar            desktop (≥ 1000px): navigation on the left
│   │   ├── #tabs           the page buttons (a bar at the bottom on a phone)
│   │   │   ├── #more-menu  📜 📊 ⚙: below 1000px a popup menu, on the desktop part of the sidebar
│   │   │   └── #more-btn   ☰, opens #more-menu (hidden on the desktop)
│   │   └── #side-foot      desktop: the account and the button that folds the sidebar
│   └── #content
│       ├── #header         hero, level, gold, HP and XP bars (sticky on top)
│       └── main
│           ├── #page-quests      quest lists and the boss
│           ├── #page-hero        hero, pet, inventory
│           ├── #page-shop        shop and rewards
│           ├── #page-chronicle   log of events, archive of done to-dos and projects
│           ├── #page-stats       statistics
│           └── #page-settings    settings
└── #battle                 the battle screen (full screen)
```

Each page (`.page`) is a column of cards. From 720px wide the cards stand in two columns, from 1000px
the sidebar appears on the left.

## Useful selectors

| Selector | What it is |
|---|---|
| `body` | the whole page |
| `h1`, `h2`, `h3` | headings (uppercase, gold) |
| `.card` | every box on every page |
| `.btn` | buttons; also `.btn.gold`, `.btn.red`, `.btn.grey`, `.btn.small`, `.btn.big` |
| `.quest` | one quest row; `.quest.done` (ticked), `.quest.overdue`, `.quest.due-today`, `.quest.not-today` |
| `.check` | the tick box in a quest row; `.check.linked` (dashed: ticks itself, the "keep working on" daily) |
| `.quest.project` | a project card (progress bar, opens the project's tasks) |
| `.quest.compact` | a quest as one line (the list's view "compact"); `.label-dot` is a label's small square there |
| `.label` | a player's label on a quest (filled tag); its color is `--l`, one of `--label1` … `--label8` (text: `--label-ink`) |
| `#pick-bar`, `.pick-row` | choosing several tasks: the bar with the actions, and a row with its mark (chosen: `.picked`) |
| `.series`, `.foldline` | the forts of a series above a project's card, and the lines that unfold in the window "project finished" |
| `.sec`, `.sec-body` | the line of a section (or label group) of a project's tasks, and the tasks below it |
| `.label-choice`, `.label-swatch` | a label to pick in the quest form (`.label-choice.on` = picked) and a color to pick for a label |
| `.tour-spot`, `.tour-bubble` | the tour for new players: the gold frame around the explained part and the bubble with the text |
| `#offline-bar` | the slim bar above the header when the page shows stored data without a network |
| `.bag-tabs`, `.stack` | the inventory with the hero: its tabs, and the number on a slot that holds several of a kind |
| `.practice-tag` | the small "Practice" tag at the training dummy's name in the practice fight |
| `.note-btn` | the 📝 button of a quest with a note |
| `dialog.sheet` | popups that fill the screen between header and tab bar on a phone (below 720px): quest form, checklist, note |
| `#note-dialog`, `#note-text` | the note popup and its formatted text (`h1`–`h3`, `ul`, `table`, `pre`, `code`, `blockquote`) |
| `.archive-row`, `#archive-dialog`, `.note-text` | an entry in the archive (a button), its popup (note, a project's tasks, copy and erase) and the note inside it |
| `.archive-search`, `.archive-more` | the archive's search field and its "Load more" button |
| `.form-ok` | the fixed bar at the bottom edge of the quest form with "Cancel" and "Create" |
| `#form-lines`, `.line-head`, `.line-name`, `.line-value`, `.line-body` | the quest form's lines: the frame, a line to tap, its name, its value, the fields below it (`.open` = the unfolded line) |
| `#form-plus`, `.title-line`, `.joined` | in the quest form: the "+" buttons of what isn't used, the title with its button, a choice as one joined bar |
| `.later` | a new daily that is not due today: its card for a moment, with "Saved for tomorrow" |
| `.trap-hole` | the hole a missed daily falls into after "Let go"; `--edge` is the color of its rim |
| `.found-still` | with "Reduce animations": the still edge around what a search led to (otherwise it blinks) |
| `html.typing` | on a phone while its keyboard is open: `#tabs` and `.day-bar` are hidden |
| `.day-bar`, `.day-add`, `.day-close` | the bar with "+ Quest" and "Close day" (from 1400px both buttons stand in `.quest-tools` below the boss) |
| `#account-dialog`, `.identicon`, `#menu-account`, `#side-account` | the account popup, an account's picture (its color is `fill`) and the two buttons that open the popup |
| `.day-view`, `.view-line` | the view button next to "+ Quest", and a list's line in its menu |
| `.smart`, `.smart-rows`, `.smart-head`, `.habit-strip` | the smart view: around its boxes, the quests in a box (`--smart-columns` next to each other), a group's heading (`.over`, `.time`, `.due` …) and the row of habits |
| `.grip`, `.card.held` | the handle to drag a list (mouse only) and the list while it is dragged |
| `.list-head`, `.list-tools`, `.tool-btn` | a quest list's heading with its ⇅ sort and ⏷ filter buttons; `.tool-btn.active` (dot: filter changed) |
| `#list-menu`, `.menu-item`, `.hidden-line` | the sort/filter menu, its choices (`.menu-item.active`) and the line below a list saying how many the filter hides |
| `#course-fields`, `.lessons`, `.lesson`, `.lesson-meta`, `#course-paste` | in the new project form: the course import, its lesson list, one lesson, its length/stars/link and the field to paste lessons |
| `.qr`, `.totp-secret`, `.recovery-codes` | two-factor setup in ⚙: the QR code, the key to type and the recovery codes |
| `#calendar-dialog`, `.cal-ready`, `.cal-link`, `.cal-used` | calendar link in ⚙: the popup right after it was made, the picture and the link in it, and the line that tells when it was last fetched |
| `#week-dialog`, `#week-body` | the week preview popup (📅 below the boss) and its days |
| `.version`, `#sidebar-version`, `#changes-dialog`, `.release` | the version line (bottom of ⚙, login page, desktop sidebar), the release notes popup and each version's title in it |
| `#login-legal`, `#legal-dialog` | imprint and privacy: the links on the login page (in ⚙ they sit in a second `.version` line) and their popup |
| `#unsaved` | the question before leaving unsaved fields (cancel / discard / save all) |
| `#search-dialog`, `#search-input`, `#search-results` | the search popup (🔍 below the boss), its field and its hits |
| `#move-field`, `#hourglass-field` | in the edit form: moving a to-do into a project, using an hourglass on a project |
| `.bar` | progress bars; `.bar.hp` (red), `.bar.boss` (purple), the fill is `.bar > i` |
| `.stage`, `.stage-view`, `.stage-bars` | the card with pet and boss on the quest page, its picture and the numbers below it (`.mine` = care, `.his` = the boss's HP). The picture's own colors come from care and season |
| `.stage-tag`, `.stage-talk` | in that picture: the sign with the boss's name and days, and the pet's speech bubble (`.stage-talk.think` when it thinks of its wish) |
| `.wish-paw` | the paw on the quest the pet wishes for |
| `.stage-pet`, `.stage-foe`, `.stage-bowl` | what stands in that picture: the pet, the boss, and the bowl you tap to feed the pet |
| `.friends`, `.heart-row` | the friendship on the pet's card: its level and the row of hearts |
| `.pet-stats`, `.talent` | in the pet's cards: its picture with the lines next to it (statistics page), and its talent (hero page) |
| `#hatch`, `.hatch-box`, `.hatch-egg` | the first pet hatches: the popup, its content, the egg you tap |
| `.enc-banner`, `.enc-banner.fresh` | the banner under the header when a random traveller (or a festival) waits; `.fresh` until its card was opened (the picture hops, the `.bang` blinks) |
| `#encounter-dialog`, `.enc-card`, `#encounter-body`, `.bubble` | a traveller's or festival's card: picture, speech bubble (`.bubble`) and the offer |
| `.stats-menu`, `.stats-back`, `.stats-main` | on the statistics page: the topics (tiles on a phone, a list on the left on wide screens), the way back on a phone, and what is open |
| `.journey-picture`, `.gold-picture` | the painted pictures there: your journey and your gold (each a `<canvas>`) |
| `.bars`, `.lying`, `.wall`, `.records` | standing bars (weeks, weekdays), lying bars, the boss wall and the records |
| `#quest-stats`, `.quest-calendar` | the popup of one daily or habit and its calendar |
| `.pet-fact`, `.quest-ask` | on the statistics page: the pet that tells you something, the question about a quest that rarely fits |
| `#boss-story`, `.story-scene`, `.story-foe`, `.story-stamp` | who a boss is, tapped in its logbook: the popup, the picture on top (`.story-foe` = the boss) and the stamp of the wanted poster in the Seal scheme |
| `#lucky`, `.lucky-scene`, `.lucky-title`, `.lucky-won` | the Lucky Day (the pet beat the boss alone): the popup, the scene with the bed (also on the result card after a battle), its title and the line with the medal |
| `.medal`, `.slot-medal`, `.medals` | the medals for beaten bosses: on the result card after a battle, on the boss in its logbook, counted in its story |
| `.enc-effects`, `.enc-effect`, `.enc-steps` | on the quest page: running effects of travellers and the calendar (full moon, market, resolution …), one small card each; `.enc-steps` counts days (`i.on` = done) |
| `.chron-pic` | the small picture in front of a chronicle line about a traveller or the calendar |
| `.goal-card`, `.goal-btn`, `.goal-btn.on` | in the shop: the reward you save for (its card with a gold bar), the target button of each reward (`.on` = the goal) |
| `.check.waiting` | in the Android app: a tick made offline that is sent later (dashed) |
| `.raid`, `.bar.raid` | a project's raid boss in its view (picture and gold HP bar); `.raid.hit` twitches once when HP go down, `.raid.defeated` when all tasks are done |
| `.fx`, `.arena.crit`, `.number` | battle animations: `.fx` pieces lie over the arena for a moment (colors `--fx-hit`, `--fx-strong`, `--fx-boss`, `--fx-heal`, `--fx-ray`, edge `--fx-edge`, set on `#battle`); `.arena.crit` blinks for a critical hit; `.number.small` / `.number.big` show how strong a hit was |
| `.bar > i`, `.icons.hp`, `.icons.xp` | bars are cut into segments by a background pattern; with the bars setting "symbols" (Ruby starts with it) life and XP are rows of hearts and gems instead (`.icons`, one `img` each) |
| `.hud` | the arcade score line (LV, SCORE, STREAK), hidden in the other schemes |
| `.stamp` | the "Done" stamp on quests in the Seal scheme, hidden in the others |
| `.seals`, `.slot.chosen`, `.seal-mini` | badges: the wax seals on the hero page (the tapped one is `.chosen`) and the small seal in the chronicle |
| `.tab-icon` | the pixel pictures of the tabs and the sidebar |
| `.px.icon`, `.px.glyph` | small pixel symbols in texts and buttons (fire, coin, tick …); a `.glyph` is a shape painted in the text color (`background: currentColor`), so `color` recolors it |
| `.settings-menu`, `.settings-menu button.on` | the topics of the settings; the chosen one is marked on wide screens only (from 720 px) |
| `.set-card`, `.set-line`, `.switch` | settings: a topic's card, one line in it, the switch at its end |
| `.settings-find` | the search field of the settings (and of the help) |
| `.help-top`, `.help-hit` | the help's search: the sticky bar with its field, one result |
| `.peek`, `.love` | pet animations: the pet that climbs onto a message, the hearts when it is petted |
| `.pet-bed`, `.stage-zz` | the sleeping pet with its blanket (at night), the "z Z" next to a sleeper |
| `.top-hero`, `.held-badge`, `.confetti` | the hero on a message for a new level or badge, the badge he holds up, the confetti |
| `.px.dim` | a dimmed picture (defeated raid boss, broken armor) |
| `.hero-stage` | the big hero picture on the hero page |
| `.px` | pixel images (keep `image-rendering: pixelated`) |
| `.muted` | secondary text |
| `.toast` | short messages at the bottom; `.toast.error`, `.toast.with-picture` (a new badge with its seal) |
| `input`, `select`, `textarea` | form fields |

## Examples

```css
/* Purple night instead of blue, in every color scheme */
html[data-theme] { --night: #2a1b3a; --panel: #3a2752; }

/* Round cards and soft shadows */
.card { border-radius: 12px; box-shadow: 0 4px 12px rgba(0, 0, 0, .4); }

/* Bigger tick boxes, easier to hit on a phone */
.check { width: 44px; height: 44px; }
```

## My wish

(Write what you want here, e.g. "a calm pastel look with rounder corners".)
