// Kwesto – the interface: ideas (server: game/ideas.py). Noted, but not promised: their card in a project and
// below the quest lists, their version of the quest form, and "Plan", which makes a real quest of one.

const PLAN_LIGHT_MS = 600;   // as long as .idea.light in style.css
let ideaId = null;           // the idea open in the quest form (editId in app.js is only for quests)

const isIdeaForm = () => questForm.kind.value === "idea";
const ideasOf = (projectId) => S.ideas.filter((i) => i.project_id === projectId);

// One idea: a dashed frame, because nothing is settled yet. A tap opens the form.
function ideaRow(i) {
  const note = i.note ? `<button type="button" class="mini" data-action="idea-note" data-id="${i.id}" title="${t("quest.note")}">${icon("note")}</button>` : "";
  return `<div class="idea" data-action="idea-edit" data-id="${i.id}" title="${t("idea.edit")}" tabindex="0">
    ${icon("bulb", 3)}
    <div class="title">${esc(i.title)}<br><small>${stars(i.weight)} ${esc(t("idea.since", { date: fmtDate(i.created_day) }))}${withTags(i)}</small></div>
    ${note}<button type="button" class="btn small" data-action="idea-plan" data-id="${i.id}">${esc(t("idea.plan"))} ${icon("right")}</button>
  </div>`;
}

// The card, only there when there are ideas. projectId null = the ones without a project.
function ideasCard(projectId = null) {
  const list = ideasOf(projectId);
  if (!list.length) return "";
  return `<div class="card ideas" data-list-card="idea">
    <div class="list-head"><h2>${icon("bulb")} ${esc(t("idea.title"))} · ${list.length}</h2></div>
    ${list.map(ideaRow).join("")}
    <div class="row">${ideaButton(projectId)}</div>
  </div>`;
}
const ideaButton = (projectId) =>
  `<button type="button" class="btn grey" data-action="idea-new" data-id="${projectId ?? ""}">${esc(t("idea.add"))}</button>`;

// ------------------------------------------------------------------ The form
// The quest form with the kind "Idea": title, stars, labels, note and project. idea = null: a new one,
// `values` fills it in (a copy from the archive).
function openIdeaForm(idea, projectId = null, values = idea) {
  const f = questForm;
  openQuestForm(null);
  ideaId = idea ? idea.id : null;
  f.kind.value = "idea";
  $("#kind-choice").hidden = true;
  $("#multi-field").hidden = !!idea;
  $("#quest-remove").hidden = $("#idea-plan").hidden = !idea;
  setKey($("#quest-form-title"), idea ? "idea.edit" : "idea.new");
  setKey($("#quest-form-ok"), idea ? "save" : "create");
  if (values) {
    f.title.value = values.title;
    f.weight.value = String(values.weight);
    f.note.value = values.note || "";
    f.note.disabled = values.note_rev !== undefined;   // the long note couldn't be loaded, see fillNotes
    drawLabelPick(values.labels || []);
  }
  fillProjects(idea ? idea.project_id : projectId);
  updateForm();
  markSaved(f);
}

async function saveIdea() {
  const f = questForm;
  const values = { title: f.title.value, weight: Number(f.weight.value), note: f.note.disabled ? null : f.note.value,
                   project_id: Number(f.move.value) || null, labels: pickedLabels() };
  if (multiOn()) {
    values.lines = multiLines().slice(0, quickMax()).map(({ title, weight }) => ({ title, weight }));
    values.note = null;
    if (!values.lines.length) { f.lines.focus(); return false; }
  }
  const r = await run(ideaId ? `/api/ideas/${ideaId}/edit` : "/api/ideas", values);
  if (!r) return false;
  dialog.close();
  f.title.value = f.lines.value = "";
  if (r.ids) revealIdea(r.ids[0]);
  return true;
}

// Into the archive or the trash bin. An idea does nothing in the game, so nothing is lost today.
async function removeIdea(what) {
  if (prefs.confirm_delete && !await ask(t(`confirm.${what}_idea`))) return;
  if (await run(`/api/ideas/${ideaId}/${what}`)) dialog.close();
}

