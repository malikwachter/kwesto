// Kwesto – the interface: outage days, on which the server was off or nobody could reach it (game/outage.py). A window
// tells the player once (S.outage_news), with a small scene: at night the pet finds the plug and pushes it back in.
// Below it the admin's part in ⚙ "Server": the switch, and marking days afterwards (GET /api/outages).

// ------------------------------------------------------------------ The window
const OUTAGE_ROOM = 300;   // pet, plug and server stand in a box this wide, in the middle of the card
let outageShown = "";      // the news told last: its "seen" may still be on the way to the server

// The pictures of the scene for the player of lucky.js (drawLucky): [ms, sky, HTML]. Without a pet the hero pushes the plug.
function outagePictures() {
  const pet = S.pet ? petPicture(S.pet) : "hero", wide = SPRITES[pet][0].length * LUCKY_SIZE, high = SPRITES[pet].length * LUCKY_SIZE;
  const at = (left, bottom, picture, css = "") => `<span class="${css}" style="left:${left}px;bottom:${bottom}px">${picture}</span>`;
  const server = (lamp) => at(216, 14, sprite("srv", 4, "", { L: { off: "#3a3f52", warn: "#f5c542", on: "#2fbf71" }[lamp] })) + at(203, 17, sprite("srv_socket", LUCKY_SIZE));
  const plug = (left) => at(left, 19, sprite("srv_plug", LUCKY_SIZE));
  const it = (left, face = "", up = 0) => at(left, 16 + up, sprite(SPRITES[pet + face] ? pet + face : pet, LUCKY_SIZE), S.pet ? "pet-pic" : "");
  const stars = LUCKY_STARS.map(([x, y]) => `<b class="stage-star" style="left:${x}%;top:${y}px"></b>`).join("");
  const room = (things) => `<div class="lucky-room" style="width:${OUTAGE_ROOM}px">${things}</div>`;
  const night = (ms, things, lamp = "off") => [ms, "night", stars + room(server(lamp) + things)];

  const LIES = 128, IN = 173, behind = (left) => left - wide + 4, start = Math.max(0, behind(LIES) - 66);   // where the plug lies and ends
  const steps = [0.4, 0.75].map((share, i) => night(130, plug(LIES) + it(Math.round(start + (behind(LIES) - start) * share), "", i ? 0 : 6)));
  const pushes = [LIES + 12, LIES + 24, LIES + 36, IN].map((left) => night(130, plug(left) + it(behind(left))));
  return [night(700, plug(LIES) + it(start, "_blink")),
    night(450, plug(LIES) + it(start) + at(start + wide / 2, 22 + high, icon("bang", 3))), ...steps, ...pushes,
    night(110, plug(IN) + it(behind(IN)) + at(194, 35, sprite("srv_spark", 4))), night(110, plug(IN) + it(behind(IN) - 3)),
    night(350, plug(IN) + it(behind(IN) - 5), "warn"),
    [380, "dawn", room(server("on") + plug(IN) + it(behind(IN) - 6))],
    [0, "day", room(server("on") + plug(IN) + it(behind(IN) - 6, "_joy") + at(behind(IN) - 16 + wide / 2, 22 + high, sprite("heart", 3), "lucky-heart"))]];
}

// The days one by one with their weekday, or, from five on, as ranges.
function outageTags(days) {
  const name = (iso) => `${weekdayName((new Date(iso + "T12:00").getDay() + 6) % 7 + 1)} ${fmtDate(iso)}`;
  const tags = days.length < 5 ? days.map(name) : pauseRanges(days).map(([a, b]) => a === b ? name(a) : `${fmtDate(a)} – ${fmtDate(b)}`);
  return `<div class="outage-days">${tags.map((tag) => `<span>${esc(tag)}</span>`).join("")}</div>`;
}

// What the battles had taken and the player has again: only after the admin marked days the server had fought by itself.
function outageBack(back) {
  const lines = [back.xp && [icon("level_up"), t(back.levels ? "outage.xp_level" : "outage.xp", { xp: num(back.xp), level: S.player.level })],
    back.gold && [icon("coin"), t("outage.gold", { gold: num(back.gold) })], back.hp && [icon("heart"), t("outage.hp", { hp: back.hp })],
    back.streak && [icon("fire"), t("outage.streak", { days: back.streak })],
    ...(back.items || []).map((item) => [sprite(itemDef(item).image, 1), itemName(item)])].filter(Boolean);
  return lines.length ? `<div class="outage-back"><b>${esc(t("outage.back"))}</b>${lines.map(([pic, text]) => `<span>${pic} ${esc(text)}</span>`).join("")}</div>` : "";
}

