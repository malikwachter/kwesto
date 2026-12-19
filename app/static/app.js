// Kwesto – the interface. Fetches the state from the server (/api/state) and draws it.
// Every button has data-action="…"; at the very bottom is what happens for which action.
// All visible texts come from i18n.js via t("key").

const $ = (sel) => document.querySelector(sel);
let S = null;          // last state from the server
let selectedItem = null;
let selectedBadge = null;   // key of the seal tapped on the hero page

// ------------------------------------------------------------------ Server
async function api(path, data) {
  const options = data === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data),
  };
  const response = await fetch(path, options);
  const json = await response.json().catch(() => ({}));
  if (response.status === 401 && !path.startsWith("/api/login")) { showLogin(); throw new Error(t("error.login_required")); }
  if (!response.ok) {
    const error = new Error(json.error ? t(json.error, json.params) : t("error.http", { status: response.status }));
    error.key = json.error;   // for the few places that react to one error in particular
    throw error;
  }
  return json;
}

// Runs an action, shows the messages and reloads afterwards.
async function run(path, data = {}) {
  try {
    const r = await api(path, data);
    (r.messages || []).forEach((m) => toast(tm(m)));
    if ((r.messages || []).some((m) => m.key === "msg.level_up")) buzz("level_up");
    await load();
    return r;
  } catch (e) { toast(e.message, "error"); }
}

async function load() {
  S = await api("/api/state");
  // The language saved in the account wins over the browser's, so it follows you to every device.
  // The weekday buttons follow both the language and the week start (⚙ Settings).
  const language = S.account.language && S.account.language !== LANG;
  if (language) setLanguage(S.account.language);
  if (language || S.week_start !== rhythmWeekStart) buildRhythmButtons();
  takePrefs(S.account.prefs, S.account.custom_css);
  if (S.account.role === "admin") {
    // Imprint and privacy only change when the admin saves them ("legal-form"): fetched once, not after every click
    const [list, legal] = await Promise.all([api("/api/accounts"), legalTexts ? null : api("/api/legal")]);
    S.accounts = list.accounts;
    S.signup = list.signup;   // open sign-up switched on (only the admin sees it)
    if (legal) {
      legalTexts = legal.texts;
      legalShown = LEGAL_KINDS.filter((kind) => legalTexts[kind]);   // after saving, the links follow right away
    }
  }
  draw();
  const version = $("#sidebar-version");
  version.textContent = versionName(S.account.version);
  version.disabled = S.account.version === "dev";
  showNews();
  showBadgeNews();
}

// New badges the player wasn't shown yet (game.badge_news): mostly from the day change, which nobody
// watches. One toast each, with its seal, then the server forgets them: the Android app sends no
// notification for what the page already showed (and the other way round). A hidden page shows nothing:
// it would use the news up unseen, and it loads again anyway when it comes back (visibilitychange).
let badgeNewsShown = 0;
function showBadgeNews() {
  const news = S.badge_news;
  if (!news || document.hidden || news.steps <= badgeNewsShown) return;   // the "seen" may still be on its way
  badgeNewsShown = news.steps;
  [...news.new].reverse().forEach((b) =>   // oldest first, so the newest ends up at the bottom
    toast(t("battle.achievement", { badge: b.key, step: b.step }), "", seal(b.key, b.tier, 2)));
  if (news.count > news.new.length) toast(t("badges.more", { n: news.count - news.new.length }));
  api("/api/badges/seen", { steps: news.steps }).catch((e) => toast(e.message, "error"));
}

// ------------------------------------------------------------------ Helpers
function esc(text) {
  return String(text ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
// picture: an <img> from sprites.js (never text from outside: it goes in as HTML), e.g. a badge's seal.
function toast(text, kind = "", picture = "") {
  const el = document.createElement("div");
  el.className = "toast " + kind + (picture ? " with-picture" : "");
  el.textContent = text;
  if (picture) el.insertAdjacentHTML("afterbegin", picture);
  $("#toasts").append(el);
  setTimeout(() => el.remove(), 3500);
}
function bar(value, max, kind = "", text = "") {
  const p = Math.max(0, Math.min(100, (value / max) * 100));
  return `<div class="bar ${kind}"><i style="width:${p}%"></i><b>${esc(text)}</b></div>`;
}

// Life and XP: a bar, or a row of ten symbols (⚙ Display → Bars). "standard" follows the color
// scheme: Rubin starts with symbols, because its main color is red like life (Designkonzept).
const BARS = ["standard", "bars", "icons"];
const ICON_SCHEMES = ["rubin"];
function useIcons() {
  return prefs.bars === "icons" || (prefs.bars !== "bars" && ICON_SCHEMES.includes(document.documentElement.dataset.theme));
}
function meter(value, max, kind, text) {
  if (!useIcons()) return bar(value, max, kind, text);
  const css = getComputedStyle(document.documentElement);   // the scheme's colors, so the pixels match it
  const color = (name) => css.getPropertyValue(name).trim();
  const share = Math.max(0, Math.min(1, value / max));
  // Life rounds up: a hero with 1 HP still has a heart. XP rounds down: a gem is only full when earned.
  const full = kind === "hp" ? Math.ceil(share * 10) : Math.floor(share * 10);
  const fill = kind === "hp" ? color("--red") : color("--xp") || color("--green");
  const on = { k: color("--border"), r: fill, w: "#ffffff" };
  const off = { k: color("--border"), r: color("--panel-light"), w: color("--panel-light") };
  const shape = kind === "hp" ? "heart" : "gem";
  const row = Array.from({ length: 10 }, (_, i) => sprite(shape, 2, "", i < full ? on : off)).join("");
  return `<div class="icons ${kind}" role="img" aria-label="${esc(text)}" title="${esc(text)}">${row}</div>`;
}
const stars = (w) => `<span class="stars">${"★".repeat(w)}</span>`;
const petName = (p) => p.name || t("pet." + p.species);
// Finds a quest, item or account by its id. Number() because ids from data-id arrive as text.
const byId = (list, id) => list.find((x) => x.id === Number(id));

// Our own popup instead of confirm()/prompt(), so it looks like the rest of the app.
// level: "info" (a plain question), "warn" (think twice), "danger" (cannot be undone).
// Returns a Promise: true/false, or, when `value` is given, the typed text (null = cancelled).
// Use it with await: if (await ask(t("confirm.delete"))) { … }
// maxLength: as long as the server allows for that field (it checks again anyway).
// secret: the field shows dots (a password), and the answer is not trimmed (spaces may belong to it).
function ask(text, { level = "warn", value = null, maxLength = 30, extra = null, secret = false } = {}) {
  const box = $("#ask");
  const input = $("#ask-input");
  // extra = { label, onClick }: a third button that does something and leaves the question open.
  // onclick (not addEventListener), so the next ask() replaces it instead of adding a second one.
  const more = $("#ask-extra");
  more.hidden = !extra;
  more.textContent = extra?.label ?? "";
  more.onclick = extra?.onClick ?? null;
  box.className = level;
  $("#ask-title").textContent = t("ask." + level);
  $("#ask-text").textContent = text;
  $("#ask-ok").textContent = t(level === "danger" ? "ask.ok_danger" : "ok");
  $("#ask-ok").className = "btn" + (level === "danger" ? " red" : "");
  input.hidden = value === null;
  input.type = secret ? "password" : "text";
  input.value = value ?? "";
  input.maxLength = maxLength;
  box.returnValue = "";
  box.showModal();
  // Danger: the cursor starts on "Cancel", so a quick Enter never does the irreversible thing.
  (value !== null ? input : level === "danger" ? $("#ask-cancel") : $("#ask-ok")).focus();
  if (value) input.select();   // a value to copy (e.g. a token) is selected right away
  // With an input: the typed text, "" if OK with an empty field, null if cancelled.
  return new Promise((resolve) => box.addEventListener("close", () => {
    const ok = box.returnValue === "ok";   // Esc and "Cancel" leave returnValue empty
    resolve(value === null ? ok : ok ? (secret ? input.value : input.value.trim()) : null);
  }, { once: true }));
}

// An admin's changes to accounts ask for the admin's own password (the server checks it).
// Returns { admin_password } to send along, or null when cancelled or left empty.
async function adminPassword(text = t("prompt.admin_password"), level = "info") {
  const password = await ask(text, { level, value: "", maxLength: 256, secret: true });
  return password ? { admin_password: password } : null;
}
$("#ask-cancel").addEventListener("click", () => $("#ask").close(""));

// Phone popups (dialog.sheet): they fill the space between header and tab bar (style.css) and
// leave both usable, so a tab tap leads straight to another page (openTab closes the popup).
// That needs show() instead of showModal(): a modal popup locks the rest of the page.
// A modal popup closes with the back button by itself, a plain one doesn't: the CloseWatcher
// (a browser feature) catches back and Esc for it. Without CloseWatcher, or on a wider screen,
// the popup stays modal as before.
const PHONE = matchMedia("(max-width: 719.98px)");   // the same width as in style.css
function showSheet(box) {
  if (box.open) return;   // "plan it" switches the open quest form, it is shown already
  if (!PHONE.matches || !("CloseWatcher" in window)) return box.showModal();
  box.show();
  box.watcher = new CloseWatcher();
  box.watcher.onclose = () => box.close();
}
document.querySelectorAll("dialog.sheet").forEach((box) => box.addEventListener("close", () => {
  // The "close" event comes a moment later: if the popup was opened again meanwhile (see below),
  // its new watcher must stay.
  if (box.open) return;
  box.watcher?.destroy();
  box.watcher = null;
}));
// The browser fixes modal or not when a popup opens. When the window crosses the phone width
// while one is open, close it and open it again in the right way. Its form keeps what was typed.
PHONE.addEventListener("change", () => document.querySelectorAll("dialog.sheet[open]").forEach((box) => {
  box.watcher?.destroy();   // the old one goes now: the close listener above keeps hands off
  box.watcher = null;
  box.close();
  showSheet(box);
}));
// style.css needs to know how tall header and tab bar are (they change with font size and wrapping)
const barSizes = new ResizeObserver(() => {
  const root = document.documentElement.style;
  root.setProperty("--header-h", $("#header").offsetHeight + "px");
  root.setProperty("--tabs-h", $("#tabs").offsetHeight + "px");
});
barSizes.observe($("#header"));
barSizes.observe($("#tabs"));

// ------------------------------------------------------------------ Unsaved changes
// Fields you type into and then save with a button. Leaving their page (or closing the quest form)
// asks first: cancel, discard or save all. A redraw (after any action, or when the app comes back
// to the front) keeps what was typed. Settings that save on change (dropdowns, switches) and one-time
// actions (password, HA token, new account, import, pause day) are not drafts.
// page: where the fields live; null = a popup that closes with any tab tap.
const DRAFTS = [
  { page: "settings", el: () => $("#legal-form"), name: () => t("settings.legal"), save: saveLegal },
  { page: "settings", el: () => $("#custom-css"), name: () => t("settings.custom_css"), save: saveOwnCss },
  { page: "shop", el: () => $("#reward-form"), name: () => t("shop.rewards"), save: saveReward },
  { page: null, el: () => (dialog.open ? questForm : null), name: () => $("#quest-form-title").textContent, save: saveQuest },
];

// What a form (or a single field) holds right now. The quest form keeps its checklist outside its fields.
function fieldValues(el) {
  const fields = el.matches("form") ? [...el.querySelectorAll("input, textarea, select")] : [el];
  return fields.map((f) => f.type === "checkbox" || f.type === "radio" ? f.checked : f.value);
}
const fieldState = (el) => JSON.stringify([fieldValues(el), el === questForm ? formItems : null]);
function setFields(el, values) {
  const fields = el.matches("form") ? [...el.querySelectorAll("input, textarea, select")] : [el];
  if (fields.length !== values.length) return;   // drawn differently meanwhile: keep the new one
  fields.forEach((f, i) => (f.type === "checkbox" || f.type === "radio" ? (f.checked = values[i]) : (f.value = values[i])));
}
// "Saved" = as it was drawn or last sent. The state is kept on the element itself.
const markSaved = (el) => (el.savedState = fieldState(el));
const isDirty = (el) => !!el && el.savedState !== undefined && fieldState(el) !== el.savedState;

// Sends one draft. It counts as saved while the request runs, so the redraw afterwards shows what
// the server stored instead of putting the typed text back. A failed save makes it unsaved again.
async function saveDraft(el, send) {
  const before = el.savedState;
  markSaved(el);
  const ok = await send();
  if (!ok) el.savedState = before;
  return !!ok;
}

// Before leaving for `page` (null = logging out): true = go on, false = stay.
async function leaveDrafts(page) {
  const lost = () => DRAFTS.filter((d) => d.page !== page && isDirty(d.el()));
  if (!lost().length) return true;
  const answer = await askUnsaved(lost().map((d) => d.name()));
  if (answer === "discard") {
    for (const d of lost()) {
      const el = d.el();
      if (d.page) setFields(el, JSON.parse(el.savedState)[0]);   // back to what is saved
      else dialog.close();   // the quest form starts fresh next time anyway
    }
    return true;
  }
  if (answer !== "save") return false;
  // One after the other: a save redraws the page, so each draft is looked up again.
  for (const d of lost()) {
    if (!(await d.save())) return false;   // refused: stay, its error shows as a toast
  }
  return true;
}

// The question itself: "save", "discard" or "" (cancel, also Esc). `names` = where the changes are.
async function askUnsaved(names) {
  const box = $("#unsaved");
  $("#unsaved-text").textContent = t("unsaved.text", { list: names.join(", ") });
  box.returnValue = "";   // Esc keeps the last answer otherwise
  box.showModal();
  await new Promise((resolve) => box.addEventListener("close", resolve, { once: true }));
  return box.returnValue;
}

// Closing or reloading the page: the browser's own question (it allows no own text or buttons).
globalThis.addEventListener("beforeunload", (e) => {
  if (DRAFTS.some((d) => isDirty(d.el()))) e.preventDefault();
});

// Our own hint instead of the browser's bubble ("Please fill out this field"), in the app's
// look and language. The browser still checks the rules (required, min, minlength …);
// we only catch its "invalid" event, stop the bubble and show our text.
let hintShown = false;
document.addEventListener("invalid", (e) => {
  e.preventDefault();                        // no browser bubble
  if (hintShown) return;                     // one submit can make several fields invalid: hint only the first
  hintShown = true;
  setTimeout(() => (hintShown = false));     // they all arrive in the same moment, so reset right after
  showHint(e.target);
}, true);   // true = listen on the way down: "invalid" does not bubble up to document

function hintText(el) {
  const v = el.validity;
  if (v.valueMissing) return t("hint.required");
  if (v.tooShort) return t("hint.too_short", { min: el.minLength });
  if (v.rangeUnderflow) return t("hint.too_small", { min: el.min });
  return t("hint.invalid");
}

function showHint(el) {
  document.querySelectorAll(".hint").forEach((h) => h.remove());
  const hint = document.createElement("div");
  hint.className = "hint";
  hint.textContent = hintText(el);
  const r = el.getBoundingClientRect();
  hint.style.left = r.left + "px";
  hint.style.top = r.bottom + 10 + "px";
  // Inside an open dialog the hint must go into the dialog, otherwise the dialog covers it.
  (el.closest("dialog") || document.body).append(hint);
  el.focus();
  const remove = () => hint.remove();
  el.addEventListener("input", remove, { once: true });
  setTimeout(remove, 4000);
}

// ------------------------------------------------------------------ Display settings
// They change nothing in the game, but live in the account (accounts.PREFS on the server),
// so phone and desktop look the same. This browser keeps a copy in localStorage: the text size
// is right from the first moment, before the account has answered.
const PREFS_STORAGE = "kw-prefs";   // key in localStorage
const PAGES = ["quests", "hero", "shop", "chronicle", "stats", "settings"];
const DONE_MODES = ["normal", "end", "fold"];
// What each quest list can be ordered and filtered by (⇅ and ⏷ above it). Same as accounts.LISTS.
const LIST_SORTS = {
  daily: ["weight", "created", "title", "urgency", "streak", "progress"],
  todo: ["weight", "created", "title", "urgency", "progress"],
  habit: ["weight", "created", "title", "streak"],
  project: ["weight", "created", "title", "urgency", "progress"],
  task: ["weight", "created", "title", "progress"],
};
const LIST_ONLY = {
  daily: ["checklist", "note"], todo: ["checklist", "note", "overdue"], habit: ["note"],
  project: ["note", "overdue"], task: ["checklist", "note"],
};
const SORT_DOWN = ["weight", "streak", "progress"];   // most first; the others start with the smallest (oldest, A, soonest)
const DATE_LOOKS = ["auto", "dmy", "mdy", "iso"];   // the same lists as accounts.PREFS "date" and "clock"
const CLOCKS = ["24", "12"];
// FONT_SIZES, THEMES and applyLook() come from theme.js, which runs earlier in <head>.
const prefs = loadPrefs();
let startPageShown = false;   // the start page opens once per visit, not after every action
let doneOpen = false;         // the folded done quests stay open while you work in the list

function loadPrefs() {
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem(PREFS_STORAGE)) || {}; } catch { /* blocked or broken: defaults */ }
  return { start: "quests", font: "normal", calm: false, vibrate: true, rail: false, done: "fold", confirm_delete: true, weight: 2, milestones: 1, sort: "weight", theme: "glut", bars: "standard", css: true, date: "auto", clock: "24", remind_battle: true, remind_result: true, remind_badge: true, remind_evening: true, remind_hour: 21, remind_daily: true, remind_due: true, remind_week_goal: true, remind_hp: true, remind_overdue: true, remind_morning: false, remind_morning_hour: 8, remind_review: false, remind_sticky: false, remind_promote: false, ...saved };
}

function cachePrefs() {
  try {
    localStorage.setItem(PREFS_STORAGE, JSON.stringify(prefs));
    localStorage.setItem(CSS_STORAGE, ownCss.text);   // CSS_STORAGE, ownCss and applyOwnCss(): theme.js
  } catch { /* see loadPrefs */ }
}

// After every load(): the account's settings win. An account that never saved any gets the ones
// this browser remembered from before they lived in the account (once, then the account has them).
function takePrefs(saved, css) {
  if (saved) Object.assign(prefs, saved);
  else api("/api/settings", { prefs }).catch(() => {});
  ownCss.text = css;
  cachePrefs();
  applyPrefs();
}

function savePref(key, value) {
  prefs[key] = value;
  cachePrefs();
  applyPrefs();
  if (key === "done") drawQuests();
  if (key === "date" || key === "clock") draw();   // dates and times are on every page
  if (key === "theme") draw();   // pictures everywhere: a scheme may limit their tones (--px-tones)
  else if (key === "bars") drawHeader();
  api("/api/settings", { prefs: { [key]: value } }).catch((err) => toast(err.message, "error"));
}

function applyPrefs() {
  TIME_LOOK.date = prefs.date;   // read by fmtDate()/fmtTime()/fmtHour() in i18n.js
  TIME_LOOK.clock = prefs.clock;
  applyLook(prefs);
  applyOwnCss(ownCss.text, prefs.css);
}
// "auto" follows when the device switches (e.g. at sunset); pictures are redrawn in the new colors
deviceLight.addEventListener("change", () => { applyPrefs(); if (S) draw(); });

// Tab icons are pixel pictures, not emoji: emoji come in the phone's own colorful style.
function drawTabIcons() {
  document.querySelectorAll(".tab-icon[data-sprite]").forEach((i) => (i.innerHTML = sprite(i.dataset.sprite, 3)));
}

