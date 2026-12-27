// Kwesto – the interface: the quest form's lines. A setting that isn't used waits below as "+ Time"; used, it is a line
// with its name and value, and a tap unfolds the fields. One is open at a time. The fields always are in the page
// (index.html), so saving, "duplicate" and the check for unsaved changes (quest-form.js, core.js) know nothing of this.
//
// A line has `hidden` when this quest can't have the setting (updateForm and others set it), "waiting" when it isn't used.

// By data-line: name = its text key, add = another one for the "+" button, value = what is set, as HTML ("" = nothing).
const chosenText = (select) => select.value ? esc(select.selectedOptions[0]?.textContent ?? "") : "";
const counted = (n, one, many) => n === 0 ? "" : n === 1 ? t(one) : t(many, { n });
const FORM_LINES = {
  goal: { name: () => questForm.bad.value === "1" ? "line.limit" : "line.goal", value: () => Number(questForm.week_goal.value) ? goalText() : "" },
  labels: { name: () => "line.labels", add: "line.label",
    value: () => pickedLabels().map((id) => byId(S.labels, id)).filter(Boolean).map((l) => labelTag(l)).join("") },
  time: { name: () => "new.remind_time", value: () => {
    const time = questForm.remind_time.value;
    return time && `${esc(fmtTime("2000-01-01T" + time))}${questForm.remind_on.checked ? ` ${icon("bell")}` : ""}`;
  } },
  start: { name: () => "new.starts", add: "line.start", value: () => {
    const { startmode, start } = questForm;
    return startmode.value === "today" ? "" : startmode.value === "date" && start.value ? fmtDate(start.value) : t("start." + startmode.value);
  } },
  due: { name: () => "new.due", value: () => questForm.due.value && fmtDate(questForm.due.value) },
  remind: { name: () => "new.remind_before", value: () => chosenText(questForm.remind_before) },
  project: { name: () => "new.project", value: () => chosenText(questForm.move) },
  section: { name: () => "section.one", value: () => chosenText(questForm.section) },
  milestones: { name: () => "line.milestones", value: () => questForm.due.value && questForm.milestones.value },   // they count up to the deadline
  follows: { name: () => "line.follows", value: () => chosenText(questForm.follows) },
  note: { name: () => "line.note", value: () => esc(questForm.note.value.slice(0, 200).replace(/[*_`#>~]/g, "").trim()) },
  checklist: { name: () => "line.checklist", value: () => counted(formItems.length, "line.item", "line.items") },
  course: { name: () => "line.course", value: () => counted(chosenLessons().length, "line.lesson", "line.lessons") },
};
const LINE_FOCUS = { note: "[name=note]", checklist: "#checklist-new", course: "[name=course_url]" };   // here one wants to type at once
const formLine = (key) => $(`#form-lines > [data-line="${key}"]`);

let openLine = null;      // the unfolded line
let lineWas = "";         // what it showed when it was unfolded: another value blinks when it folds

for (const el of $("#form-lines").children) {
  el.insertAdjacentHTML("afterbegin", `<button type="button" class="line-head" data-action="form-line" data-id="${el.dataset.line}"></button>`);
}

function drawFormLines() {
  const waiting = [];
  drawMdMore();
  if (openLine && formLine(openLine).hidden) openLine = null;   // e.g. another kind was chosen
  for (const el of $("#form-lines").children) {
    const key = el.dataset.line, { name, add, value } = FORM_LINES[key];
    const open = key === openLine, set = value(), head = el.firstElementChild;
    el.classList.toggle("open", open);
    el.classList.toggle("waiting", !open && !set);
    head.setAttribute("aria-expanded", String(open));
    head.innerHTML = `<span class="line-name">${t(name())}</span><span class="line-value${set ? " set" : ""}">${set || "–"}</span>${icon(open ? "fold" : "unfold")}`;
    if (!el.hidden && !open && !set) waiting.push(`<button type="button" data-action="form-line" data-id="${key}">+ ${t(add || name())}</button>`);
  }
  $("#form-lines").hidden = !$("#form-lines > :not([hidden], .waiting)");
  $("#form-plus").hidden = !waiting.length;
  $("#form-plus").innerHTML = waiting.join("");
}

// A tap on a line or a "+" button (key = null: fold what is open). The one open before folds to its value.
function tapFormLine(key) {
  const before = openLine;
  if (before === "checklist") addFormItem();   // text still typed in the "add" field would be out of sight
  openLine = key === before ? null : key;
  drawFormLines();
  if (before) {
    const value = formLine(before).querySelector(".line-value");
    if (value.innerHTML !== lineWas) restart(value, "new");
  }
  if (!openLine) return before && formLine(before).firstElementChild.focus({ preventScroll: true });
  const el = formLine(openLine);
  lineWas = el.querySelector(".line-value").innerHTML;
  restart(el, "unfolds");
  el.scrollIntoView({ block: "nearest" });
  (LINE_FOCUS[key] ? questForm.querySelector(LINE_FOCUS[key]) : el.firstElementChild).focus({ preventScroll: true });   // the "+" is gone: the keyboard goes on here
}

// Before saving: is a field wrong (no title, a broken address)? The browser can only point at one that is in view, so its
// line unfolds first. What this quest doesn't have at all doesn't count, e.g. the course's address after choosing "To-do".
function showWrongField() {
  const wrong = [...questForm.querySelectorAll("input:invalid, textarea:invalid, select:invalid")]
    .find((el) => !el.closest("[hidden]:not(#form-lines)"));   // the frame itself is hidden while no line is used
  if (!wrong) return false;
  const key = wrong.closest("[data-line]")?.dataset.line;
  if (key && key !== openLine) tapFormLine(key);
  wrong.reportValidity();
  return true;
}

// ------------------------------------------------------------------ − and + for the weekly goal and the milestones
function goalText() {
  const n = Number(questForm.week_goal.value);
  return !n ? t("goal.none") : questForm.bad.value === "1" ? t("goal.free", { n }) : n === 1 ? t("goal.day") : t("goal.days", { n });
}
function stepField(field, by) {
  const value = Math.min(Number(field.max), Math.max(Number(field.min), Number(field.value) + by));
  field.value = String(value);
  if (field === questForm.milestones) milestonesWish = value;
  updateForm();
}
function drawSteps() {
  $("#goal-text").textContent = goalText();
  $("#milestones-text").textContent = questForm.milestones.value;
  for (const b of questForm.querySelectorAll("[data-action=form-step]")) {
    const field = questForm[b.dataset.id];
    b.disabled = Number(b.dataset.by) < 0 ? Number(field.value) <= Number(field.min) : Number(field.value) >= Number(field.max);
  }
}

// ------------------------------------------------------------------ The note's buttons
// Seven are enough most of the time. "＋" shows all of them, "−" the seven again.
function drawMdMore(tapped = false) {
  const bar = $("#md-bar"), b = $("#md-more");
  if (tapped) bar.classList.toggle("all");
  const all = bar.classList.contains("all");
  b.textContent = all ? "−" : "＋";
  b.title = b.ariaLabel = t(all ? "md.fewer" : "md.all");
}
