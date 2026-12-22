// Kwesto – the interface: the frame of the settings page (⚙): the topics, the lines in them, what is
// open, the way back and the search. What the lines hold (forms, devices, backup …) is in settings.js.

// Every topic with all its lines stands on the page all the time, also what an arrow opens. Opening,
// going back and searching only change classes: nothing is drawn again, so a half-typed form stays,
// and a search result is the real switch, not a copy of it.
//
// On a phone (below 720 px) one thing shows at a time: the overview, a topic, or the page behind an arrow.
// On a wide screen the menu stays on the left, and an arrow unfolds below its line.

// ------------------------------------------------------------------ What is open
// Only this page's state, kept over a redraw (which comes after many actions).
let settingsTopic = null;   // null = the overview (phone); a wide screen then shows the first topic
let settingsLine = null;    // the line whose arrow is open
let settingsQuery = "";

// Order: what people change most often first, one-time things after, tinkering and admin last.
// state = the small line below the name, so the overview already tells what is set.
const SETTINGS_TOPICS = {
  look: { icon: "view", lines: () => drawLook(), state: () => t("settings.state_look", {
    theme: t("settings.theme_" + prefs.theme), font: t("settings.font_" + prefs.font).toLowerCase() }) },
  quests: { icon: "checkbox_done", lines: () => drawQuestSettings(),
    state: () => `${t("settings.done")}: ${t("settings.done_" + prefs.done)}` },
  game: { icon: "swords", lines: () => drawGameSettings(), state: () => t("settings.state_game", {
    difficulty: t("difficulty." + S.difficulty_tomorrow), hour: S.account.battle_deadline_hour }) },
  time: { icon: "globe", lines: () => drawTimeSettings(), state: () => t("settings.state_time", {
    language: LANGUAGES[LANG], hour: (S.account.clock_next ?? S.account).day_change_hour }) },
  notifications: { icon: "clock", lines: () => drawReminders(), state: () => {
    const kinds = Object.values(REMIND_GROUPS).flat().filter((k) => remindShown(k) && !REMIND_HOURS[k]);
    return t("settings.state_notifications", { on: kinds.filter((k) => prefs[k]).length, all: kinds.length });
  } },
  app: { icon: "home", lines: () => drawAppSettings(), state: () => lineNames("app") },
  account: { icon: "key", lines: () => drawAccountSettings(),
    state: () => [S.account.name, deviceCount()].filter(Boolean).join(" · ") },
  extras: { icon: "robot", lines: () => drawOwnCss() + drawHaToken(), state: () => lineNames("extras") },
  admin: { icon: "flask", lines: () => drawDev() + (S.account.role === "admin" ? drawAccounts() + drawLegal() : ""),
    state: () => lineNames("admin") },
};
const settingsTopics = () => Object.keys(SETTINGS_TOPICS).filter((key) =>
  key === "app" ? appCaps : key === "admin" ? S.account.role !== "user" : true);

const settingsPart = (key) => $(`#page-settings [data-group="${key}"]`);
const settingsLineEl = (id) => $(`#page-settings [data-line="${id}"]`);
const lineName = (el) => el.querySelector(".set-name").textContent.trim();
const lineNames = (key) => [...(settingsPart(key)?.querySelectorAll(".set-line") ?? [])].map(lineName).join(", ");

// ------------------------------------------------------------------ The kinds of lines
// Name on the left, control on the right. `id` is also the key of its other words for the search
// ("settings.words.<id>"). notes = small lines below, already as HTML text (from t(), or esc()).
const setNotes = (notes) => notes.filter(Boolean).map((n) => `<p class="set-note">${n}</p>`).join("");

const setLine = (id, name, control, ...notes) =>
  `<div class="set-line" data-line="${id}"><label class="set-row"><span class="set-name">${name}</span>${control}</label>${setNotes(notes)}</div>`;

// A real checkbox that looks like a pixel switch: keyboard and screen readers work by themselves.
const setSwitch = (attributes, on) => `<input type="checkbox" class="switch" role="switch" ${attributes} ${on ? "checked" : ""}>`;

// A few short choices next to each other, across the whole line: [value, text], `attributes` for each.
const setChoice = (id, name, group, attributes, choices, chosen) =>
  `<div class="set-line" data-line="${id}"><div class="set-full"><span class="set-name">${name}</span><div class="choice">${
    choices.map(([value, text]) => `<label><input type="radio" name="${group}" value="${value}" ${attributes} ${
      value === chosen ? "checked" : ""}><span>${text}</span></label>`).join("")}</div></div></div>`;

