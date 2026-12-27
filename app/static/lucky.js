// Kwesto – the interface: the Lucky Day. You did nothing all day, and the pet still beat the boss alone (game/battle.py
// lucky_day). A small scene tells it: at night you lie asleep in your bed, the pet bites twice, the boss sinks, the sun
// comes up. Two places show it, each time only once: the end of your own battle (battle.js) and, after an auto battle,
// a popup when you come back. The server knows whether it was shown (S.lucky), so it comes on one device only.

const LUCKY_SIZE = 3;     // screen pixels per pixel, like on the stage
const LUCKY_ROOM = 313;   // bed, pet and boss stand in a box this wide, in the middle of the card; on a narrow phone closer together
const LUCKY_SKIES = { night: ["#141230", "#1e1a40", "#2a2450"], dawn: ["#5a4a86", "#b8607a", "#f0a060"], day: ["#6fb4e0", "#93cbe9", "#bfe2ee"] };
const LUCKY_STARS = [[6, 14], [24, 34], [42, 12], [60, 28], [78, 10], [93, 38]];   // % from the left, px from the top
let luckyFrames = [], luckyTimer = 0;   // the pictures still to come: [ms, sky, HTML], the first one is on the screen
let luckyShown = "";                    // the day told last: its "seen" may still be on the way to the server

// The scene, what happened and what it brought. Whoever puts it on the page starts the scene (playLucky).
function luckyCard(won) {
  return `<div class="lucky-scene" data-action="lucky" aria-hidden="true"></div>
    <h2 class="lucky-title" id="lucky-title">${t("lucky.title")}</h2>
    <p>${esc(t("lucky.text", { pet: petName(S.pet) }))}</p>
    <p class="lucky-won">${medalPic(won.medal, 2)}<span>${esc(t("lucky.won", won))}<span class="own-line">${esc(t("lucky.gain", won))}</span></span></p>`;
}

function luckyPictures(won, W) {
  const wide = (name) => SPRITES[name][0].length * LUCKY_SIZE, pet = petPicture(S.pet);
  const at = (left, bottom, picture, css = "") => `<span class="${css}" style="left:${left}px;bottom:${bottom}px">${picture}</span>`;
  const [flash, , , ...sinks] = dyingPictures(won.image);
  const space = Math.min(W, LUCKY_ROOM), foeAt = space - (space < LUCKY_ROOM ? 4 : 17) - wide(won.image);
  const near = foeAt - wide(pet) + 4, far = Math.max(104, near - 26);   // where the pet bites, where it stands

  // You: the blanket goes up and down. What you wear on your head lies in front of the bed.
  const cap = S.inventory.find((i) => i.equipped && itemDef(i.item).slot === "head");
  const me = (n) => at(4, 16, sprite(n % 2 ? "bed_up" : "bed", LUCKY_SIZE)) + (cap ? at(50, 5, sprite(itemDef(cap.item).image, LUCKY_SIZE)) : "")
    + `<i class="stage-zz" style="left:40px;top:${48 - n * 7}px">${["z", "z Z", "z Z z"][n]}</i>`;
  const foe = (name = won.image) => at(foeAt, 16, sprite(name, LUCKY_SIZE));
  const it = (x, up = 0) => at(x, 16 + up, sprite(pet, LUCKY_SIZE));
  const stars = LUCKY_STARS.map(([x, y]) => `<b class="stage-star" style="left:${x}%;top:${y}px"></b>`).join("");
  const room = (things) => `<div class="lucky-room" style="width:${space}px">${things}</div>`;
  const night = (ms, n, others) => [ms, "night", stars + room(me(n) + others)];

  const bite = [night(120, 1, it(near - 9, 12) + foe()), night(90, 1, it(near) + foe(flash[0]))];
  return [night(400, 0, it(far) + foe()), night(350, 1, it(far) + foe()), ...bite, night(220, 2, it(far + 12) + foe()), ...bite,
    ...sinks.map(([name, ms], i) => night(ms, i < 4 ? 2 : 0, it(far) + foe(name))), night(350, 0, it(far)),
    [450, "dawn", room(me(1) + it(far))],
    [0, "day", room(me(2) + at(far, 16, sprite(petPicture(S.pet, "_joy"), LUCKY_SIZE), "pet-pic")
      + at(far + wide(pet) / 2 - 10, 70, sprite("heart", 3), "lucky-heart") + at(space - 51, 104, sprite("st_sun", 4)))]];
}

function playLucky(el, won) {
  luckyShown = won.day;
  api("/api/lucky/seen", { day: won.day }).catch((e) => toast(e.message, "error"));
  luckyFrames = luckyPictures(won, el.clientWidth);
  if (isCalm()) luckyFrames = luckyFrames.slice(-1);
  drawLucky(el);
}

function drawLucky(el) {
  clearTimeout(luckyTimer);
  const [ms, sky, html] = luckyFrames[0], season = STAGE_SEASONS[S.calendar.season], dark = { night: 0.6, dawn: 0.2, day: 0 }[sky];
  const colors = stageColors({ sky1: LUCKY_SKIES[sky][0], sky2: LUCKY_SKIES[sky][1], sky3: LUCKY_SKIES[sky][2],
    turf: mixColor(season.turf, "#14081a", dark), soil: mixColor(season.soil, "#14081a", dark), "n-star": "#ffe9a8",
    zz: sky === "day" ? "#22405e" : "#f6e7e2" });
  el.style.cssText = Object.entries(colors).map(([k, v]) => `--${k}:${v}`).join(";");
  el.innerHTML = html;
  if (luckyFrames.length > 1) luckyTimer = setTimeout(() => { luckyFrames.shift(); drawLucky(el); }, ms);
}

// A tap: straight to the end. After that the pet hops, like everywhere.
function tapLucky(el) {
  const pet = el.querySelector(".pet-pic");   // none in the window after an outage without a pet
  if (luckyFrames.length === 1) return pet && petTap(pet);
  luckyFrames = luckyFrames.slice(-1);
  drawLucky(el);
}

// Logged out (showLogin): the next account has its own Lucky Days, maybe one of the same day.
function luckyDrop() {
  clearTimeout(luckyTimer);
  luckyShown = "";
}

// The popup after an auto battle. Like the egg's (hatch.js) it opens as soon as nothing else is going on.
function openLucky() {
  const won = S?.lucky;
  if (!won || !S.pet || won.day === luckyShown || stagePlay || document.hidden || !$("#battle").hidden || $("dialog[open]")) return;
  $("#lucky-body").innerHTML = `${luckyCard(won)}<button class="btn big">${esc(t("lucky.ok", { pet: petName(S.pet) }))}</button>`;
  $("#lucky").showModal();
  playLucky($("#lucky .lucky-scene"), won);
}
$("#lucky").addEventListener("close", () => {
  clearTimeout(luckyTimer);
  openMood();   // mood.js: "How was yesterday?" waited for it
});
