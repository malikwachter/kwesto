// Kwesto – the interface: the order of the lists on the quest page (dailies, to-dos, projects, habits).
// Changed in a list's ⇅ menu, with a mouse by its grip, or with the arrow keys on the grip. Saved in the
// account (pref "order", checked by prefs.py), so phone and desktop show the same.

const LIST_ORDER = ["daily", "todo", "project", "habit"];
const listOrder = () => prefs.order || LIST_ORDER;
const listCards = () => [...document.querySelectorAll("#page-quests > [data-list-card]")];
const shownLists = () => listCards().map((card) => card.dataset.listCard);

// `shown` = the lists on the page in their new order. A list that isn't there (no projects) keeps its place.
function saveListOrder(shown) {
  const next = shown[Symbol.iterator]();
  savePref("order", listOrder().map((name) => shown.includes(name) ? next.next().value : name));
}

const cardPlaces = () => new Map(listCards().map((card) => [card.dataset.listCard, card.getBoundingClientRect()]));

// Every list slides from its old place to where it stands now, in visible steps of whole blocks
const SLIDE_STEPS = 8, SLIDE_MS = 400, SLIDE_BLOCK = 4;
function slideLists(before, except = null) {
  if (isCalm()) return;
  const snap = (n) => Math.round(n / SLIDE_BLOCK) * SLIDE_BLOCK;
  for (const card of listCards()) {
    const from = before.get(card.dataset.listCard), to = card.getBoundingClientRect();
    if (card === except || !from) continue;
    const dx = from.left - to.left, dy = from.top - to.top;
    if (Math.abs(dx) + Math.abs(dy) < 1) continue;
    card.animate(Array.from({ length: SLIDE_STEPS + 1 }, (_, i) => {
      const left = 1 - i / SLIDE_STEPS;
      return { transform: `translate(${snap(dx * left)}px, ${snap(dy * left)}px)`, easing: "step-end" };
    }), SLIDE_MS);
  }
}

// One place forward (-1) or back (1). True if the list moved.
function moveList(name, by) {
  const shown = shownLists(), at = shown.indexOf(name), to = at + by;
  if (at < 0 || to < 0 || to >= shown.length) return false;
  shown.splice(at, 1);
  shown.splice(to, 0, name);
  const before = cardPlaces();
  saveListOrder(shown);
  drawQuests();
  slideLists(before);
  return true;
}

// The two buttons in the ⇅ menu
function placeButtons(name) {
  const shown = shownLists(), at = shown.indexOf(name);
  if (at < 0) return "";   // a project's tasks: only one list there
  const button = (by, key, off) => `<button type="button" class="btn small grey" data-action="list-move" data-list="${name}" data-by="${by}" ${off ? "disabled" : ""}>${t(key)}</button>`;
  return `<h3>${t("list.place")}</h3><div class="row">${button(-1, "list.forward", at === 0)}${button(1, "list.backward", at === shown.length - 1)}</div>`;
}

// The grip among the list's tools: only for a mouse (pages.css), seen while the mouse is over the list
// or when Tab reaches it. Its label says the place, so a screen reader reads it after every move.
const gripButton = (name, title) => {
  if (!LIST_ORDER.includes(name)) return "";
  const label = t("list.grip", { list: title });
  return `<button type="button" class="tool-btn grip" data-grip="${name}" title="${esc(label)}" aria-label="${esc(label)}">${icon("grip")}</button>`;
};

$("#page-quests").addEventListener("keydown", (e) => {
  const name = e.target.closest?.("[data-grip]")?.dataset.grip;
  const by = { ArrowLeft: -1, ArrowUp: -1, ArrowRight: 1, ArrowDown: 1 }[e.key];
  if (!name || !by) return;
  e.preventDefault();   // the arrows would scroll the page
  if (!moveList(name, by)) return;
  const grip = $(`[data-grip="${name}"]`);   // drawn anew: the focus goes along
  grip.focus({ preventScroll: true });
  grip.closest(".card").scrollIntoView({ block: "nearest" });
});

// Dragging: the held list follows the mouse, the others make room at once. The order is saved on release.
$("#page-quests").addEventListener("pointerdown", (e) => {
  const grip = e.target.closest("[data-grip]");
  if (!grip || e.button !== 0) return;
  e.preventDefault();   // no text selection
  const card = grip.closest(".card"), start = card.getBoundingClientRect();
  const holdX = e.clientX - start.left, holdY = e.clientY - start.top;
  const stop = new AbortController(), signal = stop.signal;
  let mouse = e, last = null, moved = false;
  card.classList.add("held");
  const follow = () => {
    card.style.transform = "none";   // its real place first
    const place = card.getBoundingClientRect(), snap = (n) => Math.round(n / SLIDE_BLOCK) * SLIDE_BLOCK;
    card.style.transform = `translate(${snap(mouse.clientX - holdX - place.left)}px, ${snap(mouse.clientY - holdY - place.top)}px)`;
  };
  const move = () => {
    // Drawn anew meanwhile (new data from the server): this card is gone, so is the drag
    if (!card.isConnected) return stop.abort();
    const over = listCards().find((other) => {
      if (other === card) return false;
      const r = other.getBoundingClientRect();
      return mouse.clientX > r.left && mouse.clientX < r.right && mouse.clientY > r.top && mouse.clientY < r.bottom;
    });
    // The same list right again only after the mouse left it: with lists of different heights the mouse
    // can still be over the one that just made room, and the two would swap back and forth.
    if (over && over !== last) {
      const cards = listCards(), before = cardPlaces();
      if (cards.indexOf(over) > cards.indexOf(card)) over.after(card);
      else over.before(card);
      slideLists(before, card);
      moved = true;
    }
    last = over || null;
    follow();
  };
  const drop = () => {
    stop.abort();
    if (!card.isConnected) return;
    const before = cardPlaces();
    if (moved) saveListOrder(shownLists());
    drawQuests();
    slideLists(before);
  };
  const cancel = () => { stop.abort(); if (card.isConnected) drawQuests(); };
  addEventListener("pointermove", (m) => { mouse = m; move(); }, { signal });
  addEventListener("scroll", move, { signal });   // the wheel works while dragging
  addEventListener("pointerup", drop, { signal });
  addEventListener("pointercancel", cancel, { signal });
  addEventListener("keydown", (k) => { if (k.key === "Escape") cancel(); }, { signal });
});
