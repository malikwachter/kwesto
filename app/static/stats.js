// Kwesto – the interface: the statistics page. A short overview, every topic opens with a tap: on a phone like in the
// settings (one thing at a time, with a way back), on a wide screen the topics stand on the left. The painted pictures
// (the journey, the gold) are in journey.js, the numbers come from game/statistics.py and game/history.py.

// Its own address (/api/stats): the years of data are only fetched while this page is open.
let ST = null;             // last statistics from the server
let statsTopic = null;     // the open topic, null = the overview
// deno-lint-ignore prefer-const -- changed in app.js (lint sees one file at a time)
let reviewPeriod = "month";   // look back over: week, month, half_year, year or all
let activityYear = null;   // the year of the activity graph, null = the newest
const chosenYears = {};    // the years of the painted pictures (journey, gold): not chosen = the newest, "" = the whole game
// deno-lint-ignore prefer-const -- changed in app.js (lint sees one file at a time)
let logbookOpen = "boss";
// deno-lint-ignore prefer-const -- changed in app.js (lint sees one file at a time)
let allDailies = false;    // the list of dailies: all of them, or only the first ones
let factShift = 0;         // taps on the pet: so many facts further than today's
const DAILIES_SHOWN = 6;

// arrived: the page was just opened (a redraw after an action isn't that): the hero walks the last bit
async function loadStats(arrived = false) {
  try {
    ST = await api("/api/stats");
    drawStats(arrived);
    maybeTour("stats");   // drawn only now: its tour could not start when the tab opened (tour.js)
  } catch (e) { toast(e.message, "error"); }
}

// ------------------------------------------------------------------ The frame
// pic(n): its picture, an icon n times as big. text: the small line below its name. Topics without anything to show are left out.
const STATS_TOPICS = {
  quests: { pic: () => sprite("scroll", 2), text: () => t("stats.tile_quests", { n: num(ST.totals.done) }), draw: () => drawQuestStats() },
  battles: { pic: (n) => icon("swords", n), text: () => t(ST.bosses.defeated === 1 ? "stats.tile_battles_1" : "stats.tile_battles", { n: num(ST.bosses.defeated) }), draw: () => drawBattleStats() },
  hero: { pic: (n) => icon("trophy", n), text: () => t(freshRecords() ? "stats.tile_record" : "stats.tile_hero", { level: S.player.level }), draw: () => drawHeroStats() },
  pet: { pic: () => sprite(petPicture(S.pet), 1), name: () => petName(S.pet), on: () => ST.pet && S.pet,
    text: () => t("stats.tile_pet", { level: S.pet.level }), draw: () => drawPetStats() },
  mood: { pic: (n) => sprite("st_sun", n), on: () => ST.mood, text: () => t("mood.level_" + usualMood()), draw: () => drawMoodStats(ST.mood) },
  logbooks: { pic: (n) => icon("book", n), text: () => t("stats.tile_logbooks", {
    n: num(LOGBOOKS.reduce((sum, kind) => sum + ST[LOGBOOK_OF[kind]].logbook.filter((e) => e.found).length, 0)) }), draw: () => drawLogbooks() },
};
// The mood picked most often in the calendar's weeks; if none of them has one, the middle.
function usualMood() {
  const levels = ST.mood.calendar.map((c) => c.level).filter(Boolean), often = (l) => levels.filter((x) => x === l).length;
  return levels.length ? levels.reduce((a, b) => (often(b) > often(a) ? b : a)) : 4;
}
const statsTopics = () => Object.keys(STATS_TOPICS).filter((key) => !STATS_TOPICS[key].on || STATS_TOPICS[key].on());
const topicName = (key) => esc(STATS_TOPICS[key].name?.() ?? t("stats.topic_" + key));

const num = (n) => n.toLocaleString(LANG);
// A date that may lie years back: with its year, unless that is this one.
function farDate(iso) {
  const date = fmtDate(iso), year = iso.slice(0, 4);
  return year === S.today.slice(0, 4) || date.includes(year) ? date : date + (date.endsWith(".") ? "" : "/") + year;
}
const daysText = (n) => t(n === 1 ? "stats.day_1" : "stats.days_n", { n: num(n) });
const daysPlayed = () => daysText(ST.activity.stars.length);   // with today
const kpi = (value, label) => `<div class="kpi"><b>${value}</b><span>${label}</span></div>`;
const statsCard = (title, side, body, cls = "") => `<div class="card ${cls}"><h2 class="stats-title">${title}${side ? `<small>${side}</small>` : ""}</h2>${body}</div>`;
// A row of bars lying down: [name, share 0-100, text, color], names and colors are ready for the page.
const lyingBars = (rows) => `<div class="lying">${rows.map(([name, share, text, color]) =>
  `<span>${name}</span><i style="--w:${share}%${color ? `;--bar:${color}` : ""}"></i><b>${text}</b>`).join("")}</div>`;

