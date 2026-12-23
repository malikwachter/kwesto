// Kwesto – the interface: the quest list. Dailies, to-dos, habits and projects,
// their order and filter, checklist, note, search and the week preview.

let projectOpen = null;   // id of the project whose own view is shown instead of the quest list

function drawQuests() {
  const shown = projectOpen && byId(S.quests, projectOpen);
  if (shown) return drawProject(shown);
  projectOpen = null;   // finished (gone the next day) or deleted: back to the list
  const b = S.boss;
  const daysLeft = Math.round((new Date(b.end_day) - new Date(S.today)) / 864e5) + 1;
  const dailies = S.quests.filter((q) => q.kind === "daily");
  const todos = S.quests.filter((q) => q.kind === "todo" && !q.project_id);   // a project's tasks are in its view
  const habits = S.quests.filter((q) => q.kind === "habit");
  const projects = S.quests.filter((q) => q.kind === "project");
  // What the boss says: a battle waits / the day is closed / quests still open that would attack tonight / all done / nothing due
  // today. The server counts them like the battle does (to-dos due today too), the same number as the app's widget.
  // An answer from an older server (or stored offline by one) has no boss_threat: then count the dailies here as
  // before, so the boss never calls a day with open quests "free".
  // Dailies due today and to-dos due today or overdue (project tasks too), like the battle.
  const dueNow = S.quests.filter((q) => q.kind === "daily" ? q.due_today : q.kind === "todo" && q.due && q.due <= S.today);
  const oldOpen = dueNow.filter((q) => !q.done).length;
  const threat = S.boss_threat || { open: oldOpen, due: dueNow.length };
  const openToday = threat.open;
  // A closed day is settled: nothing open any more, but it was no free day either.
  const bossSays = S.battle_open ? "battle" : S.closed ? "closed" : S.trial_today ? "trial" : openToday === 1 ? "open_one" : openToday ? "open"
    : threat.due ? "done" : "free";
  const card = (name, title, inside) => `<div class="card" data-list-card="${name}" ${name === "daily" ? 'data-tour="lists"' : ""}>
      ${listHead(name, title)}
      ${inside}
    </div>`;
  const cards = {
    daily: card("daily", t("quests.dailies"), questList("daily", dailies, t("quests.no_dailies"))),
    todo: card("todo", t("quests.todos"), questList("todo", todos, t("quests.nothing_open"))),
    project: projects.length ? card("project", t("quests.projects"), questList("project", projects, "", (p) => projectCard(p, "open-project"))) : "",
    habit: card("habit", t("quests.habits"), habitList(habits)),
  };
  // Both stand twice on the page: among the tools below the boss, where that is a column of its own, and in
  // a bar that stays in view on everything narrower. The style sheet hides one of the two (pages.css).
  const addButton = `<button class="btn gold day-add" data-action="new">${t("quests.add")}</button>`;
  // A phone shows only the moon, so what it means is in the label. Not "disabled" when there is nothing to
  // close: a tap then says why (paused, already closed).
  const closeText = S.pause_today ? t("quests.paused")   // ticks still count, but pay nothing
    : S.closed ? t("quests.day_closed", { hour: S.day_change_hour }) : t("quests.close_day");
  const off = S.pause_today || S.closed;
  const closeButton = `<button class="btn grey day-close ${off ? "off" : ""}" data-action="${off ? "close-day-off" : "close-day"}" ${off ? 'aria-disabled="true"' : ""}
    title="${esc(closeText)}" aria-label="${esc(closeText)}">${icon("end_day")}<span> ${esc(closeText)}</span></button>`;
  $("#page-quests").innerHTML = `
    ${S.battle_open ? `<div class="battle-call wide"><strong>${esc(t("quests.battle_waiting"))}</strong>
        <div class="muted" style="color:inherit">${t("quests.battle_deadline", { date: fmtDate(S.battle_deadline), time: fmtTime(S.battle_deadline) })}</div>
        <button class="btn" data-action="battle">${t("quests.to_battle")}</button></div>` : ""}
    ${suggestionCard()}
    ${encounterEffects(calendarCards())}
    <div class="boss-side wide">
      <div class="card boss-card">
        ${sprite(b.image, 4)}
        <h2>${esc(t("boss." + b.key))}</h2>
        ${bar(b.hp, b.hp_max, "boss", `${b.hp}/${b.hp_max}`)}
        <span class="muted">${t("boss.flees_in", { days: daysLeft })}</span>
        ${say(t("boss." + b.key), "boss.say_" + bossSays, { n: openToday })}
      </div>
      <div class="row quest-tools">
        <div class="add-line">${addButton}${viewButton()}</div>
        <button class="btn" data-action="week">${esc(t("week.open"))}</button>
        <button class="btn" data-action="search">${esc(t("search.open"))}</button>
        ${closeButton}
      </div>
    </div>
    ${prefs.smart ? smartCards() : listOrder().map((name) => cards[name]).join("")}
    <div class="row wide day-bar">${addButton}${viewButton()}${closeButton}</div>`;
  swallowLater();
}

// The date line of a to-do or project: overdue, due today (the server decides both) or just the date.
const dueText = (q, date) => q.overdue ? t("quest.overdue_since", { date: fmtDate(date) })
  : q.due_is_today ? t("quest.due_today") : t("quest.due", { date: fmtDate(date) });

// The project's raid boss in its view: HP = stars of the open tasks (the server counts them).
// Only a picture, it does no damage. It twitches once when its HP went down since the last drawing.
const raidSeen = {};   // project id → HP last drawn
function raidBoss(p) {
  const { hp, hp_max } = p.raid;
  const state = hp_max && !hp ? "defeated" : hp < (raidSeen[p.id] ?? hp) ? "hit" : "";
  raidSeen[p.id] = hp;
  // A project without tasks shows a full boss: nothing is won yet
  return `<div class="raid ${state}">${sprite("raid_fort", 4, state === "defeated" ? "dim" : "")}
    ${hp_max ? bar(hp, hp_max, "raid", `HP ${hp}/${hp_max}`) : bar(1, 1, "raid")}</div>`;
}

