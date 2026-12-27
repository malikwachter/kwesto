// Kwesto – the interface: the quest form (new and edit, rhythm, reminders,
// checklist) and the new project from a course.

// The list being edited in the quest form: [{id, text}], new items have no id yet.
let formItems = [];
function drawChecklistEdit() {
  $("#checklist-edit").innerHTML = formItems.map((i, n) => `<div class="row checklist-edit-row">
    <input data-item="${n}" value="${esc(i.text)}" maxlength="80">
    <button type="button" class="x" data-action="checklist-remove" data-id="${n}" title="${t("quest.delete")}" aria-label="${t("quest.delete")}">${icon("cross")}</button>
  </div>`).join("");
  drawFormLines();   // how many there are stands on their line
}
function addFormItem() {
  const input = $("#checklist-new");
  if (!input.value.trim()) return;
  formItems.push({ text: input.value.trim() });
  input.value = "";
  drawChecklistEdit();
}
$("#checklist-edit").addEventListener("input", (e) => { formItems[e.target.dataset.item].text = e.target.value; });
// Enter in the "add an item" field adds the item instead of sending the whole form.
$("#checklist-new").addEventListener("keydown", (e) => {
  if (e.key === "Enter") { e.preventDefault(); addFormItem(); }
});

// ------------------------------------------------------------------ New quest
const dialog = $("#new-quest");
const questForm = $("#quest-form");

// Weekday numbers (1 = Monday … 7 = Sunday) in the order the account's week runs.
function weekOrder() {
  return S?.week_start === 6 ? [7, 1, 2, 3, 4, 5, 6] : [1, 2, 3, 4, 5, 6, 7];
}

// Create the buttons for weekdays, days of the month and months, with names in the current language.
let rhythmWeekStart;   // the week start the weekday buttons were built for
function buildRhythmButtons() {
  rhythmWeekStart = S?.week_start;
  const box = (value, label, checked) =>
    `<label><input type="checkbox" value="${value}" ${checked ? "checked" : ""}><span>${label}</span></label>`;
  $("#weekdays").innerHTML = weekOrder().map((n) => box(n, weekdayName(n), n <= 5)).join("");
  $("#month-days").innerHTML = Array.from({ length: 31 }, (_, i) => box(i + 1, i + 1, i === 0)).join("");
  $("#months").innerHTML = Array.from({ length: 12 }, (_, i) => box(i + 1, monthName(i + 1), true)).join("");
}

const checked = (sel) => [...document.querySelectorAll(sel + " input:checked")].map((c) => c.value);
// The other way round: ticks the numbers of a list like "1,3,5" ("*" = all)
const check = (sel, list) => document.querySelectorAll(sel + " input").forEach((c) => (c.checked = list === "*" || list.split(",").includes(c.value)));

// Builds a cron-style rhythm from the buttons: "day month weekday" (see app/rhythm.py).
function expressionFromButtons(mode = questForm.rmode.value) {
  if (mode === "week") {
    const days = checked("#weekdays");
    return "* * " + (days.length === 7 || !days.length ? "*" : days.join(","));
  }
  if (mode === "month") {
    const days = checked("#month-days"), months = checked("#months");
    return `${days.join(",") || "1"} ${months.length === 12 || !months.length ? "*" : months.join(",")} *`;
  }
  if (mode === "interval") {
    // The anchor (first date) is part of the text: a new daily counts from its start, an edit from
    // the chosen next date. The server checks the number and the date.
    const anchor = editId ? questForm.next.value || changeFrom() : startValue();
    return `every ${questForm.every.value || 2} ${anchor}`;
  }
  if (mode === "advanced") return questForm.expression.value.trim();
  return "* * *";
}

// Date sums in UTC: then a day is always 24 hours (no daylight saving switch in between).
function addDays(iso, n) {
  const d = new Date(iso + "T12:00:00Z");
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}
const daysBetween = (from, to) => Math.round((new Date(to + "T12:00:00Z") - new Date(from + "T12:00:00Z")) / 864e5);
const tomorrow = () => addDays(S.today, 1);

// An edit counts from tomorrow, a daily that starts later from its start (the server does the same).
const changeFrom = () => editStart > tomorrow() ? editStart : tomorrow();

// "every n" counted from `anchor`: the first date from changeFrom() on (what the edit form shows as "next date").
function nextIntervalDate(anchor, n) {
  const gap = daysBetween(anchor, changeFrom());
  return gap <= 0 ? anchor : addDays(anchor, Math.ceil(gap / n) * n);
}
function startValue() {
  if (editId) return changeFrom();   // changes count from there, so preview from there
  const m = questForm.startmode.value;
  return m === "tomorrow" ? tomorrow() : m === "date" ? questForm.start.value || S.today : S.today;
}

