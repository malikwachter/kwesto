// Kwesto – the interface: the stage on the quest page. Your land on the left, the boss's night on the right,
// and the pet at the border between them. Every part of the picture shows one thing:
//   the border   the boss's HP: the less it has, the more land is yours. The pet stands at the flag.
//   the sky      the pet's care: the sun rises with it and stands clear of the hills from 75 % on
//   the ground   the season, on special days with a decoration
// After a win there is no boss for a while (S.boss is null) and all the land is yours, until the next one walks in.
// The server decides all of it (S.boss, S.pet, S.calendar), here it is only drawn. Every number also
// stands in the bar below as text.

// Screen pixels. The land is never narrower than HOME (else the pet has no room), the night never than NIGHT.
const STAGE_HOME = 120, STAGE_NIGHT = 104, STAGE_PET = 72, STAGE_PLANT = 32, STAGE_BOWL = 42;
const STAGE_SIZE = 3;      // screen pixels per pixel of the pet and the boss. The widest pet is as wide as STAGE_PET
const STAGE_FOE = 90;      // the boss and its distance to the right edge
const STAGE_EGG_AT = 70;   // the egg lies where its boss stood: so far from the right edge

// Five levels of care (0 worst … 4 perfect): the sky's four bands from top to bottom, and how much of the
// season's color is lost (land, hills).
const careLevel = (care) => care >= 100 ? 4 : care >= 75 ? 3 : care >= 50 ? 2 : care >= 25 ? 1 : 0;
const STAGE_SKY = [["#0e1016", "#151821", "#1d212c", "#252a36"], ["#2a2833", "#35323d", "#433d47", "#4f474e"],
  ["#3d3352", "#5b4568", "#7d5c79", "#9d7a8a"], ["#5a3f80", "#9a5a98", "#d98aa8", "#f6c4b8"], ["#7a5ab0", "#c67fbe", "#f3adc0", "#ffe0cf"]];
const STAGE_TIRED = [0.62, 0.45, 0.2, 0, 0], HILLS_TIRED = [0.8, 0.65, 0.4, 0.05, 0];
const STAGE_NIGHT_COLORS = { sky1: "#14081a", sky2: "#1b0c22", sky3: "#22102a", hills: "#1c0d20", turf: "#5a2a50", soil: "#35152f",
  star: "#cfc8e8", line: "#3d2447", name: "#e8c9c4", days: "#ffc53d" };
const CLOUD_STORM = { a: "#4a5060", w: "#5d6478", A: "#343947" }, CLOUD_GREY = { a: "#777886", w: "#8f909c", A: "#5a5a68" },
  CLOUD_ROSE = { a: "#c9a89c", w: "#e0c4b4", A: "#a08078" }, SUN_PALE = { y: "#9a8a78", o: "#7a6c60", w: "#aa9a88" };

// What a season looks like: ground, hills, what grows there one after another ([picture, size, colors]),
// and what falls from the sky.
const ROSE = { r: "#ff6f91" }, BUTTER = { r: "#ffe08a" }, LILAC = { r: "#b9a3e3" }, PALE = { r: "#e8e8f0" },
  STRAW = { g: "#c99a45", G: "#94692a" }, SNOWY = { a: "#e6eef8", A: "#b9c7dc" };
const STAGE_SEASONS = {
  spring: { turf: "#6fbf5a", soil: "#2f6b3a", hills: "#3f7a48", air: "petal", airColors: { r: "#ffb3c6" },
    grow: [["tulip", 4, ROSE], ["grass", 3], ["tulip", 4, BUTTER], ["bloom", 4, LILAC], ["grass", 3], ["tulip", 4, PALE]] },
  summer: { turf: "#2f8a45", soil: "#1f5732", hills: "#2d5a34",
    grow: [["sunflower", 4], ["grass", 3], ["bloom", 4], ["sunflower", 4], ["bush", 3], ["bloom", 4, PALE]] },
  autumn: { turf: "#b0702e", soil: "#6b4020", hills: "#7a4a26", air: "leaf",
    grow: [["bush", 4, { g: "#d9822e", G: "#a8501e" }], ["shroom", 4], ["grass", 3, STRAW], ["bush", 3, { g: "#c24a2a", G: "#8a2f1a" }],
      ["shroom", 3, { r: "#b07a4a" }], ["grass", 3, STRAW]] },
  winter: { turf: "#e6eef8", soil: "#8296b3", hills: "#8fa3c2", air: "flake",
    grow: [["fir", 4], ["rock", 3, SNOWY], ["snowman", 4], ["rock", 3, SNOWY], ["fir", 3], ["fir", 4]] },
};

// The hills, repeated along the horizon ("x" gets the color of the land), and the tiles of what falls:
// one tile is 128 × 112 screen pixels and moves as a whole (quest-page.css .stage-air).
const HILL_LINE = [2, 3, 3, 4, 5, 6, 6, 7, 7, 6, 5, 5, 4, 3, 3, 4, 5, 7, 8, 9, 9, 8, 7, 6, 5, 4, 4, 3, 2, 2];
SPRITES.st_hills = Array.from({ length: 10 }, (_, y) => HILL_LINE.map((h) => (10 - y <= h ? "x" : ".")).join(""));
function airTile(grid, places) {
  const tile = Array.from({ length: 56 }, () => Array(64).fill("."));
  places.forEach(([x, y]) => grid.forEach((row, dy) => [...row].forEach((c, dx) => { if (c !== ".") tile[y + dy][x + dx] = c; })));
  return tile.map((row) => row.join(""));
}
for (const name of ["petal", "leaf", "flake"]) {
  SPRITES["st_air_" + name] = airTile(SPRITES["st_" + name], [[6, 5], [29, 19], [53, 10], [14, 33], [42, 38], [58, 49]]);
}
SPRITES.st_air_rain = airTile(["b", "b", "b", "b", "b"], [[3, 4], [11, 30], [18, 13], [24, 44], [31, 22], [37, 2], [43, 35], [50, 16], [57, 48], [61, 26]]);

const mixColor = (hex, to, part) => "#" + [1, 3, 5].map((i) =>
  Math.round(parseInt(hex.slice(i, i + 2), 16) * (1 - part) + parseInt(to.slice(i, i + 2), 16) * part).toString(16).padStart(2, "0")).join("");