// Opens like the egg's and the Lucky Day's window as soon as nothing else is going on.
function openOutage() {
  const news = S?.outage_news, key = JSON.stringify(news);
  if (!news || key === outageShown || stagePlay || document.hidden || !$("#battle").hidden || $("dialog[open]")) return;
  outageShown = key;
  api("/api/outage/seen", {}).catch((e) => toast(e.message, "error"));
  const n = news.days.length, back = outageBack(news.back || {}), text = back ? "outage.text_back" : "outage.text";
  $("#outage-body").innerHTML = `<div class="lucky-scene" data-action="lucky" aria-hidden="true"></div>
    <h2 class="lucky-title" id="outage-title">${esc(t(news.marked ? "outage.title_marked" : "outage.title"))}</h2>
    <p>${esc(t(n === 1 ? text + "_one" : text, { n }))}</p>${outageTags(news.days)}${back}
    ${S.battle_open ? `<p class="muted">${icon("swords")} ${esc(t("outage.battle", { date: fmtDate(S.battle_deadline), time: fmtTime(S.battle_deadline) }))}</p>` : ""}
    <button class="btn big">${esc(t("outage.ok"))}</button>`;
  $("#outage").showModal();
  luckyFrames = outagePictures();
  if (isCalm()) luckyFrames = luckyFrames.slice(-1);
  drawLucky($("#outage .lucky-scene"));
}
$("#outage").addEventListener("close", () => {
  clearTimeout(luckyTimer);
  openLucky();   // these two waited for it
  openMood();
});

// Logged out (showLogin): the next account has its own news, and may be no admin.
function outageDrop() {
  outageShown = "";
  outageView = null;
  outagePicked.clear();
}

// ------------------------------------------------------------------ The admin's part
let outageView = null;   // the answer of /api/outages and its day: fetched once (load in core.js), again on a new day or after a change
const outagePicked = new Set();

function drawServer() {
  const v = outageView;
  if (!v) return "";
  return setLine("outage_protect", t("settings.outage_protect"), setSwitch("data-outage-protect", v.protect), t("settings.outage_protect_hint"))
    + setPage("outage_mark", t("settings.outage_mark"), `<p class="muted">${t("settings.outage_mark_hint")}</p>
      <div class="outage-tiles">${[...v.days].reverse().map(outageTile).join("")}</div>
      <button type="button" class="btn" data-action="outage-mark" ${outagePicked.size ? "" : "disabled"}>${outageButton()}</button>`);
}

// One day: its lamp is green (the server ran), striped (an outage day already) or gold (chosen). A day that can't
// become one for any account, because everybody played or paused, only shows its state.
function outageTile(d) {
  const on = outagePicked.has(d.day), state = on ? "picked" : d.outage ? "out" : "ran";
  return `<button type="button" class="outage-tile ${state}" data-action="outage-day" data-id="${d.day}" aria-pressed="${on}" ${d.open ? "" : "disabled"}>
    <b>${esc(weekdayName((new Date(d.day + "T12:00").getDay() + 6) % 7 + 1))}</b>${fmtDate(d.day)}<i></i><small>${t("settings.outage_" + state)}</small></button>`;
}
const outageButton = () => !outagePicked.size ? t("confirm.outage_ok") : t(outagePicked.size === 1 ? "settings.outage_add_one" : "settings.outage_add", { n: outagePicked.size });

function pickOutageDay(el) {
  const day = el.dataset.id;
  if (!outagePicked.delete(day)) outagePicked.add(day);
  el.outerHTML = outageTile(outageView.days.find((d) => d.day === day));
  const button = $('[data-action="outage-mark"]');
  button.disabled = !outagePicked.size;
  button.textContent = outageButton();
  $(`.outage-tile[data-id="${day}"]`).focus();   // the keyboard stays where it was
}

async function markOutageDays() {
  const days = [...outagePicked].sort();
  if (!await ask(t("confirm.outage_mark", { days: days.map(fmtDate).join(", ") }), { title: t("confirm.outage_title"), ok: t("confirm.outage_ok") })) return;
  outageView = null;   // load() fetches it again
  const r = await run("/api/outages/mark", { days });
  if (!r) return;
  outagePicked.clear();
  drawSettings();
  toast(t(r.accounts === 1 ? "settings.outage_done_one" : "settings.outage_done", { n: r.accounts }));
}

async function protectOutages(on) {
  outageView = null;
  if (!await run("/api/outages/protect", { on })) load();   // refused: the old state again
}