// A line with an arrow: `body` opens (a page of its own on a phone, below the line on a wide screen).
// Its state ("3", "off") comes from SETTINGS_STATES, so it follows without a redraw.
const setPage = (id, name, body) =>
  `<div class="set-line" data-line="${id}"><button type="button" class="set-row" data-action="settings-line" data-id="${id}" aria-expanded="false">
    <span class="set-name">${name}</span><span class="set-go"><span class="set-state" data-state="${id}"></span>${icon("right")}${icon("down")}</span></button>
    <div class="set-more"><div class="set-body">${body}</div></div></div>`;

// A line with an arrow that leads somewhere else (another page, Android's settings).
const setGo = (id, name, attributes, state = "", ...notes) =>
  `<div class="set-line" data-line="${id}"><button type="button" class="set-row" ${attributes}>
    <span class="set-name">${name}</span><span class="set-go">${state}${icon("right")}</span></button>${setNotes(notes)}</div>`;

const setHead = (text) => `<h3 class="set-head">${text}</h3>`;

// ------------------------------------------------------------------ Drawing
const settingsGroup = (key) => {
  const app = key === "app" ? ` id="app-group"` : "";   // the app's answer draws only this one again
  if (!settingsTopics().includes(key)) return app ? `<section class="group"${app} hidden></section>` : "";
  return `<section class="group"${app} data-group="${key}"><h2 class="group-title">${t("settings.group_" + key)}</h2>
    <div class="set-card card">${SETTINGS_TOPICS[key].lines()}</div></section>`;
};

const drawSettingsMenu = () => settingsTopics().map((key) =>
  `<button type="button" data-action="settings-group" data-kind="${key}">${icon(SETTINGS_TOPICS[key].icon)}
    <span>${t("settings.group_" + key)}<small data-topic="${key}"></small></span><i class="num"></i>${icon("right")}</button>`).join("");

function drawSettings() {
  const page = $("#page-settings");
  if (!$("#settings-q")) {   // once: the search field keeps its text and the cursor over a redraw
    page.innerHTML = `
      <div class="settings-side">
        <label class="settings-find">${icon("search")}<input id="settings-q" type="search" autocomplete="off" enterkeyhint="search"></label>
        <nav class="settings-menu card"></nav>
      </div>
      <div class="settings-main">
        <div class="settings-top" hidden></div>
        <div class="settings-groups"></div>
        <p class="settings-none muted" hidden></p>
        <div class="settings-version"></div>
      </div>`;
  }
  $("#settings-q").placeholder = t("settings.search");
  $("#settings-q").setAttribute("aria-label", t("settings.search"));
  $(".settings-none").textContent = t("settings.search_none");
  const putBack = keepForms(page);
  $(".settings-menu").innerHTML = drawSettingsMenu();
  $(".settings-groups").innerHTML = Object.keys(SETTINGS_TOPICS).map(settingsGroup).join("");
  $(".settings-version").innerHTML = drawVersion();
  putBack();
  settingsStates();
  settingsShow();
}

// The Android app told what it can (about.js): only its topic is drawn again.
function redrawAppSettings() {
  const old = $("#app-group");
  if (!old || !S) return;
  old.outerHTML = settingsGroup("app");
  $(".settings-menu").innerHTML = drawSettingsMenu();   // the menu gains or loses "App"
  settingsStates();
  settingsShow();
}

// The small texts that tell what is set. After every change of a display setting too (savePref in
// core.js), which draws nothing again.
function settingsStates() {
  document.querySelectorAll("#page-settings [data-topic]").forEach((el) => (el.textContent = SETTINGS_TOPICS[el.dataset.topic].state()));
  document.querySelectorAll("#page-settings [data-state]").forEach((el) => (el.textContent = SETTINGS_STATES[el.dataset.state]?.() ?? ""));
}

// Half-typed forms (password, pause …) over a redraw. A form that was just sent starts empty again.
// The forms in DRAFTS (core.js) are kept by draw() itself, and so is an import form with a chosen file.
function keepForms(root) {
  const forms = () => [...root.querySelectorAll("form[id]")].filter((f) => !DRAFTS.some((d) => d.el() === f) && !f.file?.files.length);
  const typed = new Map(forms().filter((f) => isDirty(f) && !f.sent).map((f) => [f.id, fieldValues(f)]));
  return () => forms().forEach((f) => {
    markSaved(f);
    if (typed.has(f.id)) setFields(f, typed.get(f.id));
  });
}
document.addEventListener("submit", (e) => (e.target.sent = true), true);
document.addEventListener("input", (e) => { if (e.target.form) e.target.form.sent = false; }, true);

// At logout: passwords typed here must not wait for the next person.
function forgetSettings() {
  document.querySelectorAll("#page-settings form").forEach((f) => { if (!DRAFTS.some((d) => d.el() === f)) f.reset(); });
  devices = null;
  settingsHome();
}

