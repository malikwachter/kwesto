// Kwesto – the interface: the smart view of the quest page (pref "smart") and the view menu of the bar.
// The smart view shows every open quest in one order, by what matters next, instead of one list per kind.
// The menu switches between it and the lists, and holds compact/normal and the order of the lists.

// ------------------------------------------------------------------ The order
// The same groups as the app's "right now" (game/widget.py sticky_groups), so page and widget agree, and
// then what can wait. Worked out here, not on the server: the clock moves on while the page is open.
const SMART_NOW = ["over", "time", "due", "any"], SMART_WAIT = ["soon", "rest"];
const SMART_SOON = 7;         // days: "next 7 days"

// Minutes since midnight of the game day, on the account's clock: past midnight it counts on (25:00). The "Z"
// only keeps the device's own zone out of it. An answer from a server older than the page has no clock.
const accountMinutes = () => S.now ? (Date.parse(S.now + "Z") + Date.now() - S.now_at - Date.parse(S.today + "T00:00Z")) / 6e4 : null;
const daysFromToday = (day) => Math.round((Date.parse(day) - Date.parse(S.today)) / 864e5);
// What a project waits for next: a milestone that still lacks tasks, else its deadline
const smartDate = (q) => q.kind === "project" ? (q.milestone?.missing && q.milestone.day) || q.deadline : q.due;

// Where a quest belongs: its group, and within it the smallest `rank` first (compared number by number).
function smartPlace(q, minutes) {
  if (q.kind === "daily") {
    if (!q.due_today) return { group: "rest", rank: [0] };   // only shown when just made or found by the search
    if (q.catch_up_open && !q.done) return { group: "over", rank: [1, daysFromToday(q.catch_up_open.since)] };
    const time = sortValue("daily", "time", q);
    if (time === null) return { group: "any", rank: [0] };
    // On a closed or paused day no time presses any more
    if (minutes === null || S.closed || S.pause_today || time > minutes + S.limits.up_next_hours * 60) return { group: "any", rank: [1, time] };
    return { group: time <= minutes ? "over" : "time", rank: [0, time] };
  }
  const date = smartDate(q), days = date ? daysFromToday(date) : null;
  // Overdue counts from the deadline, also for a project with a milestone still ahead
  if (q.overdue) return { group: "over", rank: [1, daysFromToday(q.kind === "project" ? q.deadline : q.due)] };
  if (q.due_is_today || days === 0) return { group: "due", rank: [0] };
  if (days !== null && days <= SMART_SOON) return { group: "soon", rank: [days] };
  return { group: "rest", rank: [0] };
}

function smartOrder(quests) {
  const minutes = accountMinutes();
  const groups = Object.fromEntries([...SMART_NOW, ...SMART_WAIT].map((g) => [g, []]));
  const placed = quests.map((q) => ({ q, ...smartPlace(q, minutes) }));
  placed.sort((a, b) => a.rank[0] - b.rank[0] || (a.rank[1] ?? 0) - (b.rank[1] ?? 0) || b.q.weight - a.q.weight || a.q.id - b.q.id);
  placed.forEach(({ q, group }) => groups[group].push(q));
  return groups;
}

// ------------------------------------------------------------------ Drawing
// One box on a phone, from 720px two on top of each other: today first, below it what can wait.
const twoBoxes = matchMedia("(min-width: 720px)");
twoBoxes.addEventListener("change", () => { if (S && prefs.smart) drawQuests(); });

const smartRow = (q) => q.kind === "project" ? (prefs.compact ? compactProject(q) : projectCard(q, "open-project"))
  : (prefs.compact ? compactQuest : questRow)(q);

// What the smart view is about: all its quests, those its filter lets through, and the open ones in their groups.
function smartQuests() {
  const v = listView("smart");
  // A project's tasks are in its view, a daily not due today is not here at all
  const all = S.quests.filter((q) => (q.kind !== "todo" || !q.project_id)
    && (q.kind !== "daily" || q.due_today || laterShow.has(q.id) || q.id === revealId));
  const shown = all.filter((q) => keepQuest("smart", v, q));
  return { all, shown, groups: smartOrder(shown.filter((q) => q.kind !== "habit" && !q.done)) };
}

let smartDrawn = "";   // the order on the page, to see when the clock changes it
const smartKey = (groups) => JSON.stringify(Object.values(groups).map((g) => g.map((q) => q.id)));