function drawStats(arrived = false) {
  if (!ST) return;
  if (statsTopic && !statsTopics().includes(statsTopic)) statsTopic = null;   // e.g. the mood logbook was switched off
  const page = $("#page-stats");
  const line = (key, cls, pic, name, text) => `<button type="button" class="${cls}${key === (statsTopic || "") ? " on" : ""}" data-action="stats-topic" data-id="${key}">${pic}<span>${name}<small>${text}</small></span></button>`;
  page.dataset.view = statsTopic ? "topic" : "home";
  page.innerHTML = `
    <nav class="stats-menu${PHONE.matches ? "" : " side-menu card"}" data-tour="topics">
      ${line("", "stats-home", icon("home", 2), t("stats.overview"), daysPlayed())}
      ${statsTopics().map((key) => line(key, "", STATS_TOPICS[key].pic(PHONE.matches ? 3 : 2), topicName(key), esc(STATS_TOPICS[key].text()))).join("")}
    </nav>
    <div class="stats-main">
      ${statsTopic ? `<button type="button" class="stats-back" data-action="stats-back">${icon("left")}${STATS_TOPICS[statsTopic].pic(3)}<b>${topicName(statsTopic)}</b></button>` : ""}
      ${statsTopic ? STATS_TOPICS[statsTopic].draw() : drawOverview()}
    </div>`;
  drawPictures(arrived);
  document.dispatchEvent(new Event("kwestoback"));   // for the app: ask kwestoCanGoBack() (app.js) again
}

function openStatsTopic(key) {
  statsTopic = key || null;
  drawStats(!statsTopic);
  scrollTo({ top: 0 });
}
// One step back on a phone: the topic → the overview. On a wide screen the topics are always there.
const statsCanGoBack = () => PHONE.matches && !$("#page-stats").hidden && !!statsTopic;
function statsBack() {
  if (!statsCanGoBack()) return false;
  openStatsTopic(null);
  return true;
}

// The painted pictures need the width they really get, so they come after the page, and again with a new width.
let journeyPicture = null;
function drawPictures(walk = false) {
  const way = $("#page-stats .journey-picture canvas"), gold = $("#page-stats .gold-picture canvas");
  if (way) {
    journeyPicture = paintJourney(way, ST.journey, journeyPage());
    walkHero($("#page-stats .jr-hero"), journeyPicture, walk);
  }
  if (gold) paintGold(gold, ST.gold, pictureYear("gold"));
}
const YEAR_ROWS = matchMedia("(max-width: 999.98px)");   // the activity graph's year in two rows, the same width as in pages.css
for (const width of [YEAR_ROWS, PHONE]) width.addEventListener("change", () => { if (ST && !$("#page-stats").hidden) drawStats(); });   // PHONE: tiles or a list
let statsWidth = innerWidth;
addEventListener("resize", () => {
  if (innerWidth === statsWidth || !ST || $("#page-stats").hidden) return;   // a phone's bars come and go: only the height
  statsWidth = innerWidth;
  drawPictures();
});

// More than a year squeezed into one of them is too much: then they show one year, or all of it.
const PICTURES = { journey: () => [ST.journey.first, ST.journey.rates.length], gold: () => [ST.gold.first, ST.gold.days.length] };
function pictureYears(kind) {   // newest first; none while everything still fits
  const [first, days] = PICTURES[kind](), start = +first.slice(0, 4), end = +isoOf(dayNumber(first) + days - 1).slice(0, 4);
  return days > 365 ? Array.from({ length: end - start + 1 }, (_, i) => String(end - i)) : [];
}
function pictureYear(kind) {
  const years = pictureYears(kind);
  return years.length ? ["", ...years].includes(chosenYears[kind]) ? chosenYears[kind] : years[0] : "";   // a new game may not have it
}
const pictureChooser = (kind) => pictureYears(kind).length ? yearChooser(["", ...pictureYears(kind)], pictureYear(kind), "picture-year", kind) : "";
function pictureAxis(kind) {
  const [first, days] = PICTURES[kind](), { a, z } = shownDays(first, days, pictureYear(kind));
  const free = kind === "journey" && !pictureYear(kind) ? JOURNEY_FREE * CELL : 0;   // the land of the whole game ends before the edge
  return dayAxis(isoOf(dayNumber(first) + a), z - a + 1, free);
}
// Another year: the picture opens from left to right.
function showPictureYear(kind, year) {
  chosenYears[kind] = year;
  $(`#page-stats .${kind}-card`).outerHTML = { journey: journeyCard, gold: goldCard }[kind]();
  drawPictures();
  $(`#page-stats .${kind}-card`).classList.add("fill");
}
const yearChooser = (years, chosen, action, kind = "") => `<div class="years">${years.map((y) =>
  `<button type="button" class="${y === chosen ? "on" : ""}" data-action="${action}" data-kind="${kind}" data-id="${y}" aria-pressed="${y === chosen}">${y || t("stats.period_all")}</button>`).join("")}</div>`;