// A project as a card with its progress. In the list a tap opens its view, in its view the edit form
// (there the raid boss takes the place of the progress bar; a server older than the page sends no
// `raid`, then the plain bar stays).
function projectCard(p, action) {
  const parts = [t("project.tasks", p.tasks)];
  parts.push(p.deadline ? dueText(p, p.deadline) : t("project.no_deadline"));
  const m = p.milestone;   // the next milestone before the deadline, with what is still missing for it
  if (m) parts.push(t(m.missing ? "project.milestone" : "project.milestone_met", { ...m, date: fmtDate(m.day) }));
  if (p.factor !== 1) parts.push(t("project.factor", { factor: p.factor }));   // early boost or delay penalty
  if (p.pending) parts.push(t("quest.pending", { changes: pendingText(p.pending) }));
  const classes = ["quest", "project", "stacked", p.done && "done", p.overdue && "overdue", p.due_is_today && "due-today"].filter(Boolean).join(" ");
  return `<div class="${classes}" data-action="${action}" data-id="${p.id}">
    <div class="title">${esc(p.title)}</div>${stamp(p)}
    ${action === "edit" && p.raid ? raidBoss(p) : bar(p.tasks.done, p.tasks.total || 1, "", `${p.tasks.done}/${p.tasks.total}`)}
    <div class="note-line">
      <div class="meta">${stars(p.weight)} ${parts.map((x) => `<span>${esc(x)}</span>`).join(" · ")}${withTags(p)}</div>
      ${noteButton(p)}
    </div>
  </div>`;
}

// The project's own view, in place of the quest list: its card, its tasks, a button for a new task
// and one for its "keep working on" daily (only one per project, not for a finished one).
function drawProject(p) {
  const tasks = S.quests.filter((q) => q.project_id === p.id && q.kind === "todo");
  $("#page-quests").innerHTML = `
    <div class="row wide"><button class="btn grey" data-action="close-project">${esc(t("project.back"))}</button></div>
    <div class="card wide">${projectCard(p, "edit")}</div>
    <div class="card wide">
      ${listHead("task", t("list.tasks"))}
      ${questList("task", tasks, t("project.no_tasks"))}
      <div class="row">
        <button class="btn gold" data-action="new-task" ${p.done && S.closed ? "disabled" : ""}>${t("project.add_task")}</button>
        ${p.has_work || p.done ? "" : `<button class="btn" data-action="new-work">${esc(t("work.add"))}</button>`}
      </div>
    </div>`;
}

// A project's "keep working on" daily (a daily with project_id) shows its project's title.
const isWork = (q) => q.kind === "daily" && !!q.project_id;
const questTitle = (q) => isWork(q) ? t("work.title", { title: q.title }) : q.title;

// Done quests as chosen in ⚙: where they are ("normal"), at the end ("end") or folded behind
// one line ("fold"). Folded, not hidden: a tick set by mistake can still be taken back.
// `row` draws one entry: a quest row by default, the project list passes its cards.
function questList(name, all, empty, row = questRow) {
  if (prefs.compact) row = row === questRow ? compactQuest : compactProject;
  const { list, hidden } = viewList(name, all);
  const more = hiddenLine(name, hidden);
  const open = list.filter((q) => !q.done);
  const done = list.filter((q) => q.done);
  if (!list.length) return hidden ? more : `<p class="muted list-empty">${empty}</p>`;
  row = laterRow(name, row);
  if (prefs.done === "normal") return list.map(row).join("") + more;
  if (prefs.done === "end" || !done.length) return [...open, ...done].map(row).join("") + more;
  return open.map(row).join("") + `<details class="done-fold" ${doneOpen ? "open" : ""}>
    <summary>${esc(t("quests.done_folded", { count: done.length }))}</summary>${done.map(row).join("")}</details>` + more;
}

// Habits are tapped, never "done" for good: no folding, just order and filter.
function habitList(all) {
  const { list, hidden } = viewList("habit", all);
  if (!list.length && !hidden) return `<p class="muted list-empty">${t("quests.no_habits")}</p>`;
  return list.map(prefs.compact ? compactHabit : habitRow).join("") + hiddenLine("habit", hidden);
}

// ------------------------------------------------------------------ A new daily that isn't due today
// It shows in its place like an active one, with "Saved for tomorrow" on it, then a clock swallows it and
// the quests below move up. After that the list's filter decides, as for every daily not due today: with
// "also show dailies not due today" on it stays, greyed, and there is no clock.
const LATER_HOLD = 3000, LATER_CLOCK = 1100;   // ms: the message, then the clock (the times in style.css)
const LATER_CLOSE = 720, LATER_STEPS = 8, LATER_BLOCK = 10;   // the circle: ms, pictures, px per block of its edge
const laterShow = new Map();   // quest id → { day, since }
const isCalm = () => document.documentElement.classList.contains("calm") || matchMedia("(prefers-reduced-motion: reduce)").matches;

function showLater(ids, day) {
  if (!day) return;
  const shown = ids.filter((id) => S.quests.some((q) => q.id === id));
  shown.forEach((id) => laterShow.set(id, { day, since: performance.now() }));
  drawQuests();
  document.querySelector("#page-quests .later")?.scrollIntoView({ block: "nearest" });
  const stay = document.querySelector("#page-quests .later.stays");
  setTimeout(() => {
    shown.forEach((id) => laterShow.delete(id));
    if (S) drawQuestsSliding();
  }, LATER_HOLD + (stay || isCalm() ? 0 : LATER_CLOCK));
}

