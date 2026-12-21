// Kwesto – the interface, part 5 of 8: the statistics page.

// ------------------------------------------------------------------ Statistics
// Its own address (/api/stats): a whole year of data is only fetched while this page is open.
let ST = null;               // last statistics from the server
// deno-lint-ignore prefer-const -- changed in another file (lint sees one file at a time)
let boardSort = "bosses";    // leaderboard column to sort by (tap a column title)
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
    ${drawLogbook("encounter", ST.encounters.logbook)}
    ${drawBoard(ST.leaderboard)}`;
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

// Every color of a picture becomes black. Drawn this way (not with a CSS filter), a scheme with
// only a few tones (--px-tones) still turns it into one of its own tones.
const SILHOUETTE = Object.fromEntries(Object.keys({ ...COLORS, ...ENC_PEOPLE_COLORS }).map((char) => [char, "#000000"]));

// A logbook like a collector's album: found entries in colour with the day of the first find,
// the rest as a black silhouette with "???", so nothing is given away but the count.
function drawLogbook(kind, entries) {
  const found = entries.filter((e) => e.found).length;
  const name = (e) => kind === "item" ? itemName(e.key) : t(kind + "." + e.key);
  const count = (e) => ({ boss: () => t("stats.defeated_n", { n: e.defeated }), item: () => t("stats.owned_n", { n: e.owned }),
    encounter: () => t("stats.met_n", { n: e.times }) })[kind]();
  const slots = entries.map((e) => e.found
    ? `<div class="slot ${e.rarity || ""}" title="${esc(t("stats.found_on", { date: fmtDate(e.found) }))}">
        ${sprite(e.image, 4)}<span>${esc(name(e))}</span>
        <small class="muted">${count(e)}</small></div>`
    : `<div class="slot unknown">${sprite(e.image, 4, "silhouette", SILHOUETTE)}<span>???</span></div>`).join("");
  return `<div class="card wide">
      <h2>${t(`stats.${kind}_log`)} <span class="muted">${found} / ${entries.length}</span></h2>
      <div class="grid">${slots}</div>
    </div>`;
}

// Only names and numbers of the others. Tap a column title to sort by it.
function drawBoard(rows) {
  const cols = [["level", "Lv"], ["streak", icon("fire")], ["best_streak", icon("trophy")], ["bosses", icon("monster")], ["projects", icon("finish")], ["rate", "%"]];
  const sorted = [...rows].sort((a, b) => (b[boardSort] ?? -1) - (a[boardSort] ?? -1) || a.name.localeCompare(b.name));
  const others = rows.filter((r) => !r.me).length;
  const head = cols.map(([key, label]) =>
    `<th><button class="sort ${key === boardSort ? "active" : ""}" data-action="board-sort" data-id="${key}" title="${t("stats.col_" + key)}">${label}</button></th>`).join("");
  // Moved from another server (r.since): the server counts only from that day; level = levels gained since.
  const moved = (r) => r.since ? ` <span title="${esc(t("stats.moved", { date: fmtDate(r.since) }))}">${icon("moved")}</span>` : "";
  const cell = (r, key) => key === "level" && r.since ? `+${r.level}` : r[key] ?? "–";
  const body = sorted.map((r, i) => `<tr class="${r.me ? "me" : ""}"><td>${i + 1}</td><td class="name">${esc(r.name)}${moved(r)}</td>
      ${cols.map(([key]) => `<td>${cell(r, key)}</td>`).join("")}</tr>`).join("");
  return `<div class="card wide">
      <h2>${t("stats.leaderboard")}</h2>
      ${others ? `<div class="board-scroll"><table class="board"><thead><tr><th>#</th><th>${t("stats.col_name")}</th>${head}</tr></thead>
        <tbody>${body}</tbody></table></div>` : `<p class="muted">${t("stats.board_alone")}</p>`}
      <p class="muted">${t(S.account.test_account ? "stats.board_test" : S.account.on_leaderboard ? "stats.board_hint" : "stats.board_hidden", { days: S.limits.board_days })}</p>
    </div>`;
}

// The cards in groups, each with a heading. Order: what people change most often first
// (looks, then game rules), one-time things after (account, backup), tinkering and admin last.
// On a phone it's one long list from top to bottom. On wide screens the groups go row by row,
// left to right (1 2 / 3 4 / 5), so the two most important groups are both at the top.
// New settings get a card in the group they belong to.