// ------------------------------------------------------------------ The overview
const drawOverview = () => activityCard() + factCard() + reviewCard() + journeyCard();

// The activity graph, like on GitHub: one calendar year, a column per week, a square per day. The weeks start on the
// account's first weekday. On a narrow screen the year stands in two rows, so all of it is there without scrolling.
// The shades are cut at the quarters of that year's own active days (cuts, from the server).
function activityCard() {
  const years = Object.keys(ST.activity.cuts).reverse(), year = years.includes(activityYear) ? activityYear : years[0];
  const parts = YEAR_ROWS.matches ? [[0, 5, 27], [6, 11, 27]] : [[0, 11, 54]];
  const chooser = years.length > 1 ? yearChooser(years, year, "activity-year") : "";
  const legend = `<span class="heat-legend"><span>${t("stats.less")}</span>${[0, 1, 2, 3, 4].map((l) => `<i class="l${l}"></i>`).join("")}<span>${t("stats.more")}</span></span>`;
  return `<div class="card wide activity" data-tour="activity"><h2>${t("stats.activity")}</h2>${chooser}
    <div class="activity-year">${parts.map((p) => yearPart(year, ...p)).join("")}</div>
    <div class="activity-foot"><p class="activity-text">${activitySum(year)}</p>${legend}</div></div>`;
}

function yearDays(year) {   // the numbers of its days in ST.activity.stars, from its first day to its last
  const start = dayNumber(ST.activity.first);
  return [dayNumber(year + "-01-01") - start, dayNumber(year + "-12-31") - start];
}

function activitySum(year) {
  const [a, b] = yearDays(year), stars = ST.activity.stars.slice(Math.max(0, a), b + 1);
  return esc(t("stats.activity_sum", { days: num(stars.filter(Boolean).length), stars: num(stars.reduce((x, y) => x + y, 0)), year }));
}

// The months a to b (0 = January) of a year. Days still to come and days before the game are only outlines.
function yearPart(year, a, b, weeks) {
  const { stars, cuts, pauses, outages, first } = ST.activity, start = dayNumber(first), paused = new Set(pauses), out = new Set(outages);
  const from = Date.UTC(year, a, 1) / 864e5, to = Date.UTC(year, b + 1, 0) / 864e5;
  const blank = (new Date(from * 864e5).getUTCDay() - weekOrder()[0] % 7 + 7) % 7;   // empty places above its first day
  let cells = `<i class="off"></i>`.repeat(blank), months = "";
  for (let day = from, place = blank; day <= to; day++, place++) {
    const iso = isoOf(day), n = stars[day - start], week = Math.floor(place / 7);
    if (iso.endsWith("-01")) {   // a month's name stands over its first full week
      months += `<span style="grid-column:${week + (place % 7 && day !== from ? 2 : 1)}">${esc(monthName(+iso.slice(5, 7)))}</span>`;
    }
    const known = n !== undefined, level = n > 0 ? 1 + cuts[year].filter((c) => n > c).length : 0;
    cells += known ? `<i class="l${level}${paused.has(iso) ? " pause" : out.has(iso) ? " outage" : ""}${day === start + stars.length - 1 ? " today" : ""}" style="--n:${week + (a ? 26 : 0)}" data-day="${iso}" title="${esc(plain(dayText(iso)))}"></i>`
      : `<i class="ahead"></i>`;
  }
  return `<div class="heat-months" style="--weeks:${weeks}">${months}</div><div class="heat" style="--weeks:${weeks}">${cells}</div>`;
}

function dayText(iso) {
  const n = ST.activity.stars[dayNumber(iso) - dayNumber(ST.activity.first)];
  const date = `${longWeekday((new Date(iso + "T12:00").getDay() + 6) % 7)}, ${fmtDate(iso)}`;
  const kind = n ? null : ST.activity.pauses.includes(iso) ? "stats.pause_day" : ST.activity.outages.includes(iso) ? "stats.outage_day" : null;
  return `${date}: ${kind ? t(kind) : t("stats.stars", { n })}`;
}

// Another year: it fills up from January to December, week by week.
function showActivityYear(year) {
  activityYear = year;
  const old = $("#page-stats .activity");
  old.outerHTML = activityCard();
  $("#page-stats .activity").classList.add("fill");
}

