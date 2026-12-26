// Kwesto – the interface: links in notes (server: game/note_links.py). A note says [[#12]], the page shows the
// title of quest 12. The "#" in the note's toolbar picks the quest with the search window (quests.js).

const NOTE_LINK_TITLE = 40;   // a longer title is cut, the whole one is the tooltip

// n = the number, links = its possible targets from the server. One that leads nowhere stays plain text.
function noteLink(n, links) {
  const to = links[n.replace(/^0+(?=\d)/, "")];   // "012" is quest 12, like for the server
  if (!to) return `#${n}`;
  const title = to.title.length > NOTE_LINK_TITLE ? to.title.slice(0, NOTE_LINK_TITLE).trimEnd() + "…" : to.title;
  return `<button type="button" class="note-link${to.done ? " done" : ""}" data-action="note-link" data-id="${to.id}" title="${esc(to.title)}">${icon("right")}${esc(title)}</button>`;
}

// To the quest or idea on the quest page. What left it opens like in the archive, a finished project's task as its project.
async function openNoteLink(id) {
  const idea = id.startsWith("i"), number = Number(id.replace("i", ""));
  if (byId(idea ? S.ideas : S.quests, number)) {
    if (!(await leaveDrafts("quests"))) return;
    document.querySelectorAll("dialog[open]").forEach((box) => box.close());
    return idea ? goToIdea(number) : goToQuest(number);
  }
  try {
    const r = await api(`/api/linked/${id}`);
    openEntry(r.entry, r.trashed ? "trash" : "archive");
  } catch (e) { toast(e.message, "error"); }
}

// ------------------------------------------------------------------ Picking one
let linkPicking = false;   // the search window is open for a link

// Which quests can be linked: not the one being edited, and not those that show another one's title
const canLink = (q) => q.id !== editId && !isWork(q) && !q.habit_id;

function pickNoteLink() {
  linkPicking = true;
  openSearch();
}
// Nothing typed yet: the tasks of the same project
function nearQuests() {
  const project = taskOf || Number(questForm.move.value) || editId;
  return project ? S.quests.filter((q) => q.project_id === project && canLink(q)) : [];
}
function setNoteLink(id) {
  const field = questForm.note;
  $("#search-dialog").close();
  field.focus();
  field.setRangeText(`[[#${id}]]`, field.selectionStart, field.selectionEnd, "end");
}
$("#search-dialog").addEventListener("close", () => { linkPicking = false; });