let lastMode = "daily", previewTimer = null;
let editId = null;   // id of the quest being edited, null = new quest
let editStart = "";  // its start date ("" = none), see changeFrom()
let planOf = null;   // habit id when the form makes a new plan for it
let planMode = false;   // the form shows a habit's plan (new or existing): title and weight are the habit's
let taskOf = null;      // project id when the form makes a new task for it
let taskMode = false;   // the form shows a project's task (new or existing): a to-do without a date
let workOf = null;      // project when the form makes its "keep working on" daily
let editMovable = false;   // the form edits an open to-do or task: the only ones that can move
let copyMode = false;   // the form makes a copy of a quest (see startCopy): kind and good/bad stay hidden

// A text from i18n.js that changes with the form's mode. data-i18n remembers the key,
// so a change of language translates it too.
function setKey(el, key) {
  el.dataset.i18n = key;
  el.textContent = t(key);
}

// One form for both: new quest (q = null) or editing q. Editing keeps the kind and
// the start date, and fills in the planned values if there are any (they win tomorrow).
// With `habit` it makes a new plan for that habit: a daily that shows and counts as the habit.
// With `work` the "keep working on" daily of that project: like a plan, title and weight are the project's.
// A quest's own reminder (only the Android app sends it; game.clean_reminder checks it).
// remindWish = the "how early" the player picked: shortened while a project has short sections,
// back again when they grow (more days, fewer milestones) while the form is open.
let remindWish = null;
questForm.remind_before.addEventListener("change", (e) => {
  remindWish = e.target.value === "" ? null : Number(e.target.value);
});
// The same for a project's number of milestones (see milestonesMax and stepField in form-lines.js)
let milestonesWish = 1;
const option = (value, label, selected) => `<option value="${value}" ${selected ? "selected" : ""}>${esc(label)}</option>`;

// "Off", then how early: 0 = at the evening hour of that day, hours, days, a week; only up to `max`.
// A choice above it shows as the longest one left.
function remindBeforeOptions(selected, max = 168) {
  const label = (h) => h === 0 ? t("remind.at_evening", { hour: prefs.remind_hour })
    : h === 1 ? t("remind.hour") : h < 24 ? t("remind.hours", { n: h })
    : h === 24 ? t("remind.day") : h === 168 ? t("remind.week") : t("remind.days", { n: h / 24 });
  const allowed = S.limits.remind_before.filter((h) => h <= max);
  const chosen = selected == null ? null : Math.min(selected, max);
  return option("", t("remind.off"), chosen == null) + allowed.map((h) => option(h, label(h), h === chosen)).join("");
}

// The form mirrors two limits of the server, so it only offers what fits (the server checks again):
// - at most one milestone a day (game.milestones_max)
// - a project's reminder comes less than its shortest section before each check, so they never
//   overlap (game.remind_before_max; without pause days, which move a check: the server shortens it there).
// The days count from the plan's start; a project that gets its first deadline starts today.
const planStartOf = (q) => q && q.due ? q.plan_start || q.created_day : S.today;
const milestonesMax = (q, due) => {
  const max = S.limits.milestones_max;
  return due ? Math.min(max, Math.max(1, daysBetween(planStartOf(q), due))) : max;
};

function remindBeforeMax(q, due, n) {
  if (!due) return 168;
  const total = Math.max(0, daysBetween(planStartOf(q), due));
  const days = [0];
  for (let k = 1; k <= n; k++) {
    const day = Math.floor(total * k / n);
    if ((day > 0 || k === n) && day !== days.at(-1)) days.push(day);   // checks on one day merge
  }
  const gaps = days.slice(1).map((d, i) => d - days[i]);
  const shortest = Math.max(1, gaps.length ? Math.min(...gaps) : 1);   // a deadline today: one day
  return Math.max(...S.limits.remind_before.filter((h) => h < shortest * 24));
}

// The options of a <select>. Via textContent: titles are user text.
function fillOptions(select, list) {
  select.replaceChildren(...list.map((p) => {
    const o = document.createElement("option");
    o.value = p.id;
    o.textContent = p.title;
    return o;
  }));
}
function fillProjects(chosen) {
  const targets = S.quests.filter((p) => p.kind === "project" && (!p.done || p.id === chosen));
  fillOptions(questForm.move, [{ id: "", title: t("new.no_project") }, ...targets]);
  questForm.move.value = chosen || "";
}