// The pet tells something nice about you: another fact every day, the next one with a tap.
function factCard() {
  if (!ST.facts.length || !S.pet) return "";
  return `<div class="card wide pet-fact" data-action="pet-fact" role="button" tabindex="0"><span class="fact-pet pet-pic">${sprite(...petLook(S.pet, 2))}</span><p>${factText()}</p></div>`;
}
function factText() {
  const today = dayNumber(ST.activity.first) + ST.activity.stars.length, f = ST.facts[(today + factShift) % ST.facts.length], p = { ...f.params };
  for (const key of ["n", "before"]) if (typeof p[key] === "number") p[key] = num(p[key]);
  if (p.day) p.date = farDate(p.day);   // t() would write {day} without its year
  if (typeof p.weekday === "number") p.weekday = longWeekday(p.weekday);
  return esc(t(f.key, p));
}
function nextFact() {
  factShift++;
  $("#page-stats .pet-fact p").innerHTML = factText();
  if (!isCalm()) restart($("#page-stats .fact-pet .px"), "hop");
}

// The look back over the last days (up to yesterday) with the change against the same span before.
function reviewCard() {
  const r = ST.reviews[reviewPeriod], n = r.now;
  const pick = Object.keys(ST.reviews).map((key) =>
    `<button type="button" class="${key === reviewPeriod ? "active" : ""}" data-action="review-period" data-id="${key}">${t("stats.period_" + key)}</button>`).join("");
  const delta = (key, unit = "") => {   // more is better for all of them; less stays quiet, not red
    const diff = r.before && n[key] !== null && r.before[key] !== null ? n[key] - r.before[key] : 0;
    return diff ? `<small class="delta${diff > 0 ? " up" : ""}">${diff > 0 ? "+" : "−"}${num(Math.abs(diff))}${unit}</small>` : "";
  };
  return `<div class="card review"><h2>${t("stats.review")}</h2><div class="review-pick">${pick}</div>
    <p class="review-rate" title="${esc(t("stats.review_span", { first: fmtDate(r.first), last: fmtDate(r.last) }))}"><b>${n.rate === null ? "–" : n.rate + " %"}</b>${delta("rate", " %")}</p>
    <div class="review-bar"><i style="width:${Math.min(100, n.rate ?? 0)}%"></i></div>
    <div class="kpis">${kpi(icon("star") + " " + num(n.stars) + delta("stars"), t("stats.stars_total"))}
      ${kpi(icon("crown_s") + " " + n.bosses + delta("bosses"), t("stats.bosses_defeated"))}
      ${kpi(num(n.active_days) + delta("active_days"), t("stats.active_days"))}</div></div>`;
}

// Your way through the whole game (journey.js). Before the third day there is no way to see yet.
function journeyCard() {
  const j = ST.journey;
  if (!j || j.rates.length < 3) return "";
  const year = pictureYear("journey"), { a, b } = shownDays(j.first, j.rates.length, year);   // plus today, which is not in the picture yet
  return `<div class="card journey-card"><h2 class="stats-title">${t("stats.journey")}<small>${year ? daysText(b - a + (b === j.rates.length - 1 ? 2 : 1)) : daysPlayed()}</small></h2>${pictureChooser("journey")}
    <div class="journey-picture" role="img" aria-label="${esc(t("stats.journey"))}"><canvas></canvas><span class="jr-hero">${sprite("hero", CELL)}</span></div>
    ${pictureAxis("journey")}<p class="journey-text">${t("stats.journey_tap")}</p></div>`;
}
// The dates below a picture that shows `days` days from `first` on: months, in a young game days, over years with the year.
// Each stands exactly below its day; free = px on the right that the picture leaves empty.
function dayAxis(first, days, free = 0) {
  const start = dayNumber(first), long = days > 400, points = long ? 4 : days > 120 ? 5 : 3;
  return `<div class="day-axis" style="margin-right:${free}px">${Array.from({ length: points }, (_, i) => {
    const day = Math.round(i * (days - 1) / (points - 1)), iso = isoOf(start + day);
    return `<span style="--at:${day / (days - 1)}">${esc(days > 120 ? monthName(+iso.slice(5, 7)) + (long ? " " + iso.slice(0, 4) : "") : fmtDate(iso))}</span>`;
  }).join("")}</div>`;
}
const journeyPage = () => ({ pauses: ST.activity.pauses, outages: ST.activity.outages, ends: ST.battles.ends, year: pictureYear("journey") });
function tapJourney(e) {
  const x = Math.floor((e.clientX - $("#page-stats .journey-picture canvas").getBoundingClientRect().left) / CELL);
  if (!journeyPicture || x < 0 || x >= journeyPicture.end) return;
  const d = journeyPicture.at(x);
  journeyPicture.point(x);
  $("#page-stats .journey-text").innerHTML = `<b>${fmtDate(d.first)} – ${farDate(d.last)}</b> · ${d.rate === null ? "–" : d.rate + " %"} · LV ${d.level}${d.bosses ? ` · ${icon("crown_s")} ${d.bosses}` : ""}`;
}