function openTab(page) {
  const tab = document.querySelector(`#tabs button[data-page="${PAGES.includes(page) ? page : "quests"}"]`);
  document.querySelectorAll("#tabs button").forEach((b) => b.classList.toggle("active", b === tab));
  document.querySelectorAll(".page").forEach((p) => (p.hidden = p.id !== "page-" + tab.dataset.page));
  // A tab tap while a phone popup is open: the popup closes, back on that page it stays closed.
  document.querySelectorAll("dialog.sheet[open]").forEach((d) => d.close());
  const menu = $("#more-menu");   // a tap inside the ☰ menu doesn't close it by itself
  if (menu.matches(":popover-open")) menu.hidePopover();
  window.scrollTo(0, 0);
  if (tab.dataset.page === "stats") loadStats();
  if (tab.dataset.page === "chronicle") loadArchive();
  if (tab.dataset.page === "settings") loadSessions();
}

// ------------------------------------------------------------------ Drawing
function draw() {
  // Unsaved drafts (see DRAFTS) survive the redraw: remember them, put them into the new fields below.
  const kept = DRAFTS.map((d) => d.el()).map((el) => ({ el, values: isDirty(el) ? fieldValues(el) : null }));
  $("#login").hidden = true;
  $("#app").hidden = false;
  drawTabIcons();
  drawHeader();
  drawQuests();
  drawHero();
  drawShop();
  drawChronicle();
  drawSettings();
  DRAFTS.forEach((d, i) => {
    const el = d.el();
    if (!el || el === kept[i].el) return;   // not on the page, or not drawn again (the quest form)
    markSaved(el);   // the new fields show what the server has
    if (kept[i].values) setFields(el, kept[i].values);   // … and get the typed text back on top
  });
  if (!startPageShown) {
    startPageShown = true;
    openTab(prefs.start);
    const first = pendingJump;   // opened with /#go=… (see JUMPS)
    pendingJump = null;
    jump(first);
  } else if (!$("#page-stats").hidden) loadStats();   // after an action the open statistics page follows
}

function drawHeader() {
  const p = S.player;
  // Arcade shows a score line at the top instead of the stats (LV, SCORE = gold, STREAK); the CSS
  // hides it in the other schemes and hides the normal stats in Arcade.
  const hud = `<div class="hud"><div><small>LV</small>${p.level}</div>
    <div><small>${t("hud.score")}</small>${p.gold < 0 ? "-" + String(-p.gold).padStart(5, "0") : String(p.gold).padStart(6, "0")}</div>
    <div><small>${t("hud.streak")}</small>x${p.streak}</div></div>`;
  $("#header").innerHTML = `
    <div class="avatar">${sprite("hero", 3)}</div>
    <div class="stats">${hud}<span>LV ${p.level}</span><span class="gold">🪙 ${p.gold}</span>${streakBadge(p)}${badges()}</div>
    ${meter(p.hp, p.hp_max, "hp", `HP ${p.hp}/${p.hp_max}`)}
    ${meter(p.xp, p.xp_needed, "xp", `XP ${p.xp}/${p.xp_needed}`)}`;
}

// Small signs at the end of the stats row: ADMIN (red) and TEST (gold), side by side if both apply.
function badges() {
  const list = [S.account.role === "admin" && "admin", S.account.test_account && "test"].filter(Boolean);
  if (!list.length) return "";
  return `<div class="badges">${list.map((b) => `<span class="badge ${b}">${t("badge." + b)}</span>`).join("")}</div>`;
}

// The flame: the streak, plus how far today is (done/needed), ✓ once it counts, 🃏 if a joker is ready.
function streakBadge(p) {
  const st = S.streak_today;
  const today = st.needed ? (st.met ? "✓" : `${st.done}/${st.needed}`) : "";
  const extra = [today, st.joker ? "🃏" : ""].filter(Boolean).join(" ");
  return `<span class="streak ${st.met ? "met" : ""}" title="${t("streak.hint", { needed: st.needed, percent: st.percent })}">🔥 ${p.streak}${extra ? ` <small>${extra}</small>` : ""}</span>`;
}

// A line in a dialog box (boss card, pet box): "Name: „…“". Each situation has two lines; the date picks one,
// so it stays the same all day and changes tomorrow. Only a picture of the moment, the server decides nothing.
function say(who, key, params = {}) {
  const variant = Number(S.today.slice(-2)) % 2 + 1;   // day of the month: odd → _2, even → _1
  return `<p class="say"><b>${esc(who)}:</b> ${t(`${key}_${variant}`, params)}</p>`;
}

let projectOpen = null;   // id of the project whose own view is shown instead of the quest list

function drawQuests() {
  const shown = projectOpen && byId(S.quests, projectOpen);
  if (shown) return drawProject(shown);
  projectOpen = null;   // finished (gone the next day) or deleted: back to the list
  const b = S.boss;
  const daysLeft = Math.round((new Date(b.end_day) - new Date(S.today)) / 864e5) + 1;
  const dailies = S.quests.filter((q) => q.kind === "daily");
  const todos = S.quests.filter((q) => q.kind === "todo" && !q.project_id);   // a project's tasks are in its view
  const habits = S.quests.filter((q) => q.kind === "habit");
  const projects = S.quests.filter((q) => q.kind === "project");
  // What the boss says: a battle waits / dailies still open today / all done / nothing due today
  const openToday = dailies.filter((q) => q.due_today && !q.done).length;
  const bossSays = S.battle_open ? "battle" : openToday === 1 ? "open_one" : openToday ? "open"
    : dailies.some((q) => q.due_today) ? "done" : "free";
  $("#page-quests").innerHTML = `
    ${S.battle_open ? `<div class="battle-call wide"><strong>${t("quests.battle_waiting")}</strong>
        <div class="muted" style="color:inherit">${t("quests.battle_deadline", { date: fmtDate(S.battle_deadline), time: fmtTime(S.battle_deadline) })}</div>
        <button class="btn" data-action="battle">${t("quests.to_battle")}</button></div>` : ""}
    <div class="boss-side wide">
      <div class="card boss-card">
        ${sprite(b.image, 4)}
        <h2>${esc(t("boss." + b.key))}</h2>
        ${bar(b.hp, b.hp_max, "boss", `${b.hp}/${b.hp_max}`)}
        <span class="muted">${t("boss.flees_in", { days: daysLeft })}</span>
        ${say(t("boss." + b.key), "boss.say_" + bossSays, { n: openToday })}
      </div>
      <div class="row quest-tools">
        <button class="btn" data-action="week">${t("week.open")}</button>
        <button class="btn" data-action="search">${t("search.open")}</button>
      </div>
    </div>
    <div class="card">
      ${listHead("daily", t("quests.dailies"))}
      ${questList("daily", dailies, t("quests.no_dailies"))}
    </div>
    <div class="card">
      ${listHead("todo", t("quests.todos"))}
      ${questList("todo", todos, t("quests.nothing_open"))}
    </div>
    ${projects.length ? `<div class="card">
      ${listHead("project", t("quests.projects"))}
      ${questList("project", projects, "", (p) => projectCard(p, "open-project"))}
    </div>` : ""}
    <div class="card">
      ${listHead("habit", t("quests.habits"))}
      ${habitList(habits)}
    </div>
    <div class="row wide">
      <button class="btn gold" data-action="new">${t("quests.add")}</button>
      ${S.closed ? `<button class="btn grey" disabled>${t("quests.day_closed", { hour: S.day_change_hour })}</button>`
                 : `<button class="btn grey" data-action="close-day">${t("quests.close_day")}</button>`}
    </div>`;
}

// The date line of a to-do or project: overdue, due today (the server decides both) or just the date.
const dueText = (q, date) => q.overdue ? t("quest.overdue_since", { date: fmtDate(date) })
  : q.due_is_today ? t("quest.due_today") : t("quest.due", { date: fmtDate(date) });

// The project's raid boss in its view: HP = stars of the open tasks (the server counts them).
// Only a picture, it does no damage. It twitches once when its HP went down since the last drawing.
const raidSeen = {};   // project id → HP last drawn
function raidBoss(p) {
  const { hp, hp_max } = p.raid;
  const state = hp_max && !hp ? "defeated" : hp < (raidSeen[p.id] ?? hp) ? "hit" : "";
  raidSeen[p.id] = hp;
  // A project without tasks shows a full boss: nothing is won yet
  return `<div class="raid ${state}">${sprite("raid_fort", 4, state === "defeated" ? "dim" : "")}
    ${hp_max ? bar(hp, hp_max, "raid", `HP ${hp}/${hp_max}`) : bar(1, 1, "raid")}</div>`;
}

// A project as a card with its progress. In the list a tap opens its view, in its view the edit form
// (there the raid boss takes the place of the progress bar; a server older than the page sends no
// `raid`, then the plain bar stays).
function projectCard(p, action) {
  const parts = [t("project.tasks", p.tasks)];
  parts.push(p.deadline ? dueText(p, p.deadline) : t("project.no_deadline"));
  const m = p.milestone;   // the next milestone before the deadline, with what is still missing for it
  if (m) parts.push(t(m.missing ? "project.milestone" : "project.milestone_met", { ...m, date: fmtDate(m.day) }));
  if (p.factor !== 1) parts.push(t("project.factor", { factor: p.factor }));   // early boost or delay penalty
  if (p.pending) parts.push(t("quest.pending", { changes: pendingText(p.pending) }));
  const classes = ["quest", "project", "stacked", p.done && "done", p.overdue && "overdue", p.due_is_today && "due-today"].filter(Boolean).join(" ");
  return `<div class="${classes}" data-action="${action}" data-id="${p.id}">
    <div class="title">${esc(p.title)}</div>${stamp(p)}
    ${action === "edit" && p.raid ? raidBoss(p) : bar(p.tasks.done, p.tasks.total || 1, "", `${p.tasks.done}/${p.tasks.total}`)}
    <div class="note-line">
      <div class="meta">${stars(p.weight)} ${parts.map((x) => `<span>${esc(x)}</span>`).join(" · ")}</div>
      ${noteButton(p)}
    </div>
  </div>`;
}

// The project's own view, in place of the quest list: its card, its tasks, a button for a new task
// and one for its "keep working on" daily (only one per project, not for a finished one).
function drawProject(p) {
  const tasks = S.quests.filter((q) => q.project_id === p.id && q.kind === "todo");
  $("#page-quests").innerHTML = `
    <div class="row wide"><button class="btn grey" data-action="close-project">${t("project.back")}</button></div>
    <div class="card wide">${projectCard(p, "edit")}</div>
    <div class="card wide">
      ${listHead("task", t("list.tasks"))}
      ${questList("task", tasks, t("project.no_tasks"))}
      <div class="row">
        <button class="btn gold" data-action="new-task" ${p.done && S.closed ? "disabled" : ""}>${t("project.add_task")}</button>
        ${p.has_work || p.done ? "" : `<button class="btn" data-action="new-work">${t("work.add")}</button>`}
      </div>
    </div>`;
}

// A project's "keep working on" daily (a daily with project_id) shows its project's title.
const isWork = (q) => q.kind === "daily" && !!q.project_id;
const questTitle = (q) => isWork(q) ? t("work.title", { title: q.title }) : q.title;

// Done quests as chosen in ⚙: where they are ("normal"), at the end ("end") or folded behind
// one line ("fold"). Folded, not hidden: a tick set by mistake can still be taken back.
// `row` draws one entry: a quest row by default, the project list passes its cards.
function questList(name, all, empty, row = questRow) {
  const { list, hidden } = viewList(name, all);
  const more = hiddenLine(name, hidden);
  const open = list.filter((q) => !q.done);
  const done = list.filter((q) => q.done);
  if (!list.length) return hidden ? more : `<p class="muted">${empty}</p>`;
  if (prefs.done === "normal") return list.map(row).join("") + more;
  if (prefs.done === "end" || !done.length) return [...open, ...done].map(row).join("") + more;
  return open.map(row).join("") + `<details class="done-fold" ${doneOpen ? "open" : ""}>
    <summary>${t("quests.done_folded", { count: done.length })}</summary>${done.map(row).join("")}</details>` + more;
}

// Habits are tapped, never "done" for good: no folding, just order and filter.
function habitList(all) {
  const { list, hidden } = viewList("habit", all);
  if (!list.length && !hidden) return `<p class="muted">${t("quests.no_habits")}</p>`;
  return list.map(habitRow).join("") + hiddenLine("habit", hidden);
}

// ------------------------------------------------------------------ Order and filter of the lists
// Every list (dailies, to-dos, habits, projects, a project's tasks) has its own order and filter,
// saved in the account (prefs.lists, checked by accounts.LISTS), so phone and desktop show the same.
// Until a list is changed it starts from the old single order setting (prefs.sort).
let revealId = null;   // the search's target is shown even when the filter would hide it

function listView(name) {
  const old = LIST_SORTS[name].includes(prefs.sort) ? prefs.sort : "weight";
  return prefs.lists?.[name] || { sort: old, rev: false, stars: [1, 2, 3], today: false, only: [] };
}
const filterChanged = (name, v) => v.stars.length < 3 || v.only.length > 0 || (name === "daily" && v.today);

// The value a quest is ordered by; null = it has none (no date, no checklist) and goes last either way.
function sortValue(name, sort, q) {
  if (sort === "weight") return q.weight;
  if (sort === "created") return q.id;   // ids grow with every new quest
  if (sort === "title") return q.title;
  if (sort === "streak") return q.streak || 0;
  if (sort === "urgency") {
    if (name === "daily") return q.due_today ? (q.done ? 1 : 0) : q.starts_later ? 3 : 2;   // open today first
    if (name === "project") return q.milestone?.day || q.deadline || null;   // the next check day
    return q.due || null;
  }
  if (name === "project") return q.tasks.total ? q.tasks.done / q.tasks.total : null;   // progress
  return q.checklist.length ? q.checklist.filter((i) => i.done).length / q.checklist.length : null;
}

function keepQuest(name, v, q) {
  if (q.id === revealId) return true;
  if (!v.stars.includes(q.weight)) return false;
  if (name === "daily" && !v.today && !q.due_today) return false;
  return v.only.every((o) => o === "checklist" ? q.checklist.length > 0 : o === "note" ? !!q.note : q.overdue);
}

function viewList(name, all) {
  const v = listView(name);
  const list = all.filter((q) => keepQuest(name, v, q));
  const turn = (SORT_DOWN.includes(v.sort) ? -1 : 1) * (v.rev ? -1 : 1);
  list.sort((a, b) => {
    const x = sortValue(name, v.sort, a), y = sortValue(name, v.sort, b);
    if (x === null || y === null) {
      if (x !== y) return x === null ? 1 : -1;
    } else {
      const c = typeof x === "string" ? x.localeCompare(y, LANG, { sensitivity: "base" }) : x - y;
      if (c) return c * turn;
    }
    return b.weight - a.weight || a.id - b.id;   // equal: important first, then older first
  });
  return { list, hidden: all.length - list.length };
}

function listHead(name, title) {
  const v = listView(name);
  return `<div class="list-head"><h2>${title}</h2>
    <span class="list-tools">
      <button type="button" class="tool-btn" data-action="list-sort" data-list="${name}" title="${t("list.sort")}" aria-label="${t("list.sort")}">⇅</button>
      <button type="button" class="tool-btn ${filterChanged(name, v) ? "active" : ""}" data-action="list-filter" data-list="${name}" title="${t("list.filter")}" aria-label="${t("list.filter")}">⏷</button>
    </span></div>`;
}

const hiddenLine = (name, n) => n
  ? `<button type="button" class="hidden-line" data-action="list-filter" data-list="${name}">${t("list.hidden", { n })}</button>` : "";

// The small menu below ⇅ or ⏷. It stays open while choosing; a tap outside or Esc closes it.
let listMenu = null;   // { name, kind: "sort" | "filter" }
function openListMenu(button, kind) {
  listMenu = { name: button.dataset.list, kind };
  drawListMenu();
  const box = $("#list-menu");
  box.showModal();
  const r = button.getBoundingClientRect();
  const width = box.offsetWidth;
  box.style.left = Math.max(8, Math.min(innerWidth - width - 8, r.right - width)) + "px";
  box.style.top = Math.min(r.bottom + 6, innerHeight - box.offsetHeight - 8) + "px";
}

function drawListMenu() {
  const { name, kind } = listMenu;
  const v = listView(name);
  const body = kind === "sort"
    ? `<h3>${t("list.sort")}</h3>
      ${LIST_SORTS[name].map((s) => `<button type="button" class="menu-item ${s === v.sort ? "active" : ""}" data-action="list-sort-pick" data-sort="${s}">
        <span>${t("sort." + s)}</span>${s === v.sort ? `<small>${t(`sort.${s}_${v.rev ? 1 : 0}`)} ${v.rev ? "↑" : "↓"}</small>` : ""}</button>`).join("")}
      <p class="muted">${t("list.sort_hint")}</p>`
    : `<h3>${t("list.filter")}</h3>
      <div class="choice small">${[1, 2, 3].map((w) => `<label><input type="checkbox" data-list-star="${w}" ${v.stars.includes(w) ? "checked" : ""}><span>${"★".repeat(w)}</span></label>`).join("")}</div>
      ${name === "daily" ? `<label class="check-line"><input type="checkbox" data-list-today ${v.today ? "checked" : ""}> ${t("list.today")}</label>` : ""}
      ${LIST_ONLY[name].map((o) => `<label class="check-line"><input type="checkbox" data-list-only="${o}" ${v.only.includes(o) ? "checked" : ""}> ${t("list.only_" + o)}</label>`).join("")}
      <button type="button" class="btn small grey" data-action="list-reset" ${filterChanged(name, v) ? "" : "disabled"}>${t("list.reset")}</button>`;
  $("#list-menu-body").innerHTML = body;
}

// Saves one list's view (the server keeps the others) and redraws the list and the open menu.
function setListView(name, view) {
  prefs.lists = { ...listViews(), [name]: view };
  cachePrefs();
  drawQuests();
  if (listMenu) drawListMenu();
  api("/api/settings", { prefs: { lists: { [name]: view } } }).catch((err) => toast(err.message, "error"));
}
const listViews = () => Object.fromEntries(Object.keys(LIST_SORTS).map((n) => [n, listView(n)]));

$("#list-menu").addEventListener("click", (e) => { if (e.target === e.currentTarget) e.currentTarget.close(); });   // tap beside it
$("#list-menu").addEventListener("close", () => (listMenu = null));
$("#list-menu").addEventListener("change", (e) => {
  const { name } = listMenu, v = listView(name), d = e.target.dataset;
  if (d.listStar) {
    const w = Number(d.listStar);
    setListView(name, { ...v, stars: e.target.checked ? [...v.stars, w].sort() : v.stars.filter((x) => x !== w) });
  } else if ("listToday" in d) setListView(name, { ...v, today: e.target.checked });
  else if (d.listOnly) {
    setListView(name, { ...v, only: e.target.checked ? [...v.only, d.listOnly] : v.only.filter((x) => x !== d.listOnly) });
  }
});

// The tilted "DONE" stamp of the Siegel scheme. Always in the page, the CSS shows it only there.
const stamp = (q) => q.done ? `<span class="stamp">${t("quest.stamp")}</span>` : "";