// A scheme with only four tones (--px-tones, sprites.js) gets the painted surfaces in them too.
function stageColors(colors) {
  const tones = pxTones().split(/\s+/);
  return tones.length === 4 ? toTones(colors, tones) : colors;
}

// ------------------------------------------------------------------ The picture
// What the stage shows now. A play (below) draws it with other values for a moment. won: no boss, all the land is
// yours. care: null without a pet. egg: how high the egg is that the first boss dropped, null = there is none.
function stageNow() {
  const b = S.boss, care = S.pet ? S.pet.care : null, egg = S.egg ? 0 : null;
  return b ? { hp: b.hp, max: b.hp_max, image: b.image, boss: b.key, care, egg } : { won: true, care, egg };
}
// No boss: after a win, or before the first one comes.
const wonText = () => t(S.trial_today ? "stage.first_day" : "stage.won");

// The pet's place: in the middle when all the land is yours (W wide), else beside the border G.
const petHome = (W) => Math.min(W - STAGE_PET - 8, Math.round(W * 0.2) * 2);
const petAtBorder = (G) => G - 4 - STAGE_PET - 6;
// The border's place for a boss with this share of its HP left (0 to 1) on a stage `width` wide.
const borderAt = (width, share) => Math.round((STAGE_HOME + (width - STAGE_HOME - STAGE_NIGHT) * (1 - share)) / 2) * 2;

function stagePicture(show, W) {
  const { hp, max, image, boss, won } = show, alone = show.care === null, asleep = S.pause_today;   // alone: no pet yet
  const foeAsleep = asleep || S.outage_today;   // an outage day: it won't attack either, but the pet is awake, because ticking pays
  const lv = alone ? 1 : careLevel(show.care), season = STAGE_SEASONS[S.calendar.season];
  const G = won ? W : show.border ?? borderAt(W, hp / max), N = W - G;
  const land = stageColors({ turf: mixColor(season.turf, "#5a4630", STAGE_TIRED[lv]), soil: mixColor(season.soil, "#3d3020", STAGE_TIRED[lv]),
    hills: mixColor(season.hills, "#231d20", HILLS_TIRED[lv]), sky1: STAGE_SKY[lv][0], sky2: STAGE_SKY[lv][1], sky3: STAGE_SKY[lv][2], sky4: STAGE_SKY[lv][3] });
  land.fresh = mixColor(land.turf, "#ffffff", 0.35);
  const night = stageColors(STAGE_NIGHT_COLORS);
  const vars = [...Object.entries(land).map(([k, v]) => `--${k}:${v}`), ...Object.entries(night).map(([k, v]) => `--n-${k}:${v}`)].join(";");
  const put = (left, name, size, colors = null, bottom = 0) => `<span style="left:${left}px;bottom:${bottom}px">${sprite(name, size, "", colors)}</span>`;
  const hills = (color, size, place) => `<div class="stage-hills" style="${place};height:${size * 10}px;background-image:url(${drawSprite("st_hills", size, "", { x: color }).src})"></div>`;

  // The sky. Below 25 % it rains (in winter it snows on), clouds only where they fit.
  const care = alone ? 93 : show.care;   // before the pet the sky is grey, whatever you do
  const sunAt = Math.round((care <= 75 ? -30 + care * 68 / 75 : 38 + (care - 75) * 0.88) / 2) * 2;
  const cloud = (left, top, size, colors) => left < G - 36 ? `<span class="stage-high" style="left:${left}px;top:${top}px">${sprite("st_cloud", size, "", colors)}</span>` : "";
  const clouds = [[cloud(6, 4, 4, CLOUD_STORM), cloud(58, 12, 4, CLOUD_STORM), cloud(112, 4, 4, CLOUD_STORM)],
    [cloud(10, 8, 4, CLOUD_GREY), cloud(78, 18, 4, CLOUD_GREY)], [cloud(14, 12, 3, CLOUD_ROSE)]][lv] || [];
  const falls = lv === 0 && season.air !== "flake" ? "rain" : season.air;
  // The delay goes by the clock: drawn again in the middle of its way, the snow falls on from where it was.
  const air = falls ? `<div class="stage-air ${falls}" style="animation-delay:-${Math.round(performance.now()) % 36000}ms;background-image:url(${
    drawSprite("st_air_" + falls, 2, "", falls === "rain" ? { b: "#7f98ba" } : season.airColors || null).src})"></div>` : "";
  const stars = won ? "" : Array.from({ length: Math.ceil(N / 26) }, (_, i) => `<b class="stage-star" style="left:${G + 8 + (i * 53) % Math.max(10, N - 14)}px;top:${6 + (i * 19) % 46}px"></b>`).join("");

  // The ground: plants from left to right. New land gets the next one, the old ones stay where they are.
  const party = stageParty(put, G, N), bowlHere = !stagePlay && !asleep && S.pet?.food > 0;
  const tired = [["branch", 4], null, null], dry = [["tuft", 3], null, ["rock", 3]], buds = [["grass", 3, { g: land.turf, G: land.soil }], ["bud", 3], null];
  const plants = Array.from({ length: Math.floor((G - 6) / STAGE_PLANT) }, (_, i) => {
    const plant = i < 2 && party.land || !i && bowlHere ? null : lv >= 3 ? season.grow[i % 6] : [tired, dry, buds][lv][i % 3];
    return plant ? put(4 + i * STAGE_PLANT, "st_" + plant[0], plant[1], plant[2]) : "";
  }).join("");
  const mess = won ? "" : Array.from({ length: Math.max(0, Math.floor((N - STAGE_FOE - 8) / 40)) }, (_, i) =>
    `<span style="right:${STAGE_FOE + 8 + i * 40}px">${i % 2 ? sprite("st_rock", 3, "", { a: "#5a4058", A: "#3d2a3c" }) : sprite(BOSS_MESS[image] || "st_rock", 3)}</span>`).join("");

  // The two of them
  const petAt = show.petAt ?? (won ? petHome(W) : petAtBorder(G)), look = alone ? "" : stagePet(show);
  const petHere = alone ? "" : `<span class="stage-pet pet-pic" style="right:${W - petAt - STAGE_PET}px;bottom:${show.nod ? -6 : show.step ? 6 : 0}px" data-action="pet-tap">${look}</span>`;   // from the right: a narrower one stands at the border too
  // Food: the bowl is the button. For the meal it lands next to the pet and gets emptier (show.eat, mealFrames).
  const { food, feed } = S.pet || {}, bowlAt = party.land && petAt >= 76 + STAGE_BOWL ? 76 : 4;   // a special day's decoration keeps its place, if there is room
  const bowl = show.eat !== undefined ? `<span class="stage-bowl" style="left:${Math.max(4, petAt - STAGE_BOWL - 4)}px;bottom:${show.drop || 0}px">${sprite(show.eat === 3 ? "bowl" : "bowl_" + show.eat, 3)}</span>`
    : !bowlHere ? ""
    : `<button type="button" class="stage-bowl${feed === "now" ? "" : " no"}" style="left:${bowlAt}px" data-action="feed" aria-label="${esc(t("stage.feed_pet", { pet: petName(S.pet), n: food }))}">${
      sprite("bowl", 3, feed === "now" ? "" : "dim")}<em aria-hidden="true">${esc(t("stage.feed_" + feed, { percent: S.limits.feed_care }))}</em></button>`;
  // The egg lies where the boss dropped it, but never in the next one's night
  const egg = show.egg === null ? "" : `<span class="stage-pet" style="left:${show.past ? W - STAGE_EGG_AT : Math.min(W - STAGE_EGG_AT, petAtBorder(G))}px;bottom:${show.egg * 5}px">${sprite("egg", 3)}</span>`;
  // On the morning after its last day it still has to fight that day's battle: "last day" until then.
  const daysLeft = won || show.past ? 0 : Math.max(1, Math.round((new Date(S.boss.end_day) - new Date(S.today)) / 864e5) + 1);
  const flees = t("boss.flees_in", { days: daysLeft });
  const time = asleep ? t("stage.pause") : S.outage_today ? t("stage.outage") : daysLeft === 1 ? t("stage.last_day") : t("stage.days", { days: daysLeft });
  const name = won ? "" : t("boss." + boss), named = (name.length + time.length + 1) * 7 + 20 < N;   // in one line above the boss, if there is room
  const tag = !daysLeft ? "" : `<span class="stage-tag" title="${esc(flees)}"><span class="sr">${esc(flees)}</span>${named ? `<b aria-hidden="true">${esc(name)}</b>` : ""}<em aria-hidden="true">${esc(time)}</em></span>`;
  const sleepers = foeAsleep ? `${alone || !asleep ? "" : `<i class="stage-zz" style="left:${petAt + STAGE_PET - 12}px">z Z</i>`}${won ? "" : `<i class="stage-zz" style="right:8px">z Z</i>`}` : "";

  // The numbers. A big boss on little night keeps only what it has left.
  const all = `${hp} / ${max}`, room = all.length * 9 < N - 6;
  const mine = won ? esc(wonText()) : alone ? "" : `<span class="sr">${esc(t("pet.care", { care: show.care }))}</span><span aria-hidden="true">${sprite("st_sun", 2)} <b>${show.care} %</b></span>`;
  return `<div class="stage-view${stageTalk ? " talking" : ""}" style="${vars};--g:${G}px" data-pet="${petAt}" data-action="stage-skip">
      ${won ? "" : `<div class="stage-dark"></div>`}${stars}<span class="stage-sun" style="left:${Math.min(34, Math.round(G * 0.2))}px;bottom:${sunAt}px">${sprite("st_sun", 4, "", lv <= 1 ? SUN_PALE : null)}</span>
      ${clouds.join("")}${party.sky}${hills(land.hills, 5, `left:0;width:${G}px`)}${won ? "" : hills(night.hills, 4, `left:${G}px;right:0`)}
      ${air}${tag}${plants}${party.land}${mess}${won ? "" : put(G - 4, "st_flag", 4)}${petHere}${bowl}${egg}
      ${won || !image ? "" : `<span class="stage-foe" title="${esc(name)}">${sprite(image, STAGE_SIZE)}</span>`}${sleepers}${show.row ? stageHearts(show.row, petAt, W) : ""}${show.visitor ? stageVisitor(show.visitor) : ""}${stageBubble(petAt, W)}
    </div>
    <div class="stage-turf" style="${vars};--g:${G}px">${G > STAGE_HOME && !won ? `<s style="left:${STAGE_HOME}px;width:${G - STAGE_HOME}px"></s>` : ""}</div>
    <div class="stage-bars" style="${vars};--g:${G}px"><div class="mine${won ? " all" : ""}" title="${alone || won ? "" : esc(t("pet.care", { care: show.care }))}">${mine}</div>${
      won ? "" : `<div class="his" title="${esc(all)}"><span class="sr">HP</span><b>${hp}</b>${room ? `<span>/ ${max}</span>` : ""}</div>`}</div>`;
}