function openQuestForm(q, habit = null, project = null, work = null) {
  const f = questForm;
  openLine = null;
  editId = q ? q.id : null;
  editStart = q?.start_day || "";
  planOf = habit ? habit.id : null;
  workOf = work ? work.id : null;
  ideaId = itemOf = null;
  ideaSteps = [];
  $("#idea-plan").hidden = true;
  const working = !!work || !!(q && isWork(q));
  planMode = !!habit || !!(q && q.habit_id) || working;
  taskOf = project;
  taskMode = !!project || !!(q && q.project_id && q.kind === "todo");
  copyMode = false;
  setKey($("#quest-form-title"), habit ? "plan.title" : work ? "work.new" : q ? "edit.title" : "new.title");
  setKey($("#plan-hint"), working ? "work.hint" : "plan.hint");
  setKey($("#quest-form-ok"), q ? "save" : "create");
  setKey($("#edit-hint"), q && q.kind === "project" ? "edit.hint_project" : "edit.hint");
  $("#edit-hint").hidden = !q;
  $("#multi-field").hidden = !!q || planMode;   // "several at once" only makes new quests
  f.multi.checked = false;
  f.lines.value = "";
  $("#multi-offer").hidden = true;
  $("#quest-remove").hidden = !q;   // only an existing quest can go into the archive or trash bin
  // The id, for checking off from Home Assistant: only if HA can play this game, and only for
  // what HA can check off (not habits, projects, "keep working on").
  const idTag = $("#quest-id");
  idTag.hidden = !(q && S.account.ha_linked && q.kind !== "habit" && q.kind !== "project" && !working);
  idTag.textContent = q ? t("edit.quest_id", { id: q.id }) : "";
  idTag.title = q ? t("edit.quest_id_tip", { id: q.id }) : "";
  // A project would need its tasks and deadline copied too; a plan or "keep working on" exists only once.
  $("#quest-duplicate").hidden = !q || q.kind === "project" || planMode;
  f.querySelectorAll("[name=kind], [name=bad]").forEach((r) => (r.disabled = !!q || planMode));   // kind and good/bad stay
  f.querySelectorAll("[name=weight]").forEach((r) => (r.disabled = planMode));
  $("#weight-choice").hidden = planMode;   // the plan's weight is the habit's
  f.title.disabled = planMode;
  $("#kind-choice").hidden = !!q || planMode || taskMode;   // kind (and good/bad) stay fixed: no need to show them
  $("#plan-hint").hidden = !planMode;
  $("#quest-plan").hidden = !(q && q.kind === "habit" && !q.bad && !q.has_plan);
  // Only open to-dos and tasks can move (see game.move_quest) or go back to an idea.
  editMovable = !!q && q.kind === "todo" && !q.done;
  $("#quest-to-idea").hidden = $("#quest-split").hidden = $("#quest-working").hidden = !editMovable;
  drawFormHammer();
  fillProjects(q?.project_id);
  resetFollows();
  if (habit || work) {
    f.title.value = work ? questTitle({ kind: "daily", project_id: work.id, title: work.title }) : habit.title;
    f.kind.value = "daily";
    f.weight.value = String((habit || work).weight);
    f.due.value = "";
  } else if (q) {
    const p = q.pending || {};
    const rhythm = p.rhythm ?? q.rhythm;
    f.title.value = questTitle(q);
    f.kind.value = q.kind;
    f.bad.value = q.bad ? "1" : "0";
    f.weight.value = String(p.weight ?? q.weight);
    f.due.value = ("due" in p ? p.due : q.due) || "";
    f.week_goal.value = String(("week_goal" in p ? p.week_goal : q.week_goal) || 0);
    f.milestones.value = String(q.milestones || 1);
    f.note.value = q.note || "";
    // What the buttons can make goes back to them, anything else is shown as text.
    const every = /^every (\d+) (\S+)$/.exec(rhythm), week = /^\* \* ([1-7](?:,[1-7])*)$/.exec(rhythm);
    const month = /^(\d+(?:,\d+)*) (\*|\d+(?:,\d+)*) \*$/.exec(rhythm);
    f.rmode.value = lastMode = rhythm === "* * *" ? "daily" : every ? "interval" : week ? "week" : month ? "month" : "advanced";
    if (week) check("#weekdays", week[1]);
    if (month) { check("#month-days", month[1]); check("#months", month[2]); }
    f.expression.value = rhythm;
    f.next.value = every ? nextIntervalDate(every[2], Number(every[1])) : "";
    if (every) f.every.value = every[1];
  } else {
    f.title.value = "";
    if (taskMode) f.kind.value = "todo";
    f.weight.value = String(prefs.weight);   // a new quest starts with the weight chosen in ⚙
    f.due.value = "";
    f.week_goal.value = "0";
    f.milestones.value = String(prefs.milestones);   // like the weight: the number chosen in ⚙
    f.note.value = "";
  }
  // A long note that couldn't be loaded (fillNotes): saving its beginning would throw the rest away
  f.note.disabled = q?.note_rev !== undefined;
  // Reminders change right away like the note, so the saved values (not pending ones) go in.
  const own = q && !habit && !work ? q : null;
  f.remind_on.checked = !!own?.remind_on;
  f.catch_up.checked = !!own?.catch_up;
  rhythmGaps = true;   // until the preview says otherwise
  $("#quest-let-go").hidden = !own?.catch_up_open || own.done || S.closed;   // closed: tonight's attack is fixed
  f.remind_time.value = own?.remind_time || "";
  remindWish = own?.remind_before ?? null;   // filled into its list by updateForm, which knows the limit
  milestonesWish = Number(f.milestones.value) || 1;
  formItems = q ? q.checklist.map(({ id, text }) => ({ id, text })) : [];
  drawLabelPick(q && !habit && !work ? q.labels || [] : []);
  $("#checklist-new").value = "";
  clearCourse();
  drawChecklistEdit();
  updateForm();
  fillSections(q?.section_id);
  // The hourglass only for a project with a deadline and one in the bag; the server checks the rest.
  questForm.hourglass.checked = false;
  $("#hourglass-field").hidden = !(q && q.kind === "project" && q.due && !q.done_day
                                   && S.inventory.some((i) => i.item === "hourglass"));
  // A note field dragged bigger last time starts small again (and so does the form, see below)
  f.note.style.width = f.note.style.height = dialog.style.width = "";
  showSheet(dialog);
  f.title.focus();
  markSaved(f);   // filled in: anything different from now on is unsaved (see DRAFTS)
}

