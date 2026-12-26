// Kwesto – the interface: choosing several open tasks or to-dos and changing them in one go (server: game/several.py).
// A long press on one starts it, or "Choose" in the ⇅ menu. The bar with the actions sticks to the bottom edge.

const HOLD_MS = 500, HOLD_MOVE = 10;   // a long press; further than this many pixels it is scrolling
const PICK_LISTS = ["task", "todo"];
let picking = null;   // { list: "task" (of the open project) or "todo", ids: Set }

// The list an open quest can be chosen in, null = in none. The smart view mixes the lists, so there only a project's tasks.
function pickList(q) {
  if (q?.kind !== "todo" || q.done || waitingSync.has(q.id)) return null;
  if (projectOpen) return q.project_id === projectOpen ? "task" : null;
  return q.project_id || prefs.smart ? null : "todo";
}

function startPicking(list, id = null) {
  const row = () => document.querySelector(`#page-quests .quest[data-id="${id}"]`), before = id && row()?.getBoundingClientRect().top;
  picking = { list, ids: new Set(id ? [id] : []) };
  drawQuests();
  if (!id) return;
  scrollBy(0, row().getBoundingClientRect().top - before);   // the rows are lower now: the pressed one stays under the finger
  stampPick(row());
}
function endPicking() {
  if (!picking) return;
  picking = null;
  drawQuests();
}

// A row while choosing: a mark instead of the check box, a tap anywhere chooses it.
function pickRow(q) {
  const on = picking.ids.has(q.id);
  return `<div class="quest compact pick-row${on ? " picked" : ""}" role="checkbox" aria-checked="${on}" tabindex="0" data-action="pick" data-id="${q.id}">
    <span class="pick">${icon("tick")}</span><span class="title">${esc(q.title)}</span>${labelDots(q)}${stars(q.weight)}</div>`;
}
const pickRows = (list) => list.filter(pickList).map(pickRow).join("");

function togglePick(row) {
  const id = Number(row.dataset.id), on = !picking.ids.has(id), most = S.limits.several_max;
  if (on && picking.ids.size >= most) return toast(t("pick.max", { n: most }), "error");
  if (on) picking.ids.add(id); else picking.ids.delete(id);
  row.classList.toggle("picked", on);
  row.setAttribute("aria-checked", on);
  if (on) stampPick(row);
  drawPickBar();
}
function stampPick(row) {   // the mark lands like a stamp, only the one just chosen
  row?.classList.add("stamped");
  setTimeout(() => row?.classList.remove("stamped"), 250);
}

const pickElements = () => [...document.querySelectorAll("#page-quests .pick-row")];
function pickAll() {   // all in view (the filter counts); again: none
  const rows = pickElements().slice(0, S.limits.several_max), all = rows.every((r) => picking.ids.has(Number(r.dataset.id)));
  picking.ids = new Set(all ? [] : rows.map((r) => Number(r.dataset.id)));
  drawQuests();
}

// After every drawing of the quest page. What isn't in view any more (done, moved, filtered) isn't chosen either.
function drawPickBar() {
  if (picking && (picking.list === "task") !== !!projectOpen) picking = null;   // another page of quests is open
  document.documentElement.classList.toggle("picking", !!picking);
  const bar = $("#pick-bar");
  bar.hidden = !picking || $("#page-quests").hidden;
  if (!picking) return;
  const inView = new Set(pickElements().map((r) => Number(r.dataset.id)));
  picking.ids = new Set([...picking.ids].filter((id) => inView.has(id)));
  $("#pick-count").textContent = t("pick.count", { n: picking.ids.size });
  bar.querySelectorAll("[data-pick]").forEach((b) => (b.disabled = !picking.ids.size));
}

// ------------------------------------------------------------------ The long press
$("#page-quests").addEventListener("pointerdown", (e) => {
  const row = e.target.closest(".quest[data-id]");
  if (picking || !row || e.button !== 0 || e.target.closest("button, a, summary")) return;
  const q = byId(S.quests, row.dataset.id), list = pickList(q);
  if (!list) return;
  const stop = new AbortController(), signal = stop.signal;
  const timer = setTimeout(() => {
    stop.abort();
    swallowClick();
    startPicking(list, q.id);
  }, HOLD_MS);
  signal.addEventListener("abort", () => clearTimeout(timer));
  for (const type of ["pointerup", "pointercancel", "scroll"]) addEventListener(type, () => stop.abort(), { signal, capture: true });
  addEventListener("pointermove", (m) => {
    if (Math.hypot(m.clientX - e.clientX, m.clientY - e.clientY) > HOLD_MOVE) stop.abort();
  }, { signal });
});
// Letting go after the long press would count as a click on the row that is there now
function swallowClick() {
  const stop = new AbortController(), signal = stop.signal;
  addEventListener("click", (e) => { e.stopPropagation(); e.preventDefault(); }, { capture: true, signal });
  addEventListener("pointerup", () => setTimeout(() => stop.abort(), 50), { once: true });
  addEventListener("pointercancel", () => stop.abort(), { once: true });
}
// A phone opens its own menu on a long press
$("#page-quests").addEventListener("contextmenu", (e) => {
  const row = e.target.closest(".quest[data-id]");
  if (row && matchMedia("(pointer: coarse)").matches && (picking || pickList(byId(S.quests, row.dataset.id)))) e.preventDefault();
});
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && picking && !$("dialog[open]")) endPicking(); });

