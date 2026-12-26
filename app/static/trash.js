// The trash bin (server: game/trash.py): a window from its button below the archive. What was thrown away, the
// oldest first, because that goes next. An entry opens in the archive's popup (openArchived in hero.js).
const TRASH_DAYS = [7, 30, 90, 365, 0];   // the setting's choices, 0 = never. Must match TRASH_DAYS in game/knobs.py
const TRASH_FALL_MS = 700;                // as long as .falling-out in style.css
let TR = { entries: [], next: null, over: 0, mark: "" };

async function openTrash() {
  if (await loadTrash()) $("#trash-dialog").showModal();
}

// more = true: the next page is added below; otherwise the list starts again. Returns true when it was loaded.
async function loadTrash(more = false) {
  const from = TR;
  try {
    const page = await api("/api/trash" + (more && TR.next ? "?" + new URLSearchParams({ after: TR.next }) : ""));
    if (more && TR !== from) return false;   // tapped twice, or the list started again meanwhile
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
  $("#trash-empty").hidden = !TR.over;   // over: without what still counts today
}

// Right: that it still counts today, the days left, or the day it left the list when nothing is erased by itself.
function trashRow(q) {
  const left = q.counts ? t("archive.counts") : q.left === null ? fmtDate(q.done_day || q.removed_day) : t(q.left === 1 ? "trash.left_one" : "trash.left", { n: q.left });
  return `<button type="button" class="shop-row archive-row" data-action="trash-entry" data-counts="${q.counts}" data-id="${q.id}">
      <span class="title">${entrySign(q)}${esc(q.title)}<br><small class="muted">${archiveDetails(q)}</small></span>
      <small>${left}</small></button>`;
}

// Asks once, with the number. Then the rows fall out of the list, one after the other. What still counts today stays.
async function emptyTrash() {
  if (!(await ask(t(TR.over === 1 ? "trash.empty_ask_one" : "trash.empty_ask", { n: TR.over }), { level: "danger" }))) return;
  try { await api("/api/trash/empty", { mark: TR.mark }); } catch (e) {
    toast(e.message, "error");
    if (e.key === "error.trash_changed") await loadTrash();   // it holds something else than you were asked about
    return;
  }
  await forgetErased();
  if (!isCalm()) {
    $("#trash-body").classList.add("falling-out");
    await new Promise((done) => setTimeout(done, TRASH_FALL_MS));
    $("#trash-body").classList.remove("falling-out");
  }
  if (!(await loadTrash()) || !TR.entries.length) $("#trash-dialog").close();
  toast(t("archive.purged"));
  archiveFilter(AR.show, AR.words);   // the number on the button
}
