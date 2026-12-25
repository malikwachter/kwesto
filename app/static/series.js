// Kwesto – the interface: projects that follow one another (server: game/series.py). The forts above a project's
// card, the window with all parts, the window when a project is finished (follow-up, ideas, look back) and the field
// "Continues …" in the project form and the archive.

const FINISH_WAIT_MS = 1200;   // the last brick falls first (siege.js), then the window opens
let seriesBuilt = null;        // the project just made as a follow-up: its fort builds itself once

// "Website v1.2", "Website v1.3" → "v1.2", "v1.3": the words they all start with are left out
function shortNames(titles) {
  const words = titles.map((x) => x.split(" "));
  let same = 0;
  while (words.every((w) => w.length > same + 1 && w[same] === words[0][same])) same++;
  return words.map((w) => w.slice(same).join(" "));
}
const partTitle = (q) => q.title || t("archive.erased");

// The forts: conquered ones green, this one gold, a road between them. A tap opens the whole series.
function seriesRow(p) {
  if (!p.series) return "";
  const { parts, more, look } = p.series, names = shortNames(parts.map(partTitle));
  const built = seriesBuilt === p.id;
  if (built) seriesBuilt = null;
  return `<button type="button" class="series${built ? " build" : ""}" data-action="series" data-id="${p.id}" aria-label="${esc(t("series.open"))}">
      ${more ? `<span class="more">+${more}</span><i class="way-bit"></i>` : ""}${parts.map((q, i) => `${i ? '<i class="way-bit"></i>' : ""}
      <span class="named ${q.id === p.id ? "now" : q.done ? "won" : ""}">${icon("fort", 3)}<span>${esc(names[i])}</span></span>`).join("")}</button>
    ${look ? `<details class="look"><summary>${esc(t("look.of", { title: partTitle(look) }))}</summary>${lookText(look)}</details>` : ""}`;
}

const lookText = (q) => ["went_well", "next_time"].filter((k) => q[k])
  .map((k) => `<p><b>${esc(t("look." + k))}</b><br><span class="look-text">${esc(q[k])}</span></p>`).join("");

// ------------------------------------------------------------------ All parts
let seriesParts = [];
async function openSeries(id) {
  try { seriesParts = (await api(`/api/quests/${id}/series`)).parts; } catch (e) { return toast(e.message, "error"); }
  const won = seriesParts.filter((q) => q.done_day);
  $("#series-body").innerHTML = seriesParts.map((q) => {
    const line = q.done_day ? [fmtDate(q.done_day), t("archive.task_count", { n: q.tasks }), q.early === null ? ""
      : q.early > 0 ? t("archive.early", { n: q.early }) : q.early < 0 ? t("archive.overdue", { n: -q.early }) : t("archive.on_time")]
      : [t("project.tasks", { done: q.tasks_done, total: q.tasks }), q.due ? t("archive.due", { date: fmtDate(q.due) }) : ""];
    return `<button type="button" class="shop-row archive-row part${String(q.id) === String(id) ? " now" : ""}" data-action="series-part" data-id="${q.id}" ${q.erased ? "disabled" : ""}>
      <span class="${q.done_day ? "won" : "running"}">${icon("fort", 3)}</span>
      <span class="title">${esc(partTitle(q))}<br><small class="muted">${line.filter(Boolean).join(" · ")}</small></span></button>`;
  }).join("") + `<p class="muted">${esc(t("series.sum", { n: won.length, tasks: won.reduce((sum, q) => sum + q.tasks, 0) }))}</p>`;
  $("#series-dialog").showModal();
}

// A part still on the quest page opens there, an older one like in the archive.
function openPart(id) {
  const q = byId(seriesParts, id);
  if (byId(S.quests, id)) return goToProject(id);
  openEntry({ ...q, counts: false }, q.trashed ? "trash" : "archive");
}

function goToProject(id) {
  document.querySelectorAll("dialog[open]").forEach((box) => box.close());
  openTab("quests");
  projectOpen = id;
  drawQuests();
  scrollTo(0, 0);
}

// ------------------------------------------------------------------ A project is finished
let finishing = null;            // what the server offers for it (game.follow_offer)
const finishAsked = new Set();   // projects this page has asked about already

// After every load: finished today, with ideas left or part of a series, and not answered yet. Also when a widget
// or another device ticked the last task.
function askFinish() {
  for (const p of S.quests) if (p.kind === "project" && !p.finish_ask) finishAsked.delete(p.id);
  const p = S.quests.find((q) => q.finish_ask && !finishAsked.has(q.id));
  if (!p) return;
  setTimeout(() => {
    if (!byId(S?.quests || [], p.id)?.finish_ask || finishAsked.has(p.id) || document.hidden || !$("#battle").hidden || $("dialog[open]")) return;
    finishAsked.add(p.id);
    openFinish(p.id);
  }, isCalm() ? 0 : FINISH_WAIT_MS);
}