// ------------------------------------------------------------------ The actions
const sendPicked = (values) => run("/api/quests/several", { ids: [...picking.ids], ...values });

// How many of the chosen ones still count today, as a sentence of its own ("" = none)
function pickedCounts() {
  const picked = S.quests.filter((q) => picking.ids.has(q.id)), n = picked.filter((q) => q.counts === true).length;
  return (n ? " " + t(n === picking.ids.size ? "pick.count_today" : n === 1 ? "pick.count_today_one" : "pick.count_today_some", { n }) : "")
    + (picked.some((q) => q.counts === "next") ? " " + t("pick.count_next") : "");
}

async function pickAction(what) {
  const n = picking.ids.size;
  if (["move", "weight", "label"].includes(what)) return openPickBox(what);
  if (prefs.confirm_delete && !await ask(t("pick.ask_" + what, { n }) + pickedCounts())) return;
  if (picking && await sendPicked({ do: what })) endPicking();
}

// One small window for the three that need a choice
function openPickBox(what) {
  const f = $("#pick-form"), n = picking.ids.size;
  f.dataset.what = what;
  $("#pick-title").textContent = t("pick.title", { n });
  $("#pick-move").hidden = what !== "move";
  $("#pick-weight").hidden = what !== "weight";
  $("#pick-labels").hidden = what !== "label";
  $("#pick-ok").hidden = what === "label";
  setKey($("#pick-ok"), what === "move" ? "pick.move" : "save");
  setKey($("#pick-close"), what === "label" ? "close" : "cancel");
  if (what === "move") {
    fillOptions(f.project, [{ id: "", title: t("new.no_project") }, ...S.quests.filter((p) => p.kind === "project" && !p.done)]);
    f.project.value = projectOpen || "";
    fillPickSections();
  }
  if (what === "weight") f.weight.value = "2";
  if (what === "label") drawPickLabels();
  $("#pick-dialog").showModal();
}
function fillPickSections() {
  const f = $("#pick-form"), sections = byId(S.quests, Number(f.project.value))?.sections || [];
  $("#pick-section").hidden = !sections.length;
  fillOptions(f.section, [{ id: "", title: t("section.none") }, ...sections.map((s) => ({ id: s.id, title: s.name }))]);
}

// A tick = all chosen ones have it, a line = some. A tap gives it to all, or takes it from all. The window stays open.
function drawPickLabels() {
  const chosen = S.quests.filter((q) => picking.ids.has(q.id));
  $("#pick-labels").innerHTML = (S.labels || []).map((l) => {
    const with_ = chosen.filter((q) => q.labels.includes(l.id)).length, all = with_ === chosen.length;
    return `<button type="button" class="menu-item pick-label" role="checkbox" aria-checked="${all ? "true" : with_ ? "mixed" : "false"}" data-action="pick-label" data-id="${l.id}">
      <span class="pick${all ? " on" : with_ ? " some" : ""}">${all ? icon("tick") : ""}</span>${labelTag(l)}</button>`;
  }).join("") || `<p class="muted">${esc(t("pick.no_labels"))}</p>`;
}
async function pickLabel(button) {
  const on = button.getAttribute("aria-checked") !== "true";
  if (await sendPicked({ do: "label", label_id: Number(button.dataset.id), on }) && picking) drawPickLabels();
}

$("#pick-form").project.addEventListener("change", fillPickSections);
$("#pick-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = e.currentTarget, what = f.dataset.what, weight = Number(f.weight.value);
  const values = what === "move" ? { project_id: Number(f.project.value) || null, section_id: Number(f.section.value) || null } : { weight };
  if (!(await sendPicked({ do: what, ...values }))) return;
  $("#pick-dialog").close();
  if (what === "move") endPicking();
  else toast(t("pick.weight_saved"));   // the rows still show today's stars
});
