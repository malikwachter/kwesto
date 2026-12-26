// Random encounters (rules: game/encounters.py). A traveller turns up in the morning and waits a few
// days: a banner on every page, a tap opens the card with their offer. Running effects (bard, map …)
// show as small cards on the quest page; the logbook is on the statistics page (stats.js).
// The server decides everything; here only the slider of the two fights runs (robber, challenger).

// The banner's picture hops until the card was opened once (per encounter, only on this device and
// only until the page reloads: a reminder, nothing to keep).
let encounterSeen = null;

// The picture of an encounter. People come with the skin tone the server rolled for this visit.
function encounterPicture(e, size, cssClass = "") {
  return sprite(e.image, size, cssClass, e.skin === undefined ? null : skinColors(e.skin));
}

// The thin line under the header: "Wandering healer is waiting  OPEN ›".
function drawEncounterBanner() {
  const e = S.encounter;
  const box = $("#encounter-banner");
  if (drawFestivalBanner(box)) return;   // a festival's day comes first; the encounter keeps waiting
  box.hidden = !e;
  if (!e) return;
  const fresh = encounterSeen !== e.id;
  box.innerHTML = `<button class="enc-banner ${fresh ? "fresh" : ""}" data-action="encounter">
      ${fresh ? `<span class="bang">${icon("bang", 3)}</span>` : ""}<span class="pic">${encounterPicture(e, 2)}</span>
      <span>${esc(t("encounter.waiting", { encounter: e.key }))}</span><span class="go">${t("encounter.open")} ›</span></button>`;
}

// The buttons on the card, by kind (the server's ACTIONS). Help, gifts and tasks only have "take":
// closing the card is the "not now", they wait until they move on.
function encounterButtons(e) {
  const yes = (action, params = {}, item = "") =>
    `<button type="button" class="btn" data-action="encounter-answer" data-id="${action}" data-item="${item}">${esc(t(`encounter.${e.key}.yes`, params))}</button>`;
  const no = `<button type="button" class="btn grey" data-action="encounter-answer" data-id="decline">${t("encounter.no")}</button>`;
  if (e.key === "trader") return e.offers.map((o) => yes("buy", { item: o.item, price: o.price }, o.item)).join("") + no;
  if (e.key === "robber" || e.key === "rival") return `<button type="button" class="btn" data-action="encounter-fight">${esc(t(`encounter.${e.key}.yes`))}</button>`
    + (e.key === "rival" ? no : "");
  if (e.kind === "trade") return yes("buy", e) + no;
  if (e.key === "cauldron" || e.key === "goblin") return yes("accept", e) + no;
  return yes("take", e);
}

function drawEncounterCard() {
  const e = S.encounter;
  if (!e) return $("#encounter-dialog").close();
  const say = { ...e, item: e.item ?? "", to: e.to ?? "" };   // t() translates item names (apprentice)
  $("#encounter-body").innerHTML = `
    ${e.key === "friend" && S.pet ? `<div class="enc-meal">${encounterPicture(e, 4)}${sprite("bowl", 2)}${sprite(...petLook(S.pet, 3))}</div>` : encounterPicture(e, 4)}
    <h2>${esc(t("encounter." + e.key))}</h2>
    <div class="bubble">${esc(t(`encounter.${e.key}.say`, say))}</div>
    <div id="encounter-fight"></div>
    <div class="row">${encounterButtons(e)}</div>
    <p class="muted">${e.stay > 1 ? t("encounter.stay", { days: e.stay }) : t("encounter.stay_one")}</p>`;
}

function openEncounter() {
  encounterSeen = S.encounter.id;
  drawEncounterBanner();
  drawEncounterCard();
  showSheet($("#encounter-dialog"));
}

async function answerEncounter(action, extra = {}) {
  const id = S.encounter.id;
  await run(`/api/encounters/${id}`, { action, ...extra });
  // The merchant stays for more; everyone else is done (or went on): the card closes.
  if (S.encounter?.id === id) drawEncounterCard();
  else $("#encounter-dialog").close();
}