// "Duplicate" in the edit form: the same form becomes a new quest with q's values, so every rule of
// creating a quest holds (add_quest on the server). `values` = form fields and checklist as they were
// typed (saved just before), otherwise q's saved values. A task stays in its project, the checklist
// loses its ticks, the streak and done days stay behind: the copy starts like a new quest.
function startCopy(q, values = null) {
  const f = questForm;
  openQuestForm(q);
  if (values) {
    setFields(f, values.fields);
    formItems = values.items;
    remindWish = f.remind_before.value === "" ? null : Number(f.remind_before.value);
    milestonesWish = Number(f.milestones.value) || 1;
  }
  const moving = !$("#move-field").hidden;   // read before hiding it: the project chosen in the form
  taskOf = q.kind === "todo" ? (moving ? Number(f.move.value) || null : q.project_id) : null;
  taskMode = !!taskOf;
  editId = null;
  editMovable = false;
  copyMode = true;
  formItems = formItems.map(({ text }) => ({ text }));   // no ids: new items, not the original's
  if (f.due.value && f.due.value < S.today) f.due.value = "";   // an overdue original: a new quest can't be due in the past
  setKey($("#quest-form-title"), "copy.title");
  setKey($("#quest-form-ok"), "create");
  for (const id of ["#quest-id", "#edit-hint", "#quest-remove", "#quest-let-go", "#quest-duplicate", "#quest-to-idea", "#quest-split", "#quest-working", "#quest-plan", "#move-field", "#hourglass-field",
    "#multi-field"]) {
    $(id).hidden = true;
  }
  f.startmode.value = "today";   // like a new quest
  drawChecklistEdit();
  updateForm();
  f.title.focus();
  f.title.select();   // most copies get a new name
  markSaved(f);
}

const noteMax = (kind) => kind === "project" ? S.limits.project_note_max : S.limits.note_max;   // characters

// Does the rhythm have a day it is not due? Without one a missed daily can't come back: the next date is always there first.
let rhythmGaps = true;

