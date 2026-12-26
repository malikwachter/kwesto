// Kwesto – the interface: the animations of the quest page. What a moment looks like is here; what the list shows,
// and when, is decided in quests.js, list-order.js and smart-view.js. Everything moves in visible steps of whole
// blocks, like the pixel images. In calm mode (isCalm in core.js) nothing moves.

// ------------------------------------------------------------------ "Saved for tomorrow": the clock swallows the row (showLater in quests.js)
const LATER_CLOSE = 720, LATER_STEPS = 8, LATER_BLOCK = 10;   // the circle: ms, pictures, px per block of its edge

// A circle around the middle of a w × h box, drawn in blocks like a pixel image, as a clip-path.
function blockCircle(w, h, radius) {
  const b = LATER_BLOCK, cx = Math.round(w / 2), cy = Math.round(h / 2), right = [], left = [];
  for (let row = -Math.ceil(radius / b); row < Math.ceil(radius / b); row++) {
    const y = (row + .5) * b;   // the middle of this row of blocks
    const half = Math.round(Math.sqrt(Math.max(0, radius * radius - y * y)) / b) * b;
    if (!half) continue;
    right.push([cx + half, cy + row * b], [cx + half, cy + (row + 1) * b]);
    left.push([cx - half, cy + row * b], [cx - half, cy + (row + 1) * b]);
  }
  const points = [...right, ...left.reverse()];
  return points.length ? `polygon(${points.map(([x, y]) => `${x}px ${y}px`).join(", ")})` : "polygon(0 0, 0 0, 0 0)";
}

// Closes the block circle over the rows that wait for their clock. In JS, not CSS: the blocks need the row's size.
// "step-end" holds every picture until the next one, nothing glides.
function swallowLater() {
  if (isCalm()) return;
  document.querySelectorAll("#page-quests .later:not(.stays) > .quest").forEach((el) => {
    const w = el.offsetWidth, h = el.offsetHeight, from = Math.hypot(w, h) / 2;
    const frames = Array.from({ length: LATER_STEPS + 1 }, (_, i) =>
      ({ clipPath: i ? blockCircle(w, h, from * (1 - i / LATER_STEPS)) : "none", easing: "step-end" }));
    const since = performance.now() - laterShow.get(Number(el.dataset.id)).since;
    el.animate(frames, { delay: LATER_HOLD - since, duration: LATER_CLOSE, fill: "forwards" });
  });
}

// ------------------------------------------------------------------ "Let go": the trapdoor (letGo in quests.js)
// A hole opens under the row, the row hops once and drops in, the hole closes. In visible steps of whole
// blocks (4 px), like the pixel images. What is below the row's old bottom edge is cut off: it is in the hole.
const TRAP_MS = 1100, TRAP_STEPS = 14, TRAP_BLOCK = 4;
function trapdoor(row) {
  const w = row.offsetWidth, h = row.offsetHeight, snap = (n) => Math.round(n / TRAP_BLOCK) * TRAP_BLOCK;
  const hole = document.createElement("div");
  hole.className = "trap-hole";
  hole.innerHTML = [.62, .84, .96, 1, .96, .84, .62].map((part) => `<i style="width:${snap(w * part / 2) * 2}px"></i>`).join("");
  row.after(hole);
  hole.style.top = `${row.offsetTop + h - 14}px`;
  hole.style.left = `${row.offsetLeft}px`;
  hole.style.width = `${w}px`;
  row.classList.add("falling");
  const play = (el, picture) => el.animate(Array.from({ length: TRAP_STEPS + 1 }, (_, i) =>
    ({ ...picture(Math.min(i, TRAP_STEPS - 1)), easing: "step-end" })), { duration: TRAP_MS, fill: "forwards" });
  const open = [.2, .6, 1, 1, 1, 1, 1, 1, 1, 1, .7, .3, 0, 0];
  play(hole, (i) => ({ transform: `scaleX(${open[i]})` }));
  return play(row, (i) => {
    const down = i < 3 ? 0 : i === 3 ? -8 : Math.min(h, snap((i - 3) ** 2 * Math.max(5, h / 30)));
    return { transform: `translateY(${down}px)`, clipPath: `inset(-4px -4px ${down > 0 ? down : -4}px -4px)`, opacity: down >= h ? 0 : 1 };
  }).finished.finally(() => hole.remove());
}

// ------------------------------------------------------------------ Ticked off: the box pops up, sparks fly
// Played when the server said yes, on the row as it stood: the page may only be drawn anew once the box has popped
// (load() in core.js waits for the promise). The sparks fly over the page, so they go on while it is drawn.
const POP_MS = 180, SPARK_MS = 280, SPARK_BLOCK = 4, SPARK_FAR = [20, 24, 28, 32];   // px from the middle of the box
const SPARK_WAYS = [[-1, -1], [0, -1.3], [1, -1], [1.3, 0], [1, 1], [0, 1.3], [-1, 1], [-1.3, 0]];
function tickPop(box) {
  if (!box?.offsetWidth || isCalm()) return;   // no width: drawn anew meanwhile, its place is gone
  const place = box.getBoundingClientRect(), snap = (n) => Math.round(n / SPARK_BLOCK) * SPARK_BLOCK;
  const habit = box.dataset.action === "tap";   // stays a plus and can be tapped again
  if (!habit) box.innerHTML = icon("tick");
  box.closest(".quest")?.classList.add(habit ? "tapped" : "done", "pops");
  const sparks = document.createElement("i");
  sparks.className = "sparks";
  sparks.style.left = `${Math.round(place.left + place.width / 2) - SPARK_BLOCK / 2}px`;
  sparks.style.top = `${Math.round(place.top + place.height / 2) - SPARK_BLOCK / 2}px`;
  sparks.innerHTML = "<b></b>".repeat(SPARK_WAYS.length);
  (box.closest("dialog") || document.body).append(sparks);   // an open window lies above the page, whatever its z-index
  const flying = SPARK_WAYS.map(([x, y], i) => sparks.children[i].animate([...SPARK_FAR, 0].map((far, step) =>
    ({ transform: `translate(${snap(x * far)}px, ${snap(y * far)}px)`, opacity: step > 2 ? .5 : 1, easing: "step-end" })), SPARK_MS).finished);
  Promise.allSettled(flying).then(() => sparks.remove());
  return new Promise((popped) => setTimeout(popped, POP_MS));
}

