// The daily battle. The server decides everything (damage, boss attacks),
// this file only handles the slider and the animation.
//
// Slider: a pointer moves back and forth. Tap while it is in the green zone
// and you hit well; in the golden middle with 100 %. Outside you only graze.

// How good was the hit? 1.0 in the middle, 0.6 at the edge of the zone, 0.15 outside.
// Also for the fights with travellers (encounters.js).
function hitQuality(pos, zone) {
  const distance = Math.abs(pos - zone.middle);
  const half = zone.width / 2;
  if (distance > half) return 0.15;
  if (distance <= half * 0.2) return 1.0;
  return 1 - 0.4 * ((distance - half * 0.2) / (half * 0.8));
}

// Aiming by ear (⚙ Display → battle sound, meant for screen readers, who can't see the pointer):
// inside the zone a tone sounds that gets higher towards the golden middle, outside it is quiet.
// Web Audio makes the tone itself, so there is no sound file. Also used by encounters.js.
// Screen pixels per picture pixel in battle. Hero and boss are drawn alike; the pet's pixels are finer, so it stays the
// small one next to the hero. The training dummy is a coarser drawing (8).
const BOSS_SIZE = 5;

const AimSound = {
  osc: null, gain: null,
  loud: 0, pitch: 0,   // what was last set: a new value is only sent when it changed
  // Browsers only let a page make sound from inside a tap. Called by every tap of a fight (opening it,
  // each strike): makes the tone on the first one and wakes it if the browser started it asleep (Safari).
  unlock() {
    if (!prefs.sound) return;   // prefs: core.js, loaded later but there before the first battle
    if (!this.osc) {
      try {
        const ctx = new AudioContext();
        this.osc = ctx.createOscillator();
        this.gain = ctx.createGain();
        this.osc.type = "square";
        this.gain.gain.value = 0;
        this.loud = this.pitch = 0;
        this.osc.connect(this.gain).connect(ctx.destination);
        this.osc.start();
      } catch { return; }   // no Web Audio: silent, the slider still works
    }
    if (this.osc.context.state === "suspended") this.osc.context.resume().catch(() => {});
  },
  play(pos, zone) {
    if (!prefs.sound) return;
    if (!this.osc) this.unlock();   // a fight opened without a tap (jump link): silent until the first strike wakes it
    if (!this.osc) return;
    const half = zone.width / 2, distance = Math.abs(pos - zone.middle);
    const now = this.osc.context.currentTime;
    const loud = pos === null || distance > half || document.hidden ? 0 : 0.05;
    // setTargetAtTime glides over 10 ms: no clicks in the speaker when the value jumps
    if (loud !== this.loud) this.gain.gain.setTargetAtTime(this.loud = loud, now, 0.01);
    const pitch = Math.round(330 + 660 * Math.max(0, 1 - distance / half));
    if (loud && pitch !== this.pitch) this.osc.frequency.setTargetAtTime(this.pitch = pitch, now, 0.01);
  },
  mute() {
    if (this.osc && this.loud) this.gain.gain.setTargetAtTime(this.loud = 0, this.osc.context.currentTime, 0.01);
  },
  stop() {
    if (!this.osc) return;
    this.osc.context.close();
    this.osc = null;
  },
};
// A hidden page (another tab, the phone's home screen, the Android app's lock screen) draws no frames, so
// the pointer stands still and the tone would hang on its last note: quiet until the page is back.
document.addEventListener("visibilitychange", () => { if (document.hidden) AimSound.mute(); });

// The Android app hears when a fight begins and when it is over (its result card closed, too), whatever way it ended:
// asked at every such place, told only when it changed. A robber or challenger on the road counts as well.
let fightTold = false;
function tellFight() {
  const on = !$("#battle").hidden || EncounterFight.running;
  if (on !== fightTold) tellApp({ type: "battle", on });
  fightTold = on;
}