// A tap on a day of the activity graph tells its stars, a tap on the journey the days around it. No data-action: hundreds of squares.
$("#page-stats").addEventListener("click", (e) => {
  if (e.target.closest(".journey-picture")) return tapJourney(e);
  const day = e.target.closest("[data-day]");
  if (!day) return;
  $("#page-stats .heat .picked")?.classList.remove("picked");
  day.classList.add("picked");
  $("#page-stats .activity-text").innerHTML = esc(dayText(day.dataset.day));
});

// ------------------------------------------------------------------ Quests
function drawQuestStats() {
  const { dailies, habits, labels } = ST.quests, tot = ST.totals;
  const shown = allDailies ? dailies : dailies.slice(0, DAILIES_SHOWN), rare = dailies.find((q) => q.id === ST.quests.rare);
  const more = dailies.length > DAILIES_SHOWN ? `<button type="button" class="link" data-action="all-dailies">${t(allDailies ? "stats.show_less" : "stats.show_all", { n: dailies.length })}</button>` : "";
  const ask = rare ? `<div class="quest-ask"><span>${esc(t("stats.rarely_fits", { title: rare.title, rate: rare.rate }))}</span>
    <button type="button" class="btn small" data-action="edit" data-id="${rare.id}">${t("stats.change")}</button></div>` : "";
  const most = Math.max(1, ...(labels || []).map((l) => l.stars));
  return (dailies.length ? statsCard(t("stats.dailies"), t("stats.last_90"), shown.map(questStatRow).join("") + more + ask) : "")
    + (habits.good.length || habits.bad.length ? statsCard(t("stats.habits"), t("stats.last_14"), habits.good.map(questStatRow).join("") + habits.bad.map(questStatRow).join("")) : "")
    + weeksCard() + weekdaysCard()
    + (labels?.length ? statsCard(t("stats.labels"), t("stats.period_month"), lyingBars(labels.map((l) =>
      [l.id ? esc(l.name) : t("stats.no_label"), l.stars / most * 100, num(l.stars), l.id ? `var(--label${l.color})` : "var(--muted)"]))) : "")
    + statsCard(t("stats.totals"), "", `<div class="kpis">${kpi(num(tot.dailies), t("stats.dailies_done"))}${kpi(num(tot.todos), t("stats.todos_done"))}
      ${kpi(num(tot.habit_taps), t("stats.habit_taps"))}${kpi(num(tot.projects), t("stats.projects_done"))}${kpi(num(tot.created), t("stats.created_total"))}</div>`);
}

const dateSquares = (last) => `<span class="dates">${last.map((done) => `<i class="${done ? "done" : ""}"></i>`).join("")}</span>`;
const streakText = (q, sign = "fire") => `${icon(sign)} ${q.streak}${q.week_goal ? " " + t("stats.weeks_unit") : ""}`;   // a weekly goal's streak counts weeks
// A daily or good habit opens its own popup. A bad habit has only its clean streak.
function questStatRow(q) {
  const tap = q.last ? `<button type="button" class="quest-stat" data-action="quest-stats" data-id="${q.id}">` : `<div class="quest-stat">`;
  return `${tap}<span class="title">${esc(questTitle(q))}</span>${q.rate === undefined ? "" : `<b>${q.rate === null ? "–" : q.rate + " %"}</b>`}
    ${q.last ? dateSquares(q.last) : ""}<small>${streakText(q, q.last ? "fire" : "sparkle")} <span class="muted">(${t("stats.best_short", { n: q.best_streak })})</span></small>${q.last ? "</button>" : "</div>"}`;
}

// One bar per week (up to 52). A week without a settled day (before the start, all pause) has no bar instead of a 0 % one.
function weeksCard() {
  const weeks = ST.weeks.slice(Math.max(0, ST.weeks.findIndex((w) => w.rate !== null)));
  if (!weeks.some((w) => w.rate !== null)) return "";
  const food = S.limits.feed_care, streak = S.streak_today.percent;
  const line = (at, text) => `<u style="bottom:${at}%"><span>${esc(text)}</span></u>`;
  return statsCard(t("stats.weeks"), "", `<div class="bars weeks">${weeks.map((w) =>
    `<i class="${w.rate === null ? "empty" : w.rate >= food ? "best" : w.rate < streak ? "low" : ""}" style="--h:${Math.min(100, w.rate ?? 0)}%" title="${esc(`${t("stats.week_of", { date: fmtDate(w.week) })}: ${w.rate === null ? "–" : w.rate + " %"}`)}"></i>`).join("")}
    ${S.pet ? line(food, t("stats.line_food", { percent: food, pet: petName(S.pet) })) : ""}${line(streak, t("stats.line_streak", { percent: streak }))}</div>
    ${weeks.length > 6 ? dayAxis(weeks[0].week, (weeks.length - 1) * 7 + 1)
    : `<div class="day-axis each">${weeks.map((w) => `<span>${fmtDate(w.week)}</span>`).join("")}</div>`}`);   // a few wide bars: a date below each
}