function smartCards() {
  const { all, shown, groups } = smartQuests();
  const habits = shown.filter((q) => q.kind === "habit"), done = shown.filter((q) => q.kind !== "habit" && q.done);
  smartDrawn = smartKey(groups);
  const row = laterRow("smart", smartRow);
  const rows = (names) => names.filter((g) => groups[g].length).map((g) =>
    `<h3 class="smart-head ${g}">${t("smart." + g)} <small>${groups[g].length}</small></h3>${groups[g].map(row).join("")}`).join("");
  const grid = (inside) => inside && `<div class="smart-rows">${inside}</div>`;
  const now = rows(SMART_NOW), wait = rows(SMART_WAIT);
  const folded = !done.length ? "" : prefs.done === "fold"
    ? `<details class="done-fold" ${doneOpen ? "open" : ""}><summary>${esc(t("quests.done_folded", { count: done.length }))}</summary>${grid(done.map(row).join(""))}</details>`
    : grid(`<h3 class="smart-head">${t("smart.done")} <small>${done.length}</small></h3>${done.map(row).join("")}`);
  const strip = habits.length ? `<div class="habit-strip" role="group" aria-label="${t("quests.habits")}">${habits.map(compactHabit).join("")}</div>` : "";
  const nothing = (key) => `<p class="muted list-empty">${t(key)}</p>`;
  const hidden = hiddenLine("smart", all.length - shown.length);
  const box = (title, inside, first) => `<div class="card" ${first ? 'data-tour="lists"' : ""}>
      ${first ? listHead("smart", title) : `<div class="list-head"><h2>${title}</h2></div>`}${inside}</div>`;
  const boxes = twoBoxes.matches
    ? box(t("smart.now"), strip + (grid(now) || nothing("smart.nothing_now")) + folded + hidden, true) + (wait && box(t("smart.wait"), grid(wait)))
    : box(t("smart.all"), strip + (grid(now + wait) || nothing("quests.nothing_open")) + folded + hidden, true);
  return `<div class="smart">${boxes}</div>`;
}

// The clock moves quests on ("up next" at 15:30, overdue at 18:30): looked at once a minute, drawn anew only
// when the order really changed, and never below an open popup.
setInterval(() => {
  if (!S || !prefs.smart || !$(".smart") || $("#page-quests").hidden || document.hidden || document.querySelector("dialog[open]")) return;
  if (smartKey(smartQuests().groups) === smartDrawn) return;
  const places = questPlaces();
  drawQuests();
  slideQuests(places);
}, 60_000);

// ------------------------------------------------------------------ Quests sliding to their new place
const questRows = () => [...document.querySelectorAll("#page-quests .quest[data-id]")].filter((el) => !el.closest(".habit-strip"));
const questPlaces = () => new Map(questRows().map((el) => [el.dataset.id, el.getBoundingClientRect()]));
// From its old place to the new one, in visible steps of whole blocks, like the lists when they swap places
function slideQuests(before) {
  if (isCalm()) return;
  const snap = (n) => Math.round(n / SLIDE_BLOCK) * SLIDE_BLOCK;
  // First measure everything, then animate: otherwise the browser lays the page out again for every row
  const moves = questRows().map((el) => ({ el, from: before.get(el.dataset.id), to: el.getBoundingClientRect() }));
  for (const { el, from, to } of moves) {
    if (!from?.width || !to.width) continue;   // new here, or inside a folded "done" line
    const dx = from.left - to.left, dy = from.top - to.top;
    if (Math.abs(dx) + Math.abs(dy) < 1) continue;
    el.animate(Array.from({ length: SLIDE_STEPS + 1 }, (_, i) => {
      const left = 1 - i / SLIDE_STEPS;
      return { transform: `translate(${snap(dx * left)}px, ${snap(dy * left)}px)`, easing: "step-end" };
    }), SLIDE_MS);
  }
}

// ------------------------------------------------------------------ The view menu
// Uses the small menu of the lists (#list-menu, openListMenu in quests.js) with the kind "view".
const viewButton = () => `<button class="btn grey day-view" data-action="view-menu" title="${t("view.title")}" aria-label="${t("view.title")}">${icon("view")}</button>`;

function viewMenu() {
  const choice = (key, options) => `<div class="choice small">${options.map(([value, text]) =>
    `<label><input type="radio" name="view-${key}" data-view="${key}" value="${value}" ${prefs[key] === value ? "checked" : ""}><span>${t(text)}</span></label>`).join("")}</div>`;
  const lists = shownLists();
  const names = { daily: "quests.dailies", todo: "quests.todos", project: "quests.projects", habit: "quests.habits" };
  const step = (name, by, key, off) => `<button type="button" class="tool-btn" data-action="view-move" data-list="${name}" data-by="${by}" title="${t(key)}"
    aria-label="${esc(t(names[name]))}: ${t(key)}" ${off ? "disabled" : ""}>${icon(by < 0 ? "up" : "down")}</button>`;
  return `<h3>${t("view.page")}</h3>${choice("smart", [[true, "view.smart"], [false, "view.lists"]])}
    <h3>${t("view.quests")}</h3>
    ${choice("compact", [[true, "list.compact"], [false, "list.normal"]])}
    ${prefs.smart ? "" : `<h3>${t("view.order")}</h3>${lists.map((name, i) => `<div class="view-line"><span>${t(names[name])}</span>
      ${step(name, -1, "list.forward", !i)}${step(name, 1, "list.backward", i === lists.length - 1)}</div>`).join("")}`}`;
}

// Smart or lists, compact or normal: every quest slides from where it was. The menu stays open, to try things out.
function changeView(key, value) {
  const before = questPlaces();
  savePref(key, value);
  drawQuests();
  slideQuests(before);
  drawListMenu();
}

// One place up or down in the menu; the focus stays with the list that moved
function viewMove(name, by) {
  moveList(name, by);
  drawListMenu();
  const button = (dir) => $(`#list-menu [data-list="${name}"][data-by="${dir}"]:enabled`);
  (button(by) || button(-by))?.focus();
}

// From the settings: over to the quest page, with the menu open
async function openViewMenu() {
  if (!(await leaveDrafts("quests"))) return;
  projectOpen = null;
  openTab("quests");
  drawQuests();
  openListMenu(tourTarget("#page-quests .day-view"), "view");
}