// ------------------------------------------------------------------ Showing what is open
// data-view: "home" (overview), "topic", "line" (what an arrow opened) or "search". The CSS does the rest;
// on a wide screen "home" looks like the first topic and "line" like its topic with the line unfolded.
function settingsShow() {
  const page = $("#page-settings");
  if (!$("#settings-q")) return;   // not drawn yet
  const topics = settingsTopics();
  if (settingsTopic && !topics.includes(settingsTopic)) settingsTopic = settingsLine = null;   // e.g. "app", and the app is gone
  let line = settingsLine && settingsLineEl(settingsLine);
  if (!line) line = settingsLine = null;
  const searching = textWords(settingsQuery).length > 0;
  page.dataset.view = line ? "line" : searching ? "search" : settingsTopic ? "topic" : "home";
  page.classList.toggle("searching", searching);
  const open = settingsTopic ?? topics[0];
  page.querySelectorAll(".settings-menu button").forEach((b) => b.classList.toggle("on", !searching && b.dataset.kind === open));
  page.querySelectorAll("[data-group]").forEach((g) => {
    g.classList.toggle("open", g.dataset.group === open);
    g.classList.toggle("with-line", !!line && g.contains(line));
    g.querySelector(".set-card").classList.toggle("card", !searching);   // all results together are one card
  });
  $(".settings-groups").classList.toggle("card", searching);
  page.querySelectorAll(".set-line").forEach((el) => {
    el.classList.toggle("open", el === line);
    el.querySelector("[aria-expanded]")?.setAttribute("aria-expanded", el === line);
  });
  // Above a topic or an opened line on a phone: the way back
  const top = $(".settings-top");
  top.hidden = !line && (searching || !settingsTopic);
  if (!top.hidden) {
    const topic = line ? line.closest("[data-group]").dataset.group : settingsTopic;
    top.innerHTML = `<button type="button" class="settings-back" data-action="settings-back">${icon("left")} ${
      line && searching ? t("settings.search_back") : t("settings.group_" + topic)}</button>${
      line ? `<h2>${esc(lineName(line))}</h2>` : ""}`;
  }
  showSettingsHits(searching);
  document.dispatchEvent(new Event("kwestoback"));   // for the app: ask kwestoCanGoBack() (app.js) again
}

// From outside too (account popup, help, tour): a topic, or one line in it.
function openSettingsGroup(key, line = null) {
  settingsTopic = key;
  settingsLine = line;
  clearSettingsSearch();
  settingsShow();
  scrollTo({ top: 0 });
  if (line && !PHONE.matches) settingsLineEl(line)?.scrollIntoView({ block: "center" });
}

function clearSettingsSearch() {
  settingsQuery = "";
  if ($("#settings-q")) $("#settings-q").value = "";
}

function settingsHome() {
  settingsTopic = settingsLine = null;
  clearSettingsSearch();
  if (S) settingsShow();
}

// The arrow of a line. One is open at a time. Unfolding in steps: only right after the tap ("unfold"),
// not again with every redraw.
function toggleSettingsLine(id) {
  settingsLine = settingsLine === id ? null : id;
  settingsShow();
  if (!settingsLine) return;
  if (PHONE.matches) return scrollTo({ top: 0 });
  const more = settingsLineEl(id).querySelector(".set-more");
  more.classList.add("unfold");
  more.addEventListener("animationend", () => more.classList.remove("unfold"), { once: true });
}

// One step back on a phone: opened line → topic or results → overview. false = already there.
const settingsCanGoBack = () => PHONE.matches && !$("#page-settings").hidden && !!(settingsLine || settingsTopic || settingsQuery);
function settingsBack() {
  if (!settingsCanGoBack()) return false;
  const line = settingsLine;
  if (line) settingsLine = null;
  else if (settingsQuery) clearSettingsSearch();
  else settingsTopic = null;
  settingsShow();
  scrollTo({ top: 0 });
  if (line) settingsLineEl(line)?.scrollIntoView({ block: "center" });   // back where the arrow was
  return true;
}

// ------------------------------------------------------------------ Search
// Looks at a line's name, its other words ("settings.words.<id>", per language), the choices of its list
// and the name of its topic. All in the browser: nothing typed here is sent anywhere.

// Lower case, without accents, "ü" as "ue": typing either way finds both.
const FOLD = { ä: "ae", ö: "oe", ü: "ue", ß: "ss" };
const foldText = (text) => [...text.toLowerCase().normalize("NFC")].map((c) => FOLD[c] ?? c.normalize("NFD").replace(/\p{M}/gu, "")).join("");
const textWords = (text) => foldText(text).split(/[^\p{L}\p{N}]+/u).filter(Boolean);

