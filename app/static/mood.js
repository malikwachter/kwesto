// The mood logbook (game/mood.py) and Schonzeit/Schwungzeit (game/phases.py) on the page: the weather tiles
// when closing the day, "How was yesterday?", the suggestion card, the tag in the header, their settings and
// the statistics card. The server decides what to ask and what to suggest; this file only shows it.

const MOOD_LEVELS = [1, 2, 3, 4, 5, 6];   // 1 = very bad (storm) … 6 = very good (bright sun)
const MOOD_ASKED = "kw-mood-asked";       // the day "How was yesterday?" opened by itself on this device

const daysFrom = (a, b) => Math.round((new Date(b) - new Date(a)) / 864e5);
// A phase's effect as whole percentages: {damage: 25, pay: 15} for rest (0.75 / 0.85).
function phaseEffect(kind) {
  const e = S.phase.effect[kind];
  return { days: S.phase.days, damage: Math.round(Math.abs(e.damage - 1) * 100), pay: Math.round(Math.abs(e.pay - 1) * 100) };
}

// 0 = Monday … 6 = Sunday (Python's weekday()), written out: "Mittwoch". 2024-01-01 was a Monday.
const longWeekday = (wd) => new Date(2024, 0, wd + 1).toLocaleDateString(LANG, { weekday: "long" });

// The six weather tiles; the picked one is filled and gets a tick.
function moodTiles(picked = null) {
  return `<div class="mood-tiles">${MOOD_LEVELS.map((l) => `<button type="button" class="mood-tile l${l}${l === picked ? " on" : ""}"
    data-level="${l}" aria-pressed="${l === picked}">${icon("mood_" + l, 3)}<span>${esc(t("mood.level_" + l))}${l === picked ? " ✓" : ""}</span></button>`).join("")}</div>`;
}

// The dialog in its two forms.
// "close": closing the day, a mood may be picked (tap again: unpicked). Resolves {level} (null = none) or null if cancelled.
// "yesterday": a tap on a tile is the answer. Resolves the level, 0 = leave yesterday out, null = later.
function moodDialog(mode) {
  const box = $("#mood");
  const form = box.querySelector("form");
  let picked = null;
  const title = (key) => `<h2 class="mood-title">${icon("moon", 3)} ${esc(t(key))}</h2>`;
  const drawBox = () => {
    form.innerHTML = mode === "close"
      ? `${title("mood.close_title")}<p class="muted">${esc(t("confirm.close_day"))}</p>
        <p class="mood-ask">${esc(t("mood.close_ask"))}</p>${moodTiles(picked)}<p class="muted">${esc(t("mood.close_hint"))}</p>
        <div class="row"><button type="button" class="btn grey" data-answer="">${t("cancel")}</button>
          <button type="button" class="btn gold" data-answer="ok">${t("mood.close_go")}</button></div>`
      : `${title("mood.yesterday_title")}<p class="muted">${esc(t("mood.yesterday_text", { time: fmtHour(S.day_change_hour) }))}</p>
        ${moodTiles()}<div class="row"><button type="button" class="btn grey" data-answer="">${t("mood.later")}</button>
          <button type="button" class="btn grey" data-answer="skip">${t("mood.skip")}</button></div>`;
  };
  drawBox();
  // onclick (not addEventListener): the next dialog replaces it instead of adding a second one.
  form.onclick = (e) => {
    const tile = e.target.closest(".mood-tile");
    const button = e.target.closest("[data-answer]");
    if (tile && mode === "close") {
      const level = Number(tile.dataset.level);
      picked = picked === level ? null : level;
      drawBox();
    } else if (tile) box.close(tile.dataset.level);
    else if (button) box.close(button.dataset.answer);
  };
  box.returnValue = "";
  box.showModal();
  return new Promise((resolve) => box.addEventListener("close", () => {
    const answer = box.returnValue;   // Esc leaves it empty: cancelled, or "later"
    if (mode === "close") resolve(answer === "ok" ? { level: picked } : null);
    else resolve(answer === "skip" ? 0 : answer ? Number(answer) : null);
  }, { once: true }));
}