const Battle = {
  data: null,
  pos: 0, direction: 1, speed: 0.9,   // pointer position 0..1, speed in widths per second
  zone: { middle: 0.5, width: 0.24 },
  running: false, busy: false, lastTime: 0, hitNo: 0,
  lastHint: null,   // the hint the x-ray ray was last shown for

  async open() {
    AimSound.unlock();   // still inside the tap that opened the battle
    try {
      const r = await api("/api/battle");
      if (!r.battle) { toast(t("error.no_battle")); return load(); }
      this.data = r.battle;
      // Count the hits from the server's turns: closing and opening the battle again must not
      // reset the zone to the easy first one.
      this.hitNo = this.data.turns - this.data.turns_left;
      this.lastHint = null;   // opening the battle again shows the ray again
      this.newZone(this.hitNo);
      $("#battle").hidden = false;
      tellFight();
      this.draw();
      this.start();
      this.awake();
    } catch (e) { toast(e.message, "error"); }
  },

  // The practice fight against a training dummy (game/practice.py): the same screen, but the server
  // stores nothing, so this page keeps the round and the dummy's HP itself.
  async practice() {
    AimSound.unlock();
    try {
      this.data = (await api("/api/practice")).battle;
      this.hitNo = 0;
      this.lastHint = null;
      this.newZone(0);
      $("#battle").hidden = false;
      tellFight();
      this.draw();
      this.start();
      this.awake();
    } catch (e) { toast(e.message, "error"); }
  },

  // In the Android app the screen stays on during the battle: the app keeps it on for a while
  // after each of these (tellApp(): about.js; in a browser nothing happens).
  awake(on = true) { tellApp({ type: "keep-awake", on }); },

  // Stops what runs with the battle: the pointer, the sound, the app's "keep awake".
  halt() {
    if (this.running) this.awake(false);
    this.running = false;
    AimSound.stop();
    tellFight();
  },

  close() {
    const fought = this.running;   // halt() lets the screen sleep again itself, once is enough
    this.halt();
    if (!fought) this.awake(false);
    $("#battle").hidden = true;
    tellFight();
    $("#battle-live").textContent = "";
    load();
  },

  // A new zone after every hit: different place, a bit narrower, pointer a bit faster. Gently, and only
  // down to a width of 0.14 and up to a speed of 1.3: long fights must stay hittable for everyone.
  newZone(hitNo) {
    const width = Math.max(0.14, 0.24 - 0.012 * hitNo) * (this.data.zone || 1);   // zone: a lookout makes it wider
    this.zone = { middle: width / 2 + 0.05 + Math.random() * (0.9 - width), width };
    this.speed = Math.min(1.3, 0.9 + 0.05 * hitNo);
  },

  quality() { return hitQuality(this.pos, this.zone); },

  start() {
    if (this.running) return;   // already running
    this.running = true;
    this.lastTime = performance.now();
    const step = (time) => {
      if (!this.running) return;
      const dt = (time - this.lastTime) / 1000;
      this.lastTime = time;
      if (!this.busy) {
        this.pos += this.direction * this.speed * dt;
        if (this.pos > 1) { this.pos = 2 - this.pos; this.direction = -1; }
        if (this.pos < 0) { this.pos = -this.pos; this.direction = 1; }
        const pointer = document.querySelector("#battle .pointer");
        if (pointer) pointer.style.left = this.pos * 100 + "%";
        AimSound.play(this.pos, this.zone);
      } else AimSound.mute();   // hit animation: quiet until the pointer moves again
      requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  },

  draw() {
    const b = this.data;
    const z = this.zone;
    const hasTurns = b.turns_left > 0;
    // One button per kind of item with a count (two healing potions = one button "×2"); it uses the first one.
    const kinds = {};
    for (const i of b.items) (kinds[i.item] ||= { first: i, n: 0 }).n++;
    const items = Object.values(kinds).map(({ first: i, n }) => `<button class="btn small grey" data-battle="item" data-id="${i.id}">
        ${sprite(itemDef(i.item).image, 2)}${esc(itemName(i.item))}${n > 1 ? ` ×${n}` : ""}</button>`).join("");
    const shieldItem = { joker: "joker", half: "half_shield", jester: "jester" }[b.shield];
    // Hint from the pet with x-ray glasses, as a speech bubble above it:
    // possible attackers plus facts (cards) about the real one.
    const h = b.hint;
    // Without candidates the pet says why it saw nothing (item turn, sad, lonely).
    const hint = h && b.pet && h.reason ? `<div class="pet-hint"><span>${esc(t("battle.hint_" + h.reason, { pet: petName(b.pet) }))}</span></div>`
      : h && b.pet ? `<div class="pet-hint">
        <span>${esc(t(h.candidates.length === 1 ? "battle.hint_one" : "battle.hint_many", { pet: petName(b.pet) }))}</span>
        <div>${h.candidates.map((c) => `<span class="candidate">${esc(c)}</span>`).join(" ")}</div>
        ${h.cards.map((c) => `<small>${esc(t("battle.hint_" + c.kind, { stars: mark("star").repeat(c.value), value: c.value }))}</small>`).join("")}
      </div>` : "";
    $("#battle").innerHTML = `
      <div>
        <h2>${esc(b.practice ? t("practice.title") : t("battle.title", { date: fmtDate(b.day) }))}</h2>
        <div class="arena">
          <div class="fighter" id="f-hero">
            ${hint}
            <div class="team">${sprite("hero", 5)}${b.pet ? sprite(...petLook(b.pet, 3)) : ""}</div>
            <span class="name">${t("battle.you")} ${b.player.fatigue < 0.9 ? t("battle.tired") : ""}</span>
            ${bar(b.player.hp, b.player.hp_max, "hp", `${b.player.hp}/${b.player.hp_max}`)}
            ${b.practice ? `<small class="muted">${t("practice.no_loss")}</small>` : ""}
          </div>
          <div class="fighter" id="f-boss">
            ${sprite(b.boss.image, b.practice ? 8 : BOSS_SIZE)}
            <span class="name">${esc(t("boss." + b.boss.key))}${b.practice ? ` <span class="practice-tag">${t("practice.tag")}</span>` : ""}</span>
            ${bar(b.boss.hp, b.boss.hp_max, "boss", `${b.boss.hp}/${b.boss.hp_max}`)}
          </div>
        </div>
      </div>
      <div class="battle-log" id="b-log">${b.log.slice(-4).map((m) => `<p>${esc(tm(m))}</p>`).join("")
        || `<p>${t(b.practice ? "practice.intro" : b.perfect ? "battle.perfect" : "battle.intro", { turns: b.turns })}${b.budget ? "" : t("battle.no_budget")}</p>`}</div>
      <div class="battle-buttons">
        ${shieldItem ? `<p class="muted">${esc(t("battle.shield", { item: shieldItem }))}</p>` : ""}
        ${hasTurns ? `
          <div class="slider" data-battle="strike">
            <div class="zone" style="left:${(z.middle - z.width / 2) * 100}%;width:${z.width * 100}%"></div>
            <div class="core" style="left:${(z.middle - z.width * 0.1) * 100}%;width:${z.width * 20}%"></div>
            <div class="pointer" style="left:${this.pos * 100}%"></div>
          </div>
          <button class="btn big" data-battle="strike">${t("battle.strike")} <small>${t("battle.strike_info", { left: b.turns_left, max: b.max_damage })}</small></button>`
        : `<button class="btn big gold" data-battle="continue">${t("battle.continue")}</button>`}
        ${items ? `<div class="muted">${t("battle.use_item")}</div><div class="battle-items">${items}</div>` : ""}
        <button class="btn grey small" data-battle="close">${t(b.practice ? "practice.stop" : "battle.later")}</button>
      </div>`;
    // A new hint from the pet's x-ray glasses: it looks at the boss (once per hint, not on every redraw).
    const seen = h && b.pet && h.candidates ? JSON.stringify(h) : null;
    if (seen && seen !== this.lastHint) BattleFx.xray();
    this.lastHint = seen;
  },

  // Someone's HP changes: the bar follows at the moment of the impact (battle-fx.js calls this), not only when
  // the round is over. After the last hit there is no next round that could show the 0.
  setHp(who, hp) {
    const f = this.data[who];
    f.hp = Math.max(0, Math.min(f.hp_max, hp));
    const el = $(who === "boss" ? "#f-boss .bar" : "#f-hero .bar");
    if (!el) return;
    el.querySelector("i").style.width = (f.hp / f.hp_max) * 100 + "%";
    el.querySelector("b").textContent = `${f.hp}/${f.hp_max}`;
  },

  async turn(action, extra = {}) {
    if (this.busy) return;
    this.busy = true;
    AimSound.unlock();
    this.awake();   // a tap: the player is still there
    const quality = action === "attack" ? this.quality() : 0;
    if (this.data.practice) return this.practiceTurn(quality);
    try {
      const r = await api("/api/battle/turn", { action, quality, ...extra });
      await this.play(r.messages);
      if (r.over) return this.end(r);
      const fresh = await api("/api/battle");
      this.data = fresh.battle;
      this.hitNo = this.data.turns - this.data.turns_left;
      this.newZone(this.hitNo);
      this.draw();
    } catch (e) {
      toast(e.message, "error");
      if (["error.no_battle", "error.counted_already"].includes(e.key)) await this.catchUp();
    } finally {
      this.busy = false;
    }
  },

  // The answer to an earlier tap got lost, but its turn counted: show the battle as it really is now. If it is over, the
  // stage and the chronicle tell how it ended.
  async catchUp() {
    const now = await api("/api/battle").catch(() => null);
    if (!now || !this.running) return;
    if (!now.battle) return this.close();
    this.data = now.battle;
    this.hitNo = this.data.turns - this.data.turns_left;
    this.newZone(this.hitNo);
    this.draw();
  },

  // One practice round: the page sends which round and the dummy's HP, the server only answers.
  async practiceTurn(quality) {
    const b = this.data;
    try {
      const r = await api("/api/practice/turn", { turn: b.turns - b.turns_left + 1, quality, hp: b.boss.hp });
      await this.play(r.messages);
      if (r.over) {
        this.running = false;
        AimSound.stop();
        $("#battle").innerHTML = `<div class="result card">
            <h1>${t("result.practice")}</h1>
            ${r.messages.filter((m) => m.who === "info").map((m) => `<p>${esc(tm(m))}</p>`).join("")}
            <p>${t("practice.summary")}<span class="own-line">${t("practice.summary_real")}</span></p>
            <button class="btn big" data-battle="close">${t("battle.back")}</button>
          </div>`;
        return;
      }
      b.boss.hp = r.hp;
      b.turns_left--;
      b.log = [...b.log, ...r.messages].slice(-30);
      this.hitNo++;
      this.newZone(this.hitNo);
      this.draw();
    } catch (e) {
      toast(e.message, "error");
    } finally {
      this.busy = false;
    }
  },

  // Show the messages one after another. The animations live in battle-fx.js;
  // each one says how long it takes, so the next message waits for it.
  async play(messages) {
    const wait = (ms) => new Promise((ok) => setTimeout(ok, ms));
    // For screen readers each line also goes into #battle-live (index.html), which stays in place: the
    // log itself is drawn anew with the battle after every round, and a live region that is new may be
    // read again or not at all.
    const live = $("#battle-live");
    live.textContent = "";
    for (const m of messages) {
      const log = document.querySelector("#b-log");
      if (log) log.insertAdjacentHTML("beforeend", `<p>${esc(tm(m))}</p>`);
      live.insertAdjacentHTML("beforeend", `<p>${esc(tm(m))}</p>`);
      if (m.who === "info") {
        if (m.key === "battle.achievement") buzz("badge");   // 450 ms, over before the 900 ms wait ends
        const hatches = (x) => x.key === "battle.egg_hatched";
        if (hatches(m) && !isCalm()) document.querySelector(".egg-drop")?.classList.add("moves");
        const beaten = m.key === "battle.boss_defeated" || m.key === "practice.won";
        await wait(Math.max(900, beaten ? BattleFx.die(messages.some(hatches)) : 0));
        continue;
      }
      if (m.who === "boss" && m.damage > 0) buzz("boss");   // buzz(): about.js, quiet if switched off in ⚙
      else if (m.crit) buzz("crit");
      await wait(BattleFx.show(m));
    }
  },

  async end(r) {
    this.running = false;
    AimSound.stop();
    // A pet has just hatched: first the way back, there its egg waits to be opened (hatch.js).
    const egg = r.messages.some((m) => m.key === "battle.egg_hatched");
    const another = !egg && (await api("/api/battle").catch(() => ({}))).battle;   // no answer: the result still shows
    const medal = r.messages.find((m) => m.key === "battle.boss_defeated")?.params.medal;
    const lucky = S.pet && r.lucky;   // the pet did it alone: its scene instead of the plain "Victory!" (lucky.js)
    $("#battle").innerHTML = `<div class="result card">
        ${lucky ? luckyCard(lucky) : `<h1>${t("result." + r.result)}</h1>`}
        ${medal && !lucky ? `<div class="medal ${medal}">${medalPic(medal, 5)}<i></i><i></i><i></i></div><p class="medal-name">${t("medal." + medal)}</p>` : ""}
        ${r.messages.filter((m) => m.who === "info" && !(lucky && m.key === "battle.boss_defeated")).map((m) => `<p>${esc(tm(m))}</p>`).join("")}
        <button class="btn big" data-battle="${another ? "next" : "close"}">${t(another ? "battle.next" : "battle.back")}</button>
      </div>`;
    $("#battle").scrollTop = 0;   // the battle was longer than the screen: start at the top again
    if (lucky) playLucky($("#battle .lucky-scene"), lucky);   // there the hero lies in bed
    else if (r.messages.some((m) => m.key === "msg.level_up")) heroDances($("#battle .result"), medal ? 1100 : 400);   // party.js; first the medal falls
  },
};

// Clicks in battle. "pointerdown" instead of "click", so the hit counts exactly at the moment of the tap.
document.addEventListener("pointerdown", (e) => {
  const el = e.target.closest("[data-battle]");
  if (!el || $("#battle").hidden) return;
  e.preventDefault();
  const a = el.dataset.battle;
  if (a === "strike") Battle.turn("attack");
  if (a === "continue") Battle.turn("continue");
  if (a === "item") Battle.turn("item", { item: Number(el.dataset.id) });
  if (a === "close") Battle.close();
  if (a === "next") Battle.open();
});