// unfold: "follow" or "look", the line that is open at once (from its button)
async function openFinish(id, unfold = "") {
  try { finishing = await api(`/api/quests/${id}/finish`); } catch (e) { return toast(e.message, "error"); }
  const { follow, ideas } = finishing, f = $("#finish-form");
  f.reset();
  $("#finish-title").textContent = t("finish.title", { title: finishing.title });
  $("#finish-paid").innerHTML = `${sprite("raid_fort", 3, "dim")}<div>${finishing.xp === null ? "" : `<b>${t("archive.bonus", finishing)}</b>`}
    ${finishing.crit ? `<br><small class="muted">${icon("crit")} ×${finishing.crit}</small>` : ""}</div>`;
  $("#finish-follow").hidden = !follow;
  $("#finish-follow").open = !!follow && unfold === "follow";
  $("#finish-look").open = unfold === "look";
  f.went_well.maxLength = f.next_time.maxLength = S.limits.look_back_max;
  f.went_well.value = finishing.went_well || "";
  f.next_time.value = finishing.next_time || "";
  f.querySelectorAll("[data-icon]").forEach((el) => (el.outerHTML = icon(el.dataset.icon, 3)));
  if (follow) {
    $("#finish-next").textContent = ideas ? t("finish.next_ideas", { title: follow.title, ideas: ideasCount(ideas) }) : follow.title;
    f.title.value = follow.title;
    f.due.min = S.today;
    $("#finish-take-ideas").hidden = !ideas;
    $("#finish-ideas-text").textContent = ideasCount(ideas);
    $("#finish-take-note").hidden = !follow.note;
    $("#finish-take-work").hidden = !follow.work;
    $("#finish-work-text").textContent = follow.work?.streak ? t("follow.work_streak", { n: follow.work.streak }) : t("follow.work");
  }
  drawFinish();
  $("#finish-dialog").showModal();
}

const ideasCount = (n) => t(n === 1 ? "finish.idea" : "finish.ideas", { n });

// The line about the ideas goes while they come along, and "Create" takes the place of "Done".
function drawFinish() {
  const f = $("#finish-form"), making = $("#finish-follow").open;
  $("#finish-ideas").hidden = !finishing.ideas || (making && f.take_ideas.checked);
  $("#finish-ideas-line").textContent = ideasCount(finishing.ideas);
  setKey($("#finish-ok"), making ? "create" : "finish.done");
  $("#finish-ok").classList.toggle("gold", making);
  f.title.required = making;   // a hidden empty field must not block "Done"
  f.due.disabled = !making;
}
$("#finish-form").addEventListener("change", drawFinish);
$("#finish-follow").addEventListener("toggle", () => finishing && drawFinish());

$("#finish-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = e.currentTarget, making = $("#finish-follow").open;
  const values = { went_well: f.went_well.value, next_time: f.next_time.value };
  if (!$("#finish-ideas").hidden) values.ideas = f.ideas.value;
  if (making) {
    values.follow = { title: f.title.value, due: f.due.value || null, ideas: f.take_ideas.checked, shape: f.take_shape.checked,
                      note: f.take_note.checked, work: f.take_work.checked };
  }
  const r = await run(`/api/quests/${finishing.id}/finish`, values);
  if (!r) return;
  $("#finish-dialog").close();
  if (making) {
    seriesBuilt = r.id;
    goToProject(r.id);
    toast(t("follow.made"));
  } else if ($("#archive-dialog").open) openEntry(archived.entry, archived.from);   // its look back is new
});

// Closed with Esc or the back gesture: no answer, so the ideas stay. It doesn't ask again.
$("#finish-dialog").addEventListener("cancel", () => {
  if (byId(S.quests, finishing.id)?.finish_ask) api(`/api/quests/${finishing.id}/finish`, {}).then(load).catch(() => {});
});

// The button on a project finished today
const finishButton = (p) => p.done && p.finish_ask !== undefined
  ? `<button type="button" class="btn" data-action="finish-open" data-id="${p.id}">${esc(t("finish.button"))}</button>` : "";

// ------------------------------------------------------------------ "Continues …"
// The projects to choose from come from the server: most of them are only in the archive. Without an answer (offline)
// the field stays away and nothing is sent.
const askEarlier = (id) => api("/api/earlier-projects" + (id ? `?for=${id}` : "")).catch(() => ({ projects: [] }));
function fillEarlier(select, { projects, before }) {
  if (before && !projects.some((q) => q.id === before)) projects.push({ id: before, title: t("archive.erased") });
  fillOptions(select, [{ id: "", title: t("series.none") }, ...projects]);
  select.value = before || "";
  return projects.length > 0;
}

// In the project form: asked for once per opened form, when it is one for a project
let followsAsked = false, followsReady = false;
function resetFollows() {
  followsAsked = followsReady = false;
  $("#follows-field").hidden = true;
  questForm.follows.replaceChildren();
}
async function drawFollowsField() {
  const project = questForm.kind.value === "project" && !copyMode;
  $("#follows-field").hidden = !project || !followsReady;
  if (!project || followsAsked) return;
  followsAsked = true;
  const id = editId, answer = await askEarlier(id);
  if (id !== editId || !dialog.open) return;
  const untouched = !isDirty(questForm), some = fillEarlier(questForm.follows, answer);
  followsReady = some;
  $("#follows-field").hidden = !some || questForm.kind.value !== "project";
  if (untouched) markSaved(questForm);   // the filled field is no change of the player's
}

// In the archive: saved as soon as it is chosen
async function drawArchiveSeries(entry, full) {
  const finished = entry.kind === "project" && !!entry.done_day;
  $("#archive-series").hidden = !finished;
  $("#archive-follows").hidden = true;
  if (!finished) return;
  $("#archive-look").innerHTML = lookText(full);
  $("#archive-follow").hidden = !full.can_follow;
  const answer = await askEarlier(entry.id);
  if (archived.entry.id === entry.id) $("#archive-follows").hidden = !fillEarlier($("#archive-before"), answer);
}
$("#archive-before").addEventListener("change", (e) =>
  run(`/api/quests/${archived.entry.id}/follows`, { follows_id: Number(e.target.value) || null }));