// The pet itself, with what floats above it: asleep on a pause day and at night, happy in a play, or as it feels.
function stagePet(show) {
  const { mood } = S.pet, pet = show.age ? { ...S.pet, age: show.age } : S.pet;   // while it grows (growFrames)
  if (S.pause_today) return sprite(petPicture(pet, "_low"), STAGE_SIZE);
  if (petNaps()) return petBed();
  if (show.face !== undefined) {   // while a visitor is there (visitFrames)
    const look = sprite(petPicture(pet, show.face), STAGE_SIZE);
    return (show.heart ? `<i class="stage-mood">${sprite("heart", 3)}</i>` : "") + (show.back ? `<span class="stage-back">${look}</span>` : look);
  }
  if (show.joy) return (show.eat === 0 || show.age || show.heart ? `<i class="stage-mood">${sprite("heart", 3)}</i>` : "") + sprite(petPicture(pet, "_joy"), STAGE_SIZE, "hop");
  return (mood === "lonely" ? `<i class="stage-mood">${sprite("st_raincloud", 3)}</i>`
    : mood === "overjoyed" ? `<i class="stage-mood joy">${sprite("heart", 2)}${sprite("heart", 2)}</i>` : "") + sprite(...petLook(pet, STAGE_SIZE));
}

// Decorations of special days: on the land (they take the first two plants' place), over it, or in the night.
function stageParty(put, G, N) {
  const today = S.calendar.events, string = (name) => `<div class="stage-string" style="background-image:url(${drawSprite("st_" + name, 3, "", null).src})"></div>`;
  let land = "", sky = "";
  if (S.pet?.birthday) land = put(4, "st_balloons", 4, null, 22) + put(18, "st_cake", 3);
  else if (today.includes("spring_festival")) land = string("pennants") + put(6, "st_tulip", 5, ROSE) + put(36, "st_tulip", 5, BUTTER);
  else if (today.includes("midsummer")) land = put(8, "st_logs", 4) + put(10, "i:fire", 5, null, 8);
  else if (today.includes("harvest_festival")) land = put(2, "st_sheaf", 5) + put(38, "st_pumpkin", 4);
  else if (today.includes("night_of_lights")) land = string("lanterns") + put(4, "st_fir", 5);
  // Fireworks: the day the game started, and New Year's Eve
  if (N > 0 && (today.includes("anniversary") || S.today.endsWith("-12-31"))) {
    const burst = (left, top, size, colors) => `<span class="stage-high" style="left:${G + left}px;top:${top}px">${sprite("st_burst", size, "", colors)}</span>`;
    sky = burst(14, 8, 4, null) + (N >= 120 ? burst(62, 30, 3, { y: "#ff6f91" }) : "");
  }
  return { land, sky };
}