function updateForm() {
  const f = questForm;
  updateMulti();
  const daily = f.kind.value === "daily", habit = f.kind.value === "habit", project = f.kind.value === "project";
  f.note.maxLength = noteMax(f.kind.value);
  $("#daily-fields").hidden = !daily;
  const idea = isIdeaForm();
  $("#move-field").hidden = !(editMovable || (idea && f.move.options.length > 1));   // an idea may belong to a project
  drawSectionField();
  drawFollowsField();
  const intoProject = !$("#move-field").hidden && !!f.move.value;   // a task has no date of its own
  $("#due-field").hidden = daily || habit || idea || taskMode || intoProject;
  // How early to remind: only with a date to count from, for a project shorter than its sections.
  // A daily notifies only with a time of its own.
  $("#remind-before-field").hidden = $("#due-field").hidden || !f.due.value;
  const edited = S.quests.find((q) => q.id === editId);
  drawCatchUp();
  if (project) {   // fewer milestones while the deadline is close, the wished number again when it moves away
    f.milestones.max = milestonesMax(edited, f.due.value);
    f.milestones.value = String(Math.min(milestonesWish, Number(f.milestones.max)));
  }
  const max = project ? remindBeforeMax(edited, f.due.value, Number(f.milestones.value)) : 168;
  f.remind_before.innerHTML = remindBeforeOptions(remindWish, max);
  $("#time-field").hidden = !daily;
  $("#start-fields").hidden = !daily || !!editId;   // editing keeps the start date
  f.remind_on.disabled = f.remind_on.parentElement.hidden = !f.remind_time.value;
  $("#bell-text").textContent = t(f.remind_on.checked ? "bell.on" : "remind.off");
  for (const x of f.querySelectorAll("[data-action=field-clear]")) x.hidden = !f[x.dataset.id].value;   // not every browser's fields can be emptied
  $("#deadline-hint").hidden = !(project && editId);   // only when there is a deadline to move
  $("#milestones-field").hidden = !project;
  $("#course-fields").hidden = !project || !!editId || copyMode;   // only a new project gets lessons
  $("#habit-fields").hidden = !habit || !!editId || copyMode;
  // Good habits have a weekly goal (days), bad ones a weekly limit (free taps): one field, two meanings
  const bad = f.bad.value === "1";
  $("#goal-field").hidden = !habit;
  f.week_goal.max = bad ? "20" : "6";
  f.week_goal.value = String(Math.min(Number(f.week_goal.value), Number(f.week_goal.max)));
  $("#checklist-fields").hidden = habit || idea || planMode || project || multiOn();   // a habit is a single tap; a project's steps are its tasks
  const mode = f.rmode.value;
  // Switching to "advanced": take over the rhythm chosen so far as text
  if (mode === "advanced" && lastMode !== "advanced") f.expression.value = expressionFromButtons(lastMode);
  lastMode = mode;
  $("#weekdays").hidden = mode !== "week";
  $("#monthly").hidden = mode !== "month";
  $("#interval").hidden = mode !== "interval";
  $("#next-field").hidden = !editId;   // a new daily counts from its start date
  // Disabled fields are skipped by the browser's check: a hidden wrong number must not block saving.
  f.every.disabled = mode !== "interval";
  f.next.disabled = mode !== "interval" || !editId;
  if (mode === "interval" && editId) {
    // The next date lies within one step from changeFrom() (the server checks this too)
    f.next.min = changeFrom();
    f.next.max = addDays(changeFrom(), Math.max(1, Number(f.every.value) || 2) - 1);
    if (!f.next.value) f.next.value = changeFrom();
  }
  $("#advanced").hidden = mode !== "advanced";
  f.start.hidden = f.startmode.value !== "date";
  drawSteps();
  drawFormLines();
  if (daily) {
    clearTimeout(previewTimer);
    previewTimer = setTimeout(preview, 250);
  }
}

// A habit can be tapped any day and a project has its own dates: their plan has nothing to catch up on.
const canCatchUp = () => !planMode && !S.quests.find((q) => q.id === editId)?.habit_id;
// Only a rhythm with free days leaves room for it (game.catch_up_of)
function drawCatchUp() {
  $("#catch-up-field").hidden = !canCatchUp() || questForm.rmode.value === "daily" || !rhythmGaps;
}

// Asks the server when the daily is due the next few times.
async function preview() {
  const el = $("#rhythm-preview");
  try {
    const r = await api("/api/rhythm", { expression: expressionFromButtons(), start: startValue(),
                                         remind_time: editId ? null : questForm.remind_time.value });   // over already: from tomorrow on
    el.classList.toggle("error", !r.valid);
    if (r.valid) {
      rhythmGaps = r.gaps !== false;   // an older server doesn't say it
      drawCatchUp();
    }
    el.textContent = r.valid
      ? `${rhythmText(r.parts)} · ${t("preview.next", { dates: r.upcoming.map(fmtDate).join(", ") || t("preview.none") })}`
      : t(r.error, r.params);
  } catch { el.textContent = ""; }
}

