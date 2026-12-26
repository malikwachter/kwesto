// Kwesto – the interface: making more quests of one. A checklist item becomes a to-do of its own, and an open
// to-do or task is split in two (server: split_quest and open_item in game/quests.py).

const ITEM_LEAVE_MS = 500, CRACK_MS = 400;   // as long as .leaving and .crack in style.css
let itemOf = null;   // { quest, id }: the checklist item the open form makes a quest of

// ------------------------------------------------------------------ Item -> quest
// The item only leaves its list when the new quest is really made: "Cancel" changes nothing.
function takeItem(itemId) {
  const q = byId(S.quests, checklistId), item = byId(q.checklist, itemId), f = questForm;
  $("#checklist-dialog").close();
  openQuestForm(null, null, q.project_id);   // a project's item becomes a task of the same project
  itemOf = { quest: q, id: item.id };
  f.kind.value = "todo";
  f.title.value = item.text;
  f.weight.value = "1";
  $("#kind-choice").hidden = $("#multi-field").hidden = true;
  updateForm();
  fillSections(q.section_id);   // the same section too
  markSaved(f);
}

// Afterwards the list opens once more: the item walks out, then it is drawn without it.
function itemLeaves({ quest, id }) {
  drawChecklist(quest);
  showSheet($("#checklist-dialog"));
  const row = $(`#checklist-items [data-item="${id}"]`);
  if (isCalm() || !row) return drawChecklist();
  row.classList.add("leaving");
  setTimeout(() => { if (checklistId === quest.id) drawChecklist(); }, ITEM_LEAVE_MS);
}

// ------------------------------------------------------------------ Split
let split = null;   // { quest, big: which half has two of three stars, second: the ids of its items }

async function openSplit() {
  const q = await savedEdit();
  if (!q) return;
  try { await api(`/api/quests/${q.id}/split`, { check: true }); } catch (e) { return toast(e.message, "error"); }
  dialog.close();
  split = { quest: q, big: 0, second: new Set() };
  const f = $("#split-form");
  f.reset();
  f.first.value = q.title;
  $("#split-of").innerHTML = `${esc(q.title)} ${stars(q.weight)}`;
  drawSplit();
  $("#split-dialog").showModal();
  f.second.focus();
}

// Only what stands below the two names: redrawing the names would throw away what is typed.
function drawSplit() {
  const { quest: q, big, second } = split;
  [0, 1].forEach((half) => {
    const arrow = (action, id, tip) =>
      `<button type="button" class="tool-btn" data-action="${action}" data-id="${id}" title="${t(tip)}" aria-label="${t(tip)}">${icon(half ? "up" : "down")}</button>`;
    const three = q.weight === 3, weight = three && half === big ? 2 : 1;
    const items = q.checklist.filter((i) => second.has(i.id) === !!half);
    $(`#split-half-${half}`).innerHTML = `<div class="half-line"><span>${stars(weight)}</span>${weight === 2 ? arrow("split-star", half, "split.move_star") : ""}</div>
      ${items.map((i) => `<div class="half-line half-item ${i.done ? "done" : ""}"><span>${icon(i.done ? "checkbox_done" : "checkbox")} ${esc(i.text)}</span>${arrow("split-item", i.id, "split.move_item")}</div>`).join("")}`;
  });
}

function moveSplitItem(id) {
  if (!split.second.delete(id)) split.second.add(id);
  drawSplit();
}

async function doSplit() {
  const f = $("#split-form"), box = $("#split-dialog"), own = split;
  const still = () => box.open && split === own;   // closed meanwhile, or open for another quest: leave the window alone
  let r;
  try {
    r = await api(`/api/quests/${split.quest.id}/split`,
      { titles: [f.first.value, f.second.value], big: split.big, items: [...split.second] });
  } catch (e) { return toast(e.message, "error"); }
  if (!isCalm() && still()) {   // the two halves break apart
    box.classList.add("crack");
    await new Promise((done) => setTimeout(done, CRACK_MS));
    box.classList.remove("crack");
  }
  if (still()) box.close();
  await load().catch((e) => toast(e.message, "error"));
  const q = byId(S.quests, r.id);
  if (q && q.project_id === projectOpen) revealQuest(q);
}
let busySplit = null;   // a second tap while the request runs must not split it twice
$("#split-form").addEventListener("submit", (e) => {
  e.preventDefault();
  busySplit ??= doSplit().finally(() => { busySplit = null; });
});