// ------------------------------------------------------------------ What the pet says
// Nobody talks all the time: a bubble that is always there is soon not read any more. The pet speaks up once
// when something happened, and when it is tapped. The bubble goes after 10 seconds or with a tap.
const STAGE_TALK_MS = 10000;
let stageTalk = null, stageTalkTimer = 0;   // the text shown now
let stageThinks = false;   // it is a thought (the pet's wish), not said

// The bubble next to the pet, on the side with more room.
function stageBubble(petAt, W) {
  if (!stageTalk) return "";
  const right = W - petAt - STAGE_PET - 20, left = petAt - 14, back = right < 110 && left > right;
  return `<span class="stage-talk${back ? " back" : ""}${stageThinks ? " think" : ""}" data-action="stage-hush" style="max-width:${Math.min(200, back ? left : right)}px;${
    back ? `right:${W - petAt + 8}px` : `left:${petAt + STAGE_PET + 12}px`}"><span>${esc(stageTalk)}</span></span>`;
}

// Only the bubble changes, not the whole picture: a pet that hops (petTap in hero.js) hops on. At night it wakes up
// for what it says and falls asleep again afterwards (petRest).
function stageSay(text, thinks = false) {
  stageTalk = text;
  stageThinks = thinks;
  clearTimeout(stageTalkTimer);
  if (text) stageTalkTimer = setTimeout(() => stageSay(null), STAGE_TALK_MS);
  const view = $("#stage .stage-view");
  if (!view) return;
  view.querySelector(".stage-talk")?.remove();
  view.classList.toggle("talking", !!text);
  view.insertAdjacentHTML("beforeend", stageBubble(Number(view.dataset.pet), stageWidth()));
  petRest();
}

// Each situation has two lines; the date picks one, so it stays the same all day and changes tomorrow.
const petLine = (key, params = {}) => t(`pet.say_${key}_${Number(S.today.slice(-2)) % 2 + 1}`, params);
// A tap: how it is doing.
function petMood() {
  const p = S.pet;
  return p.mood === "lonely" ? "lonely_tap" : p.mood ? p.mood : p.sad ? "sad"
    // a friendly animal ended its sadness today: a cheered-up line that day, weak or strong by care.
    : p.cheered ? (p.care < 50 ? "cheered" : "cheered_good")
    : p.care < 50 ? "care"   // below 50 % care it also sees worse in battle (HINT_CARE_MIN in game/knobs.py)
    : S.quests.some((q) => q.done) ? "good" : "start";
}
// An open wish comes first. Tapped again while it thinks of it, the pet says how it is doing.
const openWish = () => S.pet?.wish && !S.pet.wish.done ? t("pet.wish", { quest: S.pet.wish.title }) : null;
function petTalks() {
  const wish = openWish();
  if (wish && stageTalk !== wish) stageSay(wish, true); else stageSay(petLine(petMood()));
}

// ------------------------------------------------------------------ When nothing happens
// The pet blinks now and then, and at night it sleeps under a blanket like the one on your own bed. Only pictures, no
// effect on the game. A timer changes them for a moment, so no animation runs all day; a hidden page has no timer.
// "Night" goes by the account's clock. The app's widgets take the phone's, so while you travel (or without a time zone in
// the settings) one may sleep earlier than the other: it is only a picture, not worth sending a clock along.
const PET_NIGHT = [22, 6];           // hours on your own clock. Not the game day: that one ends early in the morning
const PET_BLINK_MS = [4000, 8000];   // the next blink comes after so long, by chance: a fixed beat looks like a machine
const PET_BREATH_MS = 1100;
let petTimer = 0, petBreath = 0;

// It wakes up for everything that happens (a play, or something it says). A pet in trouble doesn't sleep: a lonely one
// has its eyes closed too, and you would not notice.
function petNaps() {
  const p = S?.pet, clock = p && accountMinutes();
  if (!p || clock === null || p.mood === "lonely" || p.sad || S.pause_today || stagePlay || stageTalk) return false;
  const hour = Math.floor(clock / 60) % 24;   // past midnight the clock counts on: 25 is one o'clock
  return hour >= PET_NIGHT[0] || hour < PET_NIGHT[1];
}

function petBed() {
  const name = petPicture(S.pet, "_low"), grid = SPRITES[name], cover = blanket(grid[0].length + 2, petBreath % 2);
  // It lies on something soft, so high that the blanket (up to 7 pixels) ends below its face ("k" = eyes and mouth)
  const face = grid.findLastIndex((row) => row.includes("k")), up = Math.max(2, face + 8 - grid.length);
  return `<span class="pet-bed" style="padding-bottom:${up * STAGE_SIZE}px">${sprite(name, STAGE_SIZE)}${sprite(cover, STAGE_SIZE)}</span><i class="stage-zz" aria-hidden="true">${["z Z", "z Z z", "z Z", "z"][petBreath % 4]}</i>`;
}

// Only the pet on the stage: the next breath, or it falls asleep or wakes up. Awake it stays as it is (it may be hopping).
function petRest() {
  const box = $("#stage .stage-pet.pet-pic");
  if (box && (petNaps() || box.querySelector(".pet-bed"))) box.innerHTML = stagePet(stageNow());
}