function questRow(q) {
  const classes = ["quest", q.done && "done", !q.due_today && "not-today", q.overdue && "overdue", q.due_is_today && "due-today"].filter(Boolean).join(" ");
  // The info as separate pieces: each one stays together, a line only breaks between them (CSS .meta > span).
  const parts = [];
  if (q.kind === "daily") {
    if (q.starts_later) parts.push(t("quest.from", { date: fmtDate(q.start_day) }));
    parts.push(rhythmText(q.rhythm_parts));
    if (q.remind_time) parts.push(t("quest.remind_at", { time: fmtHour(Number(q.remind_time.slice(0, 2)), q.remind_time.slice(3)) }));
  } else if (!q.project_id) {   // a project's task has no date of its own, the project's deadline counts
    parts.push(q.due ? dueText(q, q.due) : t("quest.no_date"));
  }
  if (q.source === "ha") parts.push("HA");
  if (q.habit_id) parts.push(t("quest.plan_of"));   // a habit's plan: checking it taps the habit
  if (isWork(q)) parts.push(t("work.of"));   // ticks itself with the project's tasks
  if (q.kind === "daily" && q.streak > 0) parts.push(t("quest.streak", { days: q.streak }));
  if (q.pending) parts.push(t("quest.pending", { changes: pendingText(q.pending) }));
  const meta = stars(q.weight) + " " + parts.map((p) => `<span>${esc(p)}</span>`).join(" · ");
  const locked = !q.due_today || (q.kind === "daily" && S.closed);
  // A "keep working on" daily ticks itself with the project's tasks: its box leads to the project instead.
  const box = isWork(q)
    ? `<button class="check linked" data-action="open-project" data-id="${q.project_id}" title="${t("work.open")}">${q.done ? "✓" : ""}</button>`
    : `<button class="check" data-action="check" data-id="${q.id}" ${locked ? "disabled" : ""}>${q.done ? "✓" : ""}</button>`;
  // Title on its own line across the full width, so long titles don't get squeezed by the buttons.
  // A click anywhere on the card opens the edit form; check box and clipboard have their own
  // data-action and win, because the click handler looks for the closest one (see below).
  return `<div class="${classes} stacked" data-action="edit" data-id="${q.id}" title="${t("quest.edit")}">
    <div class="title">${esc(questTitle(q))}</div>${stamp(q)}
    <div class="quest-line">
      ${box}
      <div class="meta">${meta}</div>
      ${noteButton(q)}
      ${q.checklist.length ? checklistButton(q) : ""}
    </div>
  </div>`;
}

// A habit looks like a quest card, but instead of a check box it has a tap button (+ or −)
// that can be pressed several times a day, and a small ↶ to take one tap back.
// Good habits turn green once tapped, bad ones red. No line through the title: you may tap again.
// A bad habit with a weekly limit turns red only above it: free taps attack nobody.
function habitRow(q) {
  const free = q.bad && q.week_goal && q.week_days <= q.week_goal;
  const classes = ["quest", "stacked", q.taps && !free && (q.bad ? "slipped" : "tapped")].filter(Boolean).join(" ");
  const parts = [t(q.bad ? "habit.bad" : "habit.good")];
  if (q.taps) parts.push(t("quest.taps", { n: q.taps }));
  if (q.has_plan) parts.push(t("habit.has_plan"));
  // A good habit's weekly goal counts days, a bad habit's limit counts taps (week_days is that number then)
  if (q.week_goal) parts.push(t(q.bad ? "habit.limit" : "habit.week", { n: q.week_days, goal: q.week_goal }));
  // With a weekly goal or limit the streak counts weeks in a row, not days
  if (q.streak > 0) parts.push(q.week_goal ? t("quest.streak_weeks", { weeks: q.streak })
                                           : t(q.bad ? "quest.clean" : "quest.streak", { days: q.streak }));
  const p = q.pending || {};
  if ("weight" in p) parts.push(t("quest.pending", { changes: pendingText(p) }));
  // A new weekly goal waits until the next week starts (week_from), so it gets its own date
  const [on, off] = q.bad ? ["habit.limit_from", "habit.limit_off_from"] : ["habit.goal_from", "habit.goal_off_from"];
  if ("week_goal" in p) parts.push(t(p.week_goal ? on : off, { date: fmtDate(p.week_from), goal: p.week_goal }));
  const meta = stars(q.weight) + " " + parts.map((p) => `<span>${esc(p)}</span>`).join(" · ");
  const locked = S.closed ? "disabled" : "";   // after "close day" today's taps are fixed (like dailies)
  return `<div class="${classes}" data-action="edit" data-id="${q.id}" title="${t("quest.edit")}">
    <div class="title">${esc(q.title)}</div>
    <div class="quest-line">
      <button class="check" data-action="tap" data-id="${q.id}" title="${t("quest.tap")}" ${locked}>${q.bad ? "−" : "+"}</button>
      <div class="meta">${meta}</div>
      ${q.taps ? `<button class="check undo" data-action="untap" data-id="${q.id}" title="${t("quest.untap")}" ${locked}>↶</button>` : ""}
      ${noteButton(q)}
    </div>
  </div>`;
}

// ------------------------------------------------------------------ Checklist
const listDone = (q) => q.checklist.filter((i) => i.done).length;

// Clipboard with "3/10" and a small bar below it; opens the checklist popup.
function checklistButton(q) {
  const done = listDone(q), total = q.checklist.length;
  return `<button class="list-btn" data-action="checklist" data-id="${q.id}" title="${t("quest.checklist")}">
    ${sprite("clipboard", 2)}<small>${done}/${total}</small>
    <span class="mini-bar"><i style="width:${(done / total) * 100}%"></i></span></button>`;
}

// ------------------------------------------------------------------ Note (Markdown: markdown.js)
// 📝 next to the clipboard, built the same way. Just for fun its bar shows how much of the
// allowed length the note uses (the limit is the form's maxlength, the server checks it too).
function noteButton(q) {
  if (!q.note) return "";
  const used = Math.min(1, q.note.length / questForm.note.maxLength);
  return `<button class="list-btn note-btn" data-action="note" data-id="${q.id}" title="${t("quest.note")}">
    <span class="note-icon">📝</span><small>${q.note.length}</small>
    <span class="mini-bar"><i style="width:${used * 100}%"></i></span></button>`;
}

function openNote(q) {
  $("#note-title").textContent = questTitle(q);
  $("#note-text").innerHTML = markdown(q.note);   // safe: markdown() escapes every piece
  showSheet($("#note-dialog"));
}

// ------------------------------------------------------------------ Search
// Only in the browser: S.quests already holds every active quest with its note (dailies not due
// today, habits, projects with their tasks, to-dos done today). What is only in the archive is not found.
// Lower case on both sides, so "äpfel" finds "Äpfel" too.
function openSearch() {
  $("#search-input").value = "";
  drawSearch();
  $("#search-dialog").showModal();
  $("#search-input").focus();
}

function drawSearch() {
  const words = $("#search-input").value.trim().toLocaleLowerCase();
  if (!words) { $("#search-results").innerHTML = ""; return; }
  const hits = (S.quests.filter((q) =>
    questTitle(q).toLocaleLowerCase().includes(words) || (q.note || "").toLocaleLowerCase().includes(words)));
  $("#search-results").innerHTML = hits.map((q) => searchRow(q, words)).join("")
    || `<p class="muted">${t("search.nothing")}</p>`;
}

// One hit: title, then its kind (and project), then a bit of the note around the found words.
function searchRow(q, words) {
  const where = [t("kind." + q.kind)];
  const project = q.project_id && byId(S.quests, q.project_id);
  if (project && !isWork(q)) where.push("🏁 " + project.title);   // a "keep working on" daily names it already
  if (q.done) where.push("✓");
  const at = (q.note || "").toLocaleLowerCase().indexOf(words);
  const bit = at < 0 ? "" : (at > 20 ? "…" : "") + q.note.slice(Math.max(0, at - 20), at + words.length + 30) + "…";
  return `<button type="button" class="shop-row archive-row" data-action="search-go" data-id="${q.id}">
      <span class="title">${esc(questTitle(q))}<br><small class="muted">${esc(where.join(" · "))}${bit ? `<br>📝 ${esc(bit)}` : ""}</small></span>
    </button>`;
}

// Leads to a hit: a project or a project's task opens the project's view, anything else is shown in
// the list. A folded "done" list is opened, and the quest blinks so the eye finds it.
async function goToQuest(id) {
  if (!(await leaveDrafts("quests"))) return;   // the search stays open
  const q = byId(S.quests, id);
  $("#search-dialog").close();
  openTab("quests");
  projectOpen = q.kind === "project" ? q.id : q.kind === "todo" ? q.project_id : null;
  revealId = q.id;   // found by the search: shown this once even if the list's filter hides it
  drawQuests();
  revealId = null;
  const el = document.querySelector(`#page-quests .quest[data-id="${q.id}"]`);
  if (!el) return;
  const fold = el.closest("details");
  if (fold) fold.open = true;
  el.scrollIntoView({ block: "center" });
  el.classList.add("found");
  // Take the class off once it has blinked: a hidden page restarts its animations when it is shown again.
  el.addEventListener("animationend", () => el.classList.remove("found"), { once: true });
}
$("#search-input").addEventListener("input", drawSearch);

// ------------------------------------------------------------------ Week preview
// The server says which quest is due on which day (it knows the rhythms, pauses and changes from
// tomorrow on); the titles come from S.quests, which holds every active quest already.
async function openWeek() {
  const week = await api("/api/week");
  $("#week-body").innerHTML = week.days.map(weekDay).join("");
  $("#week-dialog").showModal();
}

// One day: deadlines, checks and weekly goals written out, the dailies only counted (unfold for titles).
function weekDay(d) {
  const title = (id) => { const q = byId(S.quests, id); return q ? esc(questTitle(q)) : "?"; };
  const lines = [
    ...d.checks.map((c) => `🏁 ${title(c.id)} · ${t(c.k === c.n ? "week.deadline" : "week.milestone", c)}`),
    ...d.todos.map((id) => `📅 ${title(id)} · ${t("week.todo")}`),
    ...d.week_goals.map((g) => `🎯 ${title(g.id)} · ${t("week.goal", g)}`),
  ];
  const dailies = d.dailies.length ? `<details><summary>${t("week.dailies", { n: d.dailies.length })}</summary>
      <ul>${d.dailies.map((id) => `<li>${title(id)}</li>`).join("")}</ul></details>` : "";
  const empty = !lines.length && !dailies ? `<p class="muted">${t(d.pause ? "week.pause" : "week.nothing")}</p>` : "";
  const weekday = weekdayName(new Date(d.day + "T12:00:00").getDay() || 7);
  return `<section class="week-day"><h3>${weekday} ${fmtDate(d.day)}</h3>
      ${lines.map((l) => `<p>${l}</p>`).join("")}${dailies}${empty}</section>`;
}

let checklistId = null;   // quest whose checklist popup is open

// Draws the popup from the latest state S, so it is up to date after every tick.
function drawChecklist() {
  const q = byId(S.quests, checklistId);
  if (!q || !q.checklist.length) { $("#checklist-dialog").close(); return; }
  const done = listDone(q), total = q.checklist.length;
  // Same locks as the quest's own check box (see questRow)
  const locked = !q.due_today || (q.kind === "daily" && S.closed);
  $("#checklist-title").textContent = q.title;
  $("#checklist-progress").innerHTML = bar(done, total, "", `${done}/${total}`);
  $("#checklist-items").innerHTML = q.checklist.map((i) => `<div class="quest ${i.done ? "done" : ""}">
    <button type="button" class="check" data-action="item-check" data-id="${i.id}" ${locked ? "disabled" : ""}>${i.done ? "✓" : ""}</button>
    <div class="title">${esc(i.text)}</div></div>`).join("");
}

// The list being edited in the quest form: [{id, text}], new items have no id yet.
let formItems = [];
function drawChecklistEdit() {
  $("#checklist-edit").innerHTML = formItems.map((i, n) => `<div class="row checklist-edit-row">
    <input data-item="${n}" value="${esc(i.text)}" maxlength="80">
    <button type="button" class="x" data-action="checklist-remove" data-id="${n}" title="${t("quest.delete")}">✕</button>
  </div>`).join("");
}
function addFormItem() {
  const input = $("#checklist-new");
  if (!input.value.trim()) return;
  formItems.push({ text: input.value.trim() });
  input.value = "";
  drawChecklistEdit();
}
$("#checklist-edit").addEventListener("input", (e) => { formItems[e.target.dataset.item].text = e.target.value; });
// Enter in the "add an item" field adds the item instead of sending the whole form.
$("#checklist-new").addEventListener("keydown", (e) => {
  if (e.key === "Enter") { e.preventDefault(); addFormItem(); }
});

// What changes tomorrow (see edit_quest in game/quests.py), e.g. "★★★ · Mon–Fri".
function pendingText(p) {
  const parts = [];
  if ("weight" in p) parts.push("★".repeat(p.weight));   // plain text: the result gets escaped with esc()
  if ("rhythm" in p) {
    // A moved interval reads like the old one ("every 3 days"): its first date tells them apart
    const every = p.rhythm_parts?.every;
    parts.push(every ? t("rhythm.every_from", { n: every, date: fmtDate(p.rhythm_parts.anchor) }) : rhythmText(p.rhythm_parts));
  }
  if ("due" in p) parts.push(p.due ? t("quest.due", { date: fmtDate(p.due) }) : t("quest.no_date"));
  return parts.join(" · ");
}

function drawHero() {
  const p = S.player, pt = S.pet;
  const item = byId(S.inventory, selectedItem);
  $("#page-hero").innerHTML = `
    <div class="card hero-card">
      <!-- The stage: a big hero. Later, worn items and looks can be stacked on top of it here. -->
      <div class="hero-stage">${sprite("hero", 8)}</div>
      <div>
        <h2>${t("hero.title", { level: p.level })}</h2>
        <p>${t("hero.stats", { attack: p.attack, protection: p.protection, best: p.best_streak })}</p>
      </div>
    </div>
    <div class="card">
      <h2>${t("pet.title")}</h2>
      ${pt ? `<div class="pet">
          ${sprite(pt.species, 5)}
          <strong>${esc(petName(pt))} <span class="muted">${t("pet.info", { species: pt.species, level: pt.level })}</span></strong>
          ${bar(pt.care, 100, "", t("pet.care", { care: pt.care }))}
          <span class="${pt.sad ? "sad" : "muted"}">${pt.sad ? t("pet.sad_until", { date: fmtDate(pt.sad_until) }) : t("pet.ready")}</span>
          <button class="btn small grey" data-action="pet-name">${t("pet.rename")}</button>
          ${say(petName(pt), "pet.say_" + (pt.sad ? "sad"
            : pt.care < 50 ? "care"   // below 50 % care it also sees worse in battle (HINT_CARE_MIN in game/knobs.py)
            : S.quests.some((q) => q.done) ? "good" : "start"))}
        </div>`
      : `<div class="pet">${sprite("egg", 5)}<span class="muted">${t("pet.egg_hint")}</span></div>`}
    </div>
    ${badgeCard(S.achievements)}
    <div class="card wide">
      <h2>${t("inventory.title")}</h2>
      <div class="grid">${S.inventory.map(itemSlot).join("")}</div>
      ${item ? itemInfo(item) : `<p class="muted">${t("inventory.tap")}</p>`}
    </div>`;
}

// Badges: only the earned ones, each in the color of its highest step. What is still missing stays
// hidden; the server only says how many there are, so the bar shows "12/35".
function badgeCard(list) {
  if (!list) return "";   // a state from before badges (the page may be newer than the server for a moment)
  const chosen = list.earned.find((b) => b.key === selectedBadge);
  return `<div class="card wide">
      <h2>${t("badges.title")}</h2>
      ${bar(list.earned.length, list.total, "", t("badges.progress", { n: list.earned.length, total: list.total }))}
      ${list.earned.length ? `<div class="seals">${list.earned.map((b) => `
        <div class="slot ${b.key === selectedBadge ? "chosen" : ""}" data-action="select-badge" data-id="${b.key}">
          ${seal(b.key, b.tier, 4, "", true)}<span>${esc(t("badge." + b.key, { step: b.step }))}</span>
        </div>`).join("")}</div>` : ""}
      ${chosen ? `<div class="item-info"><strong>${esc(t("badge." + chosen.key, { step: chosen.step }))}</strong>
          <p>${t("badges.earned_on", { date: fmtDate(chosen.day) })}${chosen.next === null ? ""
            : "<br>" + esc(t("badges.next", { badge: chosen.key, step: chosen.next }))}</p>
          ${APP?.share_badge === true ? `<button class="btn small" data-action="share-badge">${t("badges.share")}</button>` : ""}</div>`
        : list.earned.length ? `<p class="muted">${t("badges.tap")}</p>` : ""}
    </div>`;
}

function itemSlot(i) {
  const broken = i.info.type === "armor" && i.durability === 0;
  return `<div class="slot ${i.info.rarity} ${i.equipped ? "equipped" : ""} ${broken ? "broken" : ""}" data-action="select-item" data-id="${i.id}">
    ${sprite(i.info.image, 4, broken ? "dim" : "")}<span>${esc(itemName(i.item))}</span>
    ${i.info.type === "armor" ? `<div class="durability ${i.durability < 30 ? "low" : ""}"><i style="width:${i.durability}%"></i></div>` : ""}
  </div>`;
}

function itemInfo(i) {
  const type = i.info.type;
  let button = "";
  if (["weapon", "armor", "pet_gear"].includes(type) || i.info.effect === "joker") {
    button = `<button class="btn small" data-action="equip" data-id="${i.id}">${t(i.equipped ? "item.unequip" : "item.equip")}</button>`;
  }
  // These work by themselves, in battle or (the hourglass) in a project's edit form
  if (type === "consumable" && !["joker", "half", "jester", "deadline"].includes(i.info.effect)) {
    button = `<button class="btn small" data-action="use" data-id="${i.id}">${t("item.use")}</button>`;
  }
  return `<div class="item-info"><strong>${esc(itemName(i.item))}</strong> <span class="muted">${t("rarity." + i.info.rarity)}</span>
    <p>${esc(itemText(i.item, i.info))}${type === "armor" ? " " + t("item.durability", { durability: i.durability }) : ""}</p>${button}</div>`;
}

function drawShop() {
  $("#page-shop").innerHTML = `
    <div class="card">
      <h2>${t("shop.rewards")}</h2>
      ${S.rewards.map((r) => `<div class="shop-row"><span class="title">${esc(r.title)}</span>
          <button class="btn small gold" data-action="reward-buy" data-id="${r.id}" ${S.player.gold < r.price ? "disabled" : ""}>🪙 ${r.price}</button>
          <button class="x" data-action="reward-delete" data-id="${r.id}">✕</button></div>`).join("")
        || `<p class="muted">${t("shop.rewards_empty")}</p>`}
      <form id="reward-form" class="row" style="margin-top:.8rem">
        <input name="title" placeholder="${t("shop.reward_placeholder")}" required maxlength="60" style="flex:2">
        <input name="price" type="number" min="1" max="100000" placeholder="${t("shop.gold_placeholder")}" required style="flex:1">
        <button class="btn small">+</button>
      </form>
    </div>
    <div class="card">
      <h2>${t("shop.merchant")}</h2>
      ${S.shop.map((w) => `<div class="shop-row">${sprite(w.image, 3)}<span class="title">${esc(itemName(w.key))}<br><span class="muted">${esc(itemText(w.key, w))}</span></span>
          <button class="btn small gold" data-action="shop-buy" data-id="${w.key}" ${S.player.gold < w.price ? "disabled" : ""}>🪙 ${w.price}</button></div>`).join("")}
      <p class="muted">${t("shop.not_for_sale")}</p>
    </div>`;
}

// ------------------------------------------------------------------ Chronicle and archive
// The archive has its own address (/api/archive): it grows with every done to-do, so it is only
// fetched while this page is open, one page at a time ("load more" fetches the next one).
// One list of all kinds, newest first, with a filter and a search (both done by the server, so
// old entries are found too). Notes and checklists come one at a time, when a project is tapped.
const ARCHIVE_SHOWS = ["all", "project", "todo", "deleted"];
let AR = { show: "all", words: "", entries: null, next: null };   // entries null = not loaded yet

// more = true: the next page is added below; otherwise the list starts again (new filter or search).
async function loadArchive(more = false) {
  const { show, words } = AR;
  const query = new URLSearchParams({ show });
  if (words) query.set("q", words);
  if (more && AR.next) query.set("before", AR.next);
  try {
    const page = await api("/api/archive?" + query);
    if (AR.show !== show || AR.words !== words) return;   // a newer filter or search was asked meanwhile
    AR.entries = more ? [...AR.entries, ...page.entries] : page.entries;
    AR.next = page.next;
    drawChronicle();
  } catch (e) { toast(e.message, "error"); }
}