function weekdaysCard() {
  const wd = ST.weekdays;
  if (!wd.days.some((d) => d.rate !== null)) return "";
  return statsCard(t("stats.weekdays"), "", `<div class="bars weekdays">${weekOrder().map((n) => {   // the server counts 0 = Monday, so weekday n is wd.days[n - 1]
    const d = wd.days[n - 1];
    return `<div class="${n - 1 === wd.best ? "best" : ""}" title="${esc(t("stats.weekday_tip", { days: d.days }))}"><b>${d.rate === null ? "–" : d.rate + "%"}</b>
      <i class="${d.rate === null ? "empty" : n - 1 === wd.best ? "best" : ""}" style="--h:${Math.min(100, d.rate ?? 0)}%"></i><span>${weekdayName(n)}</span></div>`;
  }).join("")}</div>`);
}

// The popup of one daily or good habit: its calendar and how it goes per weekday (/api/stats/quest/…).
async function openQuestStats(id) {
  let q;
  try { q = await api("/api/stats/quest/" + Number(id)); } catch (e) { return toast(e.message, "error"); }
  const habit = q.kind === "habit", most = habit ? Math.max(1, ...q.weekdays) : 100;
  $("#quest-stats-body").innerHTML = `<h2 id="quest-stats-name">${esc(questTitle(q))}</h2>
    <p class="muted">${esc(t("stats.since", { date: farDate(q.since) }))}</p>
    <div class="kpis">${kpi(num(q.times) + "×", t("stats.done_n"))}${kpi(streakText(q), t("stats.best_short", { n: q.best_streak }))}
      ${habit ? "" : kpi(q.rate === null ? "–" : q.rate + " %", t("stats.last_90"))}</div>
    <div class="quest-calendar">${[...q.marks].map((m, i) => m === "." ? "<i></i>" : `<i class="${m === "1" ? "done" : "missed"}" title="${fmtDate(isoOf(dayNumber(q.first) + i))}"></i>`).join("")}</div>
    ${lyingBars(weekOrder().filter((n) => q.weekdays[n - 1] !== null && (!habit || q.times)).map((n) =>
      [weekdayName(n), q.weekdays[n - 1] / most * 100, habit ? q.weekdays[n - 1] + "×" : q.weekdays[n - 1] + " %"]))}
    <button class="btn">${t("close")}</button>`;
  $("#quest-stats").showModal();
}
$("#quest-stats").addEventListener("click", (e) => { if (e.target === e.currentTarget) e.currentTarget.close(); });   // tap beside it

// ------------------------------------------------------------------ Battles
function drawBattleStats() {
  const b = ST.battles, foe = b.nemesis;
  return statsCard(t("stats.so_far"), "", `<div class="kpis">${kpi(num(ST.bosses.defeated), t("stats.bosses_defeated"))}${kpi(num(b.dealt), t("stats.damage"))}
      ${kpi(num(b.best_hit), t("stats.best_hit"))}</div>
      ${foe ? `<p class="muted">${esc(t("stats.nemesis", { title: foe.title, n: foe.attacks }))}</p>` : ""}`)
    + wallCard();
}

// The boss wall: a stack of blocks per month, one block is one boss. Every medal has a pattern too, not only a color.
const WALL_MONTHS = 12;
function wallCard() {
  const ends = ST.battles.ends;
  if (!ends.length) return "";
  const today = isoOf(dayNumber(ST.activity.first) + ST.activity.stars.length - 1), months = [];
  for (let y = +today.slice(0, 4), m = +today.slice(5, 7); months.length < WALL_MONTHS; m--) {
    if (!m) { y--; m = 12; }
    const key = `${y}-${String(m).padStart(2, "0")}`;
    if (key < ST.activity.first.slice(0, 7)) break;
    months.unshift(key);
  }
  const kinds = [...Object.keys(MEDALS), "fled"], count = (kind, list) => list.filter(([, medal]) => (medal || "fled") === kind).length;
  return statsCard(t("stats.wall"), t("stats.wall_hint"), `<div class="wall">${months.map((month) => {
    const mine = ends.filter(([day]) => day.startsWith(month));
    return `<div><small>${esc(monthName(+month.slice(5)))}</small>${kinds.map((kind) => `<i class="${kind}" title="${esc(t(kind === "fled" ? "stats.fled" : "medal." + kind))}"></i>`.repeat(count(kind, mine))).join("")}</div>`;
  }).join("")}</div><div class="wall-key">${kinds.map((kind) => `<span><i class="${kind}"></i>${count(kind, ends)} ${esc(t(kind === "fled" ? "stats.fled" : "stats.medal_" + kind))}</span>`).join("")}</div>`);
}