questForm.addEventListener("change", updateForm);
// Ctrl+B / Ctrl+I / Ctrl+K in the note, as in most editors (⌘ on a Mac)
questForm.note.addEventListener("keydown", (e) => {
  const kind = (e.ctrlKey || e.metaKey) && { b: "bold", i: "italic", k: "link" }[e.key.toLowerCase()];
  if (kind) { e.preventDefault(); mdTool(questForm.note, kind); }
});
// Dragging the note field wider takes the whole form along, up to the screen's width.
// A ResizeObserver calls back whenever the field's size changes. The browser writes the dragged
// size into field.style, so an empty style.width means: not dragged, nothing to do.
new ResizeObserver(() => {
  const field = questForm.note;
  if (!dialog.open || !field.style.width || !field.offsetWidth) return;   // no width: its line is folded
  const frame = questForm.offsetWidth - $("#md-bar").offsetWidth;   // what form and line add left and right of the field
  dialog.style.width = `min(94vw, max(420px, ${field.offsetWidth + frame}px))`;
}).observe(questForm.note);
questForm.addEventListener("input", (e) => {
  if (["expression", "every", "remind_time"].includes(e.target.name)) updateForm();
  else drawFormLines();   // what is typed stands on its line too
});
questForm.addEventListener("submit", (e) => {
  e.preventDefault();
  saveQuest();
});
// "In progress" counts at once, not with "Save": the form stays open and keeps what was typed.
function drawFormHammer() {
  const q = editId && byId(S.quests, editId);
  $("#quest-working").classList.toggle("on", !!q?.working);
  $("#quest-working").setAttribute("aria-pressed", String(!!q?.working));
}

// Before something is done to the open quest as a whole (split, back to an idea): typed changes ask first, they
// may belong to it. Returns the quest as it is stored now, null = stay in the form.
let savedId = null;   // the id saveQuest() just saved an edited quest under
async function savedEdit() {
  const q = byId(S.quests, editId);
  savedId = null;
  if (isDirty(questForm)) {
    const answer = await askUnsaved([questTitle(q)]);
    if (!answer || (answer === "save" && !await saveQuest())) return null;
  }
  return byId(S.quests, savedId ?? q.id) || null;   // moved into another project it is a copy with a new id (game.move_quest)
}

// Also called by "save all" (see DRAFTS): true when the server took it and the form closed.
async function saveQuest() {
  const f = questForm;
  if (showWrongField()) return false;   // form-lines.js; the form has novalidate, this is the browser's only check
  if (isIdeaForm()) return saveIdea();   // ideas.js
  const daily = f.kind.value === "daily", project = f.kind.value === "project";
  const dated = (f.kind.value === "todo" && !taskMode) || project;
  addFormItem();   // text still typed in the "add" field counts too
  const values = {
    checklist: f.kind.value === "habit" || planMode || project ? null : formItems,
    title: f.title.value, weight: Number(f.weight.value),
    rhythm: daily ? expressionFromButtons() : null,
    due: dated ? f.due.value || null : null,
    week_goal: f.kind.value === "habit" ? Number(f.week_goal.value) : null,
    milestones: project ? Number(f.milestones.value) : null,
    note: f.note.disabled ? null : f.note.value,   // "" removes the note, null keeps it
    labels: pickedLabels(),
    // The time stands on its own (shown on the card); the notification needs one
    remind_time: daily ? f.remind_time.value || null : null,
    remind_on: daily && !!f.remind_time.value && f.remind_on.checked,
    remind_before: dated && !$("#remind-before-field").hidden && f.remind_before.value !== "" ? Number(f.remind_before.value) : null,
  };
  // Hidden it still sends the wish: it does nothing then, but is there again with another rhythm
  if (daily && canCatchUp()) values.catch_up = f.catch_up.checked;
  if (!$("#section-field").hidden) values.section_id = Number(f.section.value) || null;
  if (project && !$("#follows-field").hidden) values.follows_id = Number(f.follows.value) || null;
  if (editId && !$("#move-field").hidden) values.project_id = Number(f.move.value) || null;
  if (editId && project && f.hourglass.checked) values.hourglass = true;
  if (multiOn()) {   // one quest per line, the rest of the form for all of them (game.add_quests)
    const lines = multiLines().slice(0, quickMax()).map(({ title, weight }) => ({ title, weight }));
    if (!lines.length) { f.lines.focus(); return false; }
    const r = await run("/api/quests/many", { ...values, lines, kind: f.kind.value, start: daily ? startValue() : null,
                                              bad: f.bad.value === "1", project_id: taskOf });
    if (r) { toast(t("multi.created", { n: r.ids.length })); dialog.close(); f.lines.value = ""; f.due.value = ""; showLater(r.ids, r.later); }
    return !!r;
  }
  const lessons = !editId && project && !$("#course-fields").hidden ? chosenLessons() : [];
  if (lessons.length) {   // a project with one task per lesson, all at once (server.api_course_create)
    const r = await run("/api/course/create", { ...values, url: course.url, lessons });
    if (r) { toast(t("course.created", { n: r.tasks })); dialog.close(); f.title.value = ""; f.due.value = ""; clearCourse(); }
    return !!r;
  }
  const editing = !!editId, item = itemOf;
  const r = editing
    ? await run(`/api/quests/${editId}/edit`, values)
    : await run("/api/quests", { ...values, kind: f.kind.value, start: daily ? startValue() : null,
                                 bad: f.bad.value === "1", habit_id: planOf, project_id: taskOf, work_of: workOf, from_item: item?.id });
  savedId = r?.id ?? null;
  if (r) { dialog.close(); f.title.value = ""; f.due.value = ""; if (!editing) showLater([r.id], r.later); if (item) itemLeaves(item); }
  return !!r;
}

