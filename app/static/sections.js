// Kwesto – the interface: a project's tasks in groups (server: game/sections.py). By the player's own sections,
// by first label or as one list (pref "task_group", in the ⇅ menu). Order and filter work inside each group.

const SECTION_FOLD_MS = 550;      // as long as .sec.finished and .sec-body.closing in quest-page.css
const groupFold = new Map();      // group key → folded, for groups without a row of their own on the server
const groupDone = new Map();      // group key → was it finished when last drawn: only then it folds in front of you
const groupClosing = new Set();   // … these are just doing that
let groupOpened = null;           // the group just tapped open, it unfolds once

// The groups of a project's tasks: [{ key, section, head (HTML), tasks }], null = one plain list.
function taskGroups(p, tasks) {
  const by = prefs.task_group, rest = [];
  let groups;
  if (by === "label") {
    groups = (S.labels || []).map((l) => ({ key: `${p.id}l${l.id}`, id: l.id, head: labelTag(l), tasks: [] }));
  } else if (by === "section") {
    groups = (p.sections || []).map((s) => ({ key: `${p.id}s${s.id}`, id: s.id, section: s, head: `<b>${esc(s.name)}</b>`, tasks: [] }));
  } else return null;
  // With several labels a task stands under its first one
  for (const q of tasks) (groups.find((g) => g.id === (by === "label" ? questLabels(q)[0]?.id : q.section_id))?.tasks || rest).push(q);
  if (by === "label") groups = groups.filter((g) => g.tasks.length);   // an empty section stays: it was made on purpose
  if (!groups.length) return null;
  if (rest.length) groups.push({ key: `${p.id}${by}0`, head: `<b class="muted">${esc(t(by === "label" ? "list.no_label" : "section.none"))}</b>`, tasks: rest });
  return groups;
}

const groupFinished = (g) => g.tasks.length > 0 && g.tasks.every((q) => q.done);
// Folded as the player left it, else once all its tasks are done. The search's target is always in view.
function groupFolded(g) {
  if (g.tasks.some((q) => q.id === revealId)) return false;
  return (g.section ? g.section.folded : groupFold.get(g.key)) ?? groupFinished(g);
}

function taskList(p, tasks) {
  const groups = taskGroups(p, tasks);
  if (!groups) return questList("task", tasks, t("project.no_tasks"));
  const { list, hidden } = viewList("task", tasks);
  return groups.map((g) => taskGroup(g, list.filter((q) => g.tasks.includes(q)))).join("") + hiddenLine("task", hidden);
}

function taskGroup(g, shown) {
  const done = g.tasks.filter((q) => q.done).length, total = g.tasks.length, finished = groupFinished(g);
  let folded = !picking && groupFolded(g);
  if (folded && finished && groupDone.get(g.key) === false && !isCalm()) {   // its last task was ticked just now
    groupClosing.add(g.key);
    setTimeout(() => { groupClosing.delete(g.key); if (S) drawQuests(); }, SECTION_FOLD_MS);
  }
  groupDone.set(g.key, finished);
  const closing = groupClosing.has(g.key);
  if (closing) folded = false;
  const opened = groupOpened === g.key;
  if (opened) groupOpened = null;
  // Finished: all its tasks as they are, a second fold for "done" inside would hide them again
  const rows = finished && !picking ? shown.map(prefs.compact ? compactQuest : questRow).join("") : groupRows("task", shown, prefs.compact ? compactQuest : questRow);
  return `<div class="sec${closing ? " finished" : ""}">
      <button type="button" class="sec-fold" data-action="section-fold" data-id="${g.key}" aria-expanded="${!folded}">
        ${icon(folded ? "right" : "down")}<span class="sec-name">${g.head}</span><small>${done}/${total}${finished ? ` ${icon("tick")}` : ""}</small>
        <span class="mini-bar"><i style="width:${total ? done / total * 100 : 0}%"></i></span></button>
      ${g.section ? `<button type="button" class="mini" data-action="section-edit" data-id="${g.section.id}" title="${t("section.edit")}" aria-label="${t("section.edit")}">${icon("edit")}</button>` : ""}
    </div>${folded ? "" : `<div class="sec-body${closing ? " closing" : opened ? " opening" : ""}">${rows}</div>`}`;
}