async function askYesterday() {
  const y = S.mood?.yesterday;
  if (!y) return;
  const level = await moodDialog("yesterday");
  if (level !== null) await run("/api/mood", { day: y.day, level });
}

// "How was yesterday?" under the header while it can still be answered (on every device of the account).
// On this device it also opens by itself once a day, unless something else is open.
function drawMoodBanner() {
  const y = S.mood?.yesterday;
  const box = $("#mood-banner");
  box.hidden = !y;
  if (!y) return;
  box.innerHTML = `<button class="enc-banner" data-action="mood-yesterday"><span class="pic">${icon("moon", 3)}</span>
    <span>${esc(t("mood.yesterday_title"))}<small>${esc(t("mood.banner_left", { h: Math.floor(y.minutes / 60), m: y.minutes % 60 }))}</small></span>
    <span class="go">${t("mood.answer")} ›</span></button>`;
  let asked = null;
  try { asked = localStorage.getItem(MOOD_ASKED); } catch { /* blocked: then the banner is enough */ return; }
  if (asked === S.today || document.querySelector("dialog[open]") || !$("#battle").hidden) return;
  localStorage.setItem(MOOD_ASKED, S.today);
  askYesterday();
}

// ------------------------------------------------------------------ Suggestion card (top of the quest page)
function suggestionCard() {
  const s = S.mood?.suggestion;
  if (!s) return "";
  const k = s.kind;
  const start = `<button class="btn${k === "boost" ? " gold" : ""}" data-action="suggestion" data-kind="${k}" data-id="start">${t(`phase.${k}_start`)}</button>`;
  // Rest offers pause days as the other way out. Boost gets "plan an idea" here once projects have ideas.
  const second = k === "rest" ? `<button class="btn grey" data-action="plan-pause">${t("suggest.plan_pause")}</button>` : "";
  return `<div class="card suggest ${k} wide">
      <h2>${icon("phase_" + k, 2)} ${esc(t(`suggest.${k}_title`))}</h2>
      <p>${esc(t(`suggest.${k}_reason`, s))}</p>
      <p class="muted">${esc(t(`phase.${k}_effect`, phaseEffect(k)))}</p>
      <div class="row">${start}${second}</div>
      <div class="row links">
        <button class="link" data-action="suggestion" data-kind="${k}" data-id="later">${t("suggest.later")}</button>
        <button class="link" data-action="suggestion" data-kind="${k}" data-id="never">${t("suggest.never")}</button>
      </div></div>`;
}

// ------------------------------------------------------------------ The tag in the header
// Shield (rest, jade) or bolt (boost, gold) and the days left, today included. A tap names effect and end.
function phaseTag() {
  const r = S.phase?.running;
  if (!r || r.start > S.today) return "";   // started after closing the day: from tomorrow on
  return `<button class="badge phase ${r.kind}" data-action="phase-info" title="${esc(t("phase." + r.kind))}">${icon("phase_" + r.kind)}
    ${t("phase.days_left", { n: daysFrom(S.today, r.until) + 1 })}</button>`;
}

function phaseInfo() {
  const r = S.phase.running;
  toast(`${t("phase.running_until", { phase: t("phase." + r.kind), day: fmtDate(r.until) })} ${t(`phase.${r.kind}_effect`, phaseEffect(r.kind))}`);
}

// ------------------------------------------------------------------ Settings (⚙ → game)
function drawPhaseCard() {
  const ph = S.phase;
  const line = (k) => {
    const name = `<span class="${k}">${icon("phase_" + k)}</span> ${esc(t("phase." + k))}`;
    if (ph.running?.kind === k) return `<div class="shop-row"><span class="title">${esc(t("phase.running_until", { phase: t("phase." + k), day: fmtDate(ph.running.until) }))}</span></div>`;
    const right = ph.running ? "" : ph.free[k] ? `<span class="muted">${esc(t("phase.again_from", { day: fmtDate(ph.free[k]) }))}</span>`
      : `<button class="btn small${k === "boost" ? " gold" : ""}" data-action="phase-start" data-kind="${k}">${t("phase.start")}</button>`;
    return `<div class="shop-row"><span class="title">${name}</span>${right}</div>`;
  };
  return `<div class="card">
      <h2>${t("phase.title")}</h2>
      ${line("rest")}${line("boost")}
      <p class="muted">${esc(t("phase.rules", { days: ph.days, spacing: ph.spacing }))}</p>
    </div>`;
}