// An open to-do back to an idea. Typed changes are saved first: they are what the idea should say.
async function questToIdea() {
  const q = byId(S.quests, editId);
  if (isDirty(questForm)) {
    const answer = await askUnsaved([questTitle(q)]);
    if (!answer || (answer === "save" && !await saveQuest())) return;
  }
  // Saving may have moved it into another project: then it is a copy with a new id (game.move_quest)
  const now = byId(S.quests, savedId ?? q.id);
  savedId = null;
  if (!now) return;
  if (prefs.confirm_delete && !await ask(t("confirm.to_idea"))) return;
  const r = await run(`/api/quests/${now.id}/idea`);
  if (r) { dialog.close(); revealIdea(r.id); }
}
let savedId = null;   // the id saveQuest() just saved an edited quest under

// ------------------------------------------------------------------ Plan
// From the row (its id) or from the open form: typed changes are saved first, they are what should be planned.
async function planFrom(id) {
  if (!id) {
    id = ideaId;
    if (isDirty(questForm) && !await saveIdea()) return;
  }
  await planIdea(id);
}

// In a project it becomes a task at once. Without one the window asks: to-do, into a project, or a project of its own.
let planned = null;
function planIdea(id) {
  const idea = byId(S.ideas, id);
  if (!idea) return;
  if (idea.project_id) return doPlan(idea, { project_id: idea.project_id });
  planned = idea;
  $("#plan-idea").innerHTML = `${icon("bulb")} ${esc(idea.title)} ${stars(idea.weight)}`;
  const targets = S.quests.filter((q) => q.kind === "project" && !q.done);
  $("#plan-into").hidden = !targets.length;
  fillOptions($("#plan-project"), targets);
  $("#plan-dialog").showModal();
}

async function planAs(kind) {
  $("#plan-dialog").close();
  await doPlan(planned, kind === "task" ? { project_id: Number($("#plan-project").value) } : { kind });
}

// The bulb lights up and the frame closes, then the lists are drawn anew and the new quest blinks.
async function doPlan(idea, how) {
  let r;
  try { r = await api(`/api/ideas/${idea.id}/plan`, how); } catch (e) { return toast(e.message, "error"); }
  dialog.close();
  const row = ideaElement(idea.id);
  if (row && !isCalm()) {
    row.classList.add("light");
    await new Promise((done) => setTimeout(done, PLAN_LIGHT_MS));
  }
  await load().catch((e) => toast(e.message, "error"));
  const q = byId(S.quests, r.id);
  if (!q) return;
  toast(t("idea.planned"));
  // Stay where you are, if the new quest can be seen from here
  if ((q.kind === "todo" ? q.project_id : null) === projectOpen) revealQuest(q);
}

function revealQuest(q) {
  const el = $(`#page-quests .quest[data-id="${q.id}"]`);
  if (!el) return;
  el.scrollIntoView({ block: "nearest" });
  markFound(el, "found");
}

// ------------------------------------------------------------------ Finding one
const ideaElement = (id) => $(`#page-quests .idea[data-id="${id}"]`);
function revealIdea(id) {
  const el = ideaElement(id);
  if (!el) return;
  el.scrollIntoView({ block: "nearest" });
  markFound(el, "found");
}

async function goToIdea(id) {
  if (!(await leaveDrafts("quests"))) return;   // the search stays open
  const idea = byId(S.ideas, id);
  $("#search-dialog").close();
  openTab("quests");
  projectOpen = idea.project_id;
  drawQuests();
  ideaElement(id)?.scrollIntoView({ block: "center" });
  revealIdea(id);
}

// ------------------------------------------------------------------ A project goes: what about its ideas?
// "keep", "along" or "" (cancel). Asked every time, also when the question before deleting is switched off.
function askIdeas(what, n) {
  $("#project-ideas-text").innerHTML = `${esc(t(`confirm.${what}_project`))}<br><br>${esc(t(n === 1 ? "idea.ask_one" : "idea.ask", { n }))}`;
  return dialogAnswer($("#project-ideas"));
}
