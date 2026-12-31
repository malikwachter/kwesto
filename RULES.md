# Kwesto – Game rules

Core idea: **a good average counts more than any single day.** A bad day hurts, a good week makes up for it.
All numbers are tuning knobs in `app/game/knobs.py` or in `app/items.py`.

## Quests

| Kind | When due | If missed |
|---|---|---|
| **Daily** | according to its rhythm, from its "Starts" day | one boss attack at the end of the day (with "Catch up later if missed": **every day** until done, see below) |
| **To-do with a date** | from the due date on | **one boss attack every day** until done |
| **To-do without a date** | never | no attack, but completing it gives a hit |
| **Habit** (good or bad) | never, tap it as often as it happens | not tapping costs nothing |

- Weight: easy ★ (1), medium ★★ (2), important ★★★ (3).
- Checking off: +10 XP and +4 gold per weight level. Unchecking takes both back (your pet's share too). It works on the same game day only: a done to-do is final from the next day on.
- **Starts:** when creating a daily you choose today, tomorrow or a date. From then on it counts and punishes when left open. A daily made today with a time of its own that is already over (at 18:00 for 7:00) starts tomorrow by itself; a time before the day change is the night at the end of the day, so it is not over. Changing the time of a daily that already counts never moves its start.
- **Several at once:** the button in the title's field takes one quest per line (at most 50), `*` to `***` at the end of a line for its stars. Everything else in the form (kind, rhythm, due date, start, reminder) counts for all of them, each made by the same rules as one by one; a bad line makes none. Not for projects (they get their tasks from a course or one by one), and no note or checklist. A shared text with several lines (not a page title with its link) offers this before anything is made.

### Habits

A habit is tapped instead of checked off, as often as it happens. When creating it you choose **good** (＋) or **bad** (−); that stays fixed.

| | Good habit (e.g. "drank water") | Bad habit (e.g. "doomscrolling") |
|---|---|---|
| Tap | +10 XP and +4 gold per weight level, but only for the **first 3 taps** a day | no reward |
| Battle | counts **once** a day as a hit (its weight fills the budget), however often tapped | **every tap = one boss attack** tonight, like a missed quest of this weight, at most **3** a day (with a weekly limit only the taps above it) |
| Own streak | 🔥 +1 for every day it was tapped, 0 otherwise (weeks with a weekly goal) | ✨ +1 for every clean day without a tap, 0 otherwise (weeks with a weekly limit) |

- A good habit fills the budget but does not count as "planned", so it cannot water down tonight's attacks from missed quests.
- Habits never count for the profile streak 🔥: one quick tap must not save a day.
- The ↶ button takes one tap back, but only until the day is closed (like dailies). A deleted habit still counts on the day it is deleted. Pause days leave its streak alone.
- Habits have no checklist and no rhythm. Only title, weight and weekly goal or limit can be edited (weight from tomorrow, weekly goal or limit from the next week).

#### Weekly goal

A good habit can get a **weekly goal**: on how many days a week (1 to 6) it should be tapped, e.g. "read 3 days a week". Weeks run Monday to Sunday, or Sunday to Saturday (⚙ Settings). For every day, plan it firmly instead (see below).

- **Starts with the next week**, also when it is set or changed: a week that has already begun keeps its goal, so lowering it on Saturday takes nothing away.
- **Only days count:** 5 taps on one day are still 1 day.
- **Goal reached** (the first tap on the goal-th day): a bonus of half a tap's XP and gold for every goal day (3 days × ★★ = +30 XP, +12 gold), and the habit's streak grows by one **week** 🔥. Taking that tap back takes both back. More days in the week give no second bonus.
- **Goal missed:** at the settlement of the week's last day one boss attack for every missing day, at most **3**, worth as much as a missed quest of the habit's weight. The week streak goes back to 0.
- **Pause days lower the goal:** with 4 days off only 3 days are left, so a goal of 5 needs just 3. A week that was short only because of pause days leaves the streak as it is (no bonus, no 0). If the week's last day is a pause day, the last day before it settles the week, so a paused week end is no escape.
- **Deleting the habit counts the missing days** in that day's battle, it is no escape either. Closing the day first changes nothing: they attack in the next battle then. To stop a goal without a cost, set it to 0: the week runs out, and from the next week on there is none. (A habit deleted on a pause day is not settled: that day has no battle.)
- With a weekly goal the streak counts **weeks** in a row, not days. Switching between "no goal" and a goal starts the streak at 0. The best streak counts when the week is settled.
- Bad habits have no weekly goal, but a weekly limit (below).

#### Weekly limit

A bad habit can get a **weekly limit**: how many taps a week (1 to 20) are free, e.g. "snacks at most 3 times a week". The counterpart of the weekly goal.

- **Starts with the next week**, also when it is set or changed: a week that has already begun keeps its limit, so raising it on Saturday makes no tap of this week free.
- **Taps count, not days:** 2 snacks on one day are 2.
- **Within the limit** a tap costs nothing. **Above it** every tap is a boss attack the same evening, like a bad habit without a limit, at most **3** a day. Limit 3, 2 taps on Monday and 2 on Tuesday = no attack on Monday, 1 on Tuesday.
- **No bonus** for staying within the limit: a bad habit you never tap would otherwise pay every week for nothing.
- The habit's streak ✨ counts **weeks** within the limit: +1 when the week is settled (like the weekly goal, a paused week end is settled the day before), 0 for a week above the limit. Switching between "no limit" and a limit starts it at 0.
- **Taps on pause days don't count:** there is no battle there, so they use up no free taps. The limit itself stays the same in a week with pause days.
- To stop a limit, set it to 0: from the next week on every tap attacks again.

#### Planning a habit firmly

A good habit can get **one plan**: a daily with its own rhythm (e.g. "read on Mon, Wed, Fri"), made with "📅 Plan it firmly" in the habit's form. The plan is the same thing as the habit, so nothing counts twice:

- **Checking the plan = one tap on the habit** (its reward, within the 3 paid taps). Tapping the habit on a plan day fulfils the plan too.
- On plan days the plan counts in the battle like a daily (planned, missed = attack, done = hit) and the habit adds no second hit.
- The plan counts for the profile streak 🔥 like any daily.
- No streak of its own: it shows the habit's streak. Title and weight also come from the habit; only the rhythm is the plan's own.
- Deleting the habit deletes its plan. A plan deleted on one of its days still counts today, so a new one is possible from tomorrow; on any other day at once. Bad habits get no plan.

### Projects

A project is a long-term goal made of to-dos ("tasks"). In the list it is one card with its progress; a tap opens its own view with all tasks.

- **Raid boss (only a picture):** in the project's view a fortress shows the progress as HP: every open task keeps as many HP as it has stars. Checking a task takes its stars off (the boss twitches, not with "Reduce animations"); a new task adds HP, a deleted one leaves the boss. When all tasks are done it lies defeated. It does no damage and pays nothing.
- **Timeline:** with a deadline the boss's HP bar is a wall. One block per milestone (the last one is the deadline), in it one brick per task due by then, as high as its stars. A done task leaves only the green floor, the arrow is today, the frame is the next milestone, a tap on a block shows its date and result. With more than 25 tasks the bricks stand without gaps, with more than 60 they melt into one bar per block.
  - **On track or behind:** the time asks for the tasks evenly over the days, rounded down like a milestone. Behind = fewer are done than it asked for by yesterday evening (red stripes), counted in days since the next missing one was asked for. Ahead = the next one isn't asked for yet. Only a sign: attacks still come from the milestones and the deadline alone.
  - A milestone's result is fixed at the day change. Moving the deadline later never changes it, so the wall and the chronicle say the same. Tasks missing there that are due again at a later milestone move to that block; a missed milestone left without tasks stays as a thin red post.

- **Tasks are plain to-dos:** they pay when checked and fill the battle budget. They have no due date of their own (the project's deadline counts, no double punishment) and can be deleted freely.
- **Weight ★–★★★ of the project:** decides how strong its attacks are. The tasks' weights decide their pay.
- **Deadline (optional):** on the deadline day **one attack per missing task, at most 3**; after it **one attack a day** until the project is done or deleted. A deadline on a pause day moves to the next day without a pause. Without a deadline a project never attacks.
  - A project's attacks (deadline, milestones) **don't count for the profile streak 🔥**, like a missed weekly goal: the boss punishes them already. Its done tasks count as usual.
- **Milestones (1–12, with a deadline):** the time from creating the project (or from setting a later deadline) to the deadline is split into N equal parts. At the end of part k, **k/N of the tasks** must be done (counted by number, rounded down, adding up: what is missing carries over). One attack per missing task, at most 3. N = 1 means only the deadline. **At most one milestone a day:** N is never more than the days until the deadline (a closer deadline lowers it for free; older projects with more count with fewer too). A milestone on a pause day moves to the next day without a pause; if it meets the next one there, they merge.
  - **The goal of a section** counts every task it had: a new task raises it at once, a deleted one still counts until the next section starts, **at most 7 days** after deleting. Nothing open any more = goal met.
- **Finished** = at least one task and every task done (deleting the last open task counts too). The project cannot be checked off itself.
  - **Bonus:** half of what all its tasks paid, once more, times the deadline factor (below). No item drop.
  - **Critical hit:** one extra strike right after your first attack in the next battle (on a day with completed quests): the highest damage of a turn × (1.2 + 0.02 per weight point of the done tasks + 0.05 per active day), at most × 3. Active day = a day on which a task of the project was done. **Only from 3 active days on**, and only once per project.
  - The finish is written into the chronicle (with the bonus), and so is every move of the deadline that costs a delay penalty, every critical hit (with its damage) and, at the day change, every milestone: reached (only if at least one task was due) or missed (with the missing tasks). A missed deadline is noted once, not every day after it.
  - Taking the last tick back on the same day (or adding a new task) opens the project again and takes the bonus back (and its chronicle entry). Once the day is closed, the project is final: no new tasks, no ticks taken back, and it disappears from the list the next day. It stays in the **archive** of the chronicle (📜).
- **Deadline factor** = 1 + early boost − delay penalty, never below 0:
  - **Early boost:** finished before the deadline: + the share of the time that was still left (20 % left = +20 %), **at most +50 %**. Measured against the earliest deadline; only if the project had its deadline from the start. Without a deadline at the end, no boost. In full only if the deadline asked for at least 1 star of tasks per day; a looser one gets that share (20 stars in 60 days: a third of the boost), so a deadline far out does not pay best.
  - **Delay penalty:** −5 % for every overdue day, and −5 % / −10 % / −25 % for moving the deadline later or choosing fewer milestones than would fit (more than 30 / more than 7 / 7 or fewer days before the **next check**, a milestone or the deadline). Removing the deadline counts as moving it later. Within 7 days of the next check it also costs **one attack** that night. Adds up, at most 100 %.
  - Moving the deadline earlier or adding milestones is free. Deadline and milestones change right away, the weight from tomorrow on.
  - **Hourglass ⌛ (only found, rare):** tick "Use an hourglass" when editing a project to move its deadline **up to 7 days later without delay penalty and without the extra attack**. One hourglass per move (it is used up). Only for an existing deadline, with at least as many milestones, not on a check day (a milestone or the deadline: tonight's attacks stay) and not after the deadline. Noted in the chronicle. It is only found while an open project has a deadline (otherwise it would be a find without use).
- **Keep working on it daily (🔁 in the project's view):** one daily per project with its own rhythm, "Keep working on: project". It **ticks itself** on a day you tick any task or checklist item of the project (also one made that day) and opens again if you take everything back; it cannot be ticked by hand. After "close day" a tick no longer counts for it.
  - Title and weight come from the project, the streak is its own. It pays **only its streak bonus** (the task already pays its reward).
  - In the battle it counts like a daily (missed = attack, done = hit); the first task done that day adds no second hit. It counts for the profile streak 🔥.
  - It ends with its project (from the day after it was finished) and is deleted with it. One deleted on one of its days still counts today, so a new one is possible from tomorrow; on any other day at once.
  - It does not make the boss stronger (it only takes the place of a task's hit) and adds no stars on the activity map (the task counts already). An ended one leaves the statistics' list of dailies.
- **Moving (field "Project" when editing):** an open to-do goes into a project, a task into another project or out of it. It is a copy plus deleting the original, so the rules of deleting hold: the original still counts today (an overdue to-do still attacks tonight) and in its old project's section for up to 7 days. Title, weight, note and checklist come along; ticks from today stay behind (one tick must not keep two projects' dailies going), and so does a to-do's due date (the project sets the pace). A planned weight change keeps its date. Done to-dos and tasks cannot be moved. Moving into a project finished today opens it again, like a new task. The moved one counts as created on the day it was moved (also in the archive), so it never counts twice.
- **From an online course (only when creating a project):** paste the address of a course page and tap "Load lessons". Kwesto reads the page's lessons (schema.org course data, otherwise the links one level below the course address; for pages that are built only in the browser, their data file, with one lesson per module or section) and shows them as a list: tick, rename and give stars to each one. The stars are only suggested by the lesson's length (up to 10 minutes ★, up to 30 ★★, longer ★★★; without a length the project's stars). Creating makes the project and one task per ticked lesson at once; a lesson's link goes into its task's note, the course address into the project's note if it has none. If the page shows no lessons (or can't be loaded), paste the lessons instead, one per line. The server only loads public addresses, never ones in your own network.
- **Deleting a project** deletes its tasks and its daily. As with every quest, everything still counts on the day of deleting. With a deadline it is also **settled pro rata** that day: the goal as of the deleting day (a quarter of the time = a quarter of the tasks, rounded down), one attack per missing task, at most 3. Deleted after the day was closed (also by a pause for today), the same attacks come in the next battle.

### Ideas

- **An idea is noted, but not promised yet:** title, stars, note, labels and, if you like, a project. It never attacks, never pays and counts nowhere, not even as an open task of its project. At most 500.
- **Where:** in its project's view next to the tasks; ideas without a project have a card below the quest lists. Both are only there when there are ideas. A project's card shows their number. The search finds them, the week preview doesn't.
- **Plan** makes a real quest of it, with every rule of a new one: in a project a task at once, otherwise you choose a to-do, a task of a project or a project of its own. Title, stars, note, labels and an old checklist go along.
- **Back to the ideas:** an open to-do or task can become an idea again. For the game that is **deleting** it: it still counts today, and in a milestone like every deleted task. So it is no way out of tonight's attack. Planned again on the same day, more stars than it had count from tomorrow.
- **Archive or trash bin** work as for quests, only that an idea never counts today. If its project goes there, you are asked: keep the ideas on the quest page, or let them go along inside the project's entry.
- A finished project's ideas stay, unless you put them into the archive with it. From the next day on they show without a project, but it keeps them: its follow-up can take them along whenever you make it (see "Series"). Putting such an idea into another project takes it away.

### Rhythm of dailies

Buttons for the usual cases, behind them is an expression like for cron jobs (only about days):

| Button | Expression |
|---|---|
| Daily | `* * *` |
| Weekdays (e.g. Mon, Wed, Fri) | `* * 1,3,5` |
| Monthly (e.g. on the 1st and 15th, only in winter) | `1,15 1,2,12 *` |
| Every X days (2 to 365) | `every 3 2026-12-16` |
| ⚙ Advanced | type it yourself: `DAY MONTH WEEKDAY` |

Allowed in every field: `*` every, `5` exactly this one, `1,15` list, `1-5` range, `*/2` every second, `10-20/3` every third within the range.
Weekday 1 = Monday … 7 = Sunday (0 works too). If day **and** weekday are both restricted, one of them is enough, like with cron:
`1 * 1` = every 1st of the month and every Monday. The form shows the next dates as a preview.
`*/3` starts counting again from the 1st in every month (like cron). For "every 3 days" across month ends use **Every X days**:
- It counts from an anchor date, which is part of the expression (`every 3 2026-12-16` = Dec 16, 19, 22, …; never before that date).
- A new daily counts from its start date. Editing it shows the **next date**, which can be moved within one step from tomorrow (every 3 days: tomorrow or one of the 2 days after); for a daily that has not started yet, within one step from its start date. Moving it further would be a hidden pause. Like every rhythm change it counts from tomorrow.
- A pause day simply drops that date; the beat stays as it was.
- Like any rhythm, only due days count for the streak: the days in between break nothing.
- Deleted quests still count on the day they are deleted, so you cannot quickly click away everything open in the evening.
- Editing a quest (tap the quest card; deleting is in there too): the title changes right away. Weight, rhythm and due date only count **from tomorrow**, so today's battle stays as it was planned (no lighter weight, no rhythm that skips today, no pushing an overdue to-do away tonight). The list shows "from tomorrow: …" until then. Setting a value back cancels the change. The kind (daily/to-do/habit, and good/bad) and the start date cannot be changed; a daily keeps its streak.
- Duplicating (button in the edit form): the form turns into a new quest with the same title, weight, rhythm, due date, weekly goal, note and checklist (without ticks); a planned change is taken over as the copy's value. A due date in the past is left empty (an overdue to-do's copy needs a new one). A task stays in its project. Then it is created like any new quest: it starts today, tomorrow or on a chosen date, with no streak and nothing done. Unsaved changes ask first: save them (the copy gets them too) or discard them. Projects, habit plans and "keep working on" dailies cannot be duplicated.
- Checklist (optional, in the new/edit form, at most 30 items): the clipboard in the quest row shows the progress and opens the list for ticking. Items give no XP of their own. Ticking the last item completes the quest; taking an item back opens the quest again. Completing the quest with items still open asks first and then ticks them all; taking the quest back leaves the items ticked. Dailies start every day with a fresh list, to-dos keep their ticks. Adding or deleting items counts right away (the battle only looks at the quest itself).
- **Item becomes a quest:** the arrow behind an open item of an open to-do or task opens the form with its text and ★; a task's item becomes a task of the same project, without a date. It leaves the list only when the new quest is made. The old quest never ticks itself this way, even if only ticked items are left. Not for dailies: their items come back every day.
- **Splitting** (button in the edit form, open to-dos and tasks): ★★★ becomes ★★ + ★, ★★ becomes ★ + ★, ★ becomes ★ + ★. You choose the names, which half gets the second star and which items it takes along (with their ticks). Both have the same project, date, reminder and labels; the note stays with the first.
  - The stars count at once, so both halves together attack and pay like the original (a split ★ like two). The old quest stays as the first half: a milestone gets one more task, no deleted one.
  - Not possible while other stars wait for tomorrow, on the day of a bounty on it, or while the pet wishes for it: the small half would earn the whole reward.
- **In progress** (hammer, open to-dos and tasks): a mark for yourself, on and off with one tap, as many at once as you like. It counts nowhere: it is no work for a project's "keep working on" daily, and nothing in the battle looks at it. The row shows since when, the project's card names its newest marked task. Ticking the quest or taking it out of the list ends it; moving takes it along, and after splitting it stays with the first half. In the compact view the hammer only shows where it is on; switch it on in the edit form.
- **Sections** (optional): a project's tasks in named groups, e.g. "Interface" and "Data". At most 12 per project (name up to 40 characters, unique in the project). They are order only: no milestones, no bonus, no effect on battle, XP or gold. A task is in one section or in none, chosen in its form ("Several at once" too). The pencil on a section's line renames, moves or deletes it; deleting keeps its tasks. A section folds by itself once all its tasks are done, or as you left it, the same on every device. Splitting a task keeps the section, moving it to another project drops it, erasing the project for good erases the names. The ⇅ menu groups the tasks by section, by label (a task with several stands under its first one) or not at all; order and filter work inside the groups.
- **Finishing a project:** when ideas are left or it is part of a series, a window opens with the reward and three lines: follow-up, ideas (keep them or into the archive with the project), look back. Nothing has to be filled in; closing it keeps the ideas. Otherwise the button "Follow-up" on the finished project opens it, later the archive does. If the project is opened again the same day, ideas that went into the archive with it are back.
- **Follow-up and series** (optional): the next project of a longer story, e.g. "Website v1.2" → "Website v1.3" (a number at the end counts up, else "(2)"). It takes along what you tick: ideas, stars with milestones, labels and empty sections, the note, the "keep working on" daily. Never the tasks, and the deadline is always chosen anew.
  - A series **pays nothing**, each part has its own bonus and critical hit as before. A part has at most one follow-up.
  - The daily keeps its **streak** only without a gap. Follow-up made on the day of the finish: the new daily starts tomorrow and gets the streak at the day change, if the old project is still finished then; otherwise it goes and the old one stays. Made the day after: it starts today. Later: a new daily with streak 0. Only one daily has the streak: if you unlink the follow-up ("Continues: none") and make another, it stays with the first. If you remove the follow-up, the next one gets it, within the same two days, unless its daily was already done.
  - "Continues" in a project's form, and for finished projects in the archive, links it to an earlier finished project that has no follow-up yet.
  - A part that was removed unfinished is left out of the series, an erased one shows as "(erased)".
- **Look back** (optional): "What went well?" and "What will you do differently?", at most 500 characters each. It can be written or changed later in the archive. The follow-up shows the one of the part before it.
- **Links in notes:** the "#" in the note's toolbar picks a quest. The note then holds `[[#12]]` and shows the quest's title, struck through once it is done; a tap leads there, also into the archive or trash bin. A moved quest and one that became an idea are still found. An erased one is only its number.
- **Several at once:** a long press on an open task or to-do, or "Choose" in the ⇅ menu, then tap the others (at most 200). They can be moved, get stars or a label, become ideas, or go into the archive or trash bin. Each follows the same rules as on its own (stars count from tomorrow, what is removed still counts today), and either all of them change or none. Ticking together is not possible on purpose. In the smart view only a project's tasks can be chosen.
- **Copy as text** (in the ⇅ menu of a project's tasks, and for a project in the archive): its done, open or all tasks as Markdown, by section or label if you like, with or without the ideas. It changes nothing.
- **Labels** (optional, every kind of quest): your own colored categories, e.g. "Bug" or "Paperwork". At most 20 per account (name up to 20 characters, unique, one of 8 colors of the color scheme) and 3 per quest. They are order only: no effect on battle, XP, gold, statistics or badges. The lists' filter (⏷) can show only quests with one of the chosen labels (or without any), the search finds `#name`. Changing them counts right away. Deleting a label takes it off every quest; the quests stay. Moving and duplicating keep them, erasing for good removes them.
- Note (optional, in the new/edit form): free text in Markdown for links and details, on every quest including projects, their tasks and plans (each has its own). The buttons above the field write headings, bold, italic, struck text, links, lists, task lists, quotes, code and lines (Ctrl+B, Ctrl+I, Ctrl+K work too); drag the field's corner and the form grows with it. The 📝 button on the card (next to the clipboard) opens the note, shown formatted; its bar shows how much of the allowed length is used: 2,000 characters, for a project 10,000. Only links starting with http:// or https:// can be clicked. A note does nothing in the game and changes right away.
- **Search** (🔍 below the boss): looks through the titles and notes of all active quests, upper and lower case alike: dailies (also when not due today), to-dos (also the ones done today), projects and their tasks, habits. What is only in the archive is not found here (the archive in 📜 has its own search). Tapping a hit leads to it: a project or a project's task opens the project, anything else blinks in the list (a folded done list opens). The search only reads, nothing can be ticked in it.
- **Week preview** (📅 below the boss): the next 7 days from tomorrow on, as planned today. Dailies that come on all seven days stand once on top. Below, per day: project milestones and deadlines (with the goal and the tasks done so far), to-do deadlines, weekly goals settled that day (days tapped so far), then that day's other dailies in the order of their time, those without a time last. Changes that count from tomorrow (rhythm, due date, weekly goal) are already in it; a pause day shows as a pause, and a deadline on it moves to the next day. It foretells no attacks: which tasks will be missing changes every day.

### Catching up a missed daily

A daily can get the option **"Catch up later if missed"** (off by default), for things that still wait after their day, like the laundry. Missed, it comes back the next day and stays until it is done, let go or its next regular date replaces it (never both at once). The rhythm itself does not change.

- **The missed day stays missed:** its attack and the lost quest streak are not taken back. In the statistics it is one missed date too, however many evenings it stays open; the quest's calendar still shows the day you did it.
- **Open, it attacks every evening**, like an overdue to-do.
- **Done later, it pays 75 %** XP and gold, without a streak bonus. It is a hit in that day's battle and counts for the 35 % of the profile streak 🔥, both like an overdue to-do. Its own quest streak only goes on with the next regular date.
- **Pause days:** a date on a pause day comes back too, on the first day after the pause, and attacks from that evening on. The quest streak stays, because nothing was missed.
- **Trial day:** the same for a new game's first day: nothing attacks that night, but what was left open comes back the next day and attacks from that evening on.
- **Let go** (button on the card and in the edit form): this one is gone at once, without an attack tonight and without pay. The daily goes on with its next date. Switching the option off does the same with an open one. After "close day" tonight's battle is fixed: letting go is locked then, and switching the option off counts for an open one from tomorrow on.
- A rhythm without a free day (every day) can't have it: the next date is always there first. Neither can habit plans (the habit can be tapped any day) and "keep working on" dailies (the project has its own dates).
- Its reminder time rings on the catch-up days too. After "close day" it is locked like every daily.

## Game day and daily battle

- The game day ends at **4:00** (each account can pick 0:00 to 6:00 in ⚙ Settings). With "Close day" you can fight earlier in the evening; after that the day's dailies are locked.
- The battle for a day goes like this:
  - **The boss** attacks once per missed quest. How hard depends on the quest's weight and stays secret until the hit.
  - **Before every boss hit it's your turn once:** attack (slider) or use an item. After your attack your pet strikes.
  - **Perfect day (nothing missed):** the boss does not attack. You get 10 % of the day's quests as free hits, always rounded up (1–10 quests = 1 hit, 11–20 = 2, …).
  - Order: you, pet, boss, you, pet, boss, …
- You can fight yourself until **12:00 the next day** (each account can pick 8:00 to 23:00, see Settings). After that an **auto battle** runs with weak hits (15 %).
- Settling happens on the next request from the app or from Home Assistant.
- **Trial day:** the first game day of a new game (a new account, or after starting over) has no battle: nothing attacks that night. Quests done that day still pay XP and gold, and their streaks count. There is no boss yet either, all the land is yours: the first one comes when the day changes. An imported backup has no trial day.
- **Practice fight** (offered by the tour, and in Help): three rounds against a training dummy, with your real level, weapon, armor and pet. A pretend missed quest "attacks" after each round, but nothing is stored: no HP lost, no XP, gold, badges or wear.

### Boss damage

- A **completely missed day costs 60 % HP**, no matter how many quests you have. Each missed quest gets its share of that by weight.
  Example: 3 quests (★, ★★, ★★★) → if you only miss the ★★★, it costs 30 % HP.
- There are 13 bosses. They differ in strength (factor 0.9 to 1.15).
- Armor reduces the damage by its protection value in percent.

### Your damage: the slider

- A pointer moves back and forth. Tap while it is in the green zone.
- Golden middle = **100 %**, edge of the zone = 60 %, outside = 15 % graze.
- After every turn the zone jumps somewhere else, gets a little narrower (down to 14 % of the bar) and the pointer a little faster (up to 1.3 bar widths per second). Closing and reopening the battle keeps this level.
- **Daily budget:** all quests completed that day fill a budget (sum of their weights). It is spread evenly over your turns.
  That way a bad day with many turns does not deal more damage to the boss than a good one: a perfect day gives a few very hard hits,
  a bad day many weak ones. Without a completed quest you deal no damage and can only use items.
- Highest damage per turn = (10 + 3 per level above 1) × (1 + weapon bonus) × budget ÷ turns. Weapons: wooden sword +5 %, iron sword +12 %, crystal blade +20 %.
- **Fatigue:** with little HP you hit weaker, at most 30 % less.
- **What you see** (only a picture, no effect on the game): your hit looks weak, medium or strong by how well you timed it (outside the zone, in the zone, gold middle), not by its damage. A boss attack looks wilder the more stars the missed quest has (1–3), even if armor or a shield catches most of it. Critical hits, pet bites, shields, potions, repairs and the x-ray glasses each have their own animation. With "Reduce animations" nothing moves, only the damage number appears (its size shows the strength).

### Items in battle

Instead of striking you can use an item. That costs your turn. If you have no turns left, it is free.

| Item | Effect |
|---|---|
| Healing potion | +35 HP (also outside of battle, but not beside a fight that has begun: then only in there) |
| Half shield | the next boss attack is only half as strong |
| Repair kit | most damaged equipped armor piece +50 (also outside of battle, but not beside a fight that has begun: then only in there) |
| Jester | blocks the next boss attack completely and gives **that quest** its streak back (the one from before the missed day, plus any days since). Only while a boss attack is left |

The joker is not used in battle any more: you equip it (see "Streaks").

### Hints: which quest attacks next?

With the **x-ray glasses** on your pet, it predicts before **every** boss attack which quest attacks next, in a speech bubble. That helps you use the jester on the quest with the longest streak.

| Your hit before (slider) | Prediction |
|---|---|
| gold middle | the one attacking quest |
| green (also: before the first attack) | 2 possible quests, plus its weight and its streak |
| miss | 3 possible quests, plus its weight |

- Care below 50 %: one step worse, but never worse than 3 possible quests.
- After an **item** turn the pet watched you, not the boss: no prediction. A **sad** pet forgets the glasses 70 % of the time. The bubble says why.
- The boss always **opens with the least important quest**: lowest streak (0 first), then the lightest. So the free first prediction does not make it too easy.
- The prediction is decided once; reloading the page does not change it.
- A quest that attacks several times (a project, a bad habit) is named only once among the candidates.

## Boss

- Every boss stays for **7 days**. A new game's first one comes on the second day, after the trial day. Its HP depends on your dailies and your level: with about 75 % completion you beat it. A habit's plan counts with the habit's weight. If you really hit more than that (to-dos, project tasks, habit taps) on average over your last 14 battles, that average counts instead, so many to-dos don't make the boss a pushover. Doing less never makes it smaller than by your dailies.
- **Victory:** +60 to 90 XP, +40 gold, one find (rather rare/epic). Remaining attacks that day are dropped. Good weeks therefore bring more loot.
- **More XP for good days:** a win never pays less than 60 XP. On top come up to 30, depending on a score for all days the boss was there: 80 % of it is how much of your quests you did, 20 % how well you hit (an average hit of 90 % counts as perfect). The bonus starts above a score of 85 %, a perfect one brings all 30. One bad day is absorbed by good ones; pause days and days with nothing planned don't count. With fewer than 4 days that count you get only a part of the bonus (1 day: a quarter), because one perfect day is easy. An auto battle's weak hits count too.
- **Medals:** every win brings one, by the same score: silver from 75 %, gold from 90 %, below that bronze. So a silver win can still pay the plain 60 XP, the bonus only starts above 85 %. The boss logbook keeps them. Bosses beaten before v0.14 count as bronze. A medal pays nothing.
- **After a win all the land is yours.** The next boss comes with the next quest you do (a good habit counts too), at the latest when the day changes or when you close the day. After a win in the evening, with the day closed, it always waits for the new day. So missed quests always find a boss to attack for them, and every boss gets its full 7 days.
- **Which one comes** is pure chance, every kind equally likely. Only a boss you just beat sits out the next 2 rolls, so the same one never comes twice in a row. One that fled can come back right away.
- Not defeated after 7 days: it **flees without loot**, once the battle of its last day is over (also if you fight it on the morning after). The next one comes at once.
- **What you see on the quest page** (only a picture, no effect on the game): your land on the left, the boss's night on the right. The border between them is its HP: every hit wins you land, a new boss brings the night back. The numbers stand below. On a pause day both sleep. From 22:00 to 6:00 on your own clock the pet sleeps under a blanket (the boss doesn't); a tap or anything that happens wakes it for a moment, and a lonely or sad pet stays awake.
- **Party** (only a picture): for a new level the hero dances on the message, also when you win back a level you lost by dying; a new badge he holds up, the best one if there are several.

## Pet

- The first defeated boss drops an **egg**. Back on the page you tap it open, three taps, and your pet hatches: one of 12 kinds, chance decides. Every kind has a talent (below). You can name it right away or later. As long as the egg is closed, nothing reaches the pet: it doesn't bite, learn or get lonely.
- It gets half your XP and levels up along with you: the next level costs 100 × its level XP, from pet level 20 on always 2,000. Unchecking a quest takes its half back too (never a level).
- **It grows up:** it hatches as a baby, is **grown from level 5** on, and from **level 30** on it is an old master with a headband. How hard it strikes depends on its level, not on its look. It grows in front of your eyes on the quest page, not while it is lonely or on a pause day, and it never gets smaller again.
- **Talent:** from level 5 on, and 1.5 times as strong from level 30 on (in brackets). None is much better than the others: in a simulated year each brings about 0 to 4 more wins. A lonely pet's talent rests.

  | Talent | Kinds | What it does |
  |---|---|---|
  | **Finder** | fox, cat, mushling | finds food 150 % (225 %) more often, and in the other mornings coins with a chance of 10 % × its care: 10 (15) gold |
  | **Lookout** | owl, bat, frog | the good zone on the battle's bar is 10 % (15 %) wider |
  | **Fighter** | dragon, ember chick, hedgehog | bites 25 % (38 %) harder |
  | **Guardian** | turtle, blob, axolotl | catches the first 4 (6) HP of damage in every battle, however many quests were missed. What it catches doesn't wear your armor |

- **Care** = your completion rate over the last 7 days that were no pause days (days with nothing planned don't count either), so a holiday changes nothing. It decides how hard it strikes, and whether it eats.
- **Food:** one bowl fills it up to its next level, with 100 % care one level more. It eats from **75 % care** on, once a day, and not while it is lonely. Below that the food waits in your inventory, it never spoils.
- **Where food comes from:** your pet finds it. Every morning the chance is 2 % × its care, more for a finder (not on pause days, not while it is lonely, not if nothing was planned in the last 7 days). There is always one on its birthday, and one in the gift of each festival. Food is never in the shop and not among the normal finds, and it doesn't count for the collector badge. Otherwise it is a rare item like others: it can be sold, and lost at a death.
- **Its damage:** one full bite = (5 + 2.5 × pet level) × care, a fighter's is harder. Like your own damage it comes from a budget: **3 full bites per battle**, spread over your turns. One turn = one triple bite, six turns = six half bites. So missing more quests never brings more pet damage. It bites after each of your hits (not after an item), at least 1.
- The boss never attacks the pet.
- **A wish:** on 30 % of the mornings, about twice a week, it wishes for one of the quests due that day. The quest has a small paw. Doing it on that day gives a **heart**, not doing it costs nothing. Only dailies and to-dos that were already there before that morning (no habits, no projects), so nobody makes a tiny one for it. No wish on a pause day and none from a lonely pet. Taking the tick back takes the heart back
- **Friendship:** 10 hearts are one level, then the next row begins. It never goes down. For now it brings nothing but the friendship
- **Where you see it:** on the quest page it stands at the border to the boss's land (after a win in the middle of it). The first boss drops its egg there, before that there is neither pet nor egg. The sky shows its care: rain below 25 %, clear from 75 % on, and the higher the sun, the better. The ground follows the season, with a decoration on the four festivals, on the pet's birthday, on the day your game started and on New Year's Eve. It says something once when there is news, and when you tap it. Its numbers (one full bite today, care, XP) are on the hero page. While you have food, its bowl stands on the land: tap it to feed.
- It can wear **x-ray glasses** (one pair, equip in the inventory), see "Hints".
- If you die, it is **sad** and only deals 20 % damage: 1 day with 100 % care, up to 4 days with bad care. After that it helps with full strength again.
- **Lonely:** after **3 days in a row** with something planned and nothing at all done, it stops biting. Days without anything planned and pause days neither count nor break the row. One small thing done breaks it.
- **Overjoyed:** a lonely pet notices you on the first day that counts for your streak (35 %), not when you only open the app. In that day's battle and for **5 more days** one full bite is 1.5 times what it would be with 100 % care, whatever its care is (not on top of the friendly animal or the full moon: the strongest counts). It eats again from that day on, its sadness is gone, and dying doesn't make it sad in that time. Every day away costs far more than this gives, so staying away never pays.
- The Android app can tell you that it misses you: on the morning after it got lonely and once more 10 days later, then never again.

## Armor and wear

- Three slots: head, body, feet. Plus a weapon.
- Every boss hit strikes a random equipped armor piece. It loses half as much durability as you lose HP.
- At 0 % it is **broken**: no protection until you repair it.

## Death (HP at 0)

- Level −1 (not below 1), XP to 0, half your gold gone (a debt stays whole), streak gone, pet sad.
- With a 30 % chance an item in your inventory breaks: first a random kind (every kind you own equally likely, worn ones included), then one piece of it. So a pile of potions or ducks does not shield your good gear.
- Afterwards full HP. The rest of the battle is dropped.

## Streak, levels, finds

- **Streak (🔥, your profile):** +1 for every day on which you did at least **35 % of the due quests** (counted, rounded up, at least 1; e.g. 1 of 1, 2 of 3, 4 of 10). Below that it breaks, and dying resets it too. Pause days and days with nothing due and nothing done do not count. Habits and a project's attacks are left out. The header shows today's progress (e.g. `🔥 5 · 0/1`, ✓ once it counts).
  - **When:** whether the 35 % were reached is fixed once per day, when the day is settled ("Close day" or 4:00, whichever comes first; a closed day is never checked again). The streak itself changes at the **end of that day's battle**.
  - **Beating the boss** in that battle counts like a fulfilled day, even below 35 %.
- **Joker:** equip it. After a battle below 35 % that you survive, it is used up automatically and the streak holds. If you die, the streak is gone anyway and the joker stays. With a streak of 0 it is never used. Only one joker is at the ready.
- **Quest streak (per daily):** +1 for every scheduled day it was done, 0 when missed. Days it is not scheduled don't count. Dying does not touch it. It is decided at the day change, so it stays fixed during the day.
- **Streak bonus:** every day of a quest streak gives +5 % XP and gold for that quest, at most +50 % (10 days). It is shown as its own message. Unchecking takes back exactly what you got.
- **Levels:** level 1 → 2 needs 100 XP, every further level 40 XP more (140, 180, …), up to level 100. From there every level needs 4,060 XP.
- **Level up:** full HP. Only a **new highest level** gives a find, so dying and re-leveling does not pay off.
- **Finds** at streaks of 3, 7, 14, 21, 30, 50, 75, 100, 150, 200 and 365 days.
- A day without a missed quest heals 10 HP.
- Jokers, half shields, jesters, hourglasses and x-ray glasses are **only found**, never sold in the shop.

## Achievements (badges)

Badges mark progress. They give **no gold, XP or items**, only a chronicle entry, so they never pay off to play differently.

Most badges have **6 steps**: bronze, silver, gold, ruby, sapphire, amethyst. The gaps grow, so the last steps take years.

| Badge | Steps | Counts |
|---|---|---|
| Bosses defeated | 10 / 25 / 50 / 100 / 250 / 500 | bosses beaten (fled ones don't count) |
| Streak | 30 / 75 / 150 / 365 / 730 / 1461 | your best profile streak |
| Level | 10 / 20 / 35 / 50 / 75 / 100 | your highest level |
| Bullseye | 1 / 3 / 10 / 25 / 50 / 100 | projects finished on time (see below) |
| On time in a row | 3 / 5 / 10 / 15 / 25 / 40 | bullseye projects in a row |
| Keeping at it | 30 / 60 / 100 / 200 / 365 / 730 | a project's "keep working on" daily held for so many days in a row |
| Week goal hero | 4 / 12 / 26 / 52 / 104 / 208 | weeks in a row a good habit reached its weekly goal; only goals of **3 days or more** (bad habits never count) |
| Unbreakable | 30 / 100 / 200 / 365 / 730 / 1461 | game days since your last death (or since the start); **pause days don't count**, but don't reset it either |
| Loyal companion | 5 / 10 / 20 / 30 / 45 / 60 | your pet's level |
| Collector | 10 / 15 / 20 / all | different items **found as loot**; the start kit, the shop and dev mode don't count. "All" means every item that can drop (seasonal goods are only sold) |
| Travellers | 5 / 10 / 15 / all | different random encounters met (they turned up, answered or not) |
| Monster expert | 1 / 5 / 10 / 25 / 50 / 100 | **every** kind of boss beaten at least so often (a new kind of boss is needed for the next step) |
| Big project | 20 / 40 / 75 / 125 / 200 / 300 | done tasks of one finished project; it needs **5 different days** of work, and at most **5 tasks a day** count |
| Perfect week | 1 / 4 / 12 / 26 / 52 / 104 | game weeks (your own week start) in which every day with something due was fully done; pause days and days with nothing due are neutral, but at least **5 days** must have had something due |
| Anniversary | 1, 2, 3 … no end | one badge for every full year since your first game day |
| First pet | once | an egg hatched |
| First project | once | a project finished |
| First victory | once | a boss defeated |
| Treat yourself | once | an own reward bought |
| Name giver | once | your pet got a name |
| Fully equipped | once | weapon, head, body and feet equipped at a day change |
| X-ray vision | once | your pet gave a prediction with the x-ray glasses (in battle) |
| Close call | once | hit in a battle and survived with 1–5 HP |
| Penny pincher | once | 1000 gold at a day change |
| Stylish | once | own CSS saved and switched on (given right when you save) |
| Comeback | once | a 7-day streak after a death |
| Wheel of the year | once | the gift taken at all four festivals (over any years) |
| Good intentions | once | a New Year's resolution won |

- **Secret badges:** 11 more. Which and how is up to you to find out.
- **On the hero page** every badge is a wax seal in the color of its highest step (single and secret badges: emerald; from ruby on with ribbons, amethyst with a crown). Badges not earned yet are not shown at all, only a bar with how many you have found ("12/35"). Tap a seal for the day you earned it and its next step. In the chronicle, a small seal marks each new badge. Home Assistant gets the same numbers, never a badge not earned yet (see `docs/home-assistant.md`).
- **When:** at the day change and at the end of a battle, so only settled days count: a tick taken back can't earn one. A few happen in a moment no table remembers (in battle, saving a setting): those come right then.
- **You hear about each new badge once:** most come at the day change, when nobody looks. The page shows them as toasts the next time you open it; the Android app sends a notification "New badge" if the game isn't open (switch: ⚙ → Notifications, "New badge"). Whichever shows it first, the other stays quiet. Badges from a battle you fight show in the battle itself. In the app you can share a badge as a picture (hero page, tap a seal, "Share"). Sharing earns nothing.
- **Never taken back:** not by dying, not by a lower level later.
- **On time** = the project had a deadline, missed no milestone, got no delay penalty (overdue day or late extension) and was finished by the deadline. An hourglass move stays on time. To count at all, a project needs at least **5 done tasks** on at least **3 different days**, so splitting work into tiny projects earns nothing. Projects made before badges existed never count for these (nobody knows if they missed a milestone).
- **Older games** get the other badges they already earned at their next day change, from the data there is.

## Random encounters

Now and then a traveller (or a thing) turns up in the morning: rare and never on a plan you can count on. A banner under the header says who is waiting; tap it to see the card with their offer.

- **When:** not in the first 7 settled days. Then a chance each morning that depends only on your level: 3 % up to level 8, about 14 % at level 25, 22 % at level 55, 30 % from level 100 on. High levels take long, so more happens on the way; doing less never brings more visitors. +10 % when things go badly (HP below 35, or died in the last 3 days; not in hardcore). At most 2 in 7 days and at least 2 days apart. Nobody comes on the morning of a pause day.
- **Waiting:** an encounter waits 4 days for an answer (pause days stop the clock), then it moves on. From its 2nd waiting day a new one may take its place. Closing the card is "not now"; help and gifts have no "no", they simply wait.
- **Who comes depends on how you are doing.** The ones who help come when you need it, the costly ones only when you are doing well (high HP, good recent rate, no recent death), so bad luck doesn't pile up.
- **Difficulty:** help comes 1.5× as often on easy, 0.6× on hard and **never in hardcore**; challenges 0.5×, 1.3×, 1.5×, and what they can cost grows the same way.
- **Help:** little fairy (+30 HP, +40 below 20 HP), herb witch (a healing potion when you have none and little gold), healing spring (+25 HP), travelling smith (repairs worn armor for free), old veteran (after a death: 30 % of the lost gold back, once per death).
- **Your pet:** a friendly animal plays with it (a sad pet is happy again, a happy one bites 50 % harder for 3 days); it digs something up (a common item or 15–40 gold); an **animal friend** feeds it (only from 75 % care on and not while it is lonely, and if it got lonely since he came, he waits for you to wake it up; works like a bowl of food, a sad pet is happy again, and you can still feed it yourself that day).
- **Trade:** wandering healer (full HP for 25 gold, hardcore 40), travelling merchant (potions for 20, sometimes a half shield, jester or joker, rarely an epic item: **the only way to buy a joker or half shield**, and expensive; more often on weekends), weapons master (a quarter level of XP for 60 + 3 × level gold, at most 360; only comes when you are stuck: last level-up at least 7 days ago, pause days not counted, and at least 70 % done in the last 7 days), wandering apprentice (upgrades a worn item one step). Weapons master and apprentice only come if at least 100 gold stay after paying.
- **Tasks:** treasure map (comes from 45 % done in the last 7 days on; 3 days with at least 75 % done, counted from the day after you take it; a weaker day tears it; win: a find and 40 gold), bounty notice (an overdue to-do pays double on the day you take the notice; only to-dos that were created before their due date and were overdue the day before, so making something overdue on purpose doesn't help).
- **Bonus:** bard (+15 % XP for 3 days), shooting star (very rare; a find that is never common: 60 % rare, 40 % epic; more likely at new moon), lucky kobold (a joker at a streak of 14+ without one), librarian (+10 % XP on ★★ and ★★★ quests for 7 days), letter from your past self (after 90 days, once: beat your rate of the last 4 weeks (at most 95 %) within 7 days for 30 % of a level's XP).
- **Challenges:** cursed cauldron (3 days of double gold from quests, but the boss hits twice as hard), dice goblin (bet 10 % of your gold, at most 5 days of income, to win double; the richer you are, the more he cheats), challenger (3 slider hits; win: a find, lose: −15 HP, never below 30), robber (one slider hit fends him off; otherwise, or if you leave him waiting, he takes 10 % of your gold, at most 10 days of income, when he goes).
- A hit with the slider counts from the edge of the zone, like a good hit in battle.
- Everything lands in the chronicle. The statistics have a logbook of everyone you met.

## Calendar

Some days are special by the real date, the same for everyone and known in advance. The quest page shows a small card only on days something changes the game.

- **Full moon** (one day a month): your pet bites 50 % harder in that day's battle. Not on top of the friendly animal: the stronger of the two counts.
- **New moon:** shooting stars come 5 times as often.
- **Weekend market:** the travelling merchant comes more often on Saturdays and Sundays. He also always sells the season's good at its full price.
- **Seasons** (December to February winter, March to May spring, …) each have a good: spring herbs (heal 50 HP, 35 gold), parasol (battle only: halves the next boss attack, 80 gold), harvest basket (+20 % gold for 3 days from the day you use it, 60 gold), hot water bottle (+5 HP on each of the next 7 mornings, 50 gold). Never in the shop and never found: only from the merchant or at a festival. One basket or bottle at a time.
- **Festivals:** spring festival (20 March), midsummer (21 June), harvest festival (22 September), night of lights (21 December). On that day a banner invites you: take a gift (a find, like at a streak milestone, and food if you have a pet) and buy up to 2 of the season's good at half price. Only that day and not on a pause day; missing it costs nothing. A waiting encounter keeps waiting meanwhile.
- **New Year's resolution:** from 1 to 30 January keep your streak every day (an equipped joker that saves it counts as kept) and play at least 20 of those days (not paused, with something due). Kept: a find like from a boss. One broken day ends it.
- **Anniversary:** every year on the day your game started, a find like from a boss.
- None of this counts as a random encounter.

## Pause (sick, holiday)

- Set in the settings (⚙ → Game rules → Pause). Never in hindsight.
- **Planned (from tomorrow on): free.** One day or a range (from – to), starting at most 30 days ahead and at most 30 days long; for longer, add another range. Planned days can be taken back until the day before.
- **Today (spontaneous, e.g. sick in the morning):** at most **3 days in any 30 days**. Unused days lapse, nothing can be saved up. A range that starts today uses one day for today; the rest is planned and free. A pause planned for today already costs nothing.
  - **Not on check days:** not when a project milestone or deadline is settled tonight (also a late extension or deleting a project with a deadline, which is settled pro rata) or a habit's weekly goal. A bad habit's weekly limit is no check day.
  - **It closes the day** like "close day": what is ticked keeps its pay, nothing more can be ticked or taken back, and the pause itself can't be taken back. Otherwise tick, pause, take back would keep the pay. Not possible once the day is closed.
  - It is written into the chronicle.
- There is no battle on pause days. Streaks stay where they are.
- **Ticks on pause days pay nothing** (no XP, no gold, no streak bonus, no weekly goal or project bonus): otherwise pausing every day would pay without any risk. Ticking still counts as done (to-dos, project tasks, weekly goals).

## Outage days (the server was off)

- A game day on which the server was off for **12 hours or more** is an outage day. It notices that by itself (also when its computer slept or its clock jumped), before any day is settled. An admin can switch this off, for a server that only runs a few hours a day.
- **Like a pause day:** no battle, nothing attacks, streaks stay, milestones and deadlines move to the next day, the pet and a waiting traveller wait. The boss stays one day longer. It uses none of the 3 spontaneous pause days; one used that morning comes back.
- **Unlike a pause day:** what you tick pays XP and gold, and done dailies and tapped habits get their streak day. Taps of a bad habit cost nothing that day. A weekly goal missed in a week that ends on an outage day doesn't break its streak.
- **The last battle before it:** if its deadline passed while the server was off, it can be fought until the same hour of the day after the server came back.
- **Ticks and taps made offline** (Android app) for an outage day count up to 7 days after it. Days without a server don't make a waiting tick older.
- In the trash bin outage days don't count.
- **Marked afterwards:** if the server ran but nobody could reach it, an admin marks the days, up to 7 days back, for all accounts. What battles the server fought by itself on those days took comes back on top of what you have now: XP (also a lost level), gold, HP, a lost item, streaks. What they won stays, and a boss that fled meanwhile stays gone. A day whose battle you fought yourself stays as it is: you did reach the server. A death on such a day no longer counts (no grave on the journey, the days alive go on), and the day's missed dailies are no missed dates.
- It is written into the chronicle, and a window tells it once at the next visit: the days, what came back, and until when a waiting battle can be fought. On the outage day itself the boss sleeps on the stage. The activity calendar shows such days with grey stripes, the journey three or more in a row as a pole with a loose wire.
- If the clock had jumped ahead and is right again, those days are taken back, and today can be played as before. Only if 12 hours of today were over when it jumped, today stays closed, with its battle there to be fought. What was ticked, created or deleted with the wrong clock counts for today.
  - Also if the server ran on with the wrong clock for up to 3 days: what it settled and fought by itself meanwhile is taken back, every streak is as long as before, and a battle that was waiting has its old deadline again. What a battle you fought yourself in that time cost or won stays.

## Rest and boost time (Schonzeit, Schwungzeit)

Only from a suggestion of the mood logbook (see below), for 7 game days (the start day included). There is no free start, so without the logbook there is no rest or boost time. A trade, so neither one is simply better:

| | Boss damage | XP and gold |
|---|---|---|
| **Rest time** (bad phases) | −25 % | −15 % |
| **Boost time** (good phases) | +15 % | +15 % |

- **Acts at once:** from the start day on, including tonight's battle. Once today is closed (close day, spontaneous pause) it starts tomorrow.
- **Can't be ended early.** Otherwise you would end a boost right before a bad day and keep its extra pay without its risk.
- One at a time. The same kind again at the earliest **30 days** after its last start; the other kind right after the running one is over.
- It multiplies with the difficulty, also with "easy" (rest on easy: 37.5 % damage, about 64 % pay).
- The days run on during pauses; a phase uses no spontaneous pause day.
- Pay counts by day like the difficulty: a tick taken back on the same day takes back what it pays now. Ticking again pays the same, so nothing is gained.
- It is written into the chronicle. The Android app's widgets show it.
- Started from the suggestion card on the quest page. While one runs, the header shows a shield (rest) or a bolt (boost) with the days left; a tap names its effect and end.

## Mood logbook

Off by default (⚙ → Game rules → Mood logbook). Switched on, closing the day also asks "How was your day?" with six weather pictures, from thunderstorm (very bad) to bright sun (very good). Picking one is optional and pays nothing: no reward for any answer. The answers matter only through the suggestions below (a rest or boost time starts only from one), and both are trades, not gifts, so there is no reason to answer anything but the truth.

- **A day closed by itself** (at the day change) gets asked about the next time you open the app: "How was yesterday?", once per device and day (after the pet and boss have played what happened), and as a banner until it is answered. Answering, or "leave yesterday out", works until today is closed. A day closed by hand without a pick is not asked again.
- **Suggestions** on the quest page, only from the logbook's own entries:
  - **Rest time** when at least 9 of the last 14 days were "rather bad" or worse. Alternatively plan pause days.
  - **Boost time** when at least 6 of the last 7 days were "rather good" or better **and** you did at least 90 % of the due stars in those days.
  - Only when that kind may start (none running, 30 days since its last start). "Not now" waits 7 days, then it comes back if it still holds. "Don't suggest again" switches that kind off; both switches are in ⚙ → Game rules → Mood logbook.
- **Statistics card:** the last 4 weeks as a calendar, the share of due stars done per mood (last 90 days, pause days left out) and, from 14 entries on, two observations: how often heavy days (more due stars than usual) were bad ones, and the worst and best weekday. They show what went together, not what caused what.
- **Private:** only you see it. Never in Home Assistant, the Android widget or the account list. Switching it off keeps the entries; "Delete all mood data" removes them. A backup carries them.

## Chronicle and archive (📜)

- **Chronicle:** the latest 30 events (level up, finds, battles, projects, purchases …), newest first.
- **Archive or trash bin:** whatever leaves the quest list lies in one of the two, **read only**. A done to-do and a finished project go into the **archive** by themselves the day after. Everything else goes where you put it: the edit form has the buttons **Archive** and **Trash**, for every kind of quest.
  - In the game both buttons do exactly the same (see deleting): a quest that was due today still counts today, a daily's streak ends, a project is settled pro rata. So archiving is no milder way out. It leaves the list at once and lies there at once.
  - **"Still counts today"** stands on what tonight's battle is about: due and still open, done or tapped today, a weekly goal or a project that is settled now. Until tomorrow it can be moved, but not erased for good. Everything else (not due today, no date, a later date) can be erased at once. On a pause day nothing counts.
  - An entry can be moved at any time: **Trash** in the archive, **Archive** in the trash bin. That only changes where it lies.
  - **Getting something back:** "Make a copy" (not for projects) opens the form like "Duplicate" with the old values (checklist without ticks). The copy is a new quest with every rule of one: new streak, no done days, starts today, tomorrow or on a chosen day. There is no way straight back into the list: a day without the quest would cost nothing.
  - A project removed unfinished is one entry with its note and the tasks that went with it. A task removed on its own is an entry of its own and names its project. A habit's plan and a "keep working on" daily went along with their habit or project. A to-do moved into or out of a project lives on as its copy, the original shows up in neither.
- **Archive:** keeps everything until you throw it away. One list, newest first, 15 at a time (**Load more** shows the next 15, back to the very first entry). Tap an entry to see its note, a project also its tasks.
  - **Filter:** All, Projects, To-dos, Dailies, Habits, Ideas.
  - **Search:** looks through the titles and notes of everything in the archive, also old entries, upper and lower case alike (Enter or 🔍; emptying the field shows everything again). It works together with the filter. The 🔍 search below the boss stays for active quests.
  - **Finished projects** with the day, bonus, critical hit factor, delay penalty, active days and number of tasks.
  - **To-dos** with weight, the day they were created and done and, with a due date, how many days early or late, or "not done".
  - **Dailies and habits** with rhythm or good/bad, weight, the day they were created, best streak and how often they were done or tapped.
- **Trash bin** (button below the archive, with the number of entries), the oldest first.
  - **By itself**, an entry is erased for good after 30 days in the bin. ⚙ → Quests & lists: 7, 30, 90 or 365 days, or never. A new choice counts from the next day change.
  - **Empty it** (after one more question) erases everything in it, as you saw it: when it changed meanwhile on another device, nothing is erased and you look again; an entry's own **Erase for good** only that one.
  - **Erased** means: title, note, look back, checklist and labels are gone, also those of what went along with it. Everything that counts stays: done days, streaks, weight, battles, statistics. So erasing never makes a game look better. The statistics' nemesis, old battles, the chronicle and an old bounty show "(erased)" instead of the title (a title another quest or one of your rewards still carries stays). Backups made afterwards hold the entry without any text; older backups still hold the text and bring it back when imported (an import replaces the whole game).
  - **From before v0.15:** deleted dailies, habits and finished projects stay in the archive, where they were. Deleted to-dos, tasks and unfinished projects, which were shown nowhere, go into the trash bin, and their days start with the update (a to-do you had moved may show up once). After an import the days start anew.

## Shop

- Healing potion (30 gold), repair kit (40 gold). Seasonal goods only from the merchant and at festivals (see Calendar).
- **Inventory (hero page):** the same items lie as one tile with a count (×5); every worn piece has its own tile. Tabs: all, gear, consumables, decor (remembered in the account). No limit.
- **Selling:** every piece that is not worn can be sold for gold: common 10, rare 25, epic 60, but never more than half of what the shop or the merchant asks (healing potion 10, repair kit 20). "Sell 1" takes the most worn spare; "All but 1" keeps one for the collection (a worn one, else the best spare). Selling the last piece of a kind asks first. Joker, half shield, jester and hourglass can be sold too. Found items stay in the logbook, so badges never go away. Sales are written into the chronicle.
- Your own rewards with your own price: "an episode of a series", "pizza" … Buying takes the gold and is written into the chronicle. A tap on a reward changes its name, price and note; one with a note shows a small sign that opens it.
- **How long until I can afford it:** under each reward the game says "≈ 5 days", "≈ 3 weeks" or "≈ 4 months". It measures how your gold really grew over the last 3 weeks (pause days included), so potions, small treats and deaths are in it. With fewer than 14 days known it says "rough", with fewer than 3 nothing; if your gold shrank over those weeks it says "not in sight at your pace". While you type a price, the same appears under the form.
- **Goal:** the target in front of a reward makes it the one you save for (tap again: no goal). It stands on top with a bar of your gold. The Android app shows it in its widget and tells you when the gold is there.
- **Debt:** taking back a check also takes back its gold, even if you spent it already. Gold can then go below 0, and the shop waits until you are out of debt. Otherwise check, spend, take back, check again would pay twice. A death halves your gold, but never a debt.

## Accounts

- Every account has its own game: hero, quests, boss, pet, items, chronicle.
- Roles: **user** plays, **tester** may also use the dev mode, **admin** may also manage accounts.
- Admins (in ⚙ Settings): create accounts, change roles, set a new password, delete an account. Each of these asks for the admin's own password, so a stolen login cookie alone can't take over accounts. Deleting removes the whole game too and cannot be undone. The **last admin** can neither be deleted nor lose the admin role, otherwise nobody could manage accounts any more.
- **Delete your own account** (⚙ → Account & backup): with your password and one last question, which also offers an export (e.g. to move to another server). It happens at once and for good: the account, the whole game, the Home Assistant token, the calendar link and the login on every device are gone. The last admin can't delete themselves (make another account admin first).
- Deleted means really deleted: the database overwrites deleted rows with zeros (`secure_delete`) and, after deleting an account, empties its write-ahead log (`kwesto.db-wal`), so nothing can be read from the files afterwards. A deleted account's id is never given to a new account, so the new one can't pass off the old one's backup files as its own. What the app can't reach: backups of the `data/` folder made by the server's operator, and the operator's log, which notes that account id N deleted itself (an admin's deletion notes the name).
- Everyone can change their own password (the current one is asked for). A new password, also one set by an admin, logs out all other devices of that account.
- **Logged-in devices** (⚙ → Account & backup): every login is listed with a rough device name guessed from the browser ("Firefox · Linux", can be renamed) and when it was last active (updated at most every 10 minutes). One device can be logged out without the password; "log out all other devices" needs it, so a stolen login cookie can't throw you out everywhere. A login lasts 90 days; logging out also ends it on the server, so a copied cookie stops working. Logins from before this list are kept (the device name appears with their next use). A Home Assistant token shows up in the list too, with when it was last used, and can be deleted there.
- Admins see in their account list when each account was last active (on any device). Unlike a login, this stays after logging out.
- After 5 wrong passwords in a row for one name from one address, that name is locked for 5 minutes there (even the right password waits). Guesses from somewhere else don't lock you out. A right password clears the count. Every wrong attempt also waits 1.5 seconds.
- **Two-factor login** (optional, ⚙ → Account & backup): with the password, scan the QR code (or type the key) into any authenticator app, then type its first 6-digit code; only then is it on. You get 10 recovery codes, shown once, each working once instead of a code (new ones with the password and a code; the old ones stop working). From then on the login asks for the code after the right password. 5 wrong codes in a row lock the code check for 5 minutes, from every address. While it is on, switching it off, new recovery codes and a new Home Assistant token need the password **and** a code (a recovery code works too), so a stolen login plus the password can't make a lasting way in. Lost the phone and the recovery codes? An admin can switch it off (with the admin's own password); your chronicle then says so and names the admin.
- **Open sign-up** (off by default): an admin switches it on in ⚙ accounts (with the own password). Then anyone who reaches the server can create a user account on the login page (or in the Android app) and is logged in at once. At most 10 tries per address and 50 from all addresses within an hour.
- The same holds where the password is asked again (import, Home Assistant token, calendar link, new password, deleting, logging out other devices, an admin's changes to accounts): 5 wrong ones in a row lock these actions for 5 minutes.
- New account names only use plain letters, digits and `_ . -`. Older accounts with other letters keep working.
- Account names cannot be changed (the name is the login and the link for Home Assistant, `KW_HA_USER`).
- **Home Assistant token:** everyone can make one token for their own account in ⚙ Settings (the password is asked for, so a stolen login cookie can't make itself a lasting way in). It is shown only once; the server keeps only a fingerprint (hash). A new token replaces the old one. A new password, deleting the token or deleting the account ends it. The list of logged-in devices shows when Home Assistant last used it (in your time zone), so you notice if someone else does. While Home Assistant can play your game, the edit form of a quest shows its id ("ID 42") at the top right: checking off by id is safer than by title.
- **Calendar link** (⚙ → Quests & lists): your deadlines in any calendar app that can subscribe to an address. Like the Home Assistant token it is made with the password, shown only once and kept only as a hash; a new link replaces the old one, and a new password, deleting the link or deleting the account ends it. ⚙ and the list of logged-in devices show when it was last fetched. Whoever has the link can read these entries, nothing else, and change nothing.
  - **In it:** milestones and deadlines of open projects and to-dos with a date (both on at first), pause days (off at first). All of them last the whole day, never mark you as busy and never ring: reminding is up to Kwesto. The days are the ones the game counts: a deadline moves with pause days, and a date you changed today shows at once.
  - **Gone from it:** what is done, let go or deleted, and milestones once their day is over. An open deadline that has passed stays on its day.
  - **Titles:** with names (then a project's entries also say how many tasks were done and when that was true), or neutral ("Kwesto: deadline"), for a calendar others can see.
  - **How fresh:** the calendar app decides how often it fetches; Kwesto suggests every 6 hours. Fetching never settles a day or starts a battle.
- On the very first start there is one account, `admin`, with the password from `KW_PASSWORD`. A game from before accounts existed belongs to it.
- Recommendation: use the admin account only to manage and test. Play with your own user account, so the dev tools never tempt you. The app is meant for people who struggle with discipline, so don't rely on it.

### Dev mode (testers and admins)

- Switched on in ⚙ Settings. From then on the account is a **test account for good** (badge TEST in the header). There is no way back, even if the role is taken away later.
- Tools: level +1 (like a real level up, with the find for a new highest level), +100 gold, full HP, give any item, call any random encounter right now, reset the game.
- Time travel: +1 hour, +1 day, to the next day change (the account's own hour), or a jump to a date and time to the minute (at most 400 days ahead), e.g. just before a reminder, a festival or 1 January. Only forward, otherwise settled days would count twice. Days you skip are settled as usual, missed quests included.
- Reset deletes the whole game of the account (quests, hero, items, chronicle) and sets the clock back to the real time. Name, password, language and the TEST badge stay.
- Every use of a tool lands in the chronicle (🧪).

## Statistics (📊)

The page only shows, it changes nothing in the game.

The page opens with an overview. Everything else is sorted into topics, one tap away.

**Overview**

- **Activity map:** one calendar year like on GitHub, one square per day (the first day of the week at the top); with more than one year you can choose. The shade counts stars: a done daily or to-do with its weight (★ = 1 to ★★★ = 3), a good habit with its weight for at most 3 taps a day (like its reward). Bad habits never count. A habit's plan counts once, as the tap it is. The four shades are cut at the quarters of your own active days in that year, so a small and a big quest list both show colour. Pause days are striped, today has a gold frame, days to come are outlines. Tapping a day tells its stars.
- **The pet tells a fact:** something nice about you, another one every day, the next one with a tap. Only facts with enough behind them (e.g. a quest done 10 times), and never about something missed.
- **Done of what was due:** the last 7 days, 30 days, 6 months, year or everything, up to **yesterday** (today is not settled yet). Shows the share of due quests done (weighted, pause days left out), stars, bosses defeated and active days. The change compares with the same number of days before, but only once that span lies completely after your first game day: empty days before you started are no "bad week".
- **Your journey** (from the 3rd settled day): your whole game as a land. The height is the share done over the last 7 days. The ground follows the season, the sky how it went. Signs stand at every 10th level, a flag at your best stretch, a tent at pauses of 3 days or more, a stone where you died. The strip below has every boss in the color of its medal, an outline for one that fled. Where two things would stand on each other, the less important one is left out. Once your game is longer than a year, the picture shows one calendar year and you can choose another one, or all of it at once; the days still to come this year are dark.

**Topics**

- **Quests:** every daily with the share done of its dates in the last 90 days and its last 14 dates one by one; habits with their streaks (bad ones with their clean streak ✨). A tap opens one quest: how often, since when, its last 26 weeks and its weekdays. The page asks about one daily that rarely fits (at least 10 dates, less than 60 % done) if it should have fewer days. One bar per week for the last 52 weeks (a week without settled days stays empty instead of 0 %), with lines for "the pet eats" and "the streak holds". The share done per weekday: the best one is only named among weekdays with at least 3 settled days, so one lucky Monday does not win. The stars of the last 30 days per label (a quest with two labels counts for both). Totals: dailies, to-dos, good habit taps, projects and quests ever created (deleted ones too). A "keep working on" daily is not counted as a done daily: its task counts already as a to-do.
- **Battles:** bosses defeated, all the damage you dealt, your hardest hit, and your **nemesis**: the quest that attacked you most often in the last 30 days (counted per quest, so a renamed quest stays one). The **boss wall** has a block per boss, a stack per month (the last 12), in the color of its medal; one that fled is an outline.
- **Hero:** records from the 7th day on (best day, best week, longest streak, hardest hit, fastest boss, longest life), a record set in the last 7 days says "new". The best week needs 4 days that counted. Then streak and lives, and your gold over time (known since v0.10; one year at a time like the journey) with what it went into.
- **Pet** (once hatched): how long you have been together, damage bitten, HP caught, meals (the animal friend's too), wishes, and who did how much of the damage.
- **Mood** (only with the mood logbook on): see there.
- **Logbooks:** every boss you met, every item you found and every random encounter you met, with the day of the first time. Tap a boss you met to read who it is. A beaten boss wears its best medal there, its story counts all of them. Used-up potions stay in. Not yet found: a black silhouette and "???", only the count ("3 / 5") gives away how many there are. Games from before the logbooks got them filled in from the chronicle, the bosses and the inventory; potions bought and used up before that are missing.

## Settings

- **Tour:** on a new account, the first visit of each page points at its main parts one after another. "Skip the tour" ends it for all pages; Help can show it again. Which pages were seen is saved in the account. Accounts from before the tour don't get it.
- Language: German or English. At first the app follows the browser language (English if it has no translation). Your choice is saved in your account and follows you to every device. Before logging in, the login page uses the browser language.
- The language changes only texts, never game values.
- **Day change:** the new game day starts between 0:00 and 6:00, 4:00 by default. Later is not offered, so there is always enough time to fight before the battle deadline (8:00 at the earliest).
- **Time zone:** the clock of your game. Empty = the server's clock (a container often runs on UTC, so set it there). All times in the game (day change, battle deadline, chronicle) follow it.
- Day change and time zone never move **today's game day**. At 2:00 a switch from 4:00 to 0:00 would jump into the next day (yesterday settled at once), the way back would bring a settled day back to tick or fight twice. So every change **counts from tomorrow**: it waits until the next game day has begun and the old and the new clock show the same day (in the example at 4:00). Also one that would keep today's day: a zone many hours behind, or a later day change, would otherwise stretch today on demand. Planned for tomorrow it is relief in advance, like a pause day. Picking the current values again cancels a waiting change.
- **Battle deadline:** fight yourself until a full hour from 8:00 to 23:00 on the day after, 12:00 by default. Every battle keeps the deadline it was set up with, so a change counts from the next battle (an open battle can't be stretched). 8:00 is always after the latest day change, 23:00 always before the next battle.
- **Difficulty:** counts from **tomorrow** (no switching to "easy" before a bad day). Picking today's level again cancels a planned change. Every battle keeps the difficulty of its own day.

  | | Boss damage on you | XP and gold | Extra |
  |---|---|---|---|
  | Easy | × 0.5 | × 0.75 | |
  | Normal | × 1 | × 1 | |
  | Hard | × 1.5 | × 1.25 | |
  | Hardcore | × 2 (a fully missed day kills) | × 1.5 | no healing on good days, 60 % instead of 30 % chance to lose an item when you die |

  Easier also pays less, so "easy" is never simply the smart choice. Pay covers quests, habits, streak and weekly goal bonuses and the boss reward. Taking a tick back happens on the same day, so it always takes back exactly what was given.
- **Week start:** Monday (default) or Sunday, for weekly goals, statistics and the order of the weekday buttons. A change counts from the **next week**, so the running week never changes. Monday and Sunday weeks never fit together, so the week in between is a **bridge week** once: 6 days (Monday to Saturday) when switching to Sunday, 8 days (Sunday to the next Sunday) when switching to Monday. It is a normal week for weekly goals; a goal can't need more days than the week has (6 of 6 in a 6-day week). You can switch back any time, even in the bridge week: that only plans the next bridge week. Statistics show older weeks the way weeks start now (only a picture, nothing is settled again).
- **Display** (saved in your account, the same on every device, no effect on the game): start page (where the game opens; a reload stays on the open tab), colors (Glut, the default for new accounts; Night, light, high contrast, forest, ocean, Ruby, Dungeon, Arcade, Handheld, Seal, Charcoal; or auto: follows the device's light/dark setting with light or Glut. The old Lava scheme became Glut; on a wide screen Handheld sits in a grey pocket console, not in the Android app), bars (like the scheme, bars, or symbols: a heart per 10 % life and a gem per 10 % XP; Ruby starts with symbols), text size, fewer animations, folded sidebar. Animations are also off when the system asks for less motion. The Android app colors its own screens (sign-in, About, crash report) in the same scheme. Settings made in a browser before they moved into the account are taken over once.
- **Ticked off offline** (Android app): a tick made without network is sent later and counts for the game day it was made on, up to 3 days back (for an outage day up to 7): XP, gold, streak bonus, that day's statistics, and a daily keeps its streak, also when several days in a row waited (if it was missed again after that day, the streak it has now stays; the late day only lengthens the run that ended there). If that day's battle was not touched yet, the boss loses the quest's attack and your budget grows, as if the tick had come on time. A later day on which it was missed keeps its attack. A battle already fought stays as it was. The app ends the day offline as well, so a tick after the day change counts for the new day. Only dailies and to-dos; a habit's plan and project tasks need network.
- **Tapped offline** (Android app, habit widget): a habit tap made without network counts the same way for its own game day, up to 3 days back (for an outage day up to 7), never on a pause day nor for today after the day was closed; sent twice, it counts once. Taking a tap back needs network and works only today. A good habit pays for that day (within the first 3 taps of that day) and counts for that week's goal while the week is not settled yet. Its first tap of that day also counts like tapped on time: the day's statistics follow, and while nobody touched that day's battle, your budget grows and the attack of the habit's plan leaves it. The habit's streak comes back, if every day since was tapped (otherwise the late day only lengthens the old run for the best streak). A bad habit counts in that day's taps and the weekly limit; its attacks go into that day's battle if nobody touched it yet, otherwise there is no attack. Its clean streak starts again after that day. Streaks that count weeks (weekly goal or limit) follow the week's own settlement only. Like the offline tick this rests on trust: the app could simply leave a bad tap out, so there is no point in hiding one. Ticks and taps still waiting when the game is replaced (import, new game) are dropped: they belong to the old game.
- **Vibration** (on by default, only shown on devices with a touchscreen that can vibrate): short patterns for a boss hit, a critical hit, a level up and a new badge. In the Android app the screen also stays on during a battle.
- **Battle sound** (off by default): for aiming without looking, e.g. with a screen reader. While the pointer is in the zone a tone sounds, higher towards the golden middle; outside it is quiet. Also in fights with travellers.
- **Notifications** (group of its own, saved in the account; only the Android app sends them): one switch per kind, the evening and morning hour. The **battle result** tells the numbers of an auto battle (damage dealt and taken, loot, level-up or what the death cost). The **week review** (off by default) comes on the first morning of a new week, not on a pause day: the finished week's rate and the change against the week before, quests ticked, bosses beaten and the streak. A boss beaten after the new week began counts for that one. The **lasting display** (off by default) shows **"right now"**: at most **9** open quests of today in four groups, in this order: **overdue** (a daily whose time has passed, then missed dailies that came back, to-dos and projects past their deadline, most days first; 3 places), **with a time** (dailies whose time comes within the next 3 hours, soonest first; 3), **due today** (to-dos and projects, and projects with a milestone today that still lacks tasks; 2), **any time** (dailies without a time; 1). A daily's time counts even if it doesn't notify. Places a group leaves free go to the others in this order, so a place is never lost. Later dailies only count in "+ n more", the next one is named. Never listed: habits, to-dos without a deadline, a project's tasks (the project stands for them). The battle waiting has its own line. With nothing left open it shows the day's numbers instead: quests done, XP and gold earned today by quests (ticks, streak bonus, good habits, weekly goal and project bonus, not the battle), good habit taps, the streak after today and whether the boss stays quiet tonight (only yes or no). A day closed with quests left shows the same numbers, without the celebration. **Highlight in the status bar** (off) shows only where the app can do it (Android 16).
- **Date and time:** dates like the language (the default), 11.12., 12/11 or 2026-12-11 (the only one with the year); times on a 24-hour clock (the default) or 12-hour clock with AM/PM, also in the hour choices for day change and battle deadline. Date fields in forms look the way the browser shows them.
- **Done quests** fold behind one line ("✓ 2 done", the default), stay in place, or move to the end of their list. Also in the view menu of the quest page (below). In the smart view they are never in place: they come last or fold. Folded, not hidden: a tick set by mistake can still be taken back.
- **Ask before deleting a quest** can be switched off. Deleting an account always asks.
- **Account:** ☰ menu on a phone, bottom of the sidebar on the desktop. The popup leads to the account settings and logs out. The picture is worked out from the name (same name, same picture), nothing is stored or sent for it.
- **View of the quest page:** the button with the two sliders next to "+ Quest" (also from ⚙ → Quests & lists) switches between **smart view** and lists (lists are the default) and between compact (one line per quest, everywhere) and normal, says where done quests go, and holds the order of the lists. Saved in the account, only the display changes.
  - **Smart view:** every open quest in one order, in groups: **overdue** (a daily whose time has passed, earliest first, then missed dailies that came back, to-dos and projects past their date, longest first), **up next** (a daily's time within the next 3 hours), **due today** (to-dos, projects, and projects with a milestone today that still lacks tasks), **still today** (dailies without a time, then later ones by time), **next 7 days** (by date, a project by its next milestone or deadline), **later or no date**. Equal ones: more stars first, then older first. The first groups are the same as in the app's "right now". Habits are never due: they stand as a narrow row of buttons on top. Dailies not due today are left out, done quests come last. On a closed or paused day no time presses. The order follows the clock while the page is open. From 720 px two boxes on top of each other: today, and what can wait. It has one filter of its own.
- **Order and filter** of each quest list (dailies, to-dos, habits, projects, a project's tasks) with the two buttons above it, saved in the account (the same on every device). Only the display changes.
  - **⇅ Sort** by importance, age, title, and where it fits urgency (to-dos by due date, projects by the next milestone or deadline, dailies: open ones due today first), streak (dailies, habits), progress (checklist, a project's tasks) or a daily's own time (earliest first; a time before the day change counts as that day's night, so 1:00 comes after 23:00). Tapping the chosen order again turns it round. Equal ones: important first, then older first. Quests without a date, checklist or time come last either way.
  - **Place of the list:** dailies, to-dos, projects and habits can swap places in the view menu (below). With a mouse also by dragging the grip that shows up next to ⇅, or with the arrow keys while the grip has the focus.
  - **⏷ Filter** by stars (★ / ★★ / ★★★), only with a checklist, only with a note, only overdue ones (where it fits). Dailies not due today are hidden until you switch them on there. A dot on ⏷ shows a changed filter, a line below the list how many it hides (a tap opens the filter). A quest found by the search is shown even when the filter hides it.
  - Until a list is changed, it keeps the order chosen before this setting existed (important first, oldest first or A–Z).
- **New quests start as** light, normal (the default) or important. Only the form's first choice, every quest can still get any weight.
- **Milestones of new projects** (1–12, default 1): likewise only the form's first value.
- **Own CSS:** your own style rules (up to 20 000 characters), saved in your account and put on after a tap on "Save CSS". A switch turns them off without losing them. They only change how the app looks for you, never the game, and never the login page. Page broken by a rule? Open the address with **#nocss** at the end, then fix or switch off the CSS. Comes along in a backup with settings. "Guides" next to "Save CSS" offers two: a guide for people who write CSS themselves, and a prompt for an AI (copied: paste it into an AI chat and add your wish).
- The settings page is sorted into topics, what you change most often first: look, quests & lists, game rules, language & time, notifications, the Android app (only inside it), account & backup, for tinkerers (own CSS, Home Assistant), testing & admin. A small line under each topic says what is set.
- **Search in the settings:** finds settings by name, by other words for them ("dark" finds the colors), by the choices in their lists and by topic; "ue" counts as "ü", and one typo in a longer word is forgiven. The results are the real switches, so you can change them right there.
- **Search in the help:** the same rules. It shows the lines with the word; a tap opens the topic at that line, "Search results" leads back.

## Backup (export and import)

- **Export** your own game as a file: the game only, or game + settings. Never in it: password, two-factor login, Home Assistant token, calendar link, login keys, the account name. After moving to another server, switch two-factor login on again there.
- **Import** replaces your whole game with the file's and asks for your password. Before that the app shows the backup's date and anything unusual.
- **Days since the backup count:** they are settled as usual on the next visit, with the quests of the backup. A backup can't bring back a lost fight or a death.
- **Signature:** the server signs every file (HMAC) for the account that exported it. Importing is always allowed. A changed file, a file from another server or from another account comes along in full, but the server can't check it. An honest move to another server needs no test badge. Such a file can't bring days or bosses dated from the import day on, nor dev mode time travel, and every running effect (a traveller's or the calendar's, like a harvest basket) lasts at most its normal length from the import day. A traveller whose stored offer the game can't use (no goods, a negative price) moves on, and such an effect ends. A test account's file stays a test account's file. Before importing, the app says which case it is: your own unchanged file, from this server but not unchanged from your account, or from another server (every file carries a short public mark of its server for this; older files without it can only say "changed or from another server"). After the import it also says whether the file was another account's.
- **Impossible numbers** are refused as a broken file: a number beyond ±1,000,000,000, a fraction where only whole numbers fit, a text where a number belongs, a day that is no date, an open battle with more than 1,000 turns left, a hero or pet below level 1 or above level 10,000, or with more XP than its next level needs (as levels needed before v0.10 for the hero, +50 per level, and before v0.14 for the pet, 100 × level, both counted up to level 100; the extra XP levels up at the next gain). Gold below 0 (a debt) is fine. Too much HP or too many project milestones are lowered to the limit, like a too long title is cut.
- **Settings** from a file go through the usual rules: difficulty from tomorrow, week start from next week, day change and time zone from tomorrow. A setting this server can't take (e.g. an unknown time zone) stays as it was, and a message names it.
- **Other versions:** every file carries a format number. Things this server doesn't know (items, bosses, pets, tables or fields from another version) are listed before the import and skipped; everything else is taken. Titles, notes, checklist items and rewards are cleaned like typed ones and cut to this version's length limits. Files older than the oldest format the server can still read are refused.
- **Age and trial run:** backups older than 400 days are refused (every day in between would be caught up), and so are files whose game runs ahead of today here (a later game day, last settled day or death; a test account's time travel comes along: its own clock counts for both limits and may run at most 10 years ahead). Phases (Schonzeit/Schwungzeit) that break the spacing or start ahead are dropped. Before your game is replaced, the server imports the file into a copy, catches up the days there, opens the page, the statistics and the app's widgets and lets an open battle run on its own; if any of that fails, the file is refused and your game stays as it was.

## Input limits

Every text is checked by the server, whatever the browser does. Too long is refused with a message, nothing is cut without a word.

| Field | At most |
|---|---|
| Quest title | 100 characters |
| Checklist item | 80 characters (30 items) |
| Quest note | 2000 characters, line breaks and spaces kept (tab = 4 spaces) |
| Reward | 60 characters, price 1 to 100,000 gold, note 2000 characters |
| Label | 20 characters (20 labels, 3 per quest) |
| Section | 40 characters (12 per project) |
| Look back | 500 characters per answer |
| Pet name | 30 characters |
| Account name | 30 characters, only `A-Z a-z 0-9 _ . -` (no look-alike letters from other alphabets) |
| Password | 8 to 256 characters |

Line breaks and tabs become one space. Invisible characters (e.g. direction markers that turn text around on screen) are removed; the joiners inside emoji stay.

## Known limits

- Whoever has access to the database can cheat. It's your own game.
- The browser reports the slider hit quality to the server. The server only checks that it lies between 0 and 1.
- No push notifications from the web page itself (no push service needed). Reminders come from the Android app (see Settings, Notifications) or via Home Assistant (see `docs/home-assistant.md`). For each open project it gets the next milestone (the deadline being the last one) with the days left and the tasks still missing as of today, the deadline and the open tasks past it: game days (day change hour, pause days) as in the app, only titles and numbers, never notes. Finished projects leave the next day; deleted ones never show.