// Twice quickly, on the stage or the hero page. Only a pet that looks as always has its eyes open; a sad one keeps still.
function petBlinks() {
  const el = [...document.querySelectorAll("#stage .stage-pet > .px, #page-hero .hero-stage.pet-pic > .px")].find((x) => x.offsetWidth);
  if (!el || !S.pet || S.pet.sad) return;
  const name = petPicture(S.pet), size = Math.round(el.getAttribute("height") / SPRITES[name].length);
  const [open, closed] = ["", "_blink"].map((face) => drawSprite(name + face, size, "", null).src);
  if (el.getAttribute("src") !== open) return;
  [closed, open, closed, open].forEach((src, i) => setTimeout(() => (el.src = src), [0, 120, 250, 370][i]));
}

function petIdle() {
  clearTimeout(petTimer);
  if (document.hidden) return;   // the listener below starts it again
  const calm = isCalm(), [least, most] = PET_BLINK_MS;
  if (S && !calm) {
    petBreath++;
    petBlinks();
  }
  if (S) petRest();   // in calm mode too: day and night still change, only the breath stands still
  petTimer = setTimeout(petIdle, !calm && petNaps() ? PET_BREATH_MS : least + Math.random() * (most - least));
}
document.addEventListener("visibilitychange", petIdle);
petIdle();

// The boss breathes all the time, here and in battle: two pictures (breathIn in sprites.js), like the pet in its sleep. On a
// pause or outage day it sleeps and breathes slower. Not while the stage plays something or once it is beaten, and never the wooden dummy.
const FOE_BREATH_MS = 1100, FOE_SLEEP_MS = 1900;
let foeTimer = 0, foeBreath = 0;
function drawBreath(img, name, size, full) {
  const out = drawSprite(name, size, "", null), now = full ? drawSprite(breathIn(name), size, "", null) : out;
  img.src = now.src;
  img.height = now.h;
  img.style.marginTop = `${out.h - now.h}px`;   // it grows upwards out of its place: nothing below it moves while you aim
}
function foeIdle() {
  clearTimeout(foeTimer);
  if (document.hidden) return;   // the listener below starts it again
  const full = foeBreath++ % 2 === 0 && !isCalm(), fight = $("#battle").hidden ? null : Battle.data, foe = $("#stage .stage-foe > .px");
  if (fight) {
    const boss = BattleFx.boss();
    if (boss && !boss.dataset.beaten && !fight.practice) drawBreath(boss, fight.boss.image, BOSS_SIZE, full);
  } else if (foe?.offsetWidth && S?.boss && !stagePlay && !foe.parentElement.dataset.nervous) drawBreath(foe, S.boss.image, STAGE_SIZE, full);
  foeTimer = setTimeout(foeIdle, (S?.pause_today || S?.outage_today) && !fight ? FOE_SLEEP_MS : FOE_BREATH_MS);
}
document.addEventListener("visibilitychange", foeIdle);
foeIdle();

// ------------------------------------------------------------------ The boss gets nervous
// Something was just ticked. His HP stay the same until the battle, so it must not look like a hit: sweat drops jump off his
// head. The more of today is done, the more nervous he is: one drop, from half of it on two, and with the last quest he
// shivers too. Only a picture, and only while he is in view.
const SWEAT_MS = 480, SHIVER_MS = 600, SHIVER_STEPS = 10;
const SWEAT_WAY = [[1, -2], [3, -4], [4, -3], [5, 0], [5, 4]];   // pixels of the picture away from the head: up, then it falls
let foeSaw = null, foeNervous = 0;   // foeSaw: what was done when the stage was drawn last. foeNervous: how much (1 to 3), still to be played

function foeWatches() {
  const { open, due } = S.boss_threat, now = { day: S.today, boss: S.boss?.id, open, done: S.quests.filter((q) => q.done).length }, old = foeSaw;
  foeSaw = now;
  if (!S.boss || S.closed || S.pause_today || S.outage_today || old?.day !== now.day || old.boss !== now.boss || now.done <= old.done) return;
  foeNervous = !due ? 1 : !open && old.open ? 3 : open * 2 <= due ? 2 : 1;
}

function foeSweats() {   // returns whether he does
  const much = foeNervous, foe = $("#stage .stage-foe"), at = foe?.getBoundingClientRect();
  foeNervous = 0;
  if (!much || isCalm() || !at?.width || at.bottom < 60 || at.top > innerHeight) return false;
  // The head ends where the fourth row of the picture does, whoever it is
  const row = SPRITES[S.boss.image][3], left = row.search(/[^.]/), right = row.length - [...row].reverse().join("").search(/[^.]/);
  const drop = (from, way) => {
    foe.insertAdjacentHTML("beforeend", `<i class="stage-sweat" style="left:${from * STAGE_SIZE}px">${sprite("drop", STAGE_SIZE)}</i>`);
    const el = foe.lastElementChild;
    return el.animate([...SWEAT_WAY, SWEAT_WAY.at(-1)].map(([x, y]) => ({ transform: `translate(${x * way * STAGE_SIZE}px, ${y * STAGE_SIZE}px)`, easing: "step-end" })), SWEAT_MS).finished.finally(() => el.remove());
  };
  const plays = [drop(left - 3, -1)];
  if (much > 1) plays.push(drop(right, 1));
  if (much > 2) plays.push(foe.animate(Array.from({ length: SHIVER_STEPS + 1 }, (_, i) =>
    ({ transform: `translateX(${i === SHIVER_STEPS ? 0 : i % 2 ? STAGE_SIZE : -STAGE_SIZE}px)`, easing: "step-end" })), SHIVER_MS).finished);
  foe.dataset.nervous = "1";   // he holds his breath (foeIdle)
  Promise.allSettled(plays).then(() => delete foe.dataset.nervous);
  return true;
}

// ------------------------------------------------------------------ A rare visitor
// About every two weeks a butterfly comes by, in winter a robin. The pet hops after it, loses it and walks back, and then
// it lands on the pet's head by itself. Only for a pet that is well, by day, and once a day at most: a surprise, not a habit.
// The date and the account pick the day, so phone and computer agree. A tap skips it, and whatever you do goes first.
const VISIT_DAYS = 14, VISIT_CARE = 75;
let visiting = false;

function visitToday() {
  let n = 7;   // a small checksum: the same day gives the same answer
  for (const c of `${S.today} ${S.account.name}`) n = (n * 31 + c.charCodeAt(0)) % 100003;
  return n % VISIT_DAYS === 0;
}
function openVisit() {
  const p = S.pet, W = stageWidth(), { said } = stageKept || {};
  if (!W || !said || said.visit === S.today || !visitToday() || isCalm() || stageTalk) return;
  if (!p || p.care < VISIT_CARE || p.mood === "lonely" || p.sad || S.pause_today || petNaps() || $("dialog[open]") || !$("#battle").hidden) return;
  said.visit = S.today;
  keepStage();
  visiting = true;
  stagePlay = visitFrames(W);
  nextStageFrame();
}

