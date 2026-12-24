// Kwesto – the interface: the statistics page.

// ------------------------------------------------------------------ Statistics
// Its own address (/api/stats): a whole year of data is only fetched while this page is open.
let ST = null;               // last statistics from the server
// deno-lint-ignore prefer-const -- changed in another file (lint sees one file at a time)
let reviewPeriod = "week";   // look-back shown: week, month, half_year or year

async function loadStats() {
  try {
    ST = await api("/api/stats");
    drawStats();
    maybeTour("stats");   // drawn only now: its tour could not start when the tab opened (tour.js)
  } catch (e) { toast(e.message, "error"); }
}

function drawStats() {
  if (!ST) return;
  const l = ST.life, tot = ST.totals, st = ST.streak;
  const kpi = (value, label) => `<div class="kpi"><b>${value}</b><span>${label}</span></div>`;
  $("#page-stats").innerHTML = `
    <div class="card wide" data-tour="activity">
      <h2>${t("stats.activity")}</h2>
      ${drawHeatmap(ST.heatmap)}
      <p class="muted">${esc(t("stats.activity_hint", { days: ST.heatmap.active_days, stars: ST.heatmap.stars }))}</p>
    </div>
    <div class="card" data-tour="numbers">
      <h2>${t("stats.numbers")}</h2>
      <div class="kpis">
        ${kpi(tot.done, t("stats.done_total"))}
        ${kpi(tot.created, t("stats.created_total"))}
        ${kpi(tot.dailies, t("stats.dailies_done"))}
        ${kpi(tot.todos, t("stats.todos_done"))}
        ${kpi(tot.habit_taps, t("stats.habit_taps"))}
        ${kpi(tot.projects, t("stats.projects_done"))}
        ${kpi(ST.bosses.defeated, t("stats.bosses_defeated"))}
      </div>
    </div>
    <div class="card">
      <h2>${t("stats.life")}</h2>
      <div class="kpis">
        ${kpi(icon("fire") + " " + st.now, t("stats.streak_now"))}
        ${kpi(icon("trophy") + " " + st.best, t("stats.streak_best"))}
        ${kpi(t("stats.days", { n: l.alive_days }), t("stats.alive_since", { date: fmtDate(l.alive_since) }))}
        ${kpi(t("stats.days", { n: l.longest_alive_days }), t("stats.longest_life"))}
        ${kpi(icon("skull") + " " + l.deaths, t("stats.deaths"))}
        ${kpi(ST.bosses.fled, t("stats.bosses_fled"))}
      </div>
      ${streakList("stats.streaks_dailies", st.dailies, icon("fire"))}
      ${streakList("stats.streaks_good", st.good_habits, icon("fire"))}
      ${streakList("stats.streaks_bad", st.bad_habits, icon("sparkle"))}
    </div>
    ${drawReview(ST.reviews[reviewPeriod], kpi)}
    ${drawRhythm(ST.weeks, ST.weekdays)}
    ${drawMoodStats(ST.mood)}
    ${drawLogbook("boss", ST.bosses.logbook)}
    ${drawLogbook("item", ST.items.logbook)}
    ${drawLogbook("encounter", ST.encounters.logbook)}`;
  // The newest weeks are on the right: on a narrow phone start there.
  const scroller = $("#page-stats .heat-scroll");
  if (scroller) scroller.scrollLeft = scroller.scrollWidth;
}

// One list of longest streaks per kind. Bad habits get ✨ like in the quest list:
// their streak counts clean days, not done ones. An empty kind shows no heading at all.
function streakList(title, quests, icon) {
  if (!quests.length) return "";
  return `<h3>${t(title)}</h3>
    ${quests.map((q) => `<div class="shop-row"><span class="title">${esc(questTitle(q))}</span>
      <span>${icon} ${q.streak}${q.week_goal ? " " + t("stats.weeks_unit") : ""}
        <span class="muted">(${t("stats.best_short", { n: q.best_streak })})</span></span></div>`).join("")}`;
}