// ------------------------------------------------------------------ Several at once
// The button in the title's field turns it into a field for one quest per line. "*" to "***" at the end of a
// line, after a space, gives that quest its stars ("Footnote*" keeps its star in the title), otherwise the form's stars count. A leading "- ", "• " or "1." (a list
// copied from a note) is dropped, like in the course import. The server checks it all again.
const quickMax = () => S.limits.quick_max;   // the server's limit
const multiOn = () => !$("#multi-field").hidden && questForm.multi.checked;

function multiLines(text = questForm.lines.value) {
  const stars = Number(questForm.weight.value);
  return text.split("\n").map((line) => {
    const own = /(?:^|\s)(\*{1,3})\s*$/.exec(line);
    const title = line.slice(0, own ? own.index : undefined).replace(/^\s*(?:[-*•]|\d{1,3}[.):])\s+/, "")
      .replace(/\s+/g, " ").trim().slice(0, 100);
    return { title, weight: own ? own[1].length : stars, own: !!own };
  }).filter((l) => l.title);
}

// Shows or hides what changes with the switch, and draws the preview with the count on the button.
function updateMulti() {
  const f = questForm;
  const multi = multiOn();
  f.title.hidden = multi;
  f.title.required = !multi;
  f.lines.hidden = !multi;
  $("#multi-field").classList.toggle("on", multi);
  $("#multi-field").setAttribute("aria-pressed", String(multi));
  $("#note-fields").hidden = multi;   // one note for many quests would be a copy in each: left out
  const projectKind = f.querySelector("[name=kind][value=project]");
  projectKind.disabled = multi || !!editId || planMode;   // projects get their tasks from the course import
  if (multi && f.kind.value === "project") f.kind.value = "todo";
  const box = $("#multi-preview");
  box.hidden = !multi;
  const ok = $("#quest-form-ok");
  if (!multi) {
    if (!editId && !ideaId && ok.dataset.i18n !== "create") setKey(ok, "create");
    return;
  }
  const lines = multiLines();
  const shown = lines.slice(0, quickMax());
  box.innerHTML = lines.length ? `<h3>${esc(t("multi.preview", { n: shown.length }))}</h3>
    <ol class="multi-list">${shown.map((l) => `<li><span>${esc(l.title)}</span><span class="stars${l.own ? " own" : ""}">${"★".repeat(l.weight)}</span></li>`).join("")}</ol>
    ${lines.length > quickMax() ? `<p class="error">${esc(t("multi.too_many", { max: quickMax(), n: lines.length }))}</p>` : ""}` : "";
  delete ok.dataset.i18n;   // the count changes with every line: not a fixed key
  ok.textContent = t("multi.create", { n: shown.length });
}
questForm.lines.addEventListener("input", updateMulti);

// A shared text (#go=new) with several lines in title and note together: offer one quest per line (the
// title as the first), with the preview before anything is made. The app makes a list's first line the
// title, so "Milk / Bread" arrives as title + one note line. Not offered when the note is just one link:
// that is a browser sharing a page (its title and address), one quest.
function offerMulti(title, note) {
  const n = multiLines([title, note].join("\n")).length;
  if (n < 2 || $("#multi-field").hidden || /^\s*\S+:\/\/\S+\s*$/.test(note)) return;
  $("#multi-offer-text").textContent = t("multi.offer", { n });
  $("#multi-offer-yes").textContent = t("multi.take", { n });
  $("#multi-offer").hidden = false;
}

// The button: what was typed as the one title becomes the first line.
function switchMulti() {
  const f = questForm;
  f.multi.checked = !f.multi.checked;
  if (f.multi.checked && !f.lines.value.trim()) f.lines.value = f.title.value;
  updateForm();
  (f.multi.checked ? f.lines : f.title).focus();
}

function takeMulti() {
  const f = questForm;
  f.multi.checked = true;
  f.lines.value = [f.title.value, f.note.value].filter((s) => s.trim()).join("\n");
  f.title.value = f.note.value = "";
  $("#multi-offer").hidden = true;
  updateForm();
  f.lines.focus();
}