// ------------------------------------------------------------------ The pet's wish came true
// The paw jumps from the quest to the pet on the stage, in an arc of a few pictures; there it becomes a heart
// (heartFrames in stage.js). Is the pet out of sight, because the page is scrolled down, it jumps up out of the page.
// Returns whether the pet can be seen: then it says thank you itself and no message is needed.
const WISH_COLOR = { o: "#ffc53d" }, WISH_JUMP_MS = 360, WISH_STEPS = 6;
function wishJump() {
  const pet = $("#stage .stage-pet")?.getBoundingClientRect(), seen = !!pet?.width && pet.top > 40 && pet.bottom < innerHeight;
  const paw = $("#page-quests .wish-paw")?.getBoundingClientRect();
  if (!paw?.width || isCalm()) return seen;
  const [x, y] = seen ? [pet.left + pet.width / 2 - paw.width / 2, pet.top + 10] : [paw.left, -paw.height - 10];
  document.body.insertAdjacentHTML("beforeend", `<i class="wish-jump" style="left:${paw.left}px;top:${paw.top}px">${sprite("paw", 2, "", WISH_COLOR)}</i>`);
  const el = document.body.lastElementChild, even = (n) => Math.round(n / 2) * 2;
  el.animate(Array.from({ length: WISH_STEPS + 1 }, (_, i) => {
    const part = i / WISH_STEPS, arc = seen ? 4 * 36 * part * (1 - part) : 0;
    return { transform: `translate(${even((x - paw.left) * part)}px, ${even((y - paw.top) * part - arc)}px)`, easing: "step-end" };
  }), { duration: WISH_JUMP_MS, fill: "forwards" }).finished.finally(() => el.remove());
  return seen;
}

// ------------------------------------------------------------------ Sliding to a new place
// One movement for lists and quests: from the old place to where it stands now, in visible steps of whole blocks.
const SLIDE_STEPS = 8, SLIDE_MS = 400, SLIDE_BLOCK = 4;
const slideSnap = (n) => Math.round(n / SLIDE_BLOCK) * SLIDE_BLOCK;

// moves = [[element, x, y], …]: how far away its old place is. All of them measured before this is called:
// otherwise the browser lays the page out again for every one.
function slide(moves) {
  for (const [el, x, y] of moves) {
    if (Math.abs(x) + Math.abs(y) < 1) continue;
    el.animate(Array.from({ length: SLIDE_STEPS + 1 }, (_, i) => {
      const left = 1 - i / SLIDE_STEPS;
      return { transform: `translate(${slideSnap(x * left)}px, ${slideSnap(y * left)}px)`, easing: "step-end" };
    }), SLIDE_MS);
  }
}
const slideWay = (el, from, to = el.getBoundingClientRect()) => [el, from.left - to.left, from.top - to.top];

// The lists, when their order changes (list-order.js)
const cardPlaces = () => new Map(listCards().map((card) => [card.dataset.listCard, card.getBoundingClientRect()]));
function slideLists(before, except = null) {
  if (isCalm()) return;
  slide(listCards().filter((card) => card !== except && before.has(card.dataset.listCard))
    .map((card) => slideWay(card, before.get(card.dataset.listCard))));
}

// The quests, when the view or the clock puts them in another order (smart-view.js)
const questRows = () => [...document.querySelectorAll("#page-quests .quest[data-id]")].filter((el) => !el.closest(".habit-strip"));
const questPlaces = () => new Map(questRows().map((el) => [el.dataset.id, el.getBoundingClientRect()]));
function slideQuests(before) {
  if (isCalm()) return;
  slide(questRows().flatMap((el) => {
    const from = before.get(el.dataset.id), to = el.getBoundingClientRect();
    return from?.width && to.width ? [slideWay(el, from, to)] : [];   // else new here, or inside a folded "done" line
  }));
}

// Draws the quests anew after one is gone: everything below it closes the gap, whole lists too (quests.js).
function drawQuestsSliding() {
  const page = $("#page-quests"), top = (el) => el.getBoundingClientRect().top;
  const rows = () => [...page.querySelectorAll(".quest[data-id]")];
  const cardsBefore = [...page.children].map(top), before = new Map(rows().map((el) => [el.dataset.id, top(el)]));
  drawQuests();
  if (isCalm()) return;
  const cards = [...page.children];
  const cardMove = new Map(cards.map((el, i) => [el, cards.length === cardsBefore.length ? cardsBefore[i] - top(el) : 0]));
  const moves = [...cardMove].map(([el, by]) => [el, 0, by]);
  rows().forEach((el) => {   // a row moves with its card, so only the rest is its own way
    if (before.has(el.dataset.id)) moves.push([el, 0, before.get(el.dataset.id) - top(el) - (cardMove.get(cards.find((c) => c.contains(el))) || 0)]);
  });
  slide(moves);
}