// One typo: a letter wrong, missing, too many, or two swapped. `word` may go on after what was typed.
function oneTypo(typed, word) {
  let i = 0;
  while (i < typed.length && typed[i] === word[i]) i++;
  const rest = (from, to) => word.startsWith(typed.slice(from), to);
  return rest(i + 1, i + 1) || rest(i, i + 1) || rest(i + 1, i)
    || (typed[i] === word[i + 1] && typed[i + 1] === word[i] && rest(i + 2, i + 2));
}
// One or two letters stand in the middle of nearly every name: they only count at the start of a word.
const inside = (typed) => typed.length > 2;
const TYPO_MIN = 5;   // letters: in shorter words one other letter is mostly another word

// How well one line fits: 0 = a word of its name begins with it, 1 = in the name, 2 = another word or a
// choice, 3 = the topic, 4 = only with a typo; null = not at all. Every typed word has to fit, the worst counts.
function lineRank(el, topicName, typed) {
  const name = foldText(lineName(el)), nameWords = textWords(lineName(el));
  const words = textWords(STRINGS[LANG]["settings.words." + el.dataset.line] ?? "");
  const choices = [...el.querySelectorAll(":scope > .set-row option, :scope > .set-full label")].flatMap((o) => textWords(o.textContent));
  const one = (q) => {
    if (nameWords.some((w) => w.startsWith(q))) return 0;
    if (inside(q) && name.includes(q)) return 1;
    if (words.some((w) => w.startsWith(q) || inside(q) && w.includes(q)) || choices.some((w) => w.startsWith(q))) return 2;
    if (textWords(topicName).some((w) => w.startsWith(q))) return 3;
    return q.length >= TYPO_MIN && [...nameWords, ...words].some((w) => oneTypo(q, w)) ? 4 : null;
  };
  const ranks = typed.map(one);
  return ranks.includes(null) ? null : Math.max(...ranks);
}

// Lines that don't fit get "miss", the others an order: the best first, inside a topic and among them.
function showSettingsHits(searching) {
  const typed = textWords(settingsQuery);
  let found = [...document.querySelectorAll("#page-settings [data-group] .set-line")].map((el) => {
    const group = el.closest("[data-group]");
    return { el, group, rank: searching ? lineRank(el, group.querySelector(".group-title").textContent, typed) : null };
  });
  const exact = found.some((f) => f.rank !== null && f.rank < 4);
  if (exact) found = found.map((f) => (f.rank === 4 ? { ...f, rank: null } : f));   // a typo only if nothing else fits
  for (const { el, rank } of found) {
    el.classList.toggle("miss", searching && rank === null);
    el.style.order = rank ?? "";
    markHit(el.querySelector(".set-name"), rank === null ? [] : typed);
  }
  document.querySelectorAll("#page-settings [data-group]").forEach((g) => {
    const ranks = found.filter((f) => f.group === g && f.rank !== null).map((f) => f.rank);
    g.classList.toggle("miss", searching && !ranks.length);
    g.style.order = ranks.length ? Math.min(...ranks) : "";
    const button = $(`.settings-menu [data-kind="${g.dataset.group}"]`), num = button.querySelector(".num");
    button.classList.toggle("none", searching && !ranks.length);
    const count = ranks.length ? String(ranks.length) : "";
    // Another number is a new element: it pops up. The same one stays still while you type on.
    if (num.textContent !== count) num.replaceWith(Object.assign(document.createElement("i"), { className: "num", textContent: count }));
  });
  const any = found.some((f) => f.rank !== null);
  $(".settings-none").hidden = !searching || any;
  $(".settings-groups").hidden = searching && !any;
}

// The typed letters marked in the name. A name with a picture in it (dev mode) stays as it is.
function markHit(el, typed) {
  if (el.querySelector("mark")) el.replaceChildren(el.textContent);   // the marks of the letters before
  if (!typed.length || el.children.length) return;
  const letters = [...el.textContent];
  const folded = letters.map(foldText), all = folded.join("");
  const on = letters.map(() => false);
  for (const q of typed) {
    const start = all.search(new RegExp(`(?<![\\p{L}\\p{N}])${q}`, "u"));   // rather the start of a word; q is only letters and digits
    const at = start >= 0 || !inside(q) ? start : all.indexOf(q);
    if (at < 0) continue;
    let pos = 0;   // "ü" is two letters in the folded text: count along
    folded.forEach((f, i) => {
      if (pos < at + q.length && pos + f.length > at) on[i] = true;
      pos += f.length;
    });
  }
  if (!on.includes(true)) return;
  el.innerHTML = letters.map((c, i) => (on[i] ? `<mark>${esc(c)}</mark>` : esc(c))).join("").replaceAll("</mark><mark>", "");
}

document.addEventListener("input", (e) => {
  if (e.target.id !== "settings-q") return;
  settingsQuery = e.target.value;
  settingsShow();
});