function foldGroup(key) {
  if (picking) return;   // all unfolded while choosing, so nothing is chosen unseen
  const p = byId(S.quests, projectOpen);
  const g = taskGroups(p, S.quests.filter((q) => q.project_id === p.id && q.kind === "todo"))?.find((x) => x.key === key);
  if (!g) return;
  const folded = !groupFolded(g);
  // What it would do by itself is not kept: a section opened again folds once it is finished
  const keep = folded === groupFinished(g) ? null : folded;
  if (!folded) groupOpened = key;
  if (g.section) {
    g.section.folded = keep;
    api(`/api/sections/${g.section.id}`, { folded: keep }).catch((e) => toast(e.message, "error"));
  } else if (keep === null) groupFold.delete(key);
  else groupFold.set(key, keep);
  drawQuests();
}

// ------------------------------------------------------------------ The window: new, rename, move, delete
let sectionEditing = null;   // the id of the section being changed, null = a new one
const projectSections = () => byId(S.quests, projectOpen)?.sections || [];
const sectionButton = (p) => p.done || !p.sections || p.sections.length >= S.limits.sections_max ? ""
  : `<button type="button" class="btn grey" data-action="section-new">${esc(t("section.add"))}</button>`;

function openSectionBox(id = null) {
  sectionEditing = id;
  const f = $("#section-form");
  f.name.maxLength = S.limits.section_name_max;
  f.name.value = id ? byId(projectSections(), id).name : "";
  setKey($("#section-title"), id ? "section.edit" : "section.new");
  setKey($("#section-ok"), id ? "save" : "create");
  $("#section-tools").hidden = !id;
  drawSectionMoves();
  $("#section-dialog").showModal();
  f.name.focus();
}

function drawSectionMoves() {
  const at = projectSections().findIndex((s) => s.id === sectionEditing);
  $("#section-up").disabled = at <= 0;
  $("#section-down").disabled = at === projectSections().length - 1;
}

$("#section-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const name = e.currentTarget.name.value;
  const r = await run(sectionEditing ? `/api/sections/${sectionEditing}` : "/api/sections", { name, project_id: projectOpen });
  if (!r) return;
  $("#section-dialog").close();
  if (!sectionEditing && prefs.task_group !== "section") {   // otherwise the new one would show nowhere
    savePref("task_group", "section");
    drawQuests();
  }
});

// Moves at once, the window stays open for the next step
async function moveSection(up) {
  if (await run(`/api/sections/${sectionEditing}`, { up })) drawSectionMoves();
}

async function deleteSection() {
  const { name } = byId(projectSections(), sectionEditing);
  if (!(await ask(t("section.delete_ask", { name }), { level: "danger" }))) return;
  if (await run(`/api/sections/${sectionEditing}/delete`)) $("#section-dialog").close();
}

// ------------------------------------------------------------------ The quest form's field
// Only for a task of a project with sections. Another project chosen above: its sections, none picked yet.
let sectionsFrom = null;   // the project whose sections the field holds
function fillSections(chosen = null) {   // when the form opens
  sectionsFrom = null;
  drawSectionField(chosen);
  drawFormLines();
}
function drawSectionField(chosen = null) {
  const f = questForm, moving = !$("#move-field").hidden;
  const from = f.kind.value !== "todo" || planMode ? null
    : moving ? Number(f.move.value) || null : taskOf || byId(S.quests, editId || 0)?.project_id || null;
  const sections = byId(S.quests, from || 0)?.sections || [];
  if (from !== sectionsFrom) {
    sectionsFrom = from;
    fillOptions(f.section, [{ id: "", title: t("section.none") }, ...sections.map((s) => ({ id: s.id, title: s.name }))]);
    f.section.value = sections.some((s) => s.id === chosen) ? String(chosen) : "";
  }
  $("#section-field").hidden = !sections.length;
}