// Look-back over the last days (up to yesterday) with the change against the same span before.
// `better` says which direction is good: more deaths is a red arrow, more bosses a green one.
function drawReview(r, kpi) {
  const pick = Object.keys(ST.reviews).map((key) =>
    `<button class="${key === reviewPeriod ? "active" : ""}" data-action="review-period" data-id="${key}">${t("stats.period_" + key)}</button>`).join("");
  const delta = (key, better = 1, unit = "") => {
    if (!r.before || r.now[key] === null || r.before[key] === null) return "";
    const diff = r.now[key] - r.before[key];
    if (!diff) return `<small class="delta">±0${unit}</small>`;
    return `<small class="delta ${diff * better > 0 ? "up" : "down"}">${diff > 0 ? "+" : ""}${diff}${unit}</small>`;
  };
  const n = r.now;
  const rate = n.rate === null ? "–" : n.rate + " %";
  return `<div class="card wide">
      <h2>${t("stats.review")}</h2>
      <div class="review-pick">${pick}</div>
      <p class="muted">${t("stats.review_span", { first: fmtDate(r.first), last: fmtDate(r.last) })}
        ${r.before ? t("stats.review_compare") : t("stats.review_no_compare")}</p>
      <div class="kpis">
        ${kpi(rate + delta("rate", 1, " %"), t("stats.rate"))}
        ${kpi(icon("star") + " " + n.stars + delta("stars"), t("stats.stars_total"))}
        ${kpi(n.active_days + delta("active_days"), t("stats.active_days"))}
        ${kpi(icon("crown_s") + " " + n.bosses + delta("bosses"), t("stats.bosses_defeated"))}
        ${kpi(icon("skull") + " " + n.deaths + delta("deaths", -1), t("stats.deaths"))}
        ${kpi(icon("gift") + " " + n.items + delta("items"), t("stats.items_found"))}
      </div>
      ${n.best_day ? `<div class="shop-row"><span>${t("stats.best_day")}</span>
        <span>${fmtDate(n.best_day.day)} · ${icon("star")} ${n.best_day.stars}</span></div>` : ""}
      ${n.nemesis ? `<div class="shop-row"><span>${t("stats.nemesis")}</span>
        <span><span class="title">${esc(n.nemesis.title || t("archive.erased"))}</span> · ${t("stats.attacks_n", { n: n.nemesis.attacks })}</span></div>` : ""}
    </div>`;
}

// Bars in percent: one per week (52) and one per weekday. An empty week (before the start,
// all pause) gets no bar at all instead of a 0 % bar.
function drawRhythm(weeks, wd) {
  const bar = (rate, tip, cls = "") => `<i class="${cls}${rate === null ? " empty" : ""}" style="--h:${rate ?? 0}%" title="${esc(tip)}"></i>`;
  const weekBars = weeks.map((w) =>
    bar(w.rate, `${t("stats.week_of", { date: fmtDate(w.week) })}: ${w.rate === null ? "–" : w.rate + " %"}`)).join("");
  const dayBars = weekOrder().map((n) => {   // the server counts 0 = Monday, so weekday n is wd.days[n - 1]
    const d = wd.days[n - 1];
    return `<div>${bar(d.rate, t("stats.weekday_tip", { days: d.days }), n - 1 === wd.best ? "best" : "")}
      <b>${d.rate === null ? "–" : d.rate + "%"}</b><span>${weekdayName(n)}</span></div>`;
  }).join("");
  return `<div class="card wide">
      <h2>${t("stats.rhythm")}</h2>
      <h3>${t("stats.weeks")}</h3>
      <div class="bars weeks">${weekBars}</div>
      <h3>${t("stats.weekdays")}</h3>
      <div class="bars weekdays">${dayBars}</div>
      <p class="muted">${wd.best === null ? t("stats.weekday_wait", { n: S.limits.weekday_min_days })
        : t("stats.weekday_best", { weekday: weekdayName(wd.best + 1) })}</p>
    </div>`;
}