// Draws the message and the clock over such a row. The list may be drawn again meanwhile: the animation
// then goes on where it was, because it starts --late in the past.
const laterRow = (name, row) => (q) => {
  const later = laterShow.get(q.id);
  if (!later) return row(q);
  const text = later.day === tomorrow() ? t("later.tomorrow") : t("later.date", { date: fmtDate(later.day) });
  return `<div class="later ${passesFilter(name, listView(name), q) ? "stays" : ""}" style="--late:-${Math.round(performance.now() - later.since)}ms">
    ${row(q)}<span class="later-msg" role="status">${esc(text)}</span><span class="later-clock">${icon("clock", 5)}</span></div>`;
};

// A circle around the middle of a w × h box, drawn in blocks like a pixel image, as a clip-path.
function blockCircle(w, h, radius) {
  const b = LATER_BLOCK, cx = Math.round(w / 2), cy = Math.round(h / 2), right = [], left = [];
  for (let row = -Math.ceil(radius / b); row < Math.ceil(radius / b); row++) {
    const y = (row + .5) * b;   // the middle of this row of blocks
    const half = Math.round(Math.sqrt(Math.max(0, radius * radius - y * y)) / b) * b;
    if (!half) continue;
    right.push([cx + half, cy + row * b], [cx + half, cy + (row + 1) * b]);
    left.push([cx - half, cy + row * b], [cx - half, cy + (row + 1) * b]);
  }
  const points = [...right, ...left.reverse()];
  return points.length ? `polygon(${points.map(([x, y]) => `${x}px ${y}px`).join(", ")})` : "polygon(0 0, 0 0, 0 0)";
}

// Closes the block circle over the rows that wait for their clock. In JS, not CSS: the blocks need the row's size.
// "step-end" holds every picture until the next one, nothing glides.
function swallowLater() {
  if (isCalm()) return;
  document.querySelectorAll("#page-quests .later:not(.stays) > .quest").forEach((el) => {
    const w = el.offsetWidth, h = el.offsetHeight, from = Math.hypot(w, h) / 2;
    const frames = Array.from({ length: LATER_STEPS + 1 }, (_, i) =>
      ({ clipPath: i ? blockCircle(w, h, from * (1 - i / LATER_STEPS)) : "none", easing: "step-end" }));
    const since = performance.now() - laterShow.get(Number(el.dataset.id)).since;
    el.animate(frames, { delay: LATER_HOLD - since, duration: LATER_CLOSE, fill: "forwards" });
  });
}

// Draws the quests anew and lets everything that moved up slide there from its old place.
function drawQuestsSliding() {
  const page = $("#page-quests"), top = (el) => el.getBoundingClientRect().top;
  const rows = () => [...page.querySelectorAll(".quest[data-id]")];
  const cardsBefore = [...page.children].map(top), before = new Map(rows().map((el) => [el.dataset.id, top(el)]));
  drawQuests();
  if (isCalm()) return;
  const cards = [...page.children], moves = [];
  const cardMove = new Map(cards.map((el, i) => [el, cards.length === cardsBefore.length ? cardsBefore[i] - top(el) : 0]));
  cardMove.forEach((by, el) => moves.push([el, by]));
  rows().forEach((el) => {   // a row moves with its card, so only the rest is its own way
    if (before.has(el.dataset.id)) moves.push([el, before.get(el.dataset.id) - top(el) - (cardMove.get(cards.find((c) => c.contains(el))) || 0)]);
  });
  moves.filter(([, by]) => Math.abs(by) > 1).forEach(([el, by]) =>
    el.animate([{ transform: `translateY(${by}px)` }, { transform: "none" }], { duration: 250, easing: "ease-out" }));
}

// ------------------------------------------------------------------ Order and filter of the lists
// Every list (dailies, to-dos, habits, projects, a project's tasks) has its own order and filter,
// saved in the account (prefs.lists, checked by LISTS in prefs.py), so phone and desktop show the same.
// Until a list is changed it starts from the old single order setting (prefs.sort).
let revealId = null;   // the search's target is shown even when the filter would hide it

function listView(name) {
  const old = LIST_SORTS[name].includes(prefs.sort) ? prefs.sort : "weight";
  // labels came later (v0.12): a view saved before has none
  return { labels: [], ...(prefs.lists?.[name] || { sort: old, rev: false, stars: [1, 2, 3], today: false, only: [] }) };
}
// Label ids of a deleted label stay in a saved view until it is changed again: they filter nothing.
const viewLabels = (v) => v.labels.filter((id) => id === 0 || labelOf(id));
const filterChanged = (name, v) => v.stars.length < 3 || v.only.length > 0 || (name === "daily" && v.today)
  || viewLabels(v).length > 0;

// The value a quest is ordered by; null = it has none (no date, no checklist) and goes last either way.
function sortValue(name, sort, q) {
  if (sort === "weight") return q.weight;
  if (sort === "created") return q.id;   // ids grow with every new quest
  if (sort === "title") return q.title;
  if (sort === "streak") return q.streak || 0;
  if (sort === "time") {
    // A daily's own time, in minutes from the day change: with the new day at 4:00, 1:00 is that day's
    // night and comes after 23:00, like in the reminders. No time: last.
    if (!q.remind_time) return null;
    const [h, m] = q.remind_time.split(":").map(Number);
    return (h < S.account.day_change_hour ? h + 24 : h) * 60 + m;
  }
  if (sort === "urgency") {
    if (name === "daily") return q.due_today || laterShow.has(q.id) ? (q.done ? 1 : 0) : q.starts_later ? 3 : 2;   // open today first
    if (name === "project") return q.milestone?.day || q.deadline || null;   // the next check day
    return q.due || null;
  }
  if (name === "project") return q.tasks.total ? q.tasks.done / q.tasks.total : null;   // progress
  return q.checklist.length ? q.checklist.filter((i) => i.done).length / q.checklist.length : null;
}