function drawChronicle() {
  // draw() runs after every action: keep what is being typed in the search field and its focus.
  const field = $("#archive-q");
  const typed = field ? field.value : AR.words;
  const focused = field && document.activeElement === field;
  // Chronicle on the left, the archive on the right (on a phone: one below the other).
  $("#page-chronicle").innerHTML = `
    <div class="card">
      <h2>${t("chronicle.title")}</h2>
      <ul class="chronicle">${S.events.map((e) => `<li><time>${fmtDate(e.time)} ${fmtTime(e.time)}</time>${
        e.params.tier === undefined ? "" : seal(e.params.badge, e.params.tier, 2, "seal-mini")}${esc(tm(e))}</li>`).join("")}</ul>
    </div>
    <div class="card">
      <h2>${t("archive.title")}</h2>
      <form id="archive-search" class="archive-search" role="search">
        <input id="archive-q" name="q" type="search" maxlength="100" autocomplete="off" placeholder="${t("search.placeholder")}" aria-label="${t("archive.search")}">
        <button type="submit" class="btn small" title="${t("archive.search")}" aria-label="${t("archive.search")}">🔍</button>
      </form>
      <div class="review-pick">${ARCHIVE_SHOWS.map((s) =>
        `<button type="button" class="${s === AR.show ? "active" : ""}" data-action="archive-show" data-id="${s}">${t("archive.show_" + s)}</button>`).join("")}</div>
      ${archiveList()}
    </div>`;
  const input = $("#archive-q");
  input.value = typed;   // set here, not in the HTML: then no typed text can ever become HTML
  if (focused) input.focus();
}

// The entries, "nothing found" or "load more" below the last one.
function archiveList() {
  if (!AR.entries) return "";
  if (!AR.entries.length) return `<p class="muted">${t(AR.words ? "search.nothing" : "archive.empty")}</p>`;
  return AR.entries.map((q) => archiveRow(q)).join("")
    + (AR.next ? `<button type="button" class="btn small grey archive-more" data-action="archive-more">${t("archive.more")}</button>` : "");
}

// A new filter or search: the list starts again at the newest entry.
function archiveFilter(show, words) {
  AR = { show, words, entries: AR.entries, next: null };
  drawChronicle();
  loadArchive();
}

// One entry: title and day, a small line below with everything worth knowing. A button: it opens
// the entry's popup (note, a project's tasks, "make a copy", "erase for good").
// label = false: a project's task in its popup, a plain row without kind (they are all to-dos).
function archiveRow(q, label = true) {
  const day = q.kind === "project" || q.kind === "todo" ? fmtDate(q.done_day) : "🗑 " + fmtDate(q.deleted_day);
  const inner = `<span class="title">${q.kind === "project" ? "🏁 " : ""}${esc(q.title)}<br><small class="muted">${archiveDetails(q, true, label)}</small></span>
      <span>${day}</span>`;
  return label
    ? `<button type="button" class="shop-row archive-row" data-action="archive-open" data-id="${q.id}">${inner}</button>`
    : `<div class="shop-row">${inner}</div>`;
}

// The small line. A project: what finishing it brought. A to-do: weight, created, deadline and
// how many days before (or after) it, as the server counted them. A deleted daily or habit:
// its rhythm or good/bad, weight, created, best streak and how often it was done or tapped.
// count = false: no "tasks: n" (in the project's popup its tasks are listed right below).
function archiveDetails(q, count = true, label = true) {
  if (q.kind === "daily" || q.kind === "habit") {
    return [
      q.kind === "daily" ? `${t("kind.daily")}: ${rhythmText(q.rhythm_parts)}` : t(q.bad ? "archive.bad_habit" : "kind.habit"),
      "★".repeat(q.weight),
      t("archive.created", { date: fmtDate(q.created_day) }),
      q.best_streak ? `🏆 ${q.best_streak}${q.weeks ? " " + t("stats.weeks_unit") : ""}` : "",
      t(q.kind === "daily" ? "archive.done_days" : "archive.taps", { n: q.count }),
    ].filter(Boolean).join(" · ");
  }
  const parts = q.kind === "project" ? [
    q.xp === null ? "" : t("archive.bonus", { xp: q.xp, gold: q.gold }),   // null: no chronicle entry
    q.crit ? `💥 ×${q.crit}` : "",
    q.late ? t("archive.late", { percent: q.late }) : "",
    t("archive.active_days", { n: q.active_days }),
    count ? t("archive.task_count", { n: q.tasks }) : "",
  ] : [
    label ? t("kind.todo") : "",
    "★".repeat(q.weight),
    t("archive.created", { date: fmtDate(q.created_day) }),
    q.due ? t("archive.due", { date: fmtDate(q.due) }) : "",
    q.early === null ? "" : q.early > 0 ? t("archive.early", { n: q.early })
      : q.early < 0 ? t("archive.overdue", { n: -q.early }) : t("archive.on_time"),
  ];
  return parts.filter(Boolean).join(" · ");
}

// One archive entry in a popup, read only: its note, a finished project also its tasks as plain rows
// (nothing to tap or tick). Below: "make a copy" (not for projects, see game.archived_copy) and
// "erase for good". archived = the entry and, for a copy, its full values from the server.
let archived = null;
async function openArchived(id) {
  const entry = AR.entries.find((q) => q.id === id);
  if (!entry) return;
  const project = entry.kind === "project";
  let full;
  try {
    full = project ? (await api(`/api/archive/${id}`)).project : (await api(`/api/archive/${id}/copy`)).quest;
  } catch (e) { toast(e.message, "error"); return; }
  archived = { entry, full };
  $("#archive-title").textContent = (project ? "🏁 " : "") + entry.title;
  const when = project ? t("archive.done", { date: fmtDate(entry.done_day) }) + " · " : "";
  $("#archive-body").innerHTML = `
    <p class="muted">${when}${archiveDetails(entry, !project)}</p>
    ${full.note ? `<div class="note-text">${markdown(full.note)}</div>` : ""}
    ${project ? `<h3>${t("archive.tasks")}</h3>${full.task_list.map((q) => archiveRow(q, false)).join("")}` : ""}`;   // markdown() escapes every piece
  $("#archive-copy").hidden = project;
  $("#archive-dialog").showModal();
  $("#archive-body").scrollTop = 0;
}

// A copy goes through the edit form like "duplicate" in the quest list: every rule of a new quest holds.
function copyArchived() {
  $("#archive-dialog").close();
  startCopy(archived.full);
}

// Title, note and checklist are gone for good; the days it was done keep counting (game.purge_quest).
async function purgeArchived() {
  if (!(await ask(t("archive.purge_ask", { title: archived.entry.title }), { level: "danger" }))) return;
  try {
    await api(`/api/archive/${archived.entry.id}/purge`, {});
  } catch (e) { toast(e.message, "error"); return; }
  $("#archive-dialog").close();
  toast(t("archive.purged"));
  archiveFilter(AR.show, AR.words);   // the list again from the top: the entry is gone
}

// ------------------------------------------------------------------ Version and release notes
// The version comes from the server (app/changes.py); "dev" = started from the source folder, no notes.
const versionName = (v) => v === "dev" ? "Kwesto dev" : `Kwesto v${v}`;

// A tag's text is plain text: git drops lines starting with #, so there are no Markdown headings.
// A short line right before a "- " list is a section title ("New", "Fixed", "Upgrade notes").
function releaseNotes(text) {
  const lines = text.split("\n");
  const title = (line, i) => line.trim() && !line.startsWith("- ") && line.length <= 30 && !/[.:]$/.test(line)
    && lines.slice(i + 1).find((l) => l.trim())?.startsWith("- ");
  return markdown(lines.map((l, i) => title(l, i) ? "### " + l : l).join("\n"));   // markdown() escapes every piece
}

let newsOpen = false;   // the popup shows "New in …": closing it marks the news as seen

// An entry with "app" is one of the Android app's versions (see "Android app" below).
function showChanges(title, list, news = false) {
  $("#changes-title").textContent = title;
  $("#changes-body").innerHTML = list.map((e) => `
    <h3 class="release">${e.app ? esc(t("version.app")) + " " : ""}v${esc(e.version)} <span class="muted">${e.date ? fmtDate(e.date) : ""}</span></h3>
    <div class="note-text">${releaseNotes(e.text)}</div>`).join("");
  newsOpen = news;
  showSheet($("#changes-dialog"));   // a long text: on a phone it gets the whole space between the bars
  $("#changes-body").scrollTop = 0;
}

// Once after an update: the versions this account has not seen yet (all of them, if several were skipped).
// The Android app's news go into the same popup, below the server's: one popup, not two.
function showNews() {
  const news = S.account.news;
  if ((!news.length && !appNews.length) || newsOpen || $("#changes-dialog").open) return;
  const title = news.length ? t("version.news", { version: news[0].version })
    : t("version.app_news", { version: appNews[0].version });
  showChanges(title, [...news, ...appEntries(appNews)], true);
}

$("#changes-dialog").addEventListener("close", () => {
  if (!newsOpen) return;
  newsOpen = false;
  if (S.account.news.length) {
    S.account.news = [];   // no second popup before the next load, even if the request is slow
    api("/api/news/seen", {}).catch((e) => toast(e.message, "error"));
  }
  if (appNews.length) {
    appNews = [];
    tellApp({ type: "app-news-seen" });   // the app remembers it, not the account: it's this phone's app
  }
});

async function openChanges() {
  try {
    const r = await api("/api/changes");
    showChanges(t("version.title"), r.changes);
  } catch (e) { toast(e.message, "error"); }
}

// In ⚙ and in the sidebar the version is a button; while it is "dev" there are no notes to open.
// In ⚙ the imprint and privacy links go below it.
function drawVersion() {
  const v = S.account.version;
  const legal = legalShown.length ? `<p class="version">${legalLinks()}</p>` : "";
  return (v === "dev" ? `<p class="muted version">${versionName(v)}</p>`
    : `<p class="version"><button class="link" data-action="changes">${esc(versionName(v))}</button></p>`)
    + drawAppVersion() + legal + `<p class="muted version">${licenseNote()}</p>`;
}

// Kwesto is under the AGPL: every user may get the source code (server: KW_SOURCE_URL).
let sourceUrl = "";   // from /api/logged-in
function licenseNote() {
  const source = sourceUrl ? ` · <a href="${esc(sourceUrl)}" target="_blank" rel="noopener">${t("version.source")}</a>` : "";
  return `${t("version.license")}${source}`;
}

// ------------------------------------------------------------------ Android app
// Inside the Kwesto Android app, the app puts globalThis.kwestoApp into the page before this script
// runs: { version: "0.2.0", news: [...], changes: [...] }, each entry { version, text: { en, de } },
// newest first. "news" are the app's versions this phone hasn't seen yet. An app that sends the
// notifications adds reminders: true (then ⚙ shows "Advanced", see drawReminders), one that can share a
// badge as a picture share_badge: true (then the profile shows "Share"). The app listens on
// KwestoApp (only for this server's own page); in a browser both are missing and nothing happens.
const APP = globalThis.kwestoApp && typeof globalThis.kwestoApp === "object" ? globalThis.kwestoApp : null;
let appNews = Array.isArray(APP?.news) ? APP.news : [];

function tellApp(message) {
  try { globalThis.KwestoApp?.postMessage(JSON.stringify(message)); } catch { /* old app: nothing to tell */ }
}

// ------------------------------------------------------------------ Vibration
// Short patterns in milliseconds: vibrate, pause, vibrate … Each one is over before the battle shows
// its next message (650 ms), because a new pattern would cut off the running one.
const BUZZ = {
  boss: [120],                        // the boss hits you: one short knock
  crit: [60, 40, 60, 40, 180],        // a finished project's critical hit: rat-a-tat, boom
  level_up: [80, 60, 80, 60, 250],    // level-up: a little fanfare
};
// A phone's browser can vibrate by itself. Inside the app the WebView needs the app's permission:
// an app that has it says so in kwestoApp (an older app, without it, doesn't, and stays silent).
// Desktop Chromium has navigator.vibrate too but no motor, so a browser also needs a touch screen.
const canVibrate = typeof navigator.vibrate === "function" &&
  (APP ? APP.vibrate === true : navigator.maxTouchPoints > 0);

function buzz(kind) {
  if (canVibrate && prefs.vibrate) navigator.vibrate(BUZZ[kind]);
}

// The app's entries in the shape showChanges() wants, in the page's language (English if missing).
const appEntries = (list) => list.map((e) => ({ version: e.version, text: e.text?.[LANG] || e.text?.en || "", app: true }));

function drawAppVersion() {
  if (!APP) return "";
  const name = esc(`${t("version.app")} v${APP.version}`);
  // "About the app": the app shows its license, source code and libraries itself (its own screen).
  const about = ` · <button class="link" data-action="app-about">${t("version.app_about")}</button>`;
  return Array.isArray(APP.changes) && APP.changes.length
    ? `<p class="version"><button class="link" data-action="app-changes">${name}</button>${about}</p>`
    : `<p class="muted version">${name}${about}</p>`;
}

// ------------------------------------------------------------------ Imprint and privacy notice (legal.py)
// The admin writes them in ⚙; an empty one has no link. Anybody can read them, logged in or not.
const LEGAL_KINDS = ["imprint", "privacy"];
let legalShown = [];   // which ones are filled in: from /api/logged-in, for admins from load()
let legalTexts = null;   // admins only: both texts for the form in ⚙ (null = fetch them in the next load())

const legalLinks = () => legalShown.map((kind) =>
  // type="button": on the login page these sit inside the login form, and a plain button there
  // would submit it (the browser then complains about the empty name field first).
  `<button type="button" class="link" data-action="legal" data-kind="${kind}">${t("legal." + kind)}</button>`).join(" · ");

async function openLegal(kind) {
  try {
    const text = (await api("/api/legal")).texts[kind];
    if (!text) return;   // switched off in the meantime (or an old link)
    $("#legal-title").textContent = t("legal." + kind);
    $("#legal-body").innerHTML = markdown(text);   // safe: markdown() escapes every piece
    $("#legal-dialog").showModal();
    $("#legal-body").scrollTop = 0;
  } catch (e) { toast(e.message, "error"); }
}

// A shared link like https://…/#imprint opens the text right away. The address loses the #… when
// the popup closes: otherwise the same link tapped again would not count as a change and do nothing.
const openLegalFromLink = () => LEGAL_KINDS.includes(location.hash.slice(1)) && openLegal(location.hash.slice(1));
globalThis.addEventListener("hashchange", openLegalFromLink);
$("#legal-dialog").addEventListener("close", () => {
  if (location.hash) history.replaceState(null, "", location.pathname + location.search);
});

// ------------------------------------------------------------------ Jumps (/#go=…)
// A link like /#go=new&title=…&note=… opens one part of the page right away: the shortcuts of the
// installed web app (manifest) and of the Android app, and the app's "share to Kwesto".
// Behind the #, so a shared text never travels to the server or into its log.
// "new" only fills in the quest form: the player still taps "Create" (nothing is made by itself).
// "close" asks "close the day?" (the app's "all done" celebration): nothing happens without a yes.
// "hero" opens the hero page with the badges (the app's notification "new badge").
const JUMPS = ["new", "today", "battle", "close", "hero"];
// The Android app asks for this list: a server without it gets no shortcuts there.
globalThis.kwestoJumps = JUMPS;
let pendingJump = null;   // came before the login: done after the first draw()

function readJump() {
  if (!location.hash.startsWith("#go=")) return null;
  const p = new URLSearchParams(location.hash.slice(1));
  // Away with it: the same jump again (a second share) must count as a change of the address.
  history.replaceState(null, "", location.pathname + location.search);
  if (!JUMPS.includes(p.get("go"))) return null;
  return { go: p.get("go"), title: p.get("title") || "", note: p.get("note") || "" };
}

async function jump(j) {
  if (!j) return;
  if (!S) { pendingJump = j; return; }   // still on the login page
  if (j.go === "hero") {
    if (await leaveDrafts("hero")) openTab("hero");
    return;
  }
  if (!(await leaveDrafts("quests"))) return;   // typed text elsewhere: ask first, like a tab tap
  projectOpen = null;   // "today" means the quest list, not a project's own view
  drawQuests();
  openTab("quests");
  if (j.go === "battle") Battle.open();   // no battle waiting: it says so itself
  if (j.go === "close" && !S.closed) await closeDay();   // closed already: the list shows it
  if (j.go === "new") {
    openQuestForm(null);
    // Cut like the server does (TITLE_MAX, NOTE_MAX in game/knobs.py). Set after openQuestForm(), so the
    // shared text counts as unsaved: closing the form asks before it is lost.
    questForm.title.value = j.title.replace(/\s+/g, " ").trim().slice(0, 100);
    questForm.note.value = j.note.trim().slice(0, 2000);
  }
}
globalThis.addEventListener("hashchange", () => jump(readJump()));

// The button below the quest list and the jump #go=close: ask, settle today, then the battle.
async function closeDay() {
  if (await ask(t("confirm.close_day"))) {
    await run("/api/close-day");
    Battle.open();
  }
}

// Only for admins: both texts in Markdown, saved together.
function drawLegal() {
  const field = (kind) => `<h3>${t("legal." + kind)}</h3>
      <textarea name="${kind}" rows="6" maxlength="20000" aria-label="${t("legal." + kind)}">${esc(legalTexts?.[kind] || "")}</textarea>`;
  return `
    <div class="card">
      <h2>${t("settings.legal")}</h2>
      <form id="legal-form">
        ${field("imprint")}
        ${field("privacy")}
        <p class="muted">${t("settings.legal_hint")}</p>
        <button class="btn">${t("save")}</button>
      </form>
    </div>`;
}

// The pause days: a setting of the game (see drawSettings), not part of the chronicle.
function drawPause() {
  return `<div class="card">
      <h2>${t("pause.title")}</h2>
      <p class="muted">${t("pause.hint")}</p>
      <form id="pause-form" class="row"><input type="date" name="day" required style="flex:2"><button class="btn small">${t("pause.add")}</button></form>
      ${S.pauses.map((d) => `<div class="shop-row"><span class="title">${fmtDate(d)}</span><button class="x" data-action="pause-remove" data-id="${d}">✕</button></div>`).join("")}
    </div>`;
}

// ------------------------------------------------------------------ Statistics
// Its own address (/api/stats): a whole year of data is only fetched while this page is open.
let ST = null;               // last statistics from the server
let boardSort = "bosses";    // leaderboard column to sort by (tap a column title)
let reviewPeriod = "week";   // look-back shown: week, month, half_year or year

async function loadStats() {
  try {
    ST = await api("/api/stats");
    drawStats();
  } catch (e) { toast(e.message, "error"); }
}