// Robber (one hit) and challenger (three): the battle's slider, the server judges each hit.
const EncounterFight = {
  pos: 0, direction: 1, speed: 0.9, zone: null, hits: [], need: 1, running: false,

  start() {
    AimSound.unlock();   // inside the tap on "fight"
    this.need = S.encounter.key === "rival" ? 3 : 1;
    this.hits = [];
    this.newZone();
    $("#encounter-dialog .row").hidden = true;
    this.draw();
    if (this.running) return;
    this.running = true;
    tellFight();   // battle.js
    let last = performance.now();
    const step = (time) => {
      if (!this.running) return;
      this.pos += this.direction * this.speed * (time - last) / 1000;
      last = time;
      if (this.pos > 1) { this.pos = 2 - this.pos; this.direction = -1; }
      if (this.pos < 0) { this.pos = -this.pos; this.direction = 1; }
      const pointer = document.querySelector("#encounter-fight .pointer");
      if (pointer) pointer.style.left = this.pos * 100 + "%";
      AimSound.play(this.pos, this.zone);
      requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  },

  newZone() {
    const width = 0.24 - 0.03 * this.hits.length;
    this.zone = { middle: width / 2 + 0.05 + Math.random() * (0.9 - width), width };
    this.speed = 0.9 + 0.1 * this.hits.length;
  },

  draw() {
    const z = this.zone;
    $("#encounter-fight").innerHTML = `
      <div class="slider" data-action="encounter-hit">
        <div class="zone" style="left:${(z.middle - z.width / 2) * 100}%;width:${z.width * 100}%"></div>
        <div class="core" style="left:${(z.middle - z.width * 0.1) * 100}%;width:${z.width * 20}%"></div>
        <div class="pointer" style="left:${this.pos * 100}%"></div>
      </div>
      <button type="button" class="btn big" data-action="encounter-hit">${t("battle.strike")}
        ${this.need > 1 ? `<small>${t("encounter.hit_n", { n: this.hits.length + 1, of: this.need })}</small>` : ""}</button>`;
  },

  async hit() {
    if (!this.running) return;
    AimSound.unlock();
    this.hits.push(hitQuality(this.pos, this.zone));
    if (this.hits.length < this.need) { this.newZone(); return this.draw(); }
    this.stop();
    await answerEncounter("fight", { quality: this.need > 1 ? this.hits : this.hits[0] });
  },

  stop() {
    this.running = false;
    AimSound.stop();
    tellFight();
  },
};
// Escape and the phone's back button close the card, too: without this the pointer and its sound would go on.
// The event comes a moment later: a card opened again meanwhile keeps its fight.
$("#encounter-dialog").addEventListener("close", (e) => { if (!e.target.open) EncounterFight.stop(); });

// Effects that run today, as small cards on the quest page: the map with its days, the others until when.
// `before`: the calendar's cards (calendar.js), in the same list.
function encounterEffects(before = []) {
  if (!S.encounter_effects.length && !before.length) return "";
  const card = (e) => {
    const params = { ...e, day: e.until };
    const progress = e.key === "map"
      ? `<div class="enc-steps">${Array.from({ length: e.need }, (_, i) => `<i class="${i < e.ok ? "on" : ""}"></i>`).join("")}</div>` : "";
    return `<div class="enc-effect">${encounterPicture(e, 2)}<div>${esc(t("encounter.effect." + e.key, params))}${progress}</div></div>`;
  };
  return `<div class="enc-effects wide">${before.join("")}${S.encounter_effects.map(card).join("")}</div>`;
}

// The encounter a chronicle line is about: named in it (moved on, said no) or in its key (event.enc.map_won).
// Dev mode's line keeps only its flask.
function encounterOfEvent(e) {
  if (e.key === "event.dev_encounter") return "";
  const key = e.params.encounter || (e.key.match(/^event\.enc\.([a-z]+)/) || [])[1];
  return key ? sprite("enc_" + key, 1, "chron-pic") : "";
}
