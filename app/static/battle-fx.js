// Battle animations. battle.js calls BattleFx.show() for every message of a turn.
// Nothing is decided here: the server already says how strong a hit was ("tier"),
// whether a shield caught the boss ("guard") and which item was used ("effect").
//
// The effects are small pieces (<i class="fx …">) laid over the arena for a moment.
// Their colors come from the scheme (--fx-* in style.css), so Handheld keeps its four tones.
// Movements use steps() instead of smooth curves: that is what makes them look like pixel art.
// With "reduce animations" (or the system setting) nothing moves, only the damage number appears.

const BattleFx = {
  calm() {
    return document.documentElement.classList.contains("calm") || matchMedia("(prefers-reduced-motion: reduce)").matches;
  },

  arena() { return document.querySelector("#battle .arena"); },
  hero() { return document.querySelector("#f-hero .team > .px:first-child"); },
  pet() { return document.querySelector("#f-hero .team > .px:nth-child(2)"); },
  boss() { return document.querySelector("#f-boss > .px"); },

  // Where an element sits inside the arena, so the pieces can be placed on it.
  box(el) {
    const arena = this.arena(), a = arena.getBoundingClientRect(), r = el.getBoundingClientRect();
    return { x: r.left - a.left - arena.clientLeft, y: r.top - a.top - arena.clientTop, w: r.width, h: r.height };
  },

  // Distance from the hero's right edge to the boss's left edge: lunges scale with the screen.
  gap() {
    const h = this.box(this.hero()), b = this.box(this.boss());
    return Math.max(40, b.x - (h.x + h.w));
  },

  // Move an element along a list of x/y offsets (in px), then back to where it was.
  move(el, points, ms) {
    if (!el || this.calm()) return;
    el.animate(points.map(([x, y = 0]) => ({ transform: `translate(${x}px, ${y}px)` })), { duration: ms, easing: "steps(6, end)" });
  },

  shake(el, px) { this.move(el, [[0], [-px], [px], [-px / 2], [0]], 350); },

  // One effect piece: placed with `css`, animated with `frames`, removed afterwards.
  piece(cls, css, frames, ms, delay = 0) {
    const arena = this.arena();
    if (!arena || this.calm()) return;
    const el = document.createElement("i");
    el.className = "fx " + cls;
    el.style.cssText = css;
    arena.append(el);
    el.animate(frames, { duration: ms, delay, easing: "steps(5, end)", fill: "both" }).finished
      .then(() => el.remove(), () => el.remove());   // also gone when the battle screen is redrawn
  },

  // The impact, `delay` ms after the move began: the number flies and the bar goes down in the same moment.
  // The practice dummy's hits are only shown, they take nothing from you (practice.no_loss).
  impact(who, m, text, cls, delay = 0) {
    const data = Battle.data, land = () => {
      if (Battle.data !== data) return;   // another battle was opened meanwhile
      this.number(who === "boss" ? "#f-boss" : "#f-hero", text, cls);
      if (who === "boss" || !data.practice) Battle.setHp(who, data[who].hp - m.damage);
    };
    if (delay && !this.calm()) setTimeout(land, delay); else land();
  },

  // The flying damage number on a fighter. Its size shows the tier, also in calm mode.
  number(fighter, text, cls = "") {
    const el = document.querySelector(fighter);
    if (el) el.insertAdjacentHTML("beforeend", `<span class="number ${cls}">${esc(text)}</span>`);
  },

  // A cut over the boss: drawn from one end to the other, then gone.
  slash(len, angle, thick, cls, delay = 0) {
    const b = this.box(this.boss());
    this.piece("fx-" + cls, `left:${b.x + b.w / 2 - len / 2}px;top:${b.y + b.h / 2}px;width:${len}px;height:${thick}px;transform:rotate(${angle}deg)`,
      [{ clipPath: "inset(0 100% 0 0)" }, { clipPath: "inset(0 0 0 0)", offset: 0.5 }, { clipPath: "inset(0 0 0 100%)" }], 350, delay);
  },

  // Small squares flying out of the boss's middle.
  sparks(count, dist, delay = 0) {
    const b = this.box(this.boss());
    for (let i = 0; i < count; i++) {
      const a = (i / count) * 2 * Math.PI;
      this.piece("fx-strong fx-dot", `left:${b.x + b.w / 2}px;top:${b.y + b.h / 2}px`,
        [{ transform: "translate(0, 0)" }, { transform: `translate(${Math.cos(a) * dist}px, ${Math.sin(a) * dist}px)`, opacity: 0 }], 450, delay);
    }
  },

  // Claw marks over the hero (boss attacks with 2 or 3 stars).
  claws(count) {
    const h = this.box(this.hero());
    for (let i = 0; i < count; i++) {
      this.piece("fx-boss", `left:${h.x + h.w * 0.15 + i * 9}px;top:${h.y + h.h * 0.1}px;width:4px;height:${h.h * 0.8}px;transform:rotate(20deg)`,
        [{ clipPath: "inset(0 0 100% 0)" }, { clipPath: "inset(0 0 0 0)", offset: 0.6 }, { opacity: 0 }], 400, i * 60);
    }
  },

  // A shield in front of the hero. "block": stands and fades; "half": breaks in two;
  // "half_on"/"jester_on": falls or springs into place when the item is used.
  shield(kind) {
    const h = this.box(this.hero());
    const x = h.x + h.w + 4, w = Math.max(10, h.w * 0.22);
    const at = (top, height) => `left:${x}px;top:${top}px;width:${w}px;height:${height}px`;
    if (kind === "half") {
      const half = h.h / 2;
      this.piece("fx-shield", at(h.y, half), [{ opacity: 1 }, { opacity: 1, offset: 0.5 }, { transform: "translate(-6px, -14px)", opacity: 0 }], 700);
      this.piece("fx-shield", at(h.y + half, half), [{ opacity: 1 }, { opacity: 1, offset: 0.5 }, { transform: "translate(-6px, 14px)", opacity: 0 }], 700);
    } else if (kind === "half_on") {
      this.piece("fx-shield fx-half", at(h.y, h.h), [{ transform: "translateY(-40px)", opacity: 0 }, { transform: "translateY(0)", opacity: 1, offset: 0.5 }, { opacity: 1 }], 600);
    } else if (kind === "jester_on") {
      this.piece("fx-shield", at(h.y, h.h), [{ transform: "scaleY(0)" }, { transform: "scaleY(1.2)", offset: 0.6 }, { transform: "scaleY(1)" }], 600);
      for (let i = 0; i < 3; i++) {
        this.piece("fx-strong fx-dot", `left:${x - 8 + i * 10}px;top:${h.y - 10}px`,
          [{ transform: "translateY(0)" }, { transform: "translateY(-16px)", opacity: 0 }], 400, 300 + i * 80);
      }
    } else {
      this.piece("fx-shield", at(h.y, h.h), [{ opacity: 0 }, { opacity: 1, offset: 0.2 }, { opacity: 1, offset: 0.8 }, { opacity: 0 }], 700);
    }
  },

  // ------------------------------------------------------------------ the moments of a turn

  // Your hit, tier 1 graze, 2 in the zone, 3 gold middle. Returns how long it takes (ms).
  hit(m) {
    const tier = m.tier || 2, boss = this.boss();
    if (tier === 1) { this.slash(40, -30, 3, "hit"); this.shake(boss, 3); }
    if (tier === 2) { this.slash(80, -35, 5, "hit"); this.shake(boss, 6); }
    if (tier === 3) {
      this.slash(90, -35, 6, "strong");
      this.slash(90, 35, 6, "strong", 120);
      this.sparks(6, 40);
      this.shake(boss, 8);
    }
    this.impact("boss", m, `-${m.damage}${tier === 3 ? t("battle.exact") : ""}`, ["small", "", "big"][tier - 1]);
    return tier === 3 ? 750 : 650;
  },

  // A finished project strikes: three cuts, many sparks, the boss is knocked back, the frame blinks.
  crit(m) {
    const arena = this.arena();
    if (arena && !this.calm()) {
      arena.classList.remove("crit");
      void arena.offsetWidth;   // restart the blinking
      arena.classList.add("crit");
    }
    [-40, 0, 40].forEach((angle, i) => this.slash(110, angle, 7, "strong", i * 90));
    this.sparks(10, 60);
    this.move(this.boss(), [[0], [18], [0]], 600);
    this.impact("boss", m, `-${m.damage}`, "big");
    return 950;
  },

  // The pet jumps at the boss and bites: two rows of teeth close.
  bite(m) {
    this.move(this.pet(), [[0], [this.gap() * 0.4, -20], [this.gap() * 0.8], [0]], 600);
    const b = this.box(this.boss()), w = b.w * 0.5, x = b.x + b.w * 0.15;
    this.piece("fx-teeth", `left:${x}px;top:${b.y + b.h * 0.2}px;width:${w}px`,
      [{ transform: "translateY(-10px)" }, { transform: "translateY(8px)", offset: 0.4 }, { transform: "translateY(8px)", opacity: 0 }], 400, 280);
    this.piece("fx-teeth", `left:${x}px;top:${b.y + b.h * 0.5}px;width:${w}px`,
      [{ transform: "translateY(10px)" }, { transform: "translateY(-8px)", offset: 0.4 }, { transform: "translateY(-8px)", opacity: 0 }], 400, 280);
    setTimeout(() => this.shake(this.boss(), 4), 300);
    this.impact("boss", m, `-${m.damage}`, "small", 300);
    return 700;
  },

  // The boss attacks with the stars of the missed quest: 1 lunge, 2 lunge and claws,
  // 3 jump, the ground shakes, shards fly. A shield ("guard") changes the end.
  bossAttack(m) {
    const tier = m.tier || 2, boss = this.boss(), hero = this.hero(), gap = this.gap();
    if (m.caught) {   // a guardian: it jumps in between
      this.move(this.pet(), [[0], [gap * 0.2, -16], [gap * 0.2], [gap * 0.2], [0]], 600);
      if (m.damage) this.shield("half");
    }
    if (m.guard === "block") {   // jester, or the guardian caught all of it: the boss bounces off the shield
      this.shield("block");
      this.move(boss, [[0], [-gap * 0.7], [-gap * 0.5], [0]], 600);
      return 750;
    }
    if (m.guard === "half") this.shield("half");
    const reach = m.guard === "half" ? 0.7 : [0.3, 0.5, 0.6][tier - 1];
    if (tier === 3) this.move(boss, [[0], [-gap * 0.3, -40], [-gap * reach], [0]], 650);
    else this.move(boss, [[0], [-gap * reach], [0]], 400);
    const delay = tier === 3 ? 380 : 200;
    setTimeout(() => {
      if (tier >= 2) this.claws(tier === 3 ? 4 : 3);
      if (tier === 3) {
        this.move(this.arena(), [[0], [0, 5], [0, -3], [0]], 350);
        const h = this.box(hero);
        for (let i = 0; i < 5; i++) {
          this.piece("fx-boss fx-dot", `left:${h.x + i * 14}px;top:${h.y + h.h - 6}px`,
            [{ transform: "translateY(0)" }, { transform: `translateY(${-20 - i * 6}px)`, opacity: 0 }], 450);
        }
      }
      this.shake(hero, [3, 6, 9][tier - 1]);
    }, this.calm() ? 0 : delay);
    this.impact("player", m, `-${m.damage}`, "red " + ["small", "", "big"][tier - 1], delay);
    return tier === 3 ? 1000 : 700;
  },

  // Items used in battle: potion heals, kit repairs, shields go on.
  item(m) {
    const h = this.box(this.hero());
    if (m.effect === "heal") {
      this.piece("fx-heal fx-ring", `left:${h.x - 6}px;top:${h.y - 6}px;width:${h.w + 6}px;height:${h.h + 6}px`,
        [{ opacity: 0 }, { opacity: 1, offset: 0.3 }, { opacity: 0 }], 600);
      for (let i = 0; i < 4; i++) {
        this.piece("fx-heal fx-plus", `left:${h.x - 8 + i * h.w * 0.4}px;top:${h.y + h.h - 10 - (i % 2) * 14}px`,
          [{ transform: "translateY(0)" }, { transform: "translateY(-36px)", opacity: 0 }], 700, i * 120);
      }
      const gain = m.params.hp - Battle.data.player.hp;   // the message has the new HP, the screen the old
      if (gain > 0) this.number("#f-hero", `+${gain}`, "heal");
      Battle.setHp("player", m.params.hp);
    } else if (m.effect === "repair") {
      for (let k = 0; k < 3; k++) {
        this.piece("fx-hammer", `left:${h.x + h.w - 4}px;top:${h.y + h.h * 0.25}px`,
          [{ transform: "rotate(-50deg)" }, { transform: "rotate(10deg)" }], 180, k * 220);
        for (let i = 0; i < 3; i++) {
          this.piece("fx-strong fx-dot", `left:${h.x + h.w + 6}px;top:${h.y + h.h * 0.35}px`,
            [{ transform: "translate(0, 0)" }, { transform: `translate(${8 + i * 6}px, ${-10 + i * 10}px)`, opacity: 0 }], 300, k * 220 + 160);
        }
      }
    } else if (m.effect === "half" || m.effect === "jester") {
      this.shield(m.effect + "_on");
    }
    return 750;
  },

  // Pet with x-ray glasses: a thin ray from its eyes to the boss, then it scans the boss top to bottom.
  xray() {
    const pet = this.pet(), boss = this.boss();
    if (!pet || !boss) return;
    const p = this.box(pet), b = this.box(boss);
    const x = p.x + p.w * 0.85, y = p.y + p.h * 0.3;   // about where the eyes are (the pet looks right)
    this.piece("fx-ray", `left:${x}px;top:${y}px;width:${Math.max(0, b.x - x)}px;height:2px`,
      [{ clipPath: "inset(0 100% 0 0)" }, { clipPath: "inset(0 0 0 0)", offset: 0.3 }, { clipPath: "inset(0 0 0 0)", offset: 0.8 }, { opacity: 0 }], 900);
    this.piece("fx-ray", `left:${b.x - 4}px;top:${b.y}px;width:${b.w + 8}px;height:3px`,
      [{ transform: "translateY(0)" }, { transform: `translateY(${b.h}px)`, opacity: 0.6 }], 500, 250);
  },

  // The boss is beaten: it flashes and sinks into the ground. The first one drops an egg, which stays there.
  // Returns how long it takes (ms).
  die(egg) {
    const boss = this.boss();
    if (!boss) return 0;
    const spot = this.box(boss), gone = () => (boss.style.visibility = "hidden");
    const drop = () => {
      this.arena()?.insertAdjacentHTML("beforeend", sprite("egg", 3, "egg-drop"));
      const el = this.arena()?.querySelector(".egg-drop");
      if (el) el.style.cssText = `left:${spot.x + spot.w / 2 - 24}px;top:${spot.y + spot.h - 48}px`;
    };
    if (this.calm()) {
      gone();
      if (egg) drop();
      return 0;
    }
    boss.dataset.beaten = "1";   // its last breath (foeIdle in stage.js)
    drawBreath(boss, Battle.data.boss.image, Battle.data.practice ? 8 : BOSS_SIZE, false);
    let ms = 0;
    for (const [name, wait] of dyingPictures(Battle.data.boss.image)) {
      setTimeout(() => (boss.src = drawSprite(name, Battle.data.practice ? 8 : BOSS_SIZE, "", null).src), ms);
      ms += wait;
    }
    setTimeout(gone, ms);
    if (egg) setTimeout(drop, ms - 500);
    return ms + 300;
  },

  // One message of a turn. Returns how long to wait before the next one (ms, at least 650).
  show(m) {
    if (!this.arena()) return 650;
    let ms = 0;
    if (m.who === "boss") ms = this.bossAttack(m);
    else if (m.who === "pet" && m.damage > 0) ms = this.bite(m);
    else if (m.who === "you" && m.effect) ms = this.item(m);
    else if (m.who === "you" && m.damage > 0) ms = m.crit ? this.crit(m) : this.hit(m);
    return Math.max(650, this.calm() ? 650 : ms);
  },
};