const stageVisitor = ({ x, y, name, back }) => `<span class="stage-visitor${back ? " stage-back" : ""}" style="left:${x}px;bottom:${y}px">${sprite(name, STAGE_SIZE)}</span>`;
function visitFrames(W) {
  const now = stageNow(), home = now.won ? petHome(W) : petAtBorder(borderAt(W, now.hp / now.max)), frames = [];
  const who = S.calendar.season === "winter" ? "robin" : "butterfly", snap = (n) => Math.round(n / STAGE_SIZE) * STAGE_SIZE;
  const head = [home + STAGE_PET / 2 - 8, SPRITES[petPicture(S.pet)].length * STAGE_SIZE - 6], far = Math.max(8, home - 108);
  const show = (ms, pet, visitor) => frames.push([{ ...now, petAt: home, face: "", ...pet, visitor }, ms]);
  let beat = 0;   // the wings, and its way up and down
  const at = ([x, y], back) => ({ x: snap(x), y: snap(y + [0, 6, 9, 3][beat++ % 4]), name: `${who}_${beat % 2 + 1}`, back: back && who === "robin" });   // a bird looks where it flies
  const fly = (steps, from, to, pet) => {
    for (let i = 1; i <= steps; i++) show(80, pet(i), at([0, 1].map((k) => from[k] + (to[k] - from[k]) * i / steps), to[0] < from[0]));
  };
  // It comes by, the pet hops after it …
  fly(9, [-12, 60], [home + 6, 66], (i) => ({ back: i > 4 }));
  fly(4, [home, 68], [home - 4, 68], (i) => ({ back: true, step: i % 2 === 0, face: "_joy" }));
  fly(12, [home - 6, 66], [-24, 84], (i) => ({ petAt: Math.max(far, home - i * 9), back: true, step: i % 2 === 1, face: "_joy" }));
  // … loses it and walks back
  for (const [ms, face] of [[350, ""], [120, "_blink"], [250, ""]]) show(ms, { petAt: far, back: true, face });
  for (let x = far + 14, i = 0; x < home; x += 16) show(80, { petAt: x, step: i++ % 2 === 0 });
  show(200, {});
  // It lands on its head, rests there and flies on
  fly(7, [head[0] - 60, 96], head, () => ({}));
  for (const [i, face] of ["_joy", "_joy", "_blink", "_joy"].entries()) show(190, { face }, { x: snap(head[0]), y: snap(head[1]), name: `${who}_${i % 2 + 1}` });
  fly(8, head, [W - 30, 110], (i) => ({ face: "_joy", heart: i > 2 }));
  return frames;
}

// ------------------------------------------------------------------ What is new since the last look
// This browser remembers what the stage showed last. When the page opens after a battle, the border moves from
// there to its new place in visible steps, the sun too, and the pet says what happened. Only a picture: without
// the memory (another device, blocked storage) the stage just shows how things stand.
const STAGE_STORAGE = "kw-stage";   // key in localStorage, removed on logout (showLogin in app.js)
const STAGE_STEPS = 8, STAGE_STEP_MS = 110;
const STAGE_JOY_MS = 900;           // the pet hops
const STAGE_NOD_MS = 100;           // eating: the pet nods into the bowl three times
const STAGE_WALK = 14, STAGE_WALK_MS = 90;   // the pet walks so many px per step, in at most as many steps
const STAGE_ALMOST = 0.15;          // "almost got it": this share of the boss's HP is left
let stagePlay = null;               // the pictures still to come, or null
let stageKept = null;               // the same memory for a browser that stores nothing: until the page is loaded again

function keepStage() {
  try { localStorage.setItem(STAGE_STORAGE, JSON.stringify(stageKept)); } catch { /* blocked: see stageKept */ }
}
function stageMemory() {
  try { return JSON.parse(localStorage.getItem(STAGE_STORAGE)) ?? stageKept; } catch { return stageKept; }
}

// Everything that happened since `old`, the most important first: [what, mark, line]. old.said keeps the mark
// of what was said already, so each thing comes once; what doesn't get its turn comes the next time.
function stageNews(old) {
  const b = S.boss, p = S.pet, { said } = old, news = [];
  const once = (what, mark, line) => { if (said[what] !== mark) news.push([what, mark, line]); };
  // Something from the chronicle, if this browser has looked before (else it would tell old news as new)
  const since = (what, line) => { const mark = lastMark(what); if (mark && said[what] !== undefined) once(what, mark, line()); };
  if (!p || S.pause_today) return news;
  if (p.mood === "lonely") {   // nothing else reaches it
    once("lonely", p.lonely_since, petLine("lonely"));
    return news;
  }
  if (p.mood === "overjoyed") once("overjoyed", p.back_on, petLine("overjoyed"));
  else if (p.sad) once("sad", p.sad_until, petLine("sad"));
  // Its wish came true. A full row counts more than the one heart
  if (allHearts() > said.hearts) news.push(["hearts", allHearts(), p.friendship.hearts ? petLine("wish") : t("pet.say_friendship", { level: p.friendship.level })]);
  if (old.boss && old.boss !== b?.id && bossEnd() === "event.boss_defeated") news.push(["won", b?.id, petLine("won")]);
  if (old.boss === null && b) news.push(["next", b.id, petLine("next")]);
  if (b && old.boss === b.id && b.hp < old.hp) news.push(["hit", b.hp, petLine("hit", { n: old.hp - b.hp })]);
  since("meal", () => petLine("fed", { level: p.level }));
  since("coins", () => petLine("coins"));
  if (p.food) since("food", () => petLine(lastMark("food").startsWith("event.food_birthday") ? "food_birthday" : "food"));
  if (openWish()) once("wish", S.today, openWish());
  if (p.cheered) once("cheered", S.today, petLine(petMood()));
  if (p.level > said.level) once("level", p.level, petLine("level", { level: p.level }));
  if (p.care >= 75 && said.sun === false) once("sun", true, petLine("sun"));
  if (b && b.hp / b.hp_max <= STAGE_ALMOST) once("almost", b.id, petLine("almost"));
  if (S.boss_threat?.due && !S.boss_threat.open) once("done", S.today, petLine("done"));
  return news;
}