const keepQuest = (name, v, q) => q.id === revealId || laterShow.has(q.id) || passesFilter(name, v, q);
function passesFilter(name, v, q) {
  if (!v.stars.includes(q.weight)) return false;
  if (q.kind === "daily" && !q.due_today && !(name === "daily" && v.today)) return false;   // the smart view has none of them
  const labels = viewLabels(v);   // one of them is enough; 0 = a quest without any label
  const own = questLabels(q).map((l) => l.id);
  if (labels.length && !labels.some((id) => id === 0 ? !own.length : own.includes(id))) return false;
  return v.only.every((o) => o === "checklist" ? q.checklist.length > 0 : o === "note" ? !!q.note : q.overdue);
}

function viewList(name, all) {
  const v = listView(name);
  const list = all.filter((q) => keepQuest(name, v, q));
  const turn = (SORT_DOWN.includes(v.sort) ? -1 : 1) * (v.rev ? -1 : 1);
  list.sort((a, b) => {
    const x = sortValue(name, v.sort, a), y = sortValue(name, v.sort, b);
    if (x === null || y === null) {
      if (x !== y) return x === null ? 1 : -1;
    } else {
      const c = typeof x === "string" ? x.localeCompare(y, LANG, { sensitivity: "base" }) : x - y;
      if (c) return c * turn;
    }
    return b.weight - a.weight || a.id - b.id;   // equal: important first, then older first
  });
  return { list, hidden: all.length - list.length };
}

function listHead(name, title) {
  const v = listView(name);
  return `<div class="list-head"><h2>${title}</h2>
    <span class="list-tools">
      ${gripButton(name, title)}
      ${name === "smart" ? "" : `<button type="button" class="tool-btn" data-action="list-sort" data-list="${name}" title="${t("list.sort")}" aria-label="${t("list.sort")}">${icon("sort")}</button>`}
      <button type="button" class="tool-btn ${filterChanged(name, v) ? "active" : ""}" data-action="list-filter" data-list="${name}" title="${t("list.filter")}" aria-label="${t("list.filter")}">${icon("filter")}</button>
    </span></div>`;
}

const hiddenLine = (name, n) => n
  ? `<button type="button" class="hidden-line" data-action="list-filter" data-list="${name}">${t("list.hidden", { n })}</button>` : "";

// The small menu of ⇅, ⏷ and the view button. It stays open while choosing; a tap outside or Esc closes it.
let listMenu = null;   // { name, kind: "sort" | "filter" | "view", at: where its button is }
function openListMenu(button, kind) {
  listMenu = { name: button.dataset.list, kind, at: button.getBoundingClientRect() };
  drawListMenu();
  $("#list-menu").showModal();
  placeListMenu();
}

// Below its button, or above it when there is no room (the view button of the bar at the bottom)
function placeListMenu() {
  const box = $("#list-menu"), r = listMenu.at, height = box.offsetHeight;
  const below = r.bottom + 6 + height <= innerHeight - 8, above = r.top - 6 - height;
  box.style.left = Math.max(8, Math.min(innerWidth - box.offsetWidth - 8, r.right - box.offsetWidth)) + "px";
  box.style.top = (below ? r.bottom + 6 : above >= 8 ? above : Math.max(8, innerHeight - height - 8)) + "px";
}

function drawListMenu() {
  const { name, kind } = listMenu;
  if (kind === "view") {
    $("#list-menu-body").innerHTML = viewMenu();
    if ($("#list-menu").open) placeListMenu();   // it got higher or lower
    return;
  }
  const v = listView(name);
  const body = kind === "sort"
    ? `<h3>${t("list.sort")}</h3>
      ${LIST_SORTS[name].map((s) => `<button type="button" class="menu-item ${s === v.sort ? "active" : ""}" data-action="list-sort-pick" data-sort="${s}">
        <span>${t("sort." + s)}</span>${s === v.sort ? `<small>${t(`sort.${s}_${v.rev ? 1 : 0}`)} ${icon(v.rev ? "up" : "down")}</small>` : ""}</button>`).join("")}
      <p class="muted">${t("list.sort_hint")}</p>`
    : `<h3>${t("list.filter")}</h3>
      <div class="choice small">${[1, 2, 3].map((w) => `<label><input type="checkbox" data-list-star="${w}" ${v.stars.includes(w) ? "checked" : ""}><span>${icon("star").repeat(w)}</span></label>`).join("")}</div>
      ${name === "daily" ? `<label class="check-line"><input type="checkbox" data-list-today ${v.today ? "checked" : ""}> ${t("list.today")}</label>` : ""}
      ${LIST_ONLY[name].map((o) => `<label class="check-line"><input type="checkbox" data-list-only="${o}" ${v.only.includes(o) ? "checked" : ""}> ${t("list.only_" + o)}</label>`).join("")}
      ${S.labels?.length ? `<h3>${t("list.labels")}</h3>
        ${[...S.labels, null].map((l) => `<label class="check-line"><input type="checkbox" data-list-label="${l ? l.id : 0}" ${viewLabels(v).includes(l ? l.id : 0) ? "checked" : ""}> ${l ? labelTag(l) : t("list.no_label")}</label>`).join("")}` : ""}
      <button type="button" class="btn small grey" data-action="list-reset" ${filterChanged(name, v) ? "" : "disabled"}>${t("list.reset")}</button>`;
  $("#list-menu-body").innerHTML = body;
}