function drawStats() {
  if (!ST) return;
  const l = ST.life, tot = ST.totals, st = ST.streak;
  const kpi = (value, label) => `<div class="kpi"><b>${value}</b><span>${label}</span></div>`;
  $("#page-stats").innerHTML = `
    <div class="card wide">
      <h2>${t("stats.activity")}</h2>
      ${drawHeatmap(ST.heatmap)}
      <p class="muted">${t("stats.activity_hint", { days: ST.heatmap.active_days, stars: ST.heatmap.stars })}</p>
    </div>
    <div class="card">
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
        ${kpi("🔥 " + st.now, t("stats.streak_now"))}
        ${kpi("🏆 " + st.best, t("stats.streak_best"))}
        ${kpi(t("stats.days", { n: l.alive_days }), t("stats.alive_since", { date: fmtDate(l.alive_since) }))}
        ${kpi(t("stats.days", { n: l.longest_alive_days }), t("stats.longest_life"))}
        ${kpi("💀 " + l.deaths, t("stats.deaths"))}
        ${kpi(ST.bosses.fled, t("stats.bosses_fled"))}
      </div>
      ${streakList("stats.streaks_dailies", st.dailies, "🔥")}
      ${streakList("stats.streaks_good", st.good_habits, "🔥")}
      ${streakList("stats.streaks_bad", st.bad_habits, "✨")}
    </div>
    ${drawReview(ST.reviews[reviewPeriod], kpi)}
    ${drawRhythm(ST.weeks, ST.weekdays)}
    ${drawLogbook("boss", ST.bosses.logbook)}
    ${drawLogbook("item", ST.items.logbook)}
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
        ${kpi("★ " + n.stars + delta("stars"), t("stats.stars_total"))}
        ${kpi(n.active_days + delta("active_days"), t("stats.active_days"))}
        ${kpi("👑 " + n.bosses + delta("bosses"), t("stats.bosses_defeated"))}
        ${kpi("💀 " + n.deaths + delta("deaths", -1), t("stats.deaths"))}
        ${kpi("🎁 " + n.items + delta("items"), t("stats.items_found"))}
      </div>
      ${n.best_day ? `<div class="shop-row"><span>${t("stats.best_day")}</span>
        <span>${fmtDate(n.best_day.day)} · ★ ${n.best_day.stars}</span></div>` : ""}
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
      <p class="muted">${wd.best === null ? t("stats.weekday_wait", { n: 3 })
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
    const tip = `${fmtDate(d.day)}: ${d.pause ? t("stats.pause_day") : t("stats.stars", { n: d.stars })}`;
    return `<i class="l${d.level}${d.pause ? " pause" : ""}${d.day === today ? " today" : ""}" title="${esc(tip)}"></i>`;
  }).join("");
  const legend = [0, 1, 2, 3, 4].map((n) => `<i class="l${n}"></i>`).join("");
  return `<div class="heat-scroll"><div class="heat-months" style="--weeks:${weeks.length}">${labels}</div>
      <div class="heat" style="--weeks:${weeks.length}">${cells}</div></div>
    <div class="heat-legend"><span>${t("stats.less")}</span>${legend}<span>${t("stats.more")}</span><i class="pause"></i><span>${t("stats.pause_day")}</span></div>`;
}

// Every color of a picture becomes black. Drawn this way (not with a CSS filter), a scheme with
// only a few tones (--px-tones) still turns it into one of its own tones.
const SILHOUETTE = Object.fromEntries(Object.keys(COLORS).map((char) => [char, "#000000"]));

// A logbook like a collector's album: found entries in colour with the day of the first find,
// the rest as a black silhouette with "???", so nothing is given away but the count.
function drawLogbook(kind, entries) {
  const found = entries.filter((e) => e.found).length;
  const name = (e) => kind === "boss" ? t("boss." + e.key) : itemName(e.key);
  const slots = entries.map((e) => e.found
    ? `<div class="slot ${e.rarity || ""}" title="${esc(t("stats.found_on", { date: fmtDate(e.found) }))}">
        ${sprite(e.image, 4)}<span>${esc(name(e))}</span>
        <small class="muted">${kind === "boss" ? t("stats.defeated_n", { n: e.defeated }) : t("stats.owned_n", { n: e.owned })}</small></div>`
    : `<div class="slot unknown">${sprite(e.image, 4, "silhouette", SILHOUETTE)}<span>???</span></div>`).join("");
  return `<div class="card wide">
      <h2>${t(kind === "boss" ? "stats.boss_log" : "stats.item_log")} <span class="muted">${found} / ${entries.length}</span></h2>
      <div class="grid">${slots}</div>
    </div>`;
}

// Only names and numbers of the others. Tap a column title to sort by it.
function drawBoard(rows) {
  const cols = [["level", "Lv"], ["streak", "🔥"], ["best_streak", "🏆"], ["bosses", "👹"], ["projects", "🏁"], ["rate", "%"]];
  const sorted = [...rows].sort((a, b) => (b[boardSort] ?? -1) - (a[boardSort] ?? -1) || a.name.localeCompare(b.name));
  const others = rows.filter((r) => !r.me).length;
  const head = cols.map(([key, label]) =>
    `<th><button class="sort ${key === boardSort ? "active" : ""}" data-action="board-sort" data-id="${key}" title="${t("stats.col_" + key)}">${label}</button></th>`).join("");
  // Moved from another server (r.since): the server counts only from that day; level = levels gained since.
  const moved = (r) => r.since ? ` <span title="${esc(t("stats.moved", { date: fmtDate(r.since) }))}">✈</span>` : "";
  const cell = (r, key) => key === "level" && r.since ? `+${r.level}` : r[key] ?? "–";
  const body = sorted.map((r, i) => `<tr class="${r.me ? "me" : ""}"><td>${i + 1}</td><td class="name">${esc(r.name)}${moved(r)}</td>
      ${cols.map(([key]) => `<td>${cell(r, key)}</td>`).join("")}</tr>`).join("");
  return `<div class="card wide">
      <h2>${t("stats.leaderboard")}</h2>
      ${others ? `<div class="board-scroll"><table class="board"><thead><tr><th>#</th><th>${t("stats.col_name")}</th>${head}</tr></thead>
        <tbody>${body}</tbody></table></div>` : `<p class="muted">${t("stats.board_alone")}</p>`}
      <p class="muted">${t(S.account.test_account ? "stats.board_test" : S.account.on_leaderboard ? "stats.board_hint" : "stats.board_hidden", { days: 30 })}</p>
    </div>`;
}

// The cards in groups, each with a heading. Order: what people change most often first
// (looks, then game rules), one-time things after (account, backup), tinkering and admin last.
// On a phone it's one long list from top to bottom. On wide screens the groups go row by row,
// left to right (1 2 / 3 4 / 5), so the two most important groups are both at the top.
// New settings get a card in the group they belong to.
function drawSettings() {
  const langButtons = Object.entries(LANGUAGES).map(([code, name]) =>
    `<label><input type="radio" name="lang" value="${code}" data-action="language" ${code === LANG ? "checked" : ""}><span>${name}</span></label>`).join("");
  // A whole group (heading and all its cards) in one box: one grid cell on wide screens.
  const group = (key, ...cards) =>
    `<div class="group"><h2 class="group-title">${t("settings.group_" + key)}</h2>${cards.join("")}</div>`;
  const admin = S.account.role !== "user";
  $("#page-settings").innerHTML = `
    ${group("display", drawDisplay(), `<div class="card">
      <h2>${t("settings.language")}</h2>
      <div class="choice">${langButtons}</div>
    </div>`)}
    ${group("game", drawGameSettings(), drawPause(), drawClock())}
    ${group("notifications", drawReminders())}
    ${group("account", `<div class="card">
      <h2>${t("settings.account")}</h2>
      <p>${esc(t("settings.logged_in_as", { name: S.account.name, role: t("role." + S.account.role) }))}</p>
      <label class="check-line"><input type="checkbox" data-action="leaderboard" ${S.account.test_account ? "disabled"
        : S.account.on_leaderboard ? "checked" : ""}>
        ${t("settings.leaderboard")}</label>
      ${S.account.test_account ? `<p class="muted">${t("settings.leaderboard_test")}</p>` : ""}
      <button class="btn grey" data-action="logout">${t("logout")}</button>
      <form id="password-form">
        <h3>${t("settings.change_password")}</h3>
        <input name="old" type="password" placeholder="${t("settings.old_password")}" required maxlength="256" autocomplete="current-password">
        <input name="new" type="password" placeholder="${t("settings.password_hint")}" required minlength="8" maxlength="256" autocomplete="new-password">
        <p class="muted">${t("settings.password_logout_hint")}</p>
        <button class="btn">${t("save")}</button>
      </form>
    </div>`, drawTotp(), drawSessions(), drawBackup())}
    ${group("extras", drawOwnCss(), drawHaToken())}
    ${admin ? group("admin", drawDev(), S.account.role === "admin" ? drawAccounts() + drawLegal() : "") : ""}
    <div class="wide">${drawVersion()}</div>`;
}

// Display settings: saved in the account (see loadPrefs).
function drawDisplay() {
  const done = DONE_MODES.map((m) => `<option value="${m}" ${m === prefs.done ? "selected" : ""}>${t("settings.done_" + m)}</option>`).join("");
  const weights = [1, 2, 3].map((w) =>
    `<label><input type="radio" name="pref-weight" value="${w}" data-pref="weight" ${w === prefs.weight ? "checked" : ""}><span>${t("weight." + w)}</span></label>`).join("");
  // 1 to 12 = game.PROJECT_MILESTONES_MAX, like the field in the quest form
  const milestones = Array.from({ length: 12 }, (_, i) => i + 1).map((n) =>
    `<option value="${n}" ${n === prefs.milestones ? "selected" : ""}>${n}</option>`).join("");
  const pages = PAGES.map((p) => `<option value="${p}" ${p === prefs.start ? "selected" : ""}>${t("tab." + p)}</option>`).join("");
  const fonts = FONT_SIZES.map((f) =>
    `<label><input type="radio" name="font" value="${f}" data-pref="font" ${f === prefs.font ? "checked" : ""}><span>${t("settings.font_" + f)}</span></label>`).join("");
  const themes = THEMES.map((m) => `<option value="${m}" ${m === prefs.theme ? "selected" : ""}>${t("settings.theme_" + m)}</option>`).join("");
  const barLooks = BARS.map((m) => `<option value="${m}" ${m === prefs.bars ? "selected" : ""}>${t("settings.bars_" + m)}</option>`).join("");
  // Each choice shows itself with today's date / 16:30, so no extra explanation is needed.
  const dates = DATE_LOOKS.map((m) => `<option value="${m}" ${m === prefs.date ? "selected" : ""}>${
    m === "auto" ? `${t("settings.date_auto")} (${fmtDate(S.today, m)})` : fmtDate(S.today, m)}</option>`).join("");
  const clocks = CLOCKS.map((c) => `<option value="${c}" ${c === prefs.clock ? "selected" : ""}>${fmtHour(16, "30", c)}</option>`).join("");
  return `
    <div class="card">
      <h2>${t("settings.display")}</h2>
      <label class="field-line">${t("settings.start_page")} <select data-pref="start">${pages}</select></label>
      <label class="field-line">${t("settings.theme")} <select data-pref="theme">${themes}</select></label>
      <label class="field-line">${t("settings.bars")} <select data-pref="bars">${barLooks}</select></label>
      <h3>${t("settings.font")}</h3>
      <div class="choice">${fonts}</div>
      <label class="check-line"><input type="checkbox" data-pref="calm" ${prefs.calm ? "checked" : ""}> ${t("settings.calm")}</label>
      ${canVibrate ? `<label class="check-line"><input type="checkbox" data-pref="vibrate" ${prefs.vibrate ? "checked" : ""}> ${t("settings.vibrate")}</label>` : ""}
      <h3>${t("settings.date_time")}</h3>
      <label class="field-line">${t("settings.date")} <select data-pref="date">${dates}</select></label>
      <label class="field-line">${t("settings.time")} <select data-pref="clock">${clocks}</select></label>
      <h3>${t("settings.lists")}</h3>
      <label class="field-line">${t("settings.done")} <select data-pref="done">${done}</select></label>
      <label class="check-line"><input type="checkbox" data-pref="confirm_delete" ${prefs.confirm_delete ? "checked" : ""}> ${t("settings.confirm_delete")}</label>
      <h3>${t("settings.weight")}</h3>
      <div class="choice">${weights}</div>
      <label class="field-line">${t("settings.milestones")} <select data-pref="milestones">${milestones}</select></label>
    </div>`;
}

// Own CSS: saved with a button, not while typing, so a half-written rule can't hide the box you type in.
// The switch (prefs.css) turns it off without losing the text. 20000 = accounts.CUSTOM_CSS_MAX.
function drawOwnCss() {
  return `
    <div class="card">
      <h2>${t("settings.custom_css")}</h2>
      <label class="check-line"><input type="checkbox" data-pref="css" ${prefs.css ? "checked" : ""}> ${t("settings.css_on")}</label>
      <textarea id="custom-css" class="code" rows="6" maxlength="20000" spellcheck="false" autocapitalize="none"
        placeholder=".card { border-radius: 8px; }">${esc(ownCss.text)}</textarea>
      <p class="muted">${t("settings.css_hint")}</p>
      <div class="dev-tools spread">
        <button class="btn" data-action="save-css">${t("settings.css_save")}</button>
        <button class="btn grey" data-action="css-guides">${t("settings.css_guides")}</button>
      </div>
    </div>`;
}

// Day change and time zone live in the account: the server's rules need them.
// A change that would skip or repeat a game day waits for the next one (clock_next):
// the lists then show the waiting values, and a line below says from when they count.
function drawClock() {
  const a = S.account;
  const next = a.clock_next ?? { day_change_hour: a.day_change_hour, timezone: a.timezone };
  const zoneName = (z) => z ? z.replaceAll("_", " ") : t("settings.timezone_server");
  const hours = [0, 1, 2, 3, 4, 5, 6].map((h) =>
    `<option value="${h}" ${h === next.day_change_hour ? "selected" : ""}>${fmtHour(h)}</option>`).join("");
  const device = Intl.DateTimeFormat().resolvedOptions().timeZone;   // offered in the list even if the server lacks it
  let zones = [];
  try { zones = Intl.supportedValuesOf("timeZone"); } catch { /* old browser: only the zones below */ }
  zones = [...new Set([device, a.timezone, next.timezone, ...zones].filter(Boolean))].sort();
  const options = `<option value="">${t("settings.timezone_server")}</option>` + zones.map((z) =>
    `<option value="${esc(z)}" ${z === next.timezone ? "selected" : ""}>${esc(zoneName(z))}</option>`).join("");
  const planned = a.clock_next
    ? `<p class="muted">${esc(t("settings.clock_planned", { hour: next.day_change_hour, zone: zoneName(next.timezone) }))}</p>` : "";
  return `
    <div class="card">
      <h2>${t("settings.clock")}</h2>
      <label class="field-line">${t("settings.day_change")} <select data-setting="day_change">${hours}</select></label>
      <p class="muted">${t("settings.day_change_hint")}</p>
      <label class="field-line">${t("settings.timezone")} <select data-setting="timezone">${options}</select></label>
      ${planned}
    </div>`;
}

// Backup: export the own game as a file, import one (replaces the whole game, asks for the password).
function drawBackup() {
  return `
    <div class="card">
      <h2>${t("settings.data")}</h2>
      <div class="dev-tools">
        <button class="btn grey" data-action="export" data-id="game">${t("settings.export_game")}</button>
        <button class="btn grey" data-action="export" data-id="all">${t("settings.export_all")}</button>
      </div>
      <form id="import-form">
        <h3>${t("settings.import")}</h3>
        <input name="file" type="file" accept=".json,application/json" required>
        <input name="password" type="password" placeholder="${t("settings.old_password")}" required maxlength="256" autocomplete="current-password">
        <p class="muted">${t("settings.import_hint")}</p>
        <button class="btn red">${t("settings.import")}</button>
      </form>
      <form id="delete-account-form" class="danger-zone">
        <h3>${t("settings.delete_account")}</h3>
        <input name="password" type="password" placeholder="${t("settings.old_password")}" required maxlength="256" autocomplete="current-password">
        <button class="btn red">${t("settings.delete_account")}</button>
      </form>
    </div>`;
}

// Deleting the own account: one question that says it's for good, with an export button for
// someone who only moves to another server. Afterwards nothing of the account stays in this
// browser either: no settings copy, no CSS copy (showLogin), no cookie (the server clears it).
async function deleteOwnAccount(form) {
  const exportFirst = { label: t("settings.export_all"), onClick: () => exportFile(true) };
  if (!(await ask(t("settings.delete_account_confirm", { name: S.account.name }),
    { level: "danger", extra: exportFirst }))) return;
  try {
    await api("/api/account/delete", { password: form.password.value });
  } catch (e) { toast(e.message, "error"); return; }
  try { localStorage.removeItem(PREFS_STORAGE); } catch { /* blocked: nothing kept anyway */ }
  showLogin();
  toast(t("settings.account_deleted"));
}

// The server sends the file as text; saved unchanged, so its signature still fits.
async function exportFile(withSettings) {
  try {
    const r = await api("/api/export", { settings: withSettings });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([r.text], { type: "application/json" }));
    link.download = r.name;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  } catch (e) { toast(e.message, "error"); }
}

// First the server reads the file and says what is in it (date, signature, unknown things),
// then the player decides, then the import.
async function importFile(form) {
  try {
    const text = await form.file.files[0].text();
    const facts = await api("/api/import/check", { text });
    const lines = [t("settings.import_confirm", { day: facts.day })];
    if (facts.settings) lines.push(t("settings.import_settings"));
    // What the server found out about the file, then what follows from it (same rule as backup.import_file):
    // a test account stays one / becomes one, otherwise trusted = in full, untrusted = leaderboard from today.
    const found = t("settings.import_from_" + facts.origin);
    if (facts.test && !S.account.test_account) lines.push(`${found} ${t("settings.import_test")}`);
    else if (S.account.test_account) lines.push(`${found} ${t("settings.import_full_test")}`);
    else lines.push(`${found} ${t(facts.trusted ? "settings.import_full" : "settings.import_ranked")}`);
    if (facts.newer) lines.push(t("settings.import_newer"));
    if (facts.unknown.length) lines.push(t("settings.import_unknown", { list: facts.unknown.join(", ") }));
    if (!(await ask(lines.join("\n\n"), { level: "danger" }))) return;
    if (await run("/api/import", { text, password: form.password.value })) form.reset();
  } catch (e) { toast(e.message, "error"); }
}

// Difficulty and battle deadline live in the account too. A new difficulty only counts from
// tomorrow (the server decides), so the card shows what is planned next to today's level.
// The Android app's notifications: one switch per kind (accounts.PREFS remind_*), in the same groups as
// the app's notification channels. They live in the account, so a browser shows them too, but only the
// app sends. "Advanced" (sound, importance …) is Android's own channel screen: only an app that can open it.
const REMIND_GROUPS = {
  day: ["remind_evening", "remind_hour", "remind_daily", "remind_morning", "remind_morning_hour"],
  battle: ["remind_battle", "remind_result", "remind_hp", "remind_badge"],
  deadlines: ["remind_due", "remind_overdue", "remind_week_goal"],
  review: ["remind_review", "remind_sticky", "remind_promote"],
};
// Shown only if the app says it can do it (kwestoApp.promote: Android 16's highlighted notifications).
const REMIND_APP_ONLY = { remind_promote: "promote" };
const REMIND_HOURS = { remind_hour: [18, 19, 20, 21, 22, 23], remind_morning_hour: [6, 7, 8, 9, 10, 11] };   // accounts.PREFS

function drawReminders() {
  const line = (key) => REMIND_HOURS[key]
    ? `<label class="field-line">${t("settings." + key)} <select data-pref="${key}">${
      REMIND_HOURS[key].map((h) => option(h, fmtHour(h), h === prefs[key])).join("")}</select></label>`
    : `<label class="check-line"><input type="checkbox" data-pref="${key}" ${prefs[key] ? "checked" : ""}> ${t("settings." + key)}</label>`;
  const shown = (key) => !REMIND_APP_ONLY[key] || APP?.[REMIND_APP_ONLY[key]] === true;
  const groups = Object.entries(REMIND_GROUPS).map(([name, keys]) =>
    `<h3>${t("settings.remind_group_" + name)}</h3>${keys.filter(shown).map(line).join("")}`).join("");
  return `
    <div class="card">
      <h2>${t("settings.reminders")}</h2>
      ${APP?.reminders ? "" : `<p class="muted">${t("settings.reminders_app_only")}</p>`}
      ${groups}
      ${APP?.reminders ? `<button class="btn grey" data-action="app-notifications">${t("settings.remind_advanced")}</button>` : ""}
    </div>`;
}

function drawGameSettings() {
  const levels = ["easy", "normal", "hard", "hardcore"].map((d) =>
    `<option value="${d}" ${d === S.difficulty_tomorrow ? "selected" : ""}>${t("difficulty." + d)}</option>`).join("");
  const hours = Array.from({ length: 16 }, (_, i) => i + 8).map((h) =>
    `<option value="${h}" ${h === S.account.battle_deadline_hour ? "selected" : ""}>${fmtHour(h)}</option>`).join("");
  const starts = [0, 6].map((d) =>   // 0 = Monday, 6 = Sunday, like Python's weekday()
    `<option value="${d}" ${d === (S.week_start_next ?? S.week_start) ? "selected" : ""}>${weekdayName(d === 0 ? 1 : 7)}</option>`).join("");
  const startPlanned = S.week_start_next !== null
    ? `<p class="muted">${t("settings.week_start_planned", { date: fmtDate(S.week_start_from), weekday: weekdayName(S.week_start_next === 0 ? 1 : 7) })}</p>` : "";
  const planned = S.difficulty_tomorrow !== S.difficulty
    ? `<p class="muted">${t("settings.difficulty_planned", { now: t("difficulty." + S.difficulty), next: t("difficulty." + S.difficulty_tomorrow) })}</p>` : "";
  return `
    <div class="card">
      <h2>${t("settings.game")}</h2>
      <label class="field-line">${t("settings.difficulty")} <select data-setting="difficulty">${levels}</select></label>
      ${planned}
      <p class="muted">${t("settings.difficulty_hint")}</p>
      <label class="field-line">${t("settings.battle_deadline")} <select data-setting="battle_deadline">${hours}</select></label>
      <p class="muted">${t("settings.battle_deadline_hint")}</p>
      <label class="field-line">${t("settings.week_start")} <select data-setting="week_start">${starts}</select></label>
      ${startPlanned}
      <p class="muted">${t("settings.week_start_hint")}</p>
    </div>`;
}

// The own logins, one per device (server: sessions.py). Their own address (/api/sessions):
// only fetched while ⚙ is open. Afterwards only this card is drawn again, not the whole page.
let devices = null;   // last list from the server, null = not fetched yet

async function loadSessions() {
  try {
    devices = (await api("/api/sessions")).sessions;
    const card = $("#sessions-card");
    if (card) card.outerHTML = drawSessions();
  } catch (e) { toast(e.message, "error"); }
}

// Before the list has arrived (or if it couldn't be fetched) the Home Assistant row still shows:
// it comes from the account, so its 🗑 always works.
function drawSessions() {
  const when = (iso) => iso ? `${fmtDate(iso)} ${fmtTime(iso)}` : "–";
  const rows = (devices ?? []).map((s) => `<div class="shop-row session">
      <span class="title">${esc(s.name || s.device || t("settings.session_unknown"))}
        ${s.current ? `<span class="badge here">${t("settings.session_this")}</span>` : ""}
        <small class="muted">${esc(t("settings.session_seen", { when: when(s.last_seen) }))}</small></span>
      <button class="btn small" data-action="session-rename" data-id="${s.id}" title="${t("settings.session_rename")}">✏️</button>
      ${s.current ? "" : `<button class="btn small red" data-action="session-end" data-id="${s.id}" title="${t("settings.session_end")}">🚪</button>`}
    </div>`).join("") + drawHaDevice(when);
  const others = (devices ?? []).some((s) => !s.current);
  return `
    <div class="card" id="sessions-card">
      <h2>${t("settings.sessions")}</h2>
      ${rows}
      ${others ? `<form id="sessions-form">
        <input name="password" type="password" placeholder="${t("settings.old_password")}" required maxlength="256" autocomplete="current-password">
        <button class="btn red">${t("settings.sessions_end_others")}</button>
      </form>` : ""}
    </div>`;
}

// The own Home Assistant token as one more "device" in the list: it is a way into the game too.
// Not a session (HA sends the token, no cookie), so it comes from the account, not from /api/sessions.
// "Used" is stored as "2026-12-10 20:00"; with a "T" it reads like the other times.
function drawHaDevice(when) {
  const a = S.account;
  if (!a.ha_token) return "";
  const used = a.ha_token_used ? t("settings.ha_used", { when: when(a.ha_token_used.replace(" ", "T")) })
    : t("settings.ha_never_used");
  return `<div class="shop-row session">
      <span class="title">🏠 ${t("settings.ha")} <small class="muted">${esc(used)}</small></span>
      <button class="btn small red" data-action="ha-token-delete" title="${t("settings.ha_delete")}">🗑</button>
    </div>`;
}

// Home Assistant token of the own account: make or renew it. The server only knows its hash, so the
// token itself is shown once, right after it was made. Whether there is one, when HA last used it
// and deleting it: in the list of logged-in devices (drawHaDevice).
function drawHaToken() {
  const a = S.account;
  return `
    <div class="card">
      <h2>${t("settings.ha")}</h2>
      ${a.ha_token ? "" : `<p>${t("settings.ha_none")}</p>`}
      <form id="ha-token-form">
        <input name="password" type="password" placeholder="${t("settings.old_password")}" required maxlength="256" autocomplete="current-password">
        ${a.totp ? codeInput() : ""}
        <p class="muted">${t(a.ha_token ? "settings.ha_renew_hint" : "settings.ha_hint")}</p>
        <button class="btn">${t(a.ha_token ? "settings.ha_renew" : "settings.ha_create")}</button>
      </form>
    </div>`;
}

// Two-factor login (server: totp.py): off → password → QR code and first code → on, with recovery
// codes shown once. totpSetup/totpCodes live outside S, so a redraw after any click keeps them.
let totpSetup = null;   // { secret, uri, qr } while setting up
let totpCodes = null;   // recovery codes right after they were made

// With two-factor login on, lasting changes (switch it off, new recovery codes, HA token) also need a
// code from the app (or a recovery code), like the login. maxlength 40 = totp.CODE_MAX.
const codeInput = () =>
  `<input name="code" placeholder="${t("login.code")}" required maxlength="40" autocomplete="one-time-code" autocapitalize="none">`;

// A QR code as SVG, from the server's rows of "1" (dark) and "0" (light), with the quiet zone around it.
function qrSvg(rows) {
  const size = rows.length;
  let path = "";
  rows.forEach((row, y) => [...row].forEach((c, x) => { if (c === "1") path += `M${x} ${y}h1v1h-1z`; }));
  return `<svg class="qr" viewBox="-4 -4 ${size + 8} ${size + 8}" shape-rendering="crispEdges" role="img"
      aria-label="${t("settings.totp_qr")}"><rect x="-4" y="-4" width="${size + 8}" height="${size + 8}" fill="#fff"/>
      <path d="${path}" fill="#000"/></svg>`;
}

function drawTotp() {
  const a = S.account;
  let body;
  if (totpCodes) {
    body = `
      <p>${t("settings.totp_codes_hint")}</p>
      <pre class="recovery-codes">${totpCodes.map(esc).join("\n")}</pre>
      <div class="dev-tools">
        <button type="button" class="btn small grey" data-action="totp-copy">${t("settings.totp_copy")}</button>
        <button type="button" class="btn small" data-action="totp-codes-done">${t("settings.totp_codes_done")}</button>
      </div>`;
  } else if (a.totp) {
    body = `
      <p>✅ ${t("settings.totp_is_on")} <span class="muted">${t("settings.totp_left", { count: a.totp_recovery_left })}</span></p>
      <form id="totp-form">
        <input name="password" type="password" placeholder="${t("settings.old_password")}" required maxlength="256" autocomplete="current-password">
        ${codeInput()}
        <div class="dev-tools">
          <button type="button" class="btn small grey" data-action="totp-recovery">${t("settings.totp_new_codes")}</button>
          <button type="button" class="btn small red" data-action="totp-off">${t("settings.totp_off")}</button>
        </div>
      </form>`;
  } else if (totpSetup) {
    const grouped = totpSetup.secret.match(/.{1,4}/g).join(" ");
    body = `
      <p>${t("settings.totp_scan")}</p>
      ${qrSvg(totpSetup.qr)}
      <p class="muted">${t("settings.totp_manual")}<br><code class="totp-secret">${esc(grouped)}</code></p>
      <p><a href="${esc(totpSetup.uri)}">${t("settings.totp_open_app")}</a></p>
      <form id="totp-enable-form">
        <input name="code" placeholder="${t("login.code")}" required maxlength="10" inputmode="numeric" autocomplete="one-time-code">
        <div class="dev-tools">
          <button class="btn">${t("settings.totp_enable")}</button>
          <button type="button" class="btn grey" data-action="totp-cancel">${t("cancel")}</button>
        </div>
      </form>`;
  } else {
    body = `
      <p class="muted">${t("settings.totp_hint")}</p>
      <form id="totp-setup-form">
        <input name="password" type="password" placeholder="${t("settings.old_password")}" required maxlength="256" autocomplete="current-password">
        <button class="btn">${t("settings.totp_setup")}</button>
      </form>`;
  }
  return `<div class="card" id="totp-card"><h2>${t("settings.totp")}</h2>${body}</div>`;
}

// Only for testers and admins. Before switching on: a warning and one button.
// After: the tools. Each button sends its tool (and step) to /api/dev/<tool>; the server decides.
function drawDev() {
  if (!S.dev) {
    return `
    <div class="card">
      <h2>${t("settings.dev")}</h2>
      <p class="muted">${t("settings.dev_hint")}</p>
      <button class="btn grey" data-action="dev-enable">${t("settings.dev_enable")}</button>
    </div>`;
  }
  const tool = (name, label, step = "") =>
    `<button class="btn small" data-action="dev" data-id="${name}" data-step="${step}">${t(label)}</button>`;
  const items = S.dev.items.map((k) => `<option value="${k}">${esc(itemName(k))}</option>`).join("");
  return `
    <div class="card">
      <h2>${t("settings.dev")}</h2>
      <p>${t("settings.dev_time", { date: fmtDate(S.dev.now), time: fmtTime(S.dev.now) })}</p>
      <div class="dev-tools">${tool("level", "dev.level")}${tool("gold", "dev.gold")}${tool("heal", "dev.heal")}</div>
      <div class="dev-tools"><select id="dev-item">${items}</select>${tool("item", "dev.item")}</div>
      <div class="dev-tools">${tool("time", "dev.hour", "hour")}${tool("time", "dev.day", "day")}${tool("time", "dev.day_change", "day_change")}</div>
      <p class="muted">${t("dev.time_hint")}</p>
      <button class="btn red" data-action="dev-reset">${t("dev.reset")}</button>
    </div>`;
}

// Only for admins: all accounts (role, new password, delete) and a form for a new one.
// The server refuses what is not allowed (e.g. the last admin), the app only shows its message.
function accountRow(a) {
  const roles = ["user", "tester", "admin"].map((r) =>
    `<option value="${r}" ${r === a.role ? "selected" : ""}>${t("role." + r)}</option>`).join("");
  const test = (a.test_account ? `<span class="badge test">TEST</span>` : "")
    + (a.totp ? ` <span class="badge here" title="${t("settings.totp")}">2FA</span>` : "");
  const seen = a.last_active ? t("settings.account_seen", { when: `${fmtDate(a.last_active)} ${fmtTime(a.last_active)}` })
    : t("settings.account_never_seen");
  return `<div class="shop-row session">
      <span class="title">${esc(a.name)} ${test} <small class="muted">${esc(seen)}</small></span>
      <select data-role="${a.id}" aria-label="${t("settings.role")}">${roles}</select>
      <button class="btn small" data-action="account-password" data-id="${a.id}" title="${t("settings.reset_password")}">🔑</button>
      ${a.totp ? `<button class="btn small grey" data-action="account-totp-off" data-id="${a.id}" title="${t("settings.totp_admin_off")}">🔓</button>` : ""}
      <button class="btn small red" data-action="account-delete" data-id="${a.id}" title="${t("settings.delete_account")}">🗑</button>
    </div>`;
}

function drawAccounts() {
  const roles = ["user", "tester", "admin"].map((r) =>
    `<label><input type="radio" name="role" value="${r}" ${r === "user" ? "checked" : ""}><span>${t("role." + r)}</span></label>`).join("");
  return `
    <div class="card">
      <h2>${t("settings.accounts")}</h2>
      <p class="muted">${t("settings.admin_hint")}</p>
      ${(S.accounts || []).map(accountRow).join("")}
      <h3>${t("settings.signup")}</h3>
      <label class="check-line"><input type="checkbox" data-signup ${S.signup ? "checked" : ""}> ${t("settings.signup_on")}</label>
      <p class="muted">${t("settings.signup_hint")}</p>
      <h3>${t("settings.new_account")}</h3>
      <form id="account-form">
        <input name="username" placeholder="${t("login.name")}" required maxlength="30" pattern="[A-Za-z0-9_.\\-]+" autocomplete="off">
        <input name="password" type="password" placeholder="${t("settings.password_hint")}" required minlength="8" maxlength="256" autocomplete="new-password">
        <div class="choice">${roles}</div>
        <button class="btn">${t("create")}</button>
      </form>
    </div>`;
}

// ------------------------------------------------------------------ Login
let signupOpen = false;   // from /api/logged-in: the admin lets anybody create an account

function showLogin() {
  $("#app").hidden = true;
  $("#battle").hidden = true;
  $("#login").hidden = false;
  showSignup(false, false);
  showCodeStep(false);
  totpSetup = totpCodes = null;   // never shown to the next person who logs in on this browser
  $("#login-signup").hidden = !signupOpen;
  $("#login-legal").innerHTML = legalLinks();
  $("#signup-form .signup-legal").innerHTML = legalLinks();
  // The login page always stays usable, and the next person on this browser doesn't get your CSS.
  applyOwnCss("", false);
  try { localStorage.removeItem(CSS_STORAGE); } catch { /* blocked: nothing kept anyway */ }
}

// With two-factor login the server answers the right password with "error.code_required": then the
// code field shows, and the next try sends name, password and code together.
$("#login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const form = e.target;
  const asking = !$("#login-code").hidden;
  try {
    const r = await api("/api/login", { name: form.username.value, password: form.password.value,
      ...(asking ? { code: form.code.value } : {}) });
    form.reset();
    showCodeStep(false);
    if (r.recovery_left !== undefined) toast(t("login.recovery_used", { count: r.recovery_left }));
    await load();
  } catch (err) {
    if (err.key === "error.code_required") return showCodeStep(true);
    toast(err.message, "error");
    if (asking) form.code.select();
  }
});

function showCodeStep(on, recovery = false) {
  const form = $("#login-form");
  $("#login-code").hidden = !on;
  form.code.required = on;
  form.code.inputMode = recovery ? "text" : "numeric";
  form.code.placeholder = t(recovery ? "login.recovery_code" : "login.code");
  form.username.readOnly = form.password.readOnly = on;   // the code belongs to this name and password
  if (on) { form.code.value = ""; form.code.focus(); }
}

// The login card or, with open sign-up, the card for a new account in its place.
function showSignup(on, focus = true) {
  $("#login-form").hidden = on;
  $("#signup-form").hidden = !on;
  if (focus) (on ? $("#signup-form") : $("#login-form")).username.focus();
}

$("#signup-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const form = e.target;
  if (form.password.value !== form.repeat.value) return toast(t("error.passwords_differ"), "error");
  try {
    await api("/api/signup", { name: form.username.value, password: form.password.value });
    form.reset();
    await load();
  } catch (err) {
    toast(err.message, "error");
    if (err.key === "error.signup_closed") {   // switched off meanwhile: back to the login
      signupOpen = false;
      showLogin();
    }
  }
});

// ------------------------------------------------------------------ New quest
const dialog = $("#new-quest");
const questForm = $("#quest-form");

// Weekday numbers (1 = Monday … 7 = Sunday) in the order the account's week runs.
function weekOrder() {
  return S?.week_start === 6 ? [7, 1, 2, 3, 4, 5, 6] : [1, 2, 3, 4, 5, 6, 7];
}

// Create the buttons for weekdays, days of the month and months, with names in the current language.
let rhythmWeekStart;   // the week start the weekday buttons were built for
function buildRhythmButtons() {
  rhythmWeekStart = S?.week_start;
  const box = (value, label, checked) =>
    `<label><input type="checkbox" value="${value}" ${checked ? "checked" : ""}><span>${label}</span></label>`;
  $("#weekdays").innerHTML = weekOrder().map((n) => box(n, weekdayName(n), n <= 5)).join("");
  $("#month-days").innerHTML = Array.from({ length: 31 }, (_, i) => box(i + 1, i + 1, i === 0)).join("");
  $("#months").innerHTML = Array.from({ length: 12 }, (_, i) => box(i + 1, monthName(i + 1), true)).join("");
}

const checked = (sel) => [...document.querySelectorAll(sel + " input:checked")].map((c) => c.value);

// Builds a cron-style rhythm from the buttons: "day month weekday" (see app/rhythm.py).
function expressionFromButtons(mode = questForm.rmode.value) {
  if (mode === "week") {
    const days = checked("#weekdays");
    return "* * " + (days.length === 7 || !days.length ? "*" : days.join(","));
  }
  if (mode === "month") {
    const days = checked("#month-days"), months = checked("#months");
    return `${days.join(",") || "1"} ${months.length === 12 || !months.length ? "*" : months.join(",")} *`;
  }
  if (mode === "interval") {
    // The anchor (first date) is part of the text: a new daily counts from its start, an edit from
    // the chosen next date. The server checks the number and the date.
    const anchor = editId ? questForm.next.value || changeFrom() : startValue();
    return `every ${questForm.every.value || 2} ${anchor}`;
  }
  if (mode === "advanced") return questForm.expression.value.trim();
  return "* * *";
}

// Date sums in UTC: then a day is always 24 hours (no daylight saving switch in between).
function addDays(iso, n) {
  const d = new Date(iso + "T12:00:00Z");
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}
const daysBetween = (from, to) => Math.round((new Date(to + "T12:00:00Z") - new Date(from + "T12:00:00Z")) / 864e5);
const tomorrow = () => addDays(S.today, 1);

// An edit counts from tomorrow, a daily that starts later from its start (the server does the same).
const changeFrom = () => editStart > tomorrow() ? editStart : tomorrow();

// "every n" counted from `anchor`: the first date from changeFrom() on (what the edit form shows as "next date").
function nextIntervalDate(anchor, n) {
  const gap = daysBetween(anchor, changeFrom());
  return gap <= 0 ? anchor : addDays(anchor, Math.ceil(gap / n) * n);
}
function startValue() {
  if (editId) return changeFrom();   // changes count from there, so preview from there
  const m = questForm.startmode.value;
  return m === "tomorrow" ? tomorrow() : m === "date" ? questForm.start.value || S.today : S.today;
}

let lastMode = "daily", previewTimer = null;
let editId = null;   // id of the quest being edited, null = new quest
let editStart = "";  // its start date ("" = none), see changeFrom()
let planOf = null;   // habit id when the form makes a new plan for it
let planMode = false;   // the form shows a habit's plan (new or existing): title and weight are the habit's
let taskOf = null;      // project id when the form makes a new task for it
let taskMode = false;   // the form shows a project's task (new or existing): a to-do without a date
let workOf = null;      // project when the form makes its "keep working on" daily
let copyMode = false;   // the form makes a copy of a quest (see startCopy): kind and good/bad stay hidden

// A text from i18n.js that changes with the form's mode. data-i18n remembers the key,
// so a change of language translates it too.
function setKey(el, key) {
  el.dataset.i18n = key;
  el.textContent = t(key);
}

// One form for both: new quest (q = null) or editing q. Editing keeps the kind and
// the start date, and fills in the planned values if there are any (they win tomorrow).
// With `habit` it makes a new plan for that habit: a daily that shows and counts as the habit.
// With `work` the "keep working on" daily of that project: like a plan, title and weight are the project's.
// A quest's own reminder (only the Android app sends it; game.clean_reminder checks it).
// remindWish = the "how early" the player picked: shortened while a project has short sections,
// back again when they grow (more days, fewer milestones) while the form is open.
let remindWish = null;
questForm.remind_before.addEventListener("change", (e) => {
  remindWish = e.target.value === "" ? null : Number(e.target.value);
});
// The same for a project's number of milestones (see milestonesMax)
let milestonesWish = 1;
questForm.milestones.addEventListener("change", (e) => {
  milestonesWish = Math.min(12, Math.max(1, Number(e.target.value) || 1));
});
const REMIND_STEP = 15;   // minutes, like game.REMIND_TIME_STEP
const REMIND_BEFORE = [0, 1, 2, 4, 24, 48, 72, 168];   // hours, like game.REMIND_BEFORE_HOURS
const option = (value, label, selected) => `<option value="${value}" ${selected ? "selected" : ""}>${esc(label)}</option>`;

// "No time", then every 15 minutes of one game day, starting at the day change: a time before it is the
// night of the same day, so the list runs in the order the day really goes (04:00 … 03:45).
function remindTimeOptions(selected) {
  const pad = (n) => String(n).padStart(2, "0");
  return option("", t("remind.no_time"), !selected) + Array.from({ length: 24 * 60 / REMIND_STEP }, (_, i) => {
    const minutes = (S.day_change_hour * 60 + i * REMIND_STEP) % (24 * 60);
    const h = Math.floor(minutes / 60), m = pad(minutes % 60);
    return option(`${pad(h)}:${m}`, fmtHour(h, m), `${pad(h)}:${m}` === selected);
  }).join("");
}

// "Off", then how early: 0 = at the evening hour of that day, hours, days, a week; only up to `max`.
// A choice above it shows as the longest one left.
function remindBeforeOptions(selected, max = 168) {
  const label = (h) => h === 0 ? t("remind.at_evening", { hour: prefs.remind_hour })
    : h === 1 ? t("remind.hour") : h < 24 ? t("remind.hours", { n: h })
    : h === 24 ? t("remind.day") : h === 168 ? t("remind.week") : t("remind.days", { n: h / 24 });
  const allowed = REMIND_BEFORE.filter((h) => h <= max);
  const chosen = selected == null ? null : Math.min(selected, max);
  return option("", t("remind.off"), chosen == null) + allowed.map((h) => option(h, label(h), h === chosen)).join("");
}

// The form mirrors two limits of the server, so it only offers what fits (the server checks again):
// - at most one milestone a day (game.milestones_max)
// - a project's reminder comes less than its shortest section before each check, so they never
//   overlap (game.remind_before_max; without pause days, which move a check: the server shortens it there).
// The days count from the plan's start; a project that gets its first deadline starts today.
const planStartOf = (q) => q && q.due ? q.plan_start || q.created_day : S.today;
const milestonesMax = (q, due) => due ? Math.min(12, Math.max(1, daysBetween(planStartOf(q), due))) : 12;

function remindBeforeMax(q, due, n) {
  if (!due) return 168;
  const total = Math.max(0, daysBetween(planStartOf(q), due));
  const days = [0];
  for (let k = 1; k <= n; k++) {
    const day = Math.floor(total * k / n);
    if ((day > 0 || k === n) && day !== days.at(-1)) days.push(day);   // checks on one day merge
  }
  const gaps = days.slice(1).map((d, i) => d - days[i]);
  const shortest = Math.max(1, gaps.length ? Math.min(...gaps) : 1);   // a deadline today: one day
  return Math.max(...REMIND_BEFORE.filter((h) => h < shortest * 24));
}

function openQuestForm(q, habit = null, project = null, work = null) {
  const f = questForm;
  editId = q ? q.id : null;
  editStart = q?.start_day || "";
  planOf = habit ? habit.id : null;
  workOf = work ? work.id : null;
  const working = !!work || !!(q && isWork(q));
  planMode = !!habit || !!(q && q.habit_id) || working;
  taskOf = project;
  taskMode = !!project || !!(q && q.project_id && q.kind === "todo");
  copyMode = false;
  setKey($("#quest-form-title"), habit ? "plan.title" : work ? "work.new" : q ? "edit.title" : "new.title");
  setKey($("#plan-hint"), working ? "work.hint" : "plan.hint");
  setKey($("#quest-form-ok"), q ? "save" : "create");
  setKey($("#edit-hint"), q && q.kind === "project" ? "edit.hint_project" : "edit.hint");
  $("#edit-hint").hidden = !q;
  $("#start-fields").hidden = !!q;
  $("#quest-delete").hidden = !q;   // deleting only makes sense for an existing quest
  // The id, for checking off from Home Assistant: only if HA can play this game, and only for
  // what HA can check off (not habits, projects, "keep working on").
  const idTag = $("#quest-id");
  idTag.hidden = !(q && S.account.ha_linked && q.kind !== "habit" && q.kind !== "project" && !working);
  idTag.textContent = q ? t("edit.quest_id", { id: q.id }) : "";
  idTag.title = q ? t("edit.quest_id_tip", { id: q.id }) : "";
  // A project would need its tasks and deadline copied too; a plan or "keep working on" exists only once.
  $("#quest-duplicate").hidden = !q || q.kind === "project" || planMode;
  f.querySelectorAll("[name=kind], [name=bad]").forEach((r) => (r.disabled = !!q || planMode));   // kind and good/bad stay
  f.querySelectorAll("[name=weight]").forEach((r) => (r.disabled = planMode));
  $("#weight-choice").hidden = planMode;   // the plan's weight is the habit's
  f.title.disabled = planMode;
  $("#kind-choice").hidden = !!q || planMode || taskMode;   // kind (and good/bad) stay fixed: no need to show them
  $("#plan-hint").hidden = !planMode;
  $("#quest-plan").hidden = !(q && q.kind === "habit" && !q.bad && !q.has_plan);
  // Only open to-dos and tasks can move (see game.move_quest). Options via textContent: titles are user text.
  const movable = !!q && q.kind === "todo" && !q.done;
  $("#move-field").hidden = !movable;
  if (movable) {
    const targets = S.quests.filter((p) => p.kind === "project" && (!p.done || p.id === q.project_id));
    f.move.replaceChildren(...[{ id: "", title: t("new.no_project") }, ...targets].map((p) => {
      const o = document.createElement("option");
      o.value = p.id;
      o.textContent = p.title;
      return o;
    }));
    f.move.value = q.project_id || "";
  }
  if (habit || work) {
    f.title.value = work ? questTitle({ kind: "daily", project_id: work.id, title: work.title }) : habit.title;
    f.kind.value = "daily";
    f.weight.value = String((habit || work).weight);
    f.due.value = "";
  } else if (q) {
    const p = q.pending || {};
    const rhythm = p.rhythm ?? q.rhythm;
    f.title.value = questTitle(q);
    f.kind.value = q.kind;
    f.bad.value = q.bad ? "1" : "0";
    f.weight.value = String(p.weight ?? q.weight);
    f.due.value = ("due" in p ? p.due : q.due) || "";
    f.week_goal.value = String(("week_goal" in p ? p.week_goal : q.week_goal) || 0);
    f.milestones.value = String(q.milestones || 1);
    f.note.value = q.note || "";
    // Plain "every day" and "every X days" go back to their buttons, anything else is shown as text.
    const every = /^every (\d+) (\S+)$/.exec(rhythm);
    f.rmode.value = lastMode = rhythm === "* * *" ? "daily" : every ? "interval" : "advanced";
    f.expression.value = rhythm;
    f.next.value = every ? nextIntervalDate(every[2], Number(every[1])) : "";
    if (every) f.every.value = every[1];
  } else {
    f.title.value = "";
    if (taskMode) f.kind.value = "todo";
    f.weight.value = String(prefs.weight);   // a new quest starts with the weight chosen in ⚙
    f.due.value = "";
    f.week_goal.value = "0";
    f.milestones.value = String(prefs.milestones);   // like the weight: the number chosen in ⚙
    f.note.value = "";
  }
  // Reminders change right away like the note, so the saved values (not pending ones) go in.
  const own = q && !habit && !work ? q : null;
  f.remind_on.checked = !!own?.remind_on;
  f.remind_time.innerHTML = remindTimeOptions(own?.remind_time);
  remindWish = own?.remind_before ?? null;   // filled into its list by updateForm, which knows the limit
  milestonesWish = Number(f.milestones.value) || 1;
  formItems = q ? q.checklist.map(({ id, text }) => ({ id, text })) : [];
  $("#checklist-new").value = "";
  clearCourse();
  drawChecklistEdit();
  updateForm();
  // The hourglass only for a project with a deadline and one in the bag; the server checks the rest.
  questForm.hourglass.checked = false;
  $("#hourglass-field").hidden = !(q && q.kind === "project" && q.due && !q.done_day
                                   && S.inventory.some((i) => i.item === "hourglass"));
  // A note field dragged bigger last time starts small again (and so does the form, see below)
  f.note.style.width = f.note.style.height = dialog.style.width = "";
  showSheet(dialog);
  f.title.focus();
  markSaved(f);   // filled in: anything different from now on is unsaved (see DRAFTS)
}

// "Duplicate" in the edit form: the same form becomes a new quest with q's values, so every rule of
// creating a quest holds (add_quest on the server). `values` = form fields and checklist as they were
// typed (saved just before), otherwise q's saved values. A task stays in its project, the checklist
// loses its ticks, the streak and done days stay behind: the copy starts like a new quest.
function startCopy(q, values = null) {
  const f = questForm;
  openQuestForm(q);
  if (values) {
    setFields(f, values.fields);
    formItems = values.items;
    remindWish = f.remind_before.value === "" ? null : Number(f.remind_before.value);
    milestonesWish = Number(f.milestones.value) || 1;
  }
  const moving = !$("#move-field").hidden;   // read before hiding it: the project chosen in the form
  taskOf = q.kind === "todo" ? (moving ? Number(f.move.value) || null : q.project_id) : null;
  taskMode = !!taskOf;
  editId = null;
  copyMode = true;
  formItems = formItems.map(({ text }) => ({ text }));   // no ids: new items, not the original's
  if (f.due.value && f.due.value < S.today) f.due.value = "";   // an overdue original: a new quest can't be due in the past
  setKey($("#quest-form-title"), "copy.title");
  setKey($("#quest-form-ok"), "create");
  for (const id of ["#quest-id", "#edit-hint", "#quest-delete", "#quest-duplicate", "#quest-plan", "#move-field", "#hourglass-field"]) {
    $(id).hidden = true;
  }
  $("#start-fields").hidden = false;
  f.startmode.value = "today";   // like a new quest
  drawChecklistEdit();
  updateForm();
  f.title.focus();
  f.title.select();   // most copies get a new name
  markSaved(f);
}

function updateForm() {
  const f = questForm;
  const daily = f.kind.value === "daily", habit = f.kind.value === "habit", project = f.kind.value === "project";
  $("#daily-fields").hidden = !daily;
  const intoProject = !$("#move-field").hidden && !!f.move.value;   // a task has no date of its own
  $("#due-field").hidden = daily || habit || taskMode || intoProject;
  // How early to remind: only with a date to count from, for a project shorter than its sections.
  // A daily notifies only with a time of its own.
  $("#remind-before-field").hidden = $("#due-field").hidden || !f.due.value;
  const edited = S.quests.find((q) => q.id === editId);
  if (project) {   // fewer milestones while the deadline is close, the wished number again when it moves away
    f.milestones.max = milestonesMax(edited, f.due.value);
    f.milestones.value = String(Math.min(milestonesWish, Number(f.milestones.max)));
  }
  const max = project ? remindBeforeMax(edited, f.due.value, Number(f.milestones.value)) : 168;
  f.remind_before.innerHTML = remindBeforeOptions(remindWish, max);
  f.remind_on.disabled = !f.remind_time.value;
  $("#deadline-hint").hidden = !(project && editId);   // only when there is a deadline to move
  $("#milestones-field").hidden = !project;
  $("#course-fields").hidden = !project || !!editId || copyMode;   // only a new project gets lessons
  $("#habit-fields").hidden = !habit || !!editId || copyMode;
  // Good habits have a weekly goal (days), bad ones a weekly limit (free taps): one field, two meanings
  const bad = f.bad.value === "1";
  $("#goal-field").hidden = !habit;
  $("#goal-good").hidden = bad;
  $("#goal-bad").hidden = !bad;
  f.week_goal.max = bad ? "20" : "6";
  $("#checklist-fields").hidden = habit || planMode || project;   // a habit is a single tap; a project's steps are its tasks
  const mode = f.rmode.value;
  // Switching to "advanced": take over the rhythm chosen so far as text
  if (mode === "advanced" && lastMode !== "advanced") f.expression.value = expressionFromButtons(lastMode);
  lastMode = mode;
  $("#weekdays").hidden = mode !== "week";
  $("#monthly").hidden = mode !== "month";
  $("#interval").hidden = mode !== "interval";
  $("#next-field").hidden = !editId;   // a new daily counts from its start date
  // Disabled fields are skipped by the browser's check: a hidden wrong number must not block saving.
  f.every.disabled = mode !== "interval";
  f.next.disabled = mode !== "interval" || !editId;
  if (mode === "interval" && editId) {
    // The next date lies within one step from changeFrom() (the server checks this too)
    f.next.min = changeFrom();
    f.next.max = addDays(changeFrom(), Math.max(1, Number(f.every.value) || 2) - 1);
    if (!f.next.value) f.next.value = changeFrom();
  }
  $("#advanced").hidden = mode !== "advanced";
  f.start.hidden = f.startmode.value !== "date";
  if (daily) {
    clearTimeout(previewTimer);
    previewTimer = setTimeout(preview, 250);
  }
}

// Asks the server when the daily is due the next few times.
async function preview() {
  const el = $("#rhythm-preview");
  try {
    const r = await api("/api/rhythm", { expression: expressionFromButtons(), start: startValue() });
    el.classList.toggle("error", !r.valid);
    el.textContent = r.valid
      ? `${rhythmText(r.parts)} · ${t("preview.next", { dates: r.upcoming.map(fmtDate).join(", ") || t("preview.none") })}`
      : t(r.error, r.params);
  } catch { el.textContent = ""; }
}

questForm.addEventListener("change", updateForm);
// Ctrl+B / Ctrl+I / Ctrl+K in the note, as in most editors (⌘ on a Mac)
questForm.note.addEventListener("keydown", (e) => {
  const kind = (e.ctrlKey || e.metaKey) && { b: "bold", i: "italic", k: "link" }[e.key.toLowerCase()];
  if (kind) { e.preventDefault(); mdTool(questForm.note, kind); }
});
// Dragging the note field wider takes the whole form along, up to the screen's width.
// A ResizeObserver calls back whenever the field's size changes. The browser writes the dragged
// size into field.style, so an empty style.width means: not dragged, nothing to do.
new ResizeObserver(() => {
  const field = questForm.note;
  if (!dialog.open || !field.style.width) return;
  const s = getComputedStyle(questForm);   // what the form adds left and right of the field
  const frame = ["paddingLeft", "paddingRight", "borderLeftWidth", "borderRightWidth"].reduce((sum, k) => sum + parseFloat(s[k]), 0);
  dialog.style.width = `min(94vw, max(420px, ${field.offsetWidth + frame}px))`;
}).observe(questForm.note);
questForm.addEventListener("input", (e) => { if (["expression", "every"].includes(e.target.name)) updateForm(); });
questForm.addEventListener("submit", (e) => {
  e.preventDefault();
  saveQuest();
});
// Also called by "save all" (see DRAFTS): true when the server took it and the form closed.
async function saveQuest() {
  const f = questForm;
  if (!f.reportValidity()) return false;   // "save all" skips the browser's own check of the submit button
  const daily = f.kind.value === "daily", project = f.kind.value === "project";
  const dated = (f.kind.value === "todo" && !taskMode) || project;
  addFormItem();   // text still typed in the "add" field counts too
  const values = {
    checklist: f.kind.value === "habit" || planMode || project ? null : formItems,
    title: f.title.value, weight: Number(f.weight.value),
    rhythm: daily ? expressionFromButtons() : null,
    due: dated ? f.due.value || null : null,
    week_goal: f.kind.value === "habit" ? Number(f.week_goal.value) : null,
    milestones: project ? Number(f.milestones.value) : null,
    note: f.note.value,   // "" removes the note
    // The time stands on its own (shown on the card); the notification needs one
    remind_time: daily ? f.remind_time.value || null : null,
    remind_on: daily && !!f.remind_time.value && f.remind_on.checked,
    remind_before: dated && !$("#remind-before-field").hidden && f.remind_before.value !== "" ? Number(f.remind_before.value) : null,
  };
  if (editId && !$("#move-field").hidden) values.project_id = Number(f.move.value) || null;
  if (editId && project && f.hourglass.checked) values.hourglass = true;
  const lessons = !editId && project && !$("#course-fields").hidden ? chosenLessons() : [];
  if (lessons.length) {   // a project with one task per lesson, all at once (server.api_course_create)
    const r = await run("/api/course/create", { ...values, url: course.url, lessons });
    if (r) { toast(t("course.created", { n: r.tasks })); dialog.close(); f.title.value = ""; f.due.value = ""; clearCourse(); }
    return !!r;
  }
  const r = editId
    ? await run(`/api/quests/${editId}/edit`, values)
    : await run("/api/quests", { ...values, kind: f.kind.value, start: daily ? startValue() : null,
                                 bad: f.bad.value === "1", habit_id: planOf, project_id: taskOf, work_of: workOf });
  if (r) { dialog.close(); f.title.value = ""; f.due.value = ""; }
  return !!r;
}

// ------------------------------------------------------------------ Project from a course
// In the form of a new project: the server fetches the course page and lists its lessons
// (courses.py), the player picks and renames them here, and saving makes one task per lesson.
// Stars come suggested by the lesson's length; without one the project's stars count.
// When the page shows no lessons, a pasted list (one lesson per line) does the same.
let course = null;   // { url, lessons: [{ title, url, minutes, weight, on }] } or null
const chosenLessons = () => (course?.lessons || []).filter((l) => l.on)
  .map(({ title, url, weight }) => ({ title, url, weight }));

function clearCourse() {
  course = null;
  questForm.course_url.value = "";
  questForm.course_text.value = "";
  $("#course-paste").hidden = true;
  $("#course-status").textContent = "";
  drawCourse();
}

async function loadCourse() {
  const field = questForm.course_url;
  if (!field.value.trim() || !field.reportValidity()) return field.focus();
  $("#course-status").textContent = t("course.loading");
  try {
    const found = await api("/api/course/preview", { url: field.value.trim() });
    const stars = Number(questForm.weight.value);
    course = { url: found.url, lessons: found.lessons.map((l) => ({ ...l, weight: l.weight ?? stars, on: true })) };
    if (!questForm.title.value.trim()) questForm.title.value = found.title;
    $("#course-paste").hidden = true;
    drawCourse();
  } catch (err) {   // nothing found or not reachable: offer the list to paste instead
    course = null;
    drawCourse();
    $("#course-status").textContent = err.message;
    $("#course-paste").hidden = false;
  }
}

// One lesson per line. "1. Title", "- Title" and a link in the line are understood.
function pasteCourse() {
  const stars = Number(questForm.weight.value);
  const lessons = questForm.course_text.value.split("\n").map((line) => {
    const url = (/https?:\/\/[^\s<>"']+/.exec(line) || [null])[0];
    const title = line.replace(url || "", "").replace(/^\s*(?:[-*•]|\d{1,3}[.):])\s*/, "").trim().slice(0, 100);
    return { title, url, minutes: null, weight: stars, on: true };
  }).filter((l) => l.title).slice(0, 100);   // 100 = courses.LESSONS_MAX
  if (!lessons.length) return questForm.course_text.focus();
  course = { url: questForm.course_url.value.trim() || null, lessons };
  $("#course-paste").hidden = true;
  drawCourse();
}

function courseStatus() {
  if (course) $("#course-status").textContent = t("course.found", { chosen: chosenLessons().length, n: course.lessons.length });
}

// Inputs via value/textContent-safe esc(): lesson titles come from someone else's page.
function drawCourse() {
  const box = $("#course-lessons");
  if (!course) { box.innerHTML = ""; return; }
  const weights = (w) => [1, 2, 3].map((n) => `<option value="${n}" ${n === w ? "selected" : ""}>${"★".repeat(n)}</option>`).join("");
  box.innerHTML = `
    <div class="row course-tools">
      <button type="button" class="btn small grey" data-action="course-all" data-on="1">${t("course.all")}</button>
      <button type="button" class="btn small grey" data-action="course-all" data-on="">${t("course.none")}</button>
      <button type="button" class="btn small grey" data-action="course-clear">${t("course.clear")}</button>
    </div>
    <ol class="lessons">${course.lessons.map((l, i) => `
      <li class="lesson ${l.on ? "" : "off"}">
        <input type="checkbox" data-lesson="${i}" data-field="on" ${l.on ? "checked" : ""} aria-label="${esc(l.title)}">
        <input class="lesson-title" data-lesson="${i}" data-field="title" value="${esc(l.title)}" maxlength="100">
        <span class="lesson-meta">
          <select data-lesson="${i}" data-field="weight" aria-label="${t("course.stars")}">${weights(l.weight)}</select>
          ${l.minutes ? `<span class="muted">${t("course.minutes", { n: l.minutes })}</span>` : ""}
          ${l.url ? `<a href="${esc(l.url)}" target="_blank" rel="noopener noreferrer" title="${esc(l.url)}">🔗</a>` : ""}
        </span>
      </li>`).join("")}
    </ol>`;
  courseStatus();
}

// Typing a title, ticking a lesson or changing its stars: keep it in `course`, no redraw (the cursor stays).
$("#course-lessons").addEventListener("input", (e) => {
  const i = e.target.dataset.lesson;
  if (i === undefined || !course) return;
  const lesson = course.lessons[Number(i)];
  const field = e.target.dataset.field;
  lesson[field] = field === "on" ? e.target.checked : field === "weight" ? Number(e.target.value) : e.target.value;
  if (field === "on") e.target.closest(".lesson").classList.toggle("off", !lesson.on);
  courseStatus();
});
// Enter in the address field loads the lessons instead of creating the project
questForm.course_url.addEventListener("keydown", (e) => {
  if (e.key === "Enter") { e.preventDefault(); loadCourse(); }
});

// ------------------------------------------------------------------ Forms in shop and chronicle
// The drafts' saves (see DRAFTS) return true when the server took them: "save all" goes on only then.
// "function", not "const": DRAFTS at the top of the file needs them before this line is reached.
function saveReward() {
  const f = $("#reward-form");
  if (!f.reportValidity()) return false;   // as above: "save all" doesn't go through the browser's check
  return saveDraft(f, () => run("/api/rewards", { title: f.title.value, price: Number(f.price.value) }));
}

function saveOwnCss() {   // load() afterwards puts the new CSS on (takePrefs)
  return saveDraft($("#custom-css"), async () => {
    const r = await run("/api/settings", { custom_css: $("#custom-css").value });
    if (r) toast(t("settings.css_saved"));
    return r;
  });
}

// Not run(): the stored copy may only be dropped after a successful save, so a failed one
// never redraws the form empty (saving that would delete both texts).
function saveLegal() {
  const f = $("#legal-form");
  return saveDraft(f, async () => {
    try {
      await api("/api/legal", { imprint: f.imprint.value, privacy: f.privacy.value });
      legalTexts = null;   // load() fetches the cleaned texts and the links again
      await load();
      toast(t("settings.legal_saved"));
      return true;
    } catch (err) { toast(err.message, "error"); }
  });
}

// The archive's search field emptied (also with its ✕): the whole archive again, without Enter.
document.addEventListener("input", (e) => {
  if (e.target.id === "archive-q" && !e.target.value && AR.words) archiveFilter(AR.show, "");
});

document.addEventListener("submit", async (e) => {
  if (e.target.id === "archive-search") {   // the server searches, so only on Enter or 🔍, not per key
    e.preventDefault();
    archiveFilter(AR.show, e.target.q.value.trim());
  }
  if (e.target.id === "reward-form") {
    e.preventDefault();
    await saveReward();
  }
  if (e.target.id === "pause-form") {
    e.preventDefault();
    await run("/api/pauses", { day: e.target.day.value, on: true });
  }
  if (e.target.id === "account-form") {
    e.preventDefault();
    const f = e.target;
    const confirm = await adminPassword();
    if (confirm && await run("/api/accounts", { name: f.username.value, password: f.password.value, role: f.role.value, ...confirm })) {
      toast(t("settings.account_created"));
    }
  }
  if (e.target.id === "totp-setup-form") {
    e.preventDefault();
    try {
      totpSetup = await api("/api/totp/setup", { password: e.target.password.value });
      draw();
    } catch (err) { toast(err.message, "error"); }
  }
  if (e.target.id === "totp-enable-form") {
    e.preventDefault();
    const r = await run("/api/totp/enable", { code: e.target.code.value });
    if (r) {
      totpSetup = null;
      totpCodes = r.recovery;
      draw();
      toast(t("settings.totp_on_now"));
    }
  }
  if (e.target.id === "ha-token-form") {
    e.preventDefault();
    const r = await run("/api/ha-token", { password: e.target.password.value, code: e.target.code?.value });
    if (r) await ask(t("settings.ha_show"), { level: "info", value: r.token, maxLength: 100 });
  }
  if (e.target.id === "import-form") {
    e.preventDefault();
    await importFile(e.target);
  }
  if (e.target.id === "delete-account-form") {
    e.preventDefault();
    await deleteOwnAccount(e.target);
  }
  if (e.target.id === "legal-form") {
    e.preventDefault();
    await saveLegal();
  }
  if (e.target.id === "password-form") {
    e.preventDefault();
    if (await run("/api/password", { old: e.target.old.value, new: e.target.new.value })) {
      toast(t("settings.password_changed"));
      loadSessions();   // the other devices are gone from the list now
    }
  }
  if (e.target.id === "sessions-form") {
    e.preventDefault();
    const r = await run("/api/sessions/others/delete", { password: e.target.password.value });
    if (r) {
      toast(t("settings.sessions_ended", { count: r.count }));
      loadSessions();
    }
  }
});

// Role dropdown in the account list: sent as soon as it changes.
document.addEventListener("change", async (e) => {
  const el = e.target;
  if (el.dataset.pref) {   // display settings (see savePref)
    // Form fields always give text: a number setting (weight) goes back to the account as a number.
    const value = el.type === "checkbox" ? el.checked : el.value;
    savePref(el.dataset.pref, typeof prefs[el.dataset.pref] === "number" ? Number(value) : value);
    return;
  }
  if (el.dataset.setting) {   // game and clock settings; refused = show the old value again
    const numbers = ["day_change", "battle_deadline", "week_start"];   // hours and weekdays go as numbers
    const value = numbers.includes(el.dataset.setting) ? Number(el.value) : el.value;
    if (!(await run("/api/settings", { [el.dataset.setting]: value }))) draw();
    return;
  }
  if ("signup" in el.dataset) {   // open sign-up on/off: asks for the admin's password like account changes
    const confirm = await adminPassword(t(el.checked ? "prompt.signup_on" : "prompt.signup_off"));
    if (!confirm || !(await run("/api/accounts/signup", { open: el.checked, ...confirm }))) draw();
    return;
  }
  const id = el.dataset.role;
  if (!id) return;
  const confirm = await adminPassword(t("prompt.admin_role", { name: byId(S.accounts, id).name }));
  // Cancelled or refused: show the old role again
  if (!confirm || !(await run(`/api/accounts/${id}/role`, { role: e.target.value, ...confirm }))) draw();
});

// ------------------------------------------------------------------ Clicks
document.addEventListener("click", async (e) => {
  const tab = e.target.closest("#tabs button[data-page]");   // not ☰: it only opens the menu (popovertarget)
  if (tab) {
    if (await leaveDrafts(tab.dataset.page)) openTab(tab.dataset.page);   // unsaved fields ask first
    return;
  }
  const el = e.target.closest("[data-action]");
  if (!el || el.disabled) return;
  const id = el.dataset.id;
  switch (el.dataset.action) {
    case "new": openQuestForm(null); break;
    case "export": await exportFile(id === "all"); break;
    case "save-css": await saveOwnCss(); break;
    case "css-guides":   // popup: guide for people (in German too) / prompt for an AI
      $("#css-guides a").href = LANG === "de" ? "/custom-css.de.html" : "/custom-css.html";
      $("#css-guides").showModal();
      break;
    case "close-css-guides": $("#css-guides").close(); break;   // the guide link: it still opens its page
    case "copy-css-guide":   // the guide (static/custom-css.md) with a ready prompt, to paste into an AI chat
      $("#css-guides").close();
      try {
        await navigator.clipboard.writeText(await (await fetch("/custom-css.md")).text());
        toast(t("settings.css_ai_copied"));
      } catch {   // the clipboard needs HTTPS (or localhost) and permission: show the file instead
        open("/custom-css.md", "_blank");
      }
      break;
    case "edit": openQuestForm(byId(S.quests, id)); break;
    case "plan-habit": openQuestForm(null, byId(S.quests, editId)); break;
    case "open-project": projectOpen = Number(id); drawQuests(); scrollTo(0, 0); break;
    case "close-project": projectOpen = null; drawQuests(); break;
    case "new-task": openQuestForm(null, null, projectOpen); break;
    case "new-work": openQuestForm(null, null, null, byId(S.quests, projectOpen)); break;
    case "close-dialog": dialog.close(); break;
    case "check": {
      // An open checklist: ask before ticking everything at once.
      const q = byId(S.quests, id);
      const done = listDone(q), total = q.checklist.length;
      if (!q.done && done < total && !(await ask(t("confirm.check_all", { done, total }), { level: "info" }))) break;
      await run(`/api/quests/${id}/check`);
      break;
    }
    case "tap": await run(`/api/quests/${id}/tap`); break;
    case "untap": await run(`/api/quests/${id}/tap`, { undo: true }); break;
    case "checklist": checklistId = Number(id); drawChecklist(); showSheet($("#checklist-dialog")); break;
    case "close-checklist": $("#checklist-dialog").close(); break;
    case "note": openNote(byId(S.quests, Number(id))); break;
    case "close-note": $("#note-dialog").close(); break;
    case "search": openSearch(); break;
    case "search-go": await goToQuest(id); break;
    case "close-search": $("#search-dialog").close(); break;
    case "week": await openWeek(); break;
    case "close-week": $("#week-dialog").close(); break;
    case "archive-open": await openArchived(Number(id)); break;
    case "archive-copy": copyArchived(); break;
    case "archive-purge": await purgeArchived(); break;
    case "archive-show": archiveFilter(id, AR.words); break;
    case "archive-more": await loadArchive(true); break;
    case "close-archive": $("#archive-dialog").close(); break;
    case "changes": openChanges(); break;
    case "signup-show": showSignup(true); break;
    case "signup-back": showSignup(false); break;
    case "app-changes": showChanges(t("version.app_title"), appEntries(APP.changes)); break;
    case "app-about": tellApp({ type: "app-about" }); break;
    case "app-notifications": tellApp({ type: "app-notifications" }); break;   // the app opens Android's channel screen
    case "legal": openLegal(el.dataset.kind); break;
    case "md": mdTool(questForm.note, el.dataset.md); break;
    case "item-check": await run(`/api/checklist/${id}/check`); drawChecklist(); break;
    case "checklist-add": addFormItem(); break;
    case "list-sort": openListMenu(el, "sort"); break;
    case "list-filter": openListMenu(el, "filter"); break;
    case "list-sort-pick": {   // another order, or the same one again: turned round
      const v = listView(listMenu.name);
      setListView(listMenu.name, { ...v, sort: el.dataset.sort, rev: el.dataset.sort === v.sort && !v.rev });
      break;
    }
    case "list-reset": setListView(listMenu.name, { ...listView(listMenu.name), stars: [1, 2, 3], today: false, only: [] }); break;
    case "course-load": await loadCourse(); break;
    case "course-paste": pasteCourse(); break;
    case "course-clear": clearCourse(); break;
    case "course-all": course.lessons.forEach((l) => (l.on = !!el.dataset.on)); drawCourse(); break;
    case "checklist-remove": formItems.splice(Number(id), 1); drawChecklistEdit(); break;
    case "duplicate-quest": {   // unsaved changes ask first: save them (and copy them), or copy what is saved
      const q = byId(S.quests, editId);
      if (!isDirty(questForm)) { startCopy(q); break; }
      const typed = { fields: fieldValues(questForm), items: formItems.map(({ text }) => ({ text })) };
      const answer = await askUnsaved([questTitle(q)]);
      if (answer === "discard") startCopy(q);
      else if (answer === "save" && await saveQuest()) startCopy(q, typed);
      break;
    }
    case "delete-quest": {   // the red button in the edit form
      // A project takes its tasks and its daily with it: that deserves its own question.
      const question = byId(S.quests, editId)?.kind === "project" ? "confirm.delete_project" : "confirm.delete";
      if ((!prefs.confirm_delete || await ask(t(question))) && await run(`/api/quests/${editId}/delete`)) dialog.close();
      break;
    }
    case "close-day": await closeDay(); break;
    case "battle": Battle.open(); break;
    case "select-item": selectedItem = Number(id); drawHero(); break;
    case "select-badge": selectedBadge = id; drawHero(); break;
    case "share-badge": {   // the app draws the picture itself (its own copy of the seals) and opens Android's share sheet
      const b = S.achievements.earned.find((e) => e.key === selectedBadge);
      if (b) tellApp({ type: "share-badge", key: b.key, step: b.step, tier: b.tier, day: b.day });
      break;
    }
    case "equip": await run(`/api/items/${id}/equip`); break;
    case "use": selectedItem = null; await run(`/api/items/${id}/use`); break;
    case "shop-buy": if (await run(`/api/shop/${id}/buy`)) toast(t("shop.bought")); break;
    case "reward-buy": if (await run(`/api/rewards/${id}/buy`)) toast(t("shop.treat")); break;
    case "reward-delete": await run(`/api/rewards/${id}/delete`); break;
    case "pause-remove": await run("/api/pauses", { day: id, on: false }); break;
    case "pet-name": {
      const name = await ask(t("prompt.pet_name"), { level: "info", value: petName(S.pet) });
      if (name) await run("/api/pet/name", { name });
      break;
    }
    case "dev-enable":
      if (await ask(t("confirm.dev_enable"), { level: "danger" })) await run("/api/dev/enable");
      break;
    case "dev": await run(`/api/dev/${id}`, { step: el.dataset.step, item: $("#dev-item").value }); break;
    case "account-password": {
      const name = byId(S.accounts, id).name;
      const password = await ask(t("prompt.new_password", { name }), { level: "info", value: "", maxLength: 256 });
      const confirm = password && await adminPassword();
      if (confirm && await run(`/api/accounts/${id}/password`, { password, ...confirm })) toast(t("settings.password_changed"));
      break;
    }
    case "account-totp-off": {
      const confirm = await adminPassword(t("prompt.totp_admin_off", { name: byId(S.accounts, id).name }), "danger");
      if (confirm && await run(`/api/accounts/${id}/totp/delete`, confirm)) toast(t("settings.totp_off_done"));
      break;
    }
    case "totp-cancel": totpSetup = null; draw(); break;
    case "totp-codes-done": totpCodes = null; draw(); break;
    case "totp-copy":
      try {
        await navigator.clipboard.writeText(totpCodes.join("\n"));
        toast(t("settings.totp_copied"));
      } catch { toast(t("settings.totp_copy_failed"), "error"); }
      break;
    case "totp-recovery": case "totp-off": {
      const form = $("#totp-form");
      if (!form.reportValidity()) break;
      const action = el.dataset.action;
      if (action === "totp-off" && !(await ask(t("confirm.totp_off"), { level: "danger" }))) break;
      const r = await run(action === "totp-off" ? "/api/totp/delete" : "/api/totp/recovery",
        { password: form.password.value, code: form.code.value });
      if (r && r.recovery) { totpCodes = r.recovery; draw(); }
      if (r && action === "totp-off") toast(t("settings.totp_off_done"));
      break;
    }
    case "login-recovery": showCodeStep(true, true); break;
    case "login-code-back":   // another name, or a typo in the password: back to both fields
      showCodeStep(false);
      $("#login-form").password.value = "";
      $("#login-form").password.focus();
      break;
    case "account-delete": {   // one popup: the warning and the admin's password together
      const confirm = await adminPassword(t("confirm.delete_account", { name: byId(S.accounts, id).name }), "danger");
      if (confirm) await run(`/api/accounts/${id}/delete`, confirm);
      break;
    }
    case "dev-reset":
      if (await ask(t("confirm.dev_reset"), { level: "danger" })) await run("/api/dev/reset");
      break;
    case "session-rename": {
      const s = byId(devices, id);
      const name = await ask(t("prompt.session_name", { device: s.device || t("settings.session_unknown") }),
        { level: "info", value: s.name || s.device, maxLength: 40 });   // 40 = sessions.NAME_MAX
      // Empty = no own name: the guessed one shows again (the server stores NULL).
      if (name !== null && await run(`/api/sessions/${id}/name`, { name })) loadSessions();
      break;
    }
    case "session-end": {
      const s = byId(devices, id);
      if (await ask(t("confirm.session_end", { device: s.name || s.device || t("settings.session_unknown") }))) {
        if (await run(`/api/sessions/${id}/delete`)) loadSessions();
      }
      break;
    }
    case "ha-token-delete":
      if (await ask(t("confirm.ha_token_delete"), { level: "danger" })) await run("/api/ha-token/delete");
      break;
    case "logout":
      if (!(await leaveDrafts(null))) break;
      await api("/api/logout", {});
      showLogin();
      break;
    case "rail": savePref("rail", !prefs.rail); break;   // fold/unfold the sidebar, remembered in the account
    case "board-sort": boardSort = id; drawStats(); break;
    case "review-period": reviewPeriod = id; drawStats(); break;
    case "leaderboard":   // the checkbox in the settings: show me on the others' leaderboard
      await run("/api/settings", { leaderboard: el.checked });
      break;
    case "language":
      // Fixed texts are swapped by setLanguage(); the rest is drawn again in the new language.
      setLanguage(el.value);
      buildRhythmButtons();
      draw();
      // Also save it in the account. No reload needed, the page already shows the new language.
      api("/api/settings", { language: el.value }).catch((err) => toast(err.message, "error"));
      break;
  }
});

// ------------------------------------------------------------------ Start
applyPrefs();
translatePage();
buildRhythmButtons();
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js");
// "toggle" doesn't bubble up, so it is caught on the way down (true = capture).
document.addEventListener("toggle", (e) => { if (e.target.classList?.contains("done-fold")) doneOpen = e.target.open; }, true);
document.addEventListener("visibilitychange", () => { if (!document.hidden && S) load().catch(() => {}); });

api("/api/logged-in").then((r) => {
  $("#login-version").textContent = versionName(r.version);
  legalShown = r.legal || [];
  signupOpen = r.signup === true;
  sourceUrl = typeof r.source === "string" && /^https?:\/\//.test(r.source) ? r.source : "";
  $("#login-license").innerHTML = licenseNote();
  openLegalFromLink();   // opened with /#imprint or /#privacy
  pendingJump = readJump();   // opened with /#go=…: after the login (or right after load())
  return r.logged_in ? load() : showLogin();
}).catch(() => toast(t("error.server_unreachable"), "error"));