// ------------------------------------------------------------------ Hero
const freshRecords = () => Object.values(ST.records || {}).filter((r) => r?.fresh).length;

function drawHeroStats() {
  const l = ST.life, st = ST.streak;
  return recordsCard()
    + statsCard(t("stats.life"), "", `<div class="kpis">${kpi(icon("fire") + " " + num(st.now), t("stats.best_days", { n: num(st.best) }))}
      ${kpi(num(l.alive_days), t("stats.alive_days"))}${kpi(icon("skull") + " " + l.deaths, t("stats.deaths"))}</div>`)
    + goldCard();
}

function goldCard() {
  const g = ST.gold;
  if (g.days.length < 3) return "";
  return statsCard(t("stats.gold"), `${icon("coin")} ${num(g.now)}`, `${pictureChooser("gold")}<div class="gold-picture"><canvas></canvas></div>${pictureAxis("gold")}
      ${g.rewards ? `<p class="muted">${esc(t(g.rewards === 1 ? "stats.gold_spent_1" : "stats.gold_spent", { gold: num(g.spent), n: num(g.rewards) }))}${
        g.favorite?.n > 1 ? " " + esc(t("stats.gold_favorite", { title: g.favorite.title, n: g.favorite.n })) : ""}</p>` : ""}`, "gold-card");
}

function recordsCard() {
  const r = ST.records, l = ST.life, st = ST.streak;
  if (!r) return "";
  const line = (name, value, small, fresh) => `<div><span>${t("record." + name)}${fresh ? ` <em class="new">${t("record.new")}</em>` : ""}</span><b>${value}</b><small>${small}</small></div>`;
  return statsCard(t("stats.records"), icon("trophy"), `<div class="records">
    ${r.day ? line("day", `${icon("star")} ${num(r.day.value)}`, farDate(r.day.day), r.day.fresh) : ""}
    ${r.week ? line("week", r.week.value + " %", t("stats.week_of", { date: farDate(r.week.day) }), r.week.fresh) : ""}
    ${st.best ? line("streak", daysText(st.best), t("record.now", { days: daysText(st.now) })) : ""}
    ${r.hit ? line("hit", num(r.hit.value), farDate(r.hit.day), r.hit.fresh) : ""}
    ${r.boss ? line("boss", daysText(r.boss.value), `${esc(t("boss." + r.boss.boss))}, ${farDate(r.boss.day)}`, r.boss.fresh) : ""}
    ${line("life", daysText(l.longest_alive_days), t("record.now", { days: daysText(l.alive_days) }))}</div>`);
}

// ------------------------------------------------------------------ The pet
function drawPetStats() {
  const p = S.pet, s = ST.pet, all = s.you + s.bitten, share = all ? Math.round(s.bitten / all * 100) : 0;
  return statsCard(esc(petName(p)), `${p.name ? esc(t("pet." + p.species)) + " · " : ""}LV ${p.level}`, `
    <div class="pet-stats"><span class="pet-pic" data-action="pet-tap">${sprite(...petLook(p, 4))}</span><div>
      ${s.since ? `<p class="muted">${esc(t("stats.together", { date: farDate(s.since) }))}</p>` : ""}
      ${meter(p.xp, p.xp_needed, "xp", `XP ${p.xp}/${p.xp_needed}`)}${friendRow(p.friendship)}</div></div>
    <div class="kpis">${kpi(num(s.bitten), t("stats.bitten"))}${s.caught ? kpi(num(s.caught), t("stats.caught")) : ""}
      ${kpi(num(s.meals), t(s.meals === 1 ? "stats.meals_1" : "stats.meals"))}${kpi(num(s.hearts), t(s.hearts === 1 ? "stats.wishes_1" : "stats.wishes"))}</div>
    ${all ? lyingBars([[t("stats.you"), 100 - share, 100 - share + " %", "var(--gold)"], [esc(petName(p)), share, share + " %", "var(--green)"]]) : ""}`);
}

// ------------------------------------------------------------------ Logbooks
const LOGBOOK_OF = { boss: "bosses", item: "items", encounter: "encounters" }, LOGBOOKS = Object.keys(LOGBOOK_OF);
const drawLogbooks = () => `<div class="review-pick wide">${LOGBOOKS.map((kind) => `<button type="button" class="${kind === logbookOpen ? "active" : ""}" data-action="logbook" data-id="${kind}">${t(`stats.log_${kind}`)}</button>`).join("")}</div>`
  + drawLogbook(logbookOpen, ST[LOGBOOK_OF[logbookOpen]].logbook);