// All hearts since the first one (0 with a state from before there were any)
const allHearts = () => { const f = S.pet?.friendship; return f ? (f.level - 1) * f.of + f.hearts : 0; };

// What the pet got to eat: the bowl you gave it, or the animal friend's; and where its newest food came from. The mark
// of the newest chronicle line about it, null without one.
const STAGE_LINES = { meal: ["event.pet_fed", "event.enc.friend", "event.enc.friend_cheered"], food: ["event.food_found", "event.food_birthday"],
  coins: ["event.pet_coins"] };
function lastMark(what) {
  const e = S.events.find((x) => STAGE_LINES[what].includes(x.key));
  return e ? `${e.key} ${e.time}` : null;
}

// How the last boss went: the newest of the two chronicle lines ("beaten" or "fled").
const bossEnd = () => S.events.find((e) => ["event.boss_defeated", "event.boss_fled"].includes(e.key))?.key;

// The pictures from the old state to the new one.
function stageFrames(old, W) {
  const now = stageNow(), frames = [], steps = (picture) => {
    for (let i = 1; i <= STAGE_STEPS; i++) frames.push([picture(i / STAGE_STEPS), STAGE_STEP_MS]);
  };
  const between = (a, b, part) => Math.round(a + (b - a) * part), even = (a, b, part) => between(a / 2, b / 2, part) * 2;
  const care = (part) => (now.care === null || old.care === null ? now.care : between(old.care, now.care, part));
  const won = { won: true, care: now.care, egg: now.egg };
  // The border walks from one place to another: a boss comes and takes its land (the pet stays until the border
  // reaches it), or another one stands there.
  const border = (from) => steps((part) => {
    const G = even(from, borderAt(W, now.hp / now.max), part);
    return { ...now, border: G, care: care(part), petAt: from === W ? Math.min(petHome(W), petAtBorder(G)) : null };
  });
  // The pet walks to its place in the middle of the land and is happy there.
  const petHomeFrom = (from) => {
    if (now.care === null) return;
    const n = Math.min(STAGE_WALK, Math.ceil(Math.abs(petHome(W) - from) / STAGE_WALK));
    for (let i = 1; i <= n; i++) frames.push([{ ...won, petAt: even(from, petHome(W), i / n), step: i % 2 && i < n }, STAGE_WALK_MS]);
    frames.push([{ ...won, joy: true }, STAGE_JOY_MS]);
  };
  if (old.boss === (S.boss ? S.boss.id : null)) {
    if (old.hp !== now.hp || (old.care !== null && old.care !== now.care)) steps((part) => ({ ...now, hp: between(old.hp, now.hp, part), care: care(part) }));
  } else if (old.boss === null) border(W);
  else if (bossEnd() === "event.boss_defeated") {
    // Its night shrinks as after every battle, it goes under (the first one drops its egg), and the land it stood
    // on is won in the same steps. Then the pet, which came along with the border, walks back to the middle.
    const beaten = { past: true, image: old.image, boss: old.key, max: old.max, hp: 0, care: now.care, egg: null };
    steps((part) => ({ ...beaten, hp: between(old.hp, 0, part), care: care(part) }));
    const dying = dyingPictures(old.image);
    dying.forEach(([image, ms]) => frames.push([{ ...beaten, image }, ms]));
    if (now.egg !== null) {   // it falls during the last pictures, then it bounces on its own
      const late = EGG_FALL.length - 3, first = frames.length - late;
      EGG_FALL.forEach((egg, i) => i < late ? (frames[first + i][0].egg = egg) : frames.push([{ ...beaten, image: null, egg }, EGG_FALL_MS]));
    }
    steps((part) => ({ ...beaten, image: null, egg: now.egg, border: even(borderAt(W, 0), W, part) }));
    petHomeFrom(petAtBorder(W));
    if (S.boss) border(W);
  } else border(borderAt(W, old.hp / old.max));
  if (old.care === null && now.care !== null) {   // just out of its egg, where that lay
    if (now.won) petHomeFrom(W - STAGE_EGG_AT);
    else frames.push([{ ...now, joy: true }, STAGE_JOY_MS]);
  }
  return frames;
}

// The pet eats: the bowl lands next to it, three nods, it gets emptier with each, then the pet hops with a heart.
function mealFrames() {
  const now = stageNow(), frames = [18, 9].map((drop) => [{ ...now, eat: 3, drop }, 70]);
  for (const eat of [3, 2, 1]) frames.push([{ ...now, eat }, STAGE_NOD_MS], [{ ...now, eat, nod: true }, STAGE_NOD_MS]);
  frames.push([{ ...now, eat: 0 }, STAGE_NOD_MS], [{ ...now, eat: 0, joy: true }, STAGE_JOY_MS / 1.5]);
  return frames;
}

// A heart for the pet: it hops with it as soon as the paw has arrived (wishJump in quest-fx.js). With the last one of a
// row all of them stand above it, jump together and become one big heart.
function heartFrames() {
  const now = stageNow(), of = S.pet.friendship.of, hop = [{ ...now, joy: true, heart: true }, STAGE_JOY_MS];
  if (S.pet.friendship.hearts) return [[now, WISH_JUMP_MS], hop];
  return [[{ ...now, row: { n: of - 1 } }, WISH_JUMP_MS], [{ ...now, row: { n: of } }, 450],
    ...[.8, .6, .4, .2, 0].map((apart, i) => [{ ...now, row: { n: of, apart, up: i === 1 || i === 2 ? 6 : 0 } }, 90]),
    ...[4, 7].map((big) => [{ ...now, row: { big } }, 110]), [{ ...now, joy: true, row: { big: 6 } }, STAGE_JOY_MS * 1.3]];
}
// The row or the big heart above the pet, in the picture W wide.
function stageHearts({ n, apart = 1, up = 0, big }, petAt, W) {
  const put = (x, y, size) => `<span class="stage-high stage-heart" style="left:${Math.round(x / 2) * 2}px;top:${y}px">${sprite("heart", size)}</span>`;
  const half = 9 * S.pet.friendship.of, middle = Math.min(W - half - 4, Math.max(half + 4, petAt + STAGE_PET / 2));
  return big ? put(middle - big * 3.5, 24 - big * 3, big)
    : Array.from({ length: n }, (_, i) => put(middle - 7 + (i * 18 - half + 9) * apart, 18 - up, 2)).join("");
}

