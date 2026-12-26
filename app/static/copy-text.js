// Kwesto – the interface: a project's tasks as Markdown text, to paste into release notes, a chat or a note. Only the
// page's work: the tasks are here already. Also for a project in the archive (hero.js).

let copyFrom = null;   // { title, tasks: [{ title, done, labels, section_id }], sections, ideas: [title, …] }

function openCopyText() {   // the open project, its tasks in the order chosen for the list
  const p = byId(S.quests, projectOpen);
  showCopyText({ title: p.title, sections: p.sections || [], ideas: ideasOf(p.id).map((i) => i.title),
    tasks: sortQuests("task", S.quests.filter((q) => q.project_id === p.id && q.kind === "todo")) });
}
function copyArchivedText() {
  const { entry, full } = archived;
  showCopyText({ title: entry.title, sections: full.sections, ideas: full.idea_list.map((i) => i.title),
    tasks: full.task_list.map((q) => ({ ...q, done: !!q.done_day })) });
}

function showCopyText(from) {
  copyFrom = from;
  const f = $("#copy-form"), { tasks, sections, ideas } = from;
  const groups = ["none", ...(tasks.some((q) => byId(sections, q.section_id)) ? ["section"] : []),
    ...(tasks.some((q) => questLabels(q).length) ? ["label"] : [])];
  $("#copy-groups").innerHTML = groups.map((g) =>
    `<label><input type="radio" name="group" value="${g}"><span>${t("section.group_" + g)}</span></label>`).join("");
  $("#copy-group-field").hidden = groups.length < 2;
  f.which.value = tasks.some((q) => q.done) ? "done" : "open";
  f.group.value = groups.includes(prefs.task_group) ? prefs.task_group : "none";
  f.ideas.checked = false;
  $("#copy-ideas").hidden = !ideas.length;
  $("#copy-share").hidden = APP?.share_text !== true;
  drawCopyText();
  $("#copy-dialog").showModal();
}

// Every change writes the text anew. It can be edited before copying.
function drawCopyText() {
  const f = $("#copy-form");
  f.text.value = projectText(copyFrom, { which: f.which.value, group: f.group.value, ideas: f.ideas.checked });
  f.text.scrollTop = 0;
}

// "- [x]" only where done and open ones stand next to each other. Tasks without a group come first, without a heading.
function projectText({ title, tasks, sections, ideas }, { which, group, ideas: withIdeas }) {
  const shown = tasks.filter((q) => which === "all" || !!q.done === (which === "done"));
  const line = (q) => `- ${which === "all" ? `[${q.done ? "x" : " "}] ` : ""}${q.title}`;
  const groupOf = (q) => group === "section" ? byId(sections, q.section_id) : group === "label" ? questLabels(q)[0] : null;
  const block = (name, list) => list.length ? [(name ? `## ${name}\n\n` : "") + list.join("\n")] : [];
  const parts = [`# ${title}`, ...block("", shown.filter((q) => !groupOf(q)).map(line))];
  for (const g of group === "section" ? sections : group === "label" ? S.labels || [] : []) {
    parts.push(...block(g.name, shown.filter((q) => groupOf(q)?.id === g.id).map(line)));
  }
  if (withIdeas) parts.push(...block(tPlain("idea.title"), ideas.map((i) => `- ${i}`)));
  return parts.join("\n\n") + "\n";
}

async function copyText() {
  const field = $("#copy-form").text;
  try {
    await navigator.clipboard.writeText(field.value);
    toast(t("copy.copied"));
    $("#copy-dialog").close();
  } catch {   // the clipboard needs HTTPS (or localhost) and permission: selected, to copy by hand
    field.focus();
    field.select();
    toast(t("copy.by_hand"));
  }
}

const SHARE_TEXT_MAX = 99_999;   // the app takes less than 100,000 characters
function shareText() {
  tellApp({ type: "share-text", title: copyFrom.title, text: $("#copy-form").text.value.slice(0, SHARE_TEXT_MAX) });
}

$("#copy-form").addEventListener("change", (e) => { if (e.target.name !== "text") drawCopyText(); });