// Saves one list's view (the server keeps the others) and redraws the list and the open menu.
function setListView(name, view) {
  prefs.lists = { ...listViews(), [name]: view };
  cachePrefs();
  drawQuests();
  if (listMenu) drawListMenu();
  api("/api/settings", { prefs: { lists: { [name]: view } } }).catch((err) => toast(err.message, "error"));
}
const listViews = () => Object.fromEntries(Object.keys(LIST_SORTS).map((n) => [n, listView(n)]));

$("#list-menu").addEventListener("click", (e) => { if (e.target === e.currentTarget) e.currentTarget.close(); });   // tap beside it
$("#list-menu").addEventListener("close", () => (listMenu = null));
$("#list-menu").addEventListener("change", (e) => {
  const d = e.target.dataset;
  if (d.view) return changeView(d.view, e.target.value === "true");
  const { name } = listMenu, v = listView(name);
  if (d.listStar) {
    const w = Number(d.listStar);
    setListView(name, { ...v, stars: e.target.checked ? [...v.stars, w].sort() : v.stars.filter((x) => x !== w) });
  } else if ("listToday" in d) setListView(name, { ...v, today: e.target.checked });
  else if (d.listLabel) {
    const id = Number(d.listLabel), labels = viewLabels(v);
    setListView(name, { ...v, labels: e.target.checked ? [...labels, id] : labels.filter((x) => x !== id) });
  } else if (d.listOnly) {
    setListView(name, { ...v, only: e.target.checked ? [...v.only, d.listOnly] : v.only.filter((x) => x !== d.listOnly) });
  }
});

// The tilted "DONE" stamp of the Siegel scheme. Always in the page, the CSS shows it only there.
const stamp = (q) => q.done ? `<span class="stamp">${t("quest.stamp")}</span>` : "";

// Ticks the Android app keeps while there is no network (quest id -> its game day). It sends them later and
// they count for that day (game.check_late); until the app reports them sent they show "waiting for sync".
const waitingSync = new Map();

// Ticking a quest. Inside an app that can queue (kwestoApp.offline_queue) a tick that finds no network goes
// to the app instead of failing. Taking a tick back needs network: it shows the normal error.
async function checkQuest(id) {
  const q = byId(S.quests, id);
  if (q.done || APP?.offline_queue !== true) return run(`/api/quests/${id}/check`);
  if (waitingSync.has(q.id)) return;
  try {
    const r = await api(`/api/quests/${id}/check`, {});
    showMessages(r.messages || []);
    await load();
  } catch (e) {
    // fetch throws a TypeError only when no answer came at all; an answer with an error is a real refusal.
    if (!(e instanceof TypeError)) return toast(e.message, "error");
    waitingSync.set(q.id, S.today);
    tellApp({ type: "queue-check", id: q.id, day: S.today });
    drawQuests();
  }
}

// The app's answer once a queued tick was sent: { id, day, ok, error, params }. Then the page loads again.
globalThis.kwestoQueueDone = (r) => {
  if (!r || !waitingSync.has(r.id)) return;
  waitingSync.delete(r.id);
  if (!r.ok && r.error) toast(t(r.error, r.params), "error");
  load().catch(() => { if (S) drawQuests(); });   // still no network: at least the mark goes
};

// After each page load the app hands over the ticks it still keeps: [{id, day}, …]. waitingSync lives only
// in this page, so without this the marks would be gone after a reload while the ticks still wait.
// Calling it again with the same list changes nothing; before the first state the next draw shows them.
globalThis.kwestoQueueWaiting = (list) => {
  if (!Array.isArray(list)) return;
  list.forEach((w) => {
    if (Number.isInteger(w?.id) && typeof w.day === "string") waitingSync.set(w.id, w.day);
  });
  if (S) drawQuests();
};

const questClasses = (q) => ["quest", q.done && "done", !q.due_today && !laterShow.has(q.id) && "not-today", q.overdue && "overdue", q.due_is_today && "due-today"].filter(Boolean).join(" ");
const withTags = (q) => q.labels?.length && questLabels(q).length ? ` · <span class="labels">${labelTags(q)}</span>` : "";

// The check box. A "keep working on" daily ticks itself with the project's tasks: its box leads to the project instead.
function questBox(q) {
  const waiting = waitingSync.has(q.id);
  return isWork(q)
    ? `<button class="check linked" data-action="open-project" data-id="${q.project_id}" title="${t("work.open")}">${q.done ? icon("tick") : ""}</button>`
    // A toggle button named after its quest: a screen reader says "Laundry, pressed"
    : `<button class="check${waiting ? " waiting" : ""}" data-action="check" data-id="${q.id}" aria-label="${esc(questTitle(q))}" aria-pressed="${!!(q.done || waiting)}" ${tickLocked(q) ? "disabled" : ""}>${q.done || waiting ? icon("tick") : ""}</button>`;
}