// Every letter of a picture becomes black. Drawn this way (not with a CSS filter), a scheme with
// only a few tones (--px-tones) still turns it into one of its own tones.
const blackOut = (image) => Object.fromEntries([...(SPRITES[image] || SPRITES.egg).join("").replaceAll(".", "")].map((char) => [char, "#000000"]));

// A logbook like a collector's album: found entries in colour with the day of the first find,
// the rest as a black silhouette with "???", so nothing is given away but the count.
function drawLogbook(kind, entries) {
  const found = entries.filter((e) => e.found).length, size = kind === "item" ? 4 : 3;   // items are small pictures; 4 for a tall visitor would not fit into its box
  const name = (e) => kind === "item" ? itemName(e.key) : t(kind + "." + e.key);
  const count = (e) => ({ boss: () => t("stats.defeated_n", { n: e.defeated }), item: () => t("stats.owned_n", { n: e.owned }),
    encounter: () => t("stats.met_n", { n: e.times }) })[kind]();
  const best = (e) => Object.keys(MEDALS).find((m) => e.medals?.[m]);   // only bosses have medals
  const slots = entries.map((e) => e.found
    ? `<div class="slot ${e.rarity || ""}" ${kind === "boss" ? `data-action="boss-story" data-id="${e.key}" role="button" tabindex="0"`
      : `title="${esc(t("stats.found_on", { date: farDate(e.found) }))}"`}>
        ${sprite(e.image, size)}<span>${esc(name(e))}</span>
        <small class="muted">${count(e)}</small>${best(e) ? `<span class="slot-medal" title="${esc(t("medal." + best(e)))}">${medalPic(best(e), 2)}</span>` : ""}</div>`
    : `<div class="slot unknown">${sprite(e.image, size, "silhouette", blackOut(e.image))}<span>???</span></div>`).join("");
  return `<div class="card wide">
      <h2>${t("stats.log_" + kind)} <span class="muted">${found} / ${entries.length}</span></h2>
      <div class="grid logbook">${slots}</div>
    </div>`;
}

// A tap on a boss you have met: who it is. It stands in its own night like on the stage (stage.js), first only as the
// black shape from the logbook, then the light goes on (pages.css). In Siegel it is a wanted poster instead: "wanted",
// the seal and the stamp are always in the page, the CSS (themes.css) shows them only there and hides the night.
const STORY_SIZE = 5;   // as big as in battle
const STORY_STARS = [[6, 20], [19, 48], [31, 14], [68, 26], [80, 60], [91, 16], [11, 82], [86, 96]];   // % from the left, px from the top
function openBossStory(key) {
  const b = ST.bosses.logbook.find((e) => e.key === key), night = stageColors(STAGE_NIGHT_COLORS);
  const mess = sprite(BOSS_MESS[b.image], STORY_SIZE), wins = t("stats.defeated_n", { n: b.defeated });
  $("#boss-story-body").innerHTML = `
    <div class="story-wanted">${seal("bosses", 3, 3)}<b>${t("boss.wanted")}</b></div>
    <div class="story-scene" style="${Object.entries(night).map(([k, v]) => `--n-${k}:${v}`).join(";")}">
      ${STORY_STARS.map(([x, y]) => `<b class="stage-star" style="left:${x}%;top:${y}px"></b>`).join("")}
      <span class="story-mess">${mess}</span><span class="story-mess right">${mess}</span>
      <span class="story-dark">${sprite(b.image, STORY_SIZE, "", blackOut(b.image))}</span>
      <span class="story-foe">${sprite(b.image, STORY_SIZE)}</span>
      ${b.defeated ? `<span class="story-stamp">${wins}</span>` : ""}
    </div>
    <h2 id="boss-story-name">${esc(t("boss." + key))}</h2>
    <p>${esc(t(`boss.${key}.story`))}</p>
    ${b.defeated ? `<div class="medals">${Object.keys(MEDALS).filter((m) => b.medals[m]).map((m) =>
      `<span title="${esc(t("medal." + m))}">${medalPic(m, 2)}${b.medals[m]}×</span>`).join("")}</div>` : ""}
    <small class="muted">${esc(t("boss.met_on", { date: farDate(b.found) }))}<span class="story-wins"> · ${wins}</span></small>
    <button class="btn">${t("close")}</button>`;
  $("#boss-story").showModal();
}
$("#boss-story").addEventListener("click", (e) => { if (e.target === e.currentTarget) e.currentTarget.close(); });   // tap beside it