// Like on GitHub: one column per week, one square per day. The server starts the map on the
// account's first weekday (Monday or Sunday), so that day is at the top of every column.
// The shade (level 0-4) comes from the server, cut at the quarters of your own active days.
function drawHeatmap(h) {
  const month = new Intl.DateTimeFormat(LANG, { month: "short" });
  const weeks = [];
  for (let i = 0; i < h.days.length; i += 7) weeks.push(h.days.slice(i, i + 7));
  let lastMonth = "";
  const labels = weeks.map((w) => {
    const m = month.format(new Date(w[0].day + "T12:00"));
    const show = m !== lastMonth;
    lastMonth = m;
    return `<span>${show ? esc(m) : ""}</span>`;
  }).join("");
  const today = h.days[h.days.length - 1].day;
  const cells = h.days.map((d) => {
    const tip = `${fmtDate(d.day)}: ${d.pause ? t("stats.pause_day") : tPlain("stats.stars", { n: d.stars })}`;
    return `<i class="l${d.level}${d.pause ? " pause" : ""}${d.day === today ? " today" : ""}" title="${esc(tip)}"></i>`;
  }).join("");
  const legend = [0, 1, 2, 3, 4].map((n) => `<i class="l${n}"></i>`).join("");
  return `<div class="heat-scroll"><div class="heat-months" style="--weeks:${weeks.length}">${labels}</div>
      <div class="heat" style="--weeks:${weeks.length}">${cells}</div></div>
    <div class="heat-legend"><span>${t("stats.less")}</span>${legend}<span>${t("stats.more")}</span><i class="pause"></i><span>${t("stats.pause_day")}</span></div>`;
}

// Every letter of a picture becomes black. Drawn this way (not with a CSS filter), a scheme with
// only a few tones (--px-tones) still turns it into one of its own tones.
const blackOut = (image) => Object.fromEntries([...(SPRITES[image] || SPRITES.egg).join("").replaceAll(".", "")].map((char) => [char, "#000000"]));

// A logbook like a collector's album: found entries in colour with the day of the first find,
// the rest as a black silhouette with "???", so nothing is given away but the count.
function drawLogbook(kind, entries) {
  const found = entries.filter((e) => e.found).length, size = kind === "boss" ? 3 : 4;   // bosses have finer pixels
  const name = (e) => kind === "item" ? itemName(e.key) : t(kind + "." + e.key);
  const count = (e) => ({ boss: () => t("stats.defeated_n", { n: e.defeated }), item: () => t("stats.owned_n", { n: e.owned }),
    encounter: () => t("stats.met_n", { n: e.times }) })[kind]();
  const best = (e) => Object.keys(MEDALS).find((m) => e.medals?.[m]);   // only bosses have medals
  const slots = entries.map((e) => e.found
    ? `<div class="slot ${e.rarity || ""}" ${kind === "boss" ? `data-action="boss-story" data-id="${e.key}" role="button" tabindex="0"`
      : `title="${esc(t("stats.found_on", { date: fmtDate(e.found) }))}"`}>
        ${sprite(e.image, size)}<span>${esc(name(e))}</span>
        <small class="muted">${count(e)}</small>${best(e) ? `<span class="slot-medal" title="${esc(t("medal." + best(e)))}">${medalPic(best(e), 2)}</span>` : ""}</div>`
    : `<div class="slot unknown">${sprite(e.image, size, "silhouette", blackOut(e.image))}<span>???</span></div>`).join("");
  return `<div class="card wide">
      <h2>${t(`stats.${kind}_log`)} <span class="muted">${found} / ${entries.length}</span></h2>
      <div class="grid">${slots}</div>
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
    <small class="muted">${esc(t("boss.met_on", { date: fmtDate(b.found) }))}<span class="story-wins"> · ${wins}</span></small>
    <button class="btn">${t("close")}</button>`;
  $("#boss-story").showModal();
}
$("#boss-story").addEventListener("click", (e) => { if (e.target === e.currentTarget) e.currentTarget.close(); });   // tap beside it