function questRow(q) {
  const classes = questClasses(q);
  // The info as separate pieces: each one stays together, a line only breaks between them (CSS .meta > span).
  const parts = [];
  if (q.kind === "daily") {
    if (q.starts_later) parts.push(t("quest.from", { date: fmtDate(q.start_day) }));
    if (q.catch_up_open) {   // missed and back again: since when, and when it comes anyway
      parts.push(t("quest.open_since", { date: fmtDate(q.catch_up_open.since) }));
      if (q.catch_up_open.next) parts.push(t("quest.again", { date: fmtDate(q.catch_up_open.next) }));
    } else parts.push(rhythmText(q.rhythm_parts));
    if (q.remind_time) parts.push(t("quest.remind_at", { time: fmtHour(Number(q.remind_time.slice(0, 2)), q.remind_time.slice(3)) }));
  } else if (!q.project_id) {   // a project's task has no date of its own, the project's deadline counts
    parts.push(q.due ? dueText(q, q.due) : t("quest.no_date"));
  }
  if (q.source === "ha") parts.push("HA");
  if (q.habit_id) parts.push(t("quest.plan_of"));   // a habit's plan: checking it taps the habit
  if (isWork(q)) parts.push(t("work.of"));   // ticks itself with the project's tasks
  if (q.kind === "daily" && q.streak > 0) parts.push(t("quest.streak", { days: q.streak }));
  if (q.pending) parts.push(t("quest.pending", { changes: pendingText(q.pending) }));
  if (waitingSync.has(q.id)) parts.push(t("quest.waiting_sync"));
  const meta = stars(q.weight) + " " + parts.map((p) => `<span>${esc(p)}</span>`).join(" · ") + withTags(q);
  const box = questBox(q);
  // Title on its own line across the full width, so long titles don't get squeezed by the buttons.
  // A click anywhere on the card opens the edit form; check box and clipboard have their own
  // data-action and win, because the click handler looks for the closest one (see below).
  return `<div class="${classes} stacked" data-action="edit" data-id="${q.id}" title="${t("quest.edit")}" tabindex="0">
    <div class="title">${esc(questTitle(q))}</div>${stamp(q)}
    <div class="quest-line">
      ${box}
      <div class="meta">${meta}</div>
      ${noteButton(q)}
      ${q.checklist.length ? checklistButton(q) : ""}
      ${q.catch_up_open && !q.done && !S.closed ? `<button type="button" class="btn small grey" data-action="let-go" data-id="${q.id}">${t("quest.let_go")}</button>` : ""}
    </div>
  </div>`;
}

// ------------------------------------------------------------------ Letting go of a missed daily
async function letGo(q) {
  if (prefs.confirm_delete && !await ask(t("confirm.let_go", { title: q.title }))) return;
  try {
    await api(`/api/quests/${q.id}/let-go`, {});
  } catch (e) { return toast(e.message, "error"); }
  dialog.close();
  const row = $(`#page-quests .quest[data-id="${q.id}"]`);
  if (row && !isCalm()) {
    await trapdoor(row);
    // The rest of the list slides up first; the new state from the server redraws it right after.
    const now = byId(S.quests, q.id);
    if (now) Object.assign(now, { catch_up_open: null, due_today: false, overdue: false });
    drawQuestsSliding();
    await new Promise((done) => setTimeout(done, 250));
  }
  await load().catch((e) => toast(e.message, "error"));
}

// A hole opens under the row, the row hops once and drops in, the hole closes. In visible steps of whole
// blocks (4 px), like the pixel images. What is below the row's old bottom edge is cut off: it is in the hole.
const TRAP_MS = 1100, TRAP_STEPS = 14, TRAP_BLOCK = 4;
function trapdoor(row) {
  const w = row.offsetWidth, h = row.offsetHeight, snap = (n) => Math.round(n / TRAP_BLOCK) * TRAP_BLOCK;
  const hole = document.createElement("div");
  hole.className = "trap-hole";
  hole.innerHTML = [.62, .84, .96, 1, .96, .84, .62].map((part) => `<i style="width:${snap(w * part / 2) * 2}px"></i>`).join("");
  row.after(hole);
  hole.style.top = `${row.offsetTop + h - 14}px`;
  hole.style.left = `${row.offsetLeft}px`;
  hole.style.width = `${w}px`;
  row.classList.add("falling");
  const play = (el, picture) => el.animate(Array.from({ length: TRAP_STEPS + 1 }, (_, i) =>
    ({ ...picture(Math.min(i, TRAP_STEPS - 1)), easing: "step-end" })), { duration: TRAP_MS, fill: "forwards" });
  const open = [.2, .6, 1, 1, 1, 1, 1, 1, 1, 1, .7, .3, 0, 0];
  play(hole, (i) => ({ transform: `scaleX(${open[i]})` }));
  return play(row, (i) => {
    const down = i < 3 ? 0 : i === 3 ? -8 : Math.min(h, snap((i - 3) ** 2 * Math.max(5, h / 30)));
    return { transform: `translateY(${down}px)`, clipPath: `inset(-4px -4px ${down > 0 ? down : -4}px -4px)`, opacity: down >= h ? 0 : 1 };
  }).finished.finally(() => hole.remove());
}

// A habit looks like a quest card, but instead of a check box it has a tap button (+ or −)
// that can be pressed several times a day, and a small ↶ to take one tap back.
// Good habits turn green once tapped, bad ones red. No line through the title: you may tap again.
// A bad habit with a weekly limit turns red only above it: free taps attack nobody.
// Card and compact row share the color class and the tap button.
function habitClasses(q) {
  const free = q.bad && q.week_goal && q.week_days <= q.week_goal;
  return ["quest", q.taps && !free && (q.bad ? "slipped" : "tapped")].filter(Boolean).join(" ");
}
// After "close day" today's taps are fixed (like dailies).
const habitBox = (q) =>
  `<button class="check" data-action="tap" data-id="${q.id}" title="${t("quest.tap")}" ${S.closed ? "disabled" : ""}>${q.bad ? "−" : "+"}</button>`;