function drawMoodSettings() {
  const m = S.mood;
  const check = (action, on, label, kind = "") =>
    `<label class="check-line"><input type="checkbox" data-action="${action}" data-kind="${kind}" ${on ? "checked" : ""}> ${esc(t(label))}</label>`;
  return `<div class="card">
      <h2>${t("mood.title")}</h2>
      ${check("mood-log", m.on, "mood.setting")}
      <p class="muted">${esc(t("mood.privacy"))}</p>
      ${m.on ? `<h3>${t("mood.suggestions")}</h3>${check("suggest", m.suggest.rest, "mood.suggest_rest", "rest")}${check("suggest", m.suggest.boost, "mood.suggest_boost", "boost")}` : ""}
      <button class="btn red small" data-action="mood-delete">${t("mood.delete")}</button>
    </div>`;
}

async function startPhase(kind) {
  const e = phaseEffect(kind);
  if (await ask(`${t(`phase.${kind}_effect`, e)} ${t("phase.start_confirm")}`, { level: "info" })) {
    await run("/api/phase", { kind });
  }
}

async function switchMoodLog(el) {
  if (el.checked || await ask(t("mood.off_confirm"))) await run("/api/settings", { mood_log: el.checked });
  else el.checked = true;
}

async function deleteMoods() {
  if (await ask(t("mood.delete_confirm"), { level: "danger" })) await run("/api/mood/delete");
}

// ------------------------------------------------------------------ Statistics card
// The last weeks as a calendar (one column per weekday), the done rate per mood and, from enough entries on,
// two facts. Only for the player: the server never shows moods to anyone else.
function drawMoodStats(m) {
  if (!m) return "";
  const days = m.calendar.slice(0, 7).map((c) => `<span class="wd">${weekdayName(new Date(c.day).getUTCDay() || 7).slice(0, 2)}</span>`).join("");
  const cells = m.calendar.map((c) => `<span class="cell l${c.level || 0}" title="${fmtDate(c.day)}${c.level ? ": " + esc(t("mood.level_" + c.level)) : ""}"></span>`).join("");
  const legend = MOOD_LEVELS.map((l) => `<span class="l${l}"><i></i>${esc(t("mood.level_" + l))}</span>`).join("")
    + `<span class="l0"><i></i>${esc(t("mood.none"))}</span>`;
  const rates = m.rates.map((r) => `<span>${esc(t("mood.level_" + r.level))}</span><span class="bar"><i class="l${r.level}" style="width:${r.rate}%"></i></span><span>${r.rate} %</span>`).join("");
  const f = m.facts;
  const facts = [
    f.load && t("mood.fact_load", f.load),
    f.weekdays && t("mood.fact_weekdays", { worst: longWeekday(f.weekdays.worst), best: longWeekday(f.weekdays.best) }),
  ].filter(Boolean);
  // Across the whole width: calendar on the left, rates and facts on the right; one below the other on a phone.
  return `<div class="card mood-stats wide">
      <h2>${t("mood.stats_title")}</h2>
      <div class="mood-cols">
        <div>
          <div class="muted">${t("mood.stats_weeks")}</div>
          <div class="mood-cal">${days}${cells}</div>
          <div class="mood-legend">${legend}</div>
        </div>
        <div>
          ${rates ? `<h3>${t("mood.stats_rates")}</h3><div class="mood-rates">${rates}</div>` : ""}
          ${facts.length ? `<div class="facts">${facts.map(esc).join("<br>")}</div>` : ""}
          ${m.entries < m.facts_min ? `<p class="muted">${esc(t("mood.facts_later", { n: m.facts_min - m.entries }))}</p>` : ""}
        </div>
      </div>
    </div>`;
}
