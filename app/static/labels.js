// ------------------------------------------------------------------ Labels (game/labels.py)
// The player's own colored tags on quests: picked in the quest form, made and changed in a small box
// (from the form's "+ New" or from ⚙ Game → Labels). Order only, the server says no more about them.
// Drawing a tag (labelTag, labelDots) is in core.js, the lists' label filter in quests.js.
// How many colors, labels and labels per quest there are: S.limits (the server's knobs.py), no copy here.

// The form's picker: the account's labels as tags, each with a hidden check box, so the form's
// unsaved-changes check and "duplicate" see them like any other field. A fourth one can't be ticked.
function drawLabelPick(chosen) {
  const full = chosen.length >= S.limits.labels_per_quest;
  $("#label-pick").classList.toggle("full", full);
  $("#label-pick").innerHTML = (S.labels || []).map((l) => {
    const on = chosen.includes(l.id);
    return `<label class="label-choice${on ? " on" : ""}"><input type="checkbox" name="labels" value="${l.id}"
      ${on ? "checked" : ""} ${!on && full ? "disabled" : ""}>${labelTag(l)}</label>`;
  }).join("") + ((S.labels || []).length < S.limits.labels_max
    ? `<button type="button" class="label-add" data-action="label-new">${t("label.add_new")}</button>` : "");
  drawFormLines();
}
const pickedLabels = () => [...questForm.querySelectorAll("[name=labels]:checked")].map((c) => Number(c.value));
$("#label-pick").addEventListener("change", () => drawLabelPick(pickedLabels()));

let labelEditing = null;    // the label being changed, null = a new one
let labelForQuest = false;  // opened from the quest form: a new label is ticked there right away

function openLabelBox(label = null, forQuest = false) {
  labelEditing = label;
  labelForQuest = forQuest;
  const f = $("#label-form");
  f.name.maxLength = S.limits.label_name_max;
  f.name.value = label?.name || "";
  const color = label?.color || ((S.labels || []).length % S.limits.label_colors) + 1;   // a new one: the next color in turn
  $("#label-colors").innerHTML = Array.from({ length: S.limits.label_colors }, (_, i) => i + 1).map((c) =>
    `<label class="label-swatch" style="--l: var(--label${c})"><input type="radio" name="color" value="${c}"
      ${c === color ? "checked" : ""} aria-label="${t("label.color", { n: c })}"><span></span></label>`).join("");
  setKey($("#label-form-title"), label ? "label.edit" : "label.new");
  setKey($("#label-ok"), label ? "save" : "create");
  $("#label-delete").hidden = !label;
  drawLabelPreview();
  $("#label-dialog").showModal();
  f.name.focus();
}

function drawLabelPreview() {
  const f = $("#label-form");
  $("#label-preview").innerHTML = labelTag({ name: f.name.value.trim() || t("label.name"), color: Number(f.color.value) });
}
$("#label-form").addEventListener("input", drawLabelPreview);

$("#label-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = e.currentTarget;
  const chosen = labelForQuest ? pickedLabels() : null;   // read before the reload draws the page again
  const r = await run(labelEditing ? `/api/labels/${labelEditing.id}` : "/api/labels",
                      { name: f.name.value, color: Number(f.color.value) });
  if (!r) return;
  $("#label-dialog").close();
  if (chosen) drawLabelPick(!labelEditing && chosen.length < S.limits.labels_per_quest ? [...chosen, r.id] : chosen);
});

// Deleting takes it off every quest (the quests stay): asked first, it can't be undone.
async function deleteLabel() {
  const l = labelEditing;
  if (!(await ask(t("label.delete_ask", { name: l.name }), { level: "danger" }))) return;
  if (await run(`/api/labels/${l.id}/delete`)) $("#label-dialog").close();
}

// ⚙ Quests → Labels: every label as its tag, a tap opens the box to rename, recolor or delete it.
function drawLabelSettings() {
  const labels = S.labels || [];
  return `<div class="label-pick">${labels.map((l) =>
      `<button type="button" class="label-choice on" data-action="label-edit" data-id="${l.id}">${labelTag(l)}</button>`).join("")}
      ${labels.length < S.limits.labels_max ? `<button type="button" class="label-add" data-action="label-new">${t("label.add")}</button>` : ""}</div>
    ${labels.length ? "" : `<p class="muted">${t("settings.labels_none")}</p>`}`;
}