function habitRow(q) {
  const classes = habitClasses(q) + " stacked";
  const parts = [t(q.bad ? "habit.bad" : "habit.good")];
  if (q.taps) parts.push(t("quest.taps", { n: q.taps }));
  if (q.has_plan) parts.push(t("habit.has_plan"));
  // A good habit's weekly goal counts days, a bad habit's limit counts taps (week_days is that number then)
  if (q.week_goal) parts.push(t(q.bad ? "habit.limit" : "habit.week", { n: q.week_days, goal: q.week_goal }));
  // With a weekly goal or limit the streak counts weeks in a row, not days
  if (q.streak > 0) parts.push(q.week_goal ? t("quest.streak_weeks", { weeks: q.streak })
                                           : t(q.bad ? "quest.clean" : "quest.streak", { days: q.streak }));
  const p = q.pending || {};
  if ("weight" in p) parts.push(t("quest.pending", { changes: pendingText(p) }));
  // A new weekly goal waits until the next week starts (week_from), so it gets its own date
  const [on, off] = q.bad ? ["habit.limit_from", "habit.limit_off_from"] : ["habit.goal_from", "habit.goal_off_from"];
  if ("week_goal" in p) parts.push(t(p.week_goal ? on : off, { date: fmtDate(p.week_from), goal: p.week_goal }));
  const meta = stars(q.weight) + " " + parts.map((p) => `<span>${esc(p)}</span>`).join(" · ") + withTags(q);
  const locked = S.closed ? "disabled" : "";
  return `<div class="${classes}" data-action="edit" data-id="${q.id}" title="${t("quest.edit")}" tabindex="0">
    <div class="title">${esc(q.title)}</div>
    <div class="quest-line">
      ${habitBox(q)}
      <div class="meta">${meta}</div>
      ${q.taps ? `<button class="check undo" data-action="untap" data-id="${q.id}" title="${t("quest.untap")}" ${locked}>${icon("undo")}</button>` : ""}
      ${noteButton(q)}
    </div>
  </div>`;
}

// ------------------------------------------------------------------ Compact view (pref "compact", view menu)
// One 40px line per quest: box, title, label dots, stars, small signs for note and checklist.
// The rest of the info is in the edit form, a tap on the row opens it like on the card.
// action: what a tap on the row does ("edit", with its tooltip; a project row opens the project instead).
function compactLine(q, classes, box, extra = "", action = "edit") {
  const note = q.note ? `<button type="button" class="mini" data-action="note" data-id="${q.id}" title="${t("quest.note")}">${icon("note")}</button>` : "";
  const title = action === "edit" ? ` title="${t("quest.edit")}"` : "";
  return `<div class="${classes} compact" data-action="${action}" data-id="${q.id}"${title} tabindex="0">
    ${box}<span class="title">${esc(questTitle(q))}</span>${labelDots(q)}${stars(q.weight)}${extra}${note}</div>`;
}
function compactQuest(q) {
  const list = q.checklist.length
    ? `<button type="button" class="mini" data-action="checklist" data-id="${q.id}" title="${t("quest.checklist")}">${listDone(q)}/${q.checklist.length}</button>` : "";
  return compactLine(q, questClasses(q), questBox(q), list);
}
function compactHabit(q) {
  return compactLine(q, habitClasses(q), habitBox(q), q.taps ? `<small class="muted">${t("quest.taps", { n: q.taps })}</small>` : "");
}
// A project has no box: its row opens the project's view, like its card. Its progress takes the box's place.
function compactProject(p) {
  const classes = ["quest", "project", p.done && "done", p.overdue && "overdue", p.due_is_today && "due-today"].filter(Boolean).join(" ");
  return compactLine(p, classes, `<small class="progress">${p.tasks.done}/${p.tasks.total}</small>`, "", "open-project");
}

// ------------------------------------------------------------------ Checklist
const listDone = (q) => q.checklist.filter((i) => i.done).length;

// Clipboard with "3/10" and a small bar below it; opens the checklist popup.
function checklistButton(q) {
  const done = listDone(q), total = q.checklist.length;
  return `<button class="list-btn" data-action="checklist" data-id="${q.id}" title="${t("quest.checklist")}">
    ${sprite("clipboard", 2)}<small>${done}/${total}</small>
    <span class="mini-bar"><i style="width:${(done / total) * 100}%"></i></span></button>`;
}

// ------------------------------------------------------------------ Note (Markdown: markdown.js)
// 📝 next to the clipboard, built the same way. Just for fun its bar shows how much of the
// allowed length the note uses (the limit is the form's maxlength, the server checks it too).
function noteButton(q) {
  if (!q.note) return "";
  const used = Math.min(1, q.note.length / questForm.note.maxLength);
  return `<button class="list-btn note-btn" data-action="note" data-id="${q.id}" title="${t("quest.note")}">
    <span class="note-icon">${icon("note")}</span><small>${q.note.length}</small>
    <span class="mini-bar"><i style="width:${used * 100}%"></i></span></button>`;
}

function openNote(q) {
  $("#note-title").textContent = questTitle(q);
  $("#note-text").innerHTML = markdown(q.note);   // safe: markdown() escapes every piece
  showSheet($("#note-dialog"));
}

// ------------------------------------------------------------------ Search
// Only in the browser: S.quests already holds every active quest with its note (dailies not due
// today, habits, projects with their tasks, to-dos done today). What is only in the archive is not found.
// Lower case on both sides, so "äpfel" finds "Äpfel" too.
function openSearch() {
  $("#search-input").value = "";
  drawSearch();
  $("#search-dialog").showModal();
  $("#search-input").focus();
}

function drawSearch() {
  const words = $("#search-input").value.trim().toLocaleLowerCase();
  if (!words) { $("#search-results").innerHTML = ""; return; }
  // "#bug" finds the quests with a label of that name (the whole name, case ignored)
  const tag = words.startsWith("#") && words.length > 1 ? words.slice(1) : null;
  const hits = (S.quests.filter((q) => tag
    ? questLabels(q).some((l) => l.name.toLocaleLowerCase() === tag)
    : questTitle(q).toLocaleLowerCase().includes(words) || (q.note || "").toLocaleLowerCase().includes(words)));
  $("#search-results").innerHTML = hits.map((q) => searchRow(q, words)).join("")
    || `<p class="muted">${t("search.nothing")}</p>`;
}

