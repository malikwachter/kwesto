// The trash bin (server: game/trash.py): a window from its button below the archive. Everything deleted, the
// oldest first, because that goes next. An entry opens in the archive's popup (showArchived in hero.js).
const TRASH_DAYS = [7, 30, 90, 365, 0];   // the setting's choices, 0 = never. Must match TRASH_DAYS in game/knobs.py
const TRASH_FALL_MS = 700;                // as long as .falling-out in style.css
let TR = { entries: [], next: null, count: 0 };

async function openTrash() {
  if (await loadTrash()) $("#trash-dialog").showModal();
}

// more = true: the next page is added below; otherwise the list starts again. Returns true when it was loaded.
async function loadTrash(more = false) {
  try {
    const page = await api("/api/trash" + (more && TR.next ? "?" + new URLSearchParams({ after: TR.next }) : ""));
    TR = { ...page, entries: more ? [...TR.entries, ...page.entries] : page.entries };
  } catch (e) { toast(e.message, "error"); return false; }
  drawTrash();
  return true;
}

function drawTrash() {
  $("#trash-body").innerHTML = TR.entries.length
    ? (TR.days ? `<p class="muted">${t("trash.after", { n: TR.days })}</p>` : "") + TR.entries.map(trashRow).join("")
      + (TR.next ? `<button type="button" class="btn small grey archive-more" data-action="trash-more">${t("archive.more")}</button>` : "")
    : `<p class="muted">${t("trash.nothing")}</p>`;
  $("#trash-empty").hidden = !TR.entries.length;
}

// Right: the days left, or the day it was deleted when nothing is erased by itself.
function trashRow(q) {
  const left = q.left === null ? fmtDate(q.deleted_day) : t(q.left === 1 ? "trash.left_one" : "trash.left", { n: q.left });
  return `<button type="button" class="shop-row archive-row" data-action="trash-entry" data-id="${q.id}">
      <span class="title">${q.kind === "project" ? icon("finish") + " " : ""}${esc(q.title)}<br><small class="muted">${trashDetails(q)}</small></span>
      <small>${left}</small></button>`;
}

function trashDetails(q) {
  if (q.kind === "daily" || q.kind === "habit") return archiveDetails(q);
  return [
    q.kind === "project" ? t("kind.project") : q.project ? t("trash.task_of", { project: esc(q.project) }) : t("kind.todo"),
    icon("star").repeat(q.weight),
    t("archive.created", { date: fmtDate(q.created_day) }),
    q.due ? t("archive.due", { date: fmtDate(q.due) }) : "",
    q.kind === "project" ? t("archive.task_count", { n: q.tasks }) : "",
  ].filter(Boolean).join(" · ");
}

async function openTrashed(id) {
  const entry = TR.entries.find((q) => q.id === id);
  if (!entry) return;
  let full;
  try { full = (await api(`/api/trash/${id}`)).quest; } catch (e) { toast(e.message, "error"); return; }
  const tasks = (full.task_list || []).map((q) =>
    `<div class="shop-row"><span class="title">${icon(q.done ? "checkbox_done" : "checkbox")} ${esc(q.title)}</span><span>${icon("star").repeat(q.weight)}</span></div>`);
  showArchived({ entry, full, from: "trash" }, t("trash.deleted", { date: fmtDate(entry.deleted_day) }) + " · " + trashDetails(entry), tasks.join(""));
}

// Asks once, with the number. Then the rows fall out of the list, one after the other.
async function emptyTrash() {
  if (!(await ask(t(TR.count === 1 ? "trash.empty_ask_one" : "trash.empty_ask", { n: TR.count }), { level: "danger" }))) return;
  try { await api("/api/trash/empty", {}); } catch (e) { toast(e.message, "error"); return; }
  if (!isCalm()) {
    $("#trash-body").classList.add("falling-out");
    await new Promise((done) => setTimeout(done, TRASH_FALL_MS));
    $("#trash-body").classList.remove("falling-out");
  }
  $("#trash-dialog").close();
  toast(t("trash.emptied"));
  archiveFilter(AR.show, AR.words);   // the number on the button
}
