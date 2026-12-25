// Kwesto – the interface: the party for good news. The hero climbs up behind the message, like the pet does for a
// reward (petPeeks in core.js): for a new level he dances in confetti, a new badge he holds above his head. There is
// only one hero: while he stands on a message, more news comes as plain messages. He never blocks anything, and he
// goes with his message. In calm mode he just stands there.

const HERO_SIZE = 3;       // screen pixels per pixel of his picture
const HERO_CLIMB_MS = 80;
// The dance: [pose (hero_… in sprites.js), to the side, up (both in pixels of the picture), ms]
const HERO_DANCE = [["left", -1, 0, 190], ["right", 1, 0, 190], ["left", -1, 0, 190], ["right", 1, 0, 190], ["left", -1, 0, 190],
  ["right", 1, 0, 190], ["up", 0, 2, 110], ["up", 0, 0, 700], ["joy", 0, 0, 0]];
const partyWait = (ms) => new Promise((ok) => setTimeout(ok, ms));

function heroPose(box, pose, x = 0, up = 0) {
  box.innerHTML = sprite("hero_" + pose, HERO_SIZE);
  box.firstChild.style.transform = `translate(${x * HERO_SIZE}px, ${-up * HERO_SIZE}px)`;
}

// Does he stand somewhere already? The card of the last battle stays in the page, hidden: it doesn't count.
const heroBusy = () => [...document.querySelectorAll(".with-hero")].some((el) => el.offsetWidth);

// Brings him up on `on` (a message, or the card after a battle): the place he stands in, or null if he is busy.
async function heroClimbs(on, delay) {
  if (heroBusy()) return null;
  on.classList.add("with-hero");
  on.insertAdjacentHTML("beforeend", `<span class="top-hero"><b></b></span>`);
  const box = on.querySelector(".top-hero b");
  if (isCalm()) return box;
  await partyWait(delay);
  for (const down of [18, 12, 6, 0]) {
    heroPose(box, "joy", 0, -down);
    await partyWait(HERO_CLIMB_MS);
  }
  return box.isConnected ? box : null;   // null: the message is gone already
}

// A new level. delay: the message slides in first.
async function heroDances(on, delay = 250) {
  const box = await heroClimbs(on, delay);
  if (!box) return;
  if (isCalm()) return heroPose(box, "up");
  const at = box.getBoundingClientRect(), css = getComputedStyle(document.documentElement);
  confetti(at.left + at.width / 2, at.bottom, ["--gold", "--green", "--red", "--xp", "--light"].map((name) => css.getPropertyValue(name).trim()).filter(Boolean));
  for (const [pose, x, up, ms] of HERO_DANCE) {
    heroPose(box, pose, x, up);
    await partyWait(ms);
  }
}

// A new badge: he lifts its seal, which shines three times. The scraps have its colors.
async function heroHolds(on, { key, tier }) {
  on.classList.add("holds");   // the seal needs more room above him
  const box = await heroClimbs(on, 250);
  if (!box) return;
  heroPose(box, "up");
  box.insertAdjacentHTML("beforeend", `<em class="held-badge">${seal(key, tier, HERO_SIZE)}</em>`);
  if (isCalm()) return;
  const held = box.querySelector(".held-badge"), at = held.getBoundingClientRect(), [wax, shade] = BADGE_TIERS[tier] || BADGE_TIERS[0];
  confetti(at.left + at.width / 2, at.top + at.height / 2, Object.values(stageColors({ wax, shade, light: "#f4f4f8" })), 0.8);
  for (let i = 0; i < 6; i++) {
    held.classList.toggle("shine");
    await partyWait(260);
  }
}

// ------------------------------------------------------------------ Confetti
const SCRAPS = 30, SCRAP_STEPS = 24, SCRAP_MS = 70, SCRAP_GRID = 4;   // how many, pictures each, ms per picture, px

// Scraps fly up from x, y (on the screen) and fall down in visible steps, turning as they go. far: how far they fly.
function confetti(x, y, colors, far = 1) {
  const box = document.createElement("div"), whole = (n) => Math.round(n / SCRAP_GRID) * SCRAP_GRID;
  box.className = "confetti";
  document.body.append(box);
  for (let i = 0; i < SCRAPS; i++) {
    const el = document.createElement("i"), frames = [];
    let px = x, py = y, side = (Math.random() - 0.5) * 26 * far, down = -(12 + Math.random() * 14) * far;
    for (let step = 0; step <= SCRAP_STEPS; step++) {
      frames.push({ transform: `translate(${whole(px)}px, ${whole(py)}px) scaleY(${(step + i) % 4 > 1 ? .5 : 1})`,
        opacity: step < SCRAP_STEPS ? 1 : 0, easing: "step-end" });
      px += side;
      py += down;
      side *= 0.92;
      down = Math.min(12, down + 2.6);
    }
    el.style.background = colors[i % colors.length];
    box.append(el);
    el.animate(frames, { duration: SCRAP_STEPS * SCRAP_MS, fill: "both" });
  }
  setTimeout(() => box.remove(), SCRAP_STEPS * SCRAP_MS);
}