// One hit: title, then its kind (and project), then a bit of the note around the found words.
function searchRow(q, words) {
  const where = [t("kind." + q.kind)];
  const project = q.project_id && byId(S.quests, q.project_id);
  if (project && !isWork(q)) where.push(mark("finish") + " " + project.title);   // a "keep working on" daily names it already
  if (q.done) where.push(mark("tick"));
  const at = (q.note || "").toLocaleLowerCase().indexOf(words);
  const bit = at < 0 ? "" : (at > 20 ? "…" : "") + q.note.slice(Math.max(0, at - 20), at + words.length + 30) + "…";
  return `<button type="button" class="shop-row archive-row" data-action="search-go" data-id="${q.id}">
      <span class="title">${esc(questTitle(q))} ${labelTags(q)}<br><small class="muted">${esc(where.join(" · "))}${bit ? `<br>${icon("note")} ${esc(bit)}` : ""}</small></span>
    </button>`;
}

// Leads to a hit: a project or a project's task opens the project's view, anything else is shown in
// the list. A folded "done" list is opened, and the quest blinks so the eye finds it.
async function goToQuest(id) {
  if (!(await leaveDrafts("quests"))) return;   // the search stays open
  const q = byId(S.quests, id);
  $("#search-dialog").close();
  openTab("quests");
  projectOpen = q.kind === "project" ? q.id : q.kind === "todo" ? q.project_id : null;
  revealId = q.id;   // found by the search: shown this once even if the list's filter hides it
  drawQuests();
  revealId = null;
  const el = document.querySelector(`#page-quests .quest[data-id="${q.id}"]`);
  if (!el) return;
  const fold = el.closest("details");
  if (fold) fold.open = true;
  el.scrollIntoView({ block: "center" });
  el.classList.add("found");
  // Take the class off once it has blinked: a hidden page restarts its animations when it is shown again.
  el.addEventListener("animationend", () => el.classList.remove("found"), { once: true });
}
$("#search-input").addEventListener("input", drawSearch);

// ------------------------------------------------------------------ Week preview
// The server says which quest is due on which day (it knows the rhythms, pauses and changes from
// tomorrow on); the titles come from S.quests, which holds every active quest already.
async function openWeek() {
  const week = await api("/api/week");
  $("#week-body").innerHTML = week.days.map(weekDay).join("");
  $("#week-dialog").showModal();
}

// One day: deadlines, checks and weekly goals written out, the dailies only counted (unfold for titles).
function weekDay(d) {
  const title = (id) => { const q = byId(S.quests, id); return q ? esc(questTitle(q)) : "?"; };
  const lines = [
    ...d.checks.map((c) => `${icon("finish")} ${title(c.id)} · ${t(c.k === c.n ? "week.deadline" : "week.milestone", c)}`),
    ...d.todos.map((id) => `${icon("calendar")} ${title(id)} · ${t("week.todo")}`),
    ...d.week_goals.map((g) => `${icon("target")} ${title(g.id)} · ${t("week.goal", g)}`),
  ];
  const dailies = d.dailies.length ? `<details><summary>${t("week.dailies", { n: d.dailies.length })}</summary>
      <ul>${d.dailies.map((id) => `<li>${title(id)}</li>`).join("")}</ul></details>` : "";
  const empty = !lines.length && !dailies ? `<p class="muted">${esc(t(d.pause ? "week.pause" : "week.nothing"))}</p>` : "";
  const weekday = weekdayName(new Date(d.day + "T12:00:00").getDay() || 7);
  return `<section class="week-day"><h3>${weekday} ${fmtDate(d.day)}</h3>
      ${lines.map((l) => `<p>${l}</p>`).join("")}${dailies}${empty}</section>`;
}

// The quest's tick and its checklist can't change: not due today, a daily after "close day", or a done
// to-do of an earlier day (it stays in a running project's view, but its tick is final, see game.check_quest).
const tickLocked = (q) => !q.due_today || (q.kind === "daily" && S.closed)
  || (q.kind === "todo" && !!q.done_day && q.done_day < S.today);

// deno-lint-ignore prefer-const -- changed in another file (lint sees one file at a time)
let checklistId = null;   // quest whose checklist popup is open

// Draws the popup from the latest state S, so it is up to date after every tick.
function drawChecklist() {
  const q = byId(S.quests, checklistId);
  if (!q || !q.checklist.length) { $("#checklist-dialog").close(); return; }
  const done = listDone(q), total = q.checklist.length;
  // Same locks as the quest's own check box (see questRow)
  const locked = tickLocked(q);
  $("#checklist-title").textContent = q.title;
  $("#checklist-progress").innerHTML = bar(done, total, "", `${done}/${total}`);
  $("#checklist-items").innerHTML = q.checklist.map((i) => `<div class="quest ${i.done ? "done" : ""}">
    <button type="button" class="check" data-action="item-check" data-id="${i.id}" ${locked ? "disabled" : ""}>${i.done ? icon("tick") : ""}</button>
    <div class="title">${esc(i.text)}</div></div>`).join("");
}


// What changes tomorrow (see edit_quest in game/quests.py), e.g. "★★★ · Mon–Fri".
function pendingText(p) {
  const parts = [];
  if ("weight" in p) parts.push(mark("star").repeat(p.weight));   // a marker in text: esc() makes it a picture
  if ("rhythm" in p) {
    // A moved interval reads like the old one ("every 3 days"): its first date tells them apart
    const every = p.rhythm_parts?.every;
    parts.push(every ? t("rhythm.every_from", { n: every, date: fmtDate(p.rhythm_parts.anchor) }) : rhythmText(p.rhythm_parts));
  }
  if ("due" in p) parts.push(p.due ? t("quest.due", { date: fmtDate(p.due) }) : t("quest.no_date"));
  return parts.join(" · ");
}