// The pet grows (level 5 and 30): it flickers between its old and its new shape, faster and faster, then it hops with
// a heart. S.pet.grows is the new age, as long as nobody has seen this. A lonely or sleeping pet waits with it.
const STAGE_GROW_MS = [420, 300, 300, 220, 220, 150, 150, 100, 100, 70, 70, 70];
let stageGrows = false;   // the play that is running ends with the bigger pet
function growFrames() {
  const now = stageNow(), { age, grows } = S.pet;
  return [...STAGE_GROW_MS.map((ms, i) => [{ ...now, age: i % 2 ? grows : age }, ms]), [{ ...now, age: grows, joy: true }, STAGE_JOY_MS * 1.3]];
}

// The play is over, or there was none (calm mode). The server notes it, so the moment comes once, on whichever
// device you look first. Without a connection it simply comes again.
function petGrew() {
  const p = S.pet;
  stageGrows = false;
  if (!p?.grows) return;   // loaded anew meanwhile, and it was seen elsewhere
  [p.age, p.grows] = [p.grows, null];
  stageLast = petLine(p.age);
  api("/api/pet/grow", {}).catch(() => {});
}

// A tap on the bowl. No message above the page: the stage shows the meal and the pet says its new level.
async function feedPet() {
  const food = S.inventory.find((i) => i.item === "pet_food");
  if (!food) return;
  try {
    await api(`/api/items/${food.id}/use`, {});
    await load();
  } catch (e) { toast(e.message, "error"); }
}

// ------------------------------------------------------------------ On the page
const stageWidth = () => { const box = $("#stage"); return box ? Math.floor(box.clientWidth / 2) * 2 : 0; };   // 0: hidden, another page is open

let stageDrawn = 0;   // the width the picture was drawn for

function drawStage() {
  const W = stageDrawn = stageWidth();
  if (W) $("#stage").innerHTML = stagePicture(stagePlay?.[0]?.[0] || stageNow(), W);
}

// Called after the quest page was drawn, and when it comes into view: shows what is new since the last look.
function openStage() {
  const W = stageWidth();
  if (!W) return;   // hidden: it stays new until you see it
  if (!$("#battle").hidden || document.hidden) return drawStage();   // the same behind the battle (closing it loads anew)
  const old = { said: {}, ...stageMemory() }, b = S.boss, p = S.pet, said = { ...old.said };
  const news = stageNews(old).filter(([what]) => !stageTalk || ["hit", "won", "next", "meal", "hearts"].includes(what));   // the rest waits until the bubble is gone
  foeWatches();
  if (visiting && (news.length || foeNervous)) stagePlay = null;   // something real happened: the visitor makes room
  if (!stagePlay && !isCalm() && old.boss !== undefined) stagePlay = [...stageFrames(old, W), ...({ meal: mealFrames, hearts: heartFrames }[news[0]?.[0]]?.() || [])];
  if (p?.grows && !stageGrows && !S.pause_today && p.mood !== "lonely") {
    if (!isCalm()) stagePlay = [...(stagePlay || []), ...growFrames()];
    stageGrows = true;
  }
  if (news.length) said[news[0][0]] = news[0][1];
  if (p) {   // nothing to say about how things already were at the first look
    said.level = news[0]?.[0] === "meal" ? p.level : said.level ?? p.level;   // it says its new level right after the meal
    for (const what of ["meal", "food", "coins"]) if (said[what] === undefined) said[what] = lastMark(what);
    said.sun = p.care >= 75 && (said.sun ?? true);
    said.hearts = Math.min(said.hearts ?? allHearts(), allHearts());   // a tick taken back took its heart along
  }
  stageKept = { care: p ? p.care : null, said,
    ...(b ? { boss: b.id, hp: b.hp, max: b.hp_max, key: b.key, image: b.image } : { boss: null }) };
  keepStage();
  const [what, , line] = news[0] || [];
  // About a win it speaks when it is in the middle of its land (also if the page is drawn again before that), and not with its mouth full
  if (["won", "meal", "hearts"].includes(what) && stagePlay?.length) {
    stageSay(null);
    stageLast = line;
  }
  else if (line && !(stageGrows && what === "level")) stageSay(line, what === "wish");   // growing says more than the level
  nextStageFrame();
}

let stageTimer = 0, stageLast = null;   // stageLast: what the pet says after the play
function nextStageFrame() {
  clearTimeout(stageTimer);
  if (!stagePlay?.length) {
    stagePlay = null;
    visiting = false;
    if (stageGrows) petGrew();
  }
  drawStage();
  if (!stagePlay && stageLast) {
    stageSay(stageLast);
    stageLast = null;
  }
  if (stagePlay) stageTimer = setTimeout(() => { stagePlay?.shift(); nextStageFrame(); }, stagePlay[0][1]);
  else {
    openEgg();    // hatch.js: the play was still without the new pet
    openOutage(); // outage.js
    openLucky();  // lucky.js
    openMood();   // mood.js: "How was yesterday?" waits until the play is over
    if (!foeSweats()) openVisit();   // last: only when nothing else wants to be seen
  }
}

// Logged out (showLogin): what still plays, or was about to be said, belongs to the last account.
function stageDrop() {
  clearTimeout(stageTimer);
  clearTimeout(stageTalkTimer);
  stagePlay = stageLast = stageTalk = stageKept = foeSaw = null;
  foeNervous = 0;
  stageGrows = false;
  stageResize.disconnect();   // the next page starts it again
}

// A tap on the picture: straight to the end.
function skipStage() {
  if (!stagePlay) return;
  stagePlay = null;
  nextStageFrame();
}

// Another width: the picture is drawn anew for it. It comes into view (width 0 before): what is new is shown now.
const stageResize = new ResizeObserver(() => {
  const W = stageWidth();
  if (W === stageDrawn) return;
  if (stageDrawn) drawStage(); else openStage();
});

// The card for the quest page. Its inside needs its width: watchStage() draws it as soon as it is on the page.
const stageCard = () => `<div class="card boss-card stage"><h2 class="sr">${esc(S.boss ? t("boss." + S.boss.key) : wonText())}</h2><div id="stage"></div></div>`;
function watchStage() {
  stageResize.disconnect();
  stageDrawn = 0;
  openStage();
  stageResize.observe($("#stage"));
}
