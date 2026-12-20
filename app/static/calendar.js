// The calendar (rules: game/calendar.py). Small cards on the quest page, only on days something
// changes the game (full or new moon, weekend market, the New Year's resolution, seasonal goods at work,
// the anniversary). A festival takes the encounter banner on its day; its card opens in the same dialog.
// The server says what matters today (S.calendar), here it is only shown.

// The festival stall's awning in its season's colours: fill X, edge Z (sprites.js "stall").
const SEASON_COLORS = {
  spring: { X: "#2fbf71", Z: "#1e8a50" }, summer: { X: "#f5c542", Z: "#b8892a" },
  autumn: { X: "#f08a3c", Z: "#a85a22" }, winter: { X: "#4a7fb5", Z: "#2c4f7c" },
};
// Like encounterSeen: the stall hops until the card was opened (this device, until reload).
let festivalSeen = null;

function stallPicture(season, size) {
  return sprite("stall", size, "", SEASON_COLORS[season]);
}

// The festival still has something to give: the gift or goods.
function festivalOpen() {
  const f = S.calendar.festival;
  return f && (!f.gift || f.left > 0) ? f : null;
}

// The cards on the quest page, built like the running encounter effects (shown in their list).
function calendarCards() {
  const c = S.calendar;
  const card = (picture, text, extra = "") => `<div class="enc-effect">${picture}<div>${esc(text)}${extra}</div></div>`;
  const cards = [];
  if (c.moon) cards.push(card(icon("moon_" + c.moon, 2), t("cal." + c.moon + "_moon")));
  if (c.events.includes("anniversary")) cards.push(card(sprite("anniversary", 2), t("cal.anniversary")));
  if (c.resolution) {
    const r = c.resolution;
    const steps = `<div class="enc-steps">${Array.from({ length: r.days }, (_, i) => `<i class="${i < r.day - 1 ? "on" : ""}"></i>`).join("")}</div>`;
    cards.push(card(sprite("resolution", 2), t("cal.resolution", { n: r.day, days: r.days }), steps));
  }
  // The seasonal goods are drawn under their own key (items.py image = key)
  for (const b of c.boosts) cards.push(card(sprite(b.item, 2), t("cal.boost." + b.item, { day: b.until })));
  if (c.events.includes("market")) cards.push(card(stallPicture(c.season, 1), t("cal.market")));
  return cards;
}

// The banner line, on the festival's day in place of a waiting encounter. Returns false without a festival.
function drawFestivalBanner(box) {
  const f = festivalOpen();
  if (!f) return false;
  const fresh = festivalSeen !== S.calendar.day;
  box.hidden = false;
  box.innerHTML = `<button class="enc-banner ${fresh ? "fresh" : ""}" data-action="festival">
      ${fresh ? `<span class="bang">${icon("bang", 3)}</span>` : ""}<span class="pic">${stallPicture(f.season, 2)}</span>
      <span>${esc(t("festival.today", { festival: f.key }))}</span><span class="go">${t("encounter.open")} ›</span></button>`;
  return true;
}

function drawFestivalCard() {
  const f = S.calendar.festival;
  if (!f) return $("#encounter-dialog").close();
  const gift = f.gift ? "" : `<button type="button" class="btn" data-action="festival-answer" data-id="gift">${t("festival.gift")}</button>`;
  const buy = f.left > 0 ? `<button type="button" class="btn" data-action="festival-answer" data-id="buy">${esc(t("festival.buy", f))}</button>` : "";
  $("#encounter-body").innerHTML = `
    ${stallPicture(f.season, 4)}
    <h2>${esc(t("festival." + f.key))}</h2>
    <div class="bubble">${esc(t(`festival.${f.key}.say`))}</div>
    <div id="encounter-fight"></div>
    <div class="row">${gift}${buy}</div>
    <p class="muted">${t("festival.only_today")}</p>`;
}

function openFestival() {
  festivalSeen = S.calendar.day;
  drawEncounterBanner();
  drawFestivalCard();
  showSheet($("#encounter-dialog"));
}

async function answerFestival(action) {
  await run("/api/festival", { action });
  if (festivalOpen()) drawFestivalCard();
  else $("#encounter-dialog").close();
}

// The picture of a calendar line in the chronicle (event.cal.*), "" for every other line.
const FESTIVAL_SEASONS = { spring_festival: "spring", midsummer: "summer", harvest_festival: "autumn", night_of_lights: "winter" };
function calendarOfEvent(e) {
  const kind = (e.key.match(/^event\.cal\.([a-z]+)/) || [])[1];
  if (!kind) return "";
  if (kind === "festival" && e.params.festival) return `<span class="chron-pic">${stallPicture(FESTIVAL_SEASONS[e.params.festival], 1)}</span>`;
  if (e.params.item) return sprite(e.params.item, 1, "chron-pic");   // a seasonal good used or bought
  if (kind === "anniversary") return sprite("anniversary", 1, "chron-pic");
  return sprite("resolution", 1, "chron-pic");
}