// ------------------------------------------------------------------ Project from a course
// In the form of a new project: the server fetches the course page and lists its lessons
// (courses.py), the player picks and renames them here, and saving makes one task per lesson.
// Stars come suggested by the lesson's length; without one the project's stars count.
// When the page shows no lessons, a pasted list (one lesson per line) does the same.
let course = null;   // { url, lessons: [{ title, url, minutes, weight, on }] } or null
const chosenLessons = () => (course?.lessons || []).filter((l) => l.on)
  .map(({ title, url, weight }) => ({ title, url, weight }));

function clearCourse() {
  course = null;
  questForm.course_url.value = "";
  questForm.course_text.value = "";
  $("#course-paste").hidden = true;
  $("#course-status").textContent = "";
  drawCourse();
}

async function loadCourse() {
  const field = questForm.course_url;
  if (!field.value.trim() || !field.reportValidity()) return field.focus();
  $("#course-status").textContent = t("course.loading");
  try {
    const found = await api("/api/course/preview", { url: field.value.trim() });
    const stars = Number(questForm.weight.value);
    course = { url: found.url, lessons: found.lessons.map((l) => ({ ...l, weight: l.weight ?? stars, on: true })) };
    if (!questForm.title.value.trim()) questForm.title.value = found.title;
    $("#course-paste").hidden = true;
    drawCourse();
  } catch (err) {   // nothing found or not reachable: offer the list to paste instead
    course = null;
    drawCourse();
    $("#course-status").textContent = err.message;
    $("#course-paste").hidden = false;
  }
}

// One lesson per line. "1. Title", "- Title" and a link in the line are understood.
function pasteCourse() {
  const stars = Number(questForm.weight.value);
  const lessons = questForm.course_text.value.split("\n").map((line) => {
    const url = (/https?:\/\/[^\s<>"']+/.exec(line) || [null])[0];
    const title = line.replace(url || "", "").replace(/^\s*(?:[-*•]|\d{1,3}[.):])\s*/, "").trim().slice(0, 100);
    return { title, url, minutes: null, weight: stars, on: true };
  }).filter((l) => l.title).slice(0, 100);   // 100 = courses.LESSONS_MAX
  if (!lessons.length) return questForm.course_text.focus();
  course = { url: questForm.course_url.value.trim() || null, lessons };
  $("#course-paste").hidden = true;
  drawCourse();
}

function courseStatus() {
  if (course) $("#course-status").textContent = t("course.found", { chosen: chosenLessons().length, n: course.lessons.length });
}

// Inputs via value/textContent-safe esc(): lesson titles come from someone else's page.
function drawCourse() {
  const box = $("#course-lessons");
  if (!course) { box.innerHTML = ""; return drawFormLines(); }
  const weights = (w) => [1, 2, 3].map((n) => `<option value="${n}" ${n === w ? "selected" : ""}>${"★".repeat(n)}</option>`).join("");
  box.innerHTML = `
    <div class="row course-tools">
      <button type="button" class="btn small grey" data-action="course-all" data-on="1">${t("course.all")}</button>
      <button type="button" class="btn small grey" data-action="course-all" data-on="">${t("course.none")}</button>
      <button type="button" class="btn small grey" data-action="course-clear">${t("course.clear")}</button>
    </div>
    <ol class="lessons">${course.lessons.map((l, i) => `
      <li class="lesson ${l.on ? "" : "off"}">
        <input type="checkbox" data-lesson="${i}" data-field="on" ${l.on ? "checked" : ""} aria-label="${esc(l.title)}">
        <input class="lesson-title" data-lesson="${i}" data-field="title" value="${esc(l.title)}" maxlength="100">
        <span class="lesson-meta">
          <select data-lesson="${i}" data-field="weight" aria-label="${t("course.stars")}">${weights(l.weight)}</select>
          ${l.minutes ? `<span class="muted">${t("course.minutes", { n: l.minutes })}</span>` : ""}
          ${l.url ? `<a href="${esc(l.url)}" target="_blank" rel="noopener noreferrer" title="${esc(l.url)}">${icon("link")}</a>` : ""}
        </span>
      </li>`).join("")}
    </ol>`;
  courseStatus();
  drawFormLines();
}

// Typing a title, ticking a lesson or changing its stars: keep it in `course`, no redraw (the cursor stays).
$("#course-lessons").addEventListener("input", (e) => {
  const i = e.target.dataset.lesson;
  if (i === undefined || !course) return;
  const lesson = course.lessons[Number(i)];
  const field = e.target.dataset.field;
  lesson[field] = field === "on" ? e.target.checked : field === "weight" ? Number(e.target.value) : e.target.value;
  if (field === "on") e.target.closest(".lesson").classList.toggle("off", !lesson.on);
  courseStatus();
});
// Enter in the address field loads the lessons instead of creating the project
questForm.course_url.addEventListener("keydown", (e) => {
  if (e.key === "Enter") { e.preventDefault(); loadCourse(); }
});
