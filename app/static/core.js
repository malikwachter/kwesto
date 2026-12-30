// Kwesto – the interface, the first page script: what every page needs. Fetches the state from the server
// (/api/state) and draws it: draw() calls the draw functions of every page.
// The interface is split into classic scripts by page or area, loaded in the order of index.html
// (app.js last; the list with what each file does is in docs/development.md).
// They share one global scope: a name from one file works in the others. Code that runs while a
// file loads may only use names of files above it; functions run later, when all are loaded.
// All visible texts come from i18n.js via t("key").

const $ = (sel) => document.querySelector(sel);
let S = null;          // last state from the server
// deno-lint-ignore prefer-const -- changed in another file (lint sees one file at a time)
let logouts = 0;       // counted by showLogin(): an answer still on its way then belongs to nobody any more
// deno-lint-ignore prefer-const -- changed in another file (lint sees one file at a time)
let selectedItem = null;
// deno-lint-ignore prefer-const -- changed in another file (lint sees one file at a time)
let selectedBadge = null;   // key of the seal tapped on the hero page

// ------------------------------------------------------------------ Server
// Did Kwesto itself answer? Every answer of the server carries X-Kwesto (end_headers in server.py). Without it the answer
// comes from a reverse proxy: while Kwesto restarts, that sends an error page of its own (502, sometimes 404), which
// means the same as no network. JSON counts too, in case a proxy lets no unknown header through. A proxy's other refusals
// (413: the file is too big for it) say nothing about Kwesto being gone. Same rule in sw.js.
const fromKwesto = (response) => response.headers.has("X-Kwesto")
  || !(response.status >= 502 && response.status <= 504) && (response.headers.get("Content-Type") || "").startsWith("application/json");
const noServer = (response) => !fromKwesto(response) && (response.ok || response.status === 404 || response.status >= 500);

// Every action carries an id. If no answer comes, nobody knows whether it counted: the same action again gets the same
// id, and the server gives its first answer again instead of buying or creating twice (once.py).
const unanswered = new Map();   // the action (address and data) -> its id
const newId = () => [...crypto.getRandomValues(new Uint8Array(16))].map((n) => n.toString(16).padStart(2, "0")).join("");   // randomUUID needs https
// Once the page shows what really happened, the same action again is meant as a new one. Not while the form that sent it
// is still open: there "save" again would create the quest twice.
const TAPPED = /\/(tap|buy|use|sell|turn)$|^\/api\/(encounters|festival)/;
const formOpen = (path) => path === "/api/rewards" ? !!$("#reward-form")?.title.value : !!$("dialog[open]");   // the only form outside a popup
const forgetSeen = () => unanswered.forEach((_, action) => {
  const path = action.split(" ")[0];
  if (TAPPED.test(path) || !formOpen(path)) unanswered.delete(action);
});

// A server that is switched off often gives no answer at all, and the browser waits for minutes. A request is over after
// this time; an action sent again has the same id. Reading a course page or a backup may take longer.
const ANSWER_MS = 20000, SLOW = /^\/api\/(course|import|export)/;
// Tells the service worker that the page shows live data already: it must not get an old answer only because a new one is slow
const WAIT = { "X-Kwesto-Wait": "1" };

async function api(path, data) {
  const body = JSON.stringify(data), action = path + " " + body, id = unanswered.get(action) ?? newId();
  const signal = !S || SLOW.test(path) || body?.length > 1e5 ? undefined : AbortSignal.timeout?.(ANSWER_MS);
  const options = data === undefined ? { signal, headers: S && !storedAt ? WAIT : {} } : {
    method: "POST", headers: { "Content-Type": "application/json", "X-Kwesto-Once": id }, body, signal,
  };
  // A TypeError, like fetch's own, is the sign for "no answer" (checkQuest in quests.js)
  const lost = () => {
    if (data !== undefined && body.length < 1e5) unanswered.set(action, id);   // not a whole backup file
    if (S) showOffline(S.now_at);
    return Object.assign(new TypeError(t("error.server_unreachable")), { lost: true });
  };
  const response = await fetch(path, options).catch(() => null);
  if (!response || noServer(response)) throw lost();
  if (data === undefined) storedAt = Number(response.headers.get("X-Kwesto-Stored")) || null;
  const json = await response.json().catch(() => {
    if (response.ok) throw lost();   // it broke off in the middle
    return {};
  });
  unanswered.delete(action);
  if (!storedAt && (path === "/api/state" || path === "/api/battle")) forgetSeen();
  if (response.status === 401 && fromKwesto(response) && !path.startsWith("/api/login")) {
    forgetStored();
    showLogin();
    throw new Error(t("error.login_required"));
  }
  if (!response.ok) {
    const error = new Error(json.error ? t(json.error, json.params) : t("error.http", { status: response.status }));
    error.key = json.error;   // for the few places that react to one error in particular
    throw error;
  }
  return json;
}

// When the last GET answer was stored by the service worker (ms since 1970), null for a live one.
let storedAt = null;

// The page shows stored data (no network), or an answer didn't come: a slim bar over the header says so and since when,
// in the look of the Android app's bar. Inside the app that bar shows already, so the page leaves it out.
// Meanwhile the page looks for the server by itself (the app does that, too).
const LOOK_AGAIN_MS = 15000;
let lookTimer = null;
function lookForServer() {
  clearTimeout(lookTimer);
  lookTimer = setTimeout(async () => {
    // A hidden page loads anyway when it comes back (visibilitychange in app.js)
    const answer = document.hidden ? null : await fetch("/api/logged-in", { headers: WAIT, signal: AbortSignal.timeout?.(ANSWER_MS) }).catch(() => null);
    if (!answer || noServer(answer) || answer.headers.has("X-Kwesto-Stored")) return lookForServer();
    load().catch(lookForServer);
  }, LOOK_AGAIN_MS);
}
function showOffline(since) {
  const bar = $("#offline-bar");
  if (since && !APP) lookForServer();
  else clearTimeout(lookTimer);
  bar.hidden = !since || Boolean(APP);
  if (bar.hidden) return;
  const then = new Date(since);
  const local = new Date(since - then.getTimezoneOffset() * 60000).toISOString();   // the device's clock, as "YYYY-MM-DDTHH:MM"
  const today = then.toDateString() === new Date().toDateString();
  bar.querySelector("span").textContent = t("offline.since", { time: (today ? "" : fmtDate(local) + " ") + fmtTime(local) });
}

// The service worker (sw.js) keeps the last answers of the game pages for offline starts. They
// belong to one account: thrown away on log out, log in and 401. caches exists only on https or localhost.
function forgetStored() {
  return globalThis.caches?.delete("kw-api").catch(() => {});
}

// What was erased for good must not stay readable offline: of the stored answers, those with the texts of the archive,
// the trash bin and long notes go. After erasing here, and once a day: at the day change the bin erases by itself,
// and another device may have emptied it.
const ERASED_DAY = "kw-erased-day";   // key in localStorage: the game day this device did it last
async function forgetErased() {
  longNotes = {};   // fetched again with the next load
  try {
    const stored = await caches.open("kw-api");
    for (const request of await stored.keys()) {
      if (/^\/api\/(archive|notes)/.test(new URL(request.url).pathname)) await stored.delete(request);
    }
  } catch { /* no caches on plain http: nothing stored either */ }
}
async function forgetErasedDaily() {
  try {
    if (localStorage.getItem(ERASED_DAY) === S.today) return;
    localStorage.setItem(ERASED_DAY, S.today);
  } catch { return; }   // blocked: the next start of a new version clears everything
  await forgetErased();
}

// What an item is (type, rarity, effect, picture, sell price): the state sends it once in "items",
// the inventory only names the key.
const itemDef = (key) => S.items[key];

// Runs an action, shows the messages and reloads afterwards.
// box: the check box that was ticked off with it. It pops up as soon as the server said yes (quest-fx.js).
async function run(path, data = {}, box = null) {
  try {
    const r = await api(path, data);
    const popped = tickPop(box);
    showMessages(r.messages || []);
    await load(popped);
    return r;
  } catch (e) {
    toast(e.message, "error");
    if (e.key === "error.counted_already") load().catch(() => {});   // the first answer got lost: show what happened
  }
}

// The server's messages after an action. A reward for a quest calls the pet.
function showMessages(messages) {
  messages.forEach((m) => {
    if (["msg.wish", "msg.friendship"].includes(m.key) && wishJump()) return;   // the pet on the stage says it (quest-fx.js)
    const el = toast(tm(m));
    if (m.key === "msg.quest_done") petPeeks(el);
    if (m.key === "msg.level_up") heroDances(el);   // party.js
  });
  if (messages.some((m) => m.key === "msg.level_up")) buzz("level_up");
}

// The pet climbs onto the reward message and hops (style.css .peek). There is only one pet: while it still
// sits on an earlier message, it just hops again there. A sad pet stays away, and so does every pet in calm mode.
function petPeeks(el) {
  if (!S?.pet || S.pet.sad || isCalm()) return;
  const sitting = $("#toasts .peek .px");
  if (sitting) return restart(sitting, "hop");
  el.classList.add("with-pet");
  el.insertAdjacentHTML("beforeend", `<span class="peek">${sprite(petPicture(S.pet), 2)}</span>`);
}

// Calm mode, or the device asks for less motion: nothing moves on its own then.
const isCalm = () => document.documentElement.classList.contains("calm") || matchMedia("(prefers-reduced-motion: reduce)").matches;

// Plays the animation of a class from its start, also while it is still running. Reading the width
// makes the browser notice that the class was gone.
function restart(el, name) {
  el.classList.remove(name);
  void el.offsetWidth;
  el.classList.add(name);
}

// The server was updated while this page was open: its files are still the old ones, and the new server may send or expect
// something else. So the page loads itself anew, but only when nothing is open or typed. Otherwise the next load() does it.
let pageVersion = null;   // the server's version when this page came
function isOutdated(state) {
  pageVersion ??= state.account.version;   // also from a stored answer: then the page came from the store, too
  return !storedAt && pageVersion !== state.account.version && $("#battle").hidden && !$("dialog[open]") && !DRAFTS.some((d) => isDirty(d.el()));
}

// first: what is still playing on the page and has to end before it is drawn anew (tickPop in quest-fx.js)
let loadsAsked = 0, loadShown = 0;   // two loads can overlap (a tick, then "undo" at once): the older answer must not win
async function load(first = null) {
  const before = S, visit = logouts, turn = ++loadsAsked;
  const [state] = await Promise.all([api("/api/state"), first]);
  if (visit !== logouts || turn < loadShown) return;   // logged out meanwhile: don't draw the old account over the login page
  loadShown = turn;
  // When the server's clock (state.now) was read: now, or when the service worker stored the answer
  state.now_at = storedAt || Date.now();
  if (isOutdated(state)) return location.reload();
  // Hatched, but its egg isn't opened yet: until then the whole page goes on without a pet (hatch.js).
  if (state.pet?.met === 0) [state.egg, state.pet] = [state.pet, null];
  S = state;
  const offline = storedAt !== null;
  showOffline(storedAt);
  if (!offline) await forgetErasedDaily();
  await fillNotes(state);
  if (visit !== logouts) return;
  // The language saved in the account wins over the browser's, so it follows you to every device.
  // The weekday buttons follow both the language and the week start (⚙ Settings).
  const language = S.account.language && S.account.language !== LANG;
  if (language) setLanguage(S.account.language);
  if (language || S.week_start !== rhythmWeekStart) buildRhythmButtons();
  takePrefs(S.account.prefs, S.account.custom_css);
  if (S.account.role === "admin") {
    // Imprint and privacy only change when the admin saves them ("legal-form"): fetched once, not after every click
    // Offline these two have no stored answer (the account list is other people's data, it stays off the
    // device): the page still draws, with the list from the last load, and the texts are fetched next time.
    const get = (path) => offline ? null : api(path).catch(() => null);   // offline: don't even wait for them
    const [list, legal, outages] = await Promise.all([get("/api/accounts"), legalTexts ? null : get("/api/legal"),
      outageView?.today === S.today ? null : get("/api/outages")]);
    if (visit !== logouts) return;
    S.accounts = list ? list.accounts : before?.accounts;
    S.signup = list ? list.signup : before?.signup;   // open sign-up switched on (only the admin sees it)
    if (outages) outageView = { ...outages, today: S.today };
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
  openEgg();
  openOutage();
  openLucky();
  openMood();
  askFinish();
}

// Long notes come cut in the state (game.short_note), it is sent after every tap. The whole texts are fetched once
// and again when their number (note_rev) changes. Afterwards every note is complete: search, popup and form need
// no special case. If that fails, note_rev stays and the form leaves the note alone (openQuestForm).
let longNotes = {};   // { quests: { id: { rev, note } }, ideas: the same }
async function fillNotes(state) {
  const cut = ["quests", "ideas"].flatMap((name) => state[name].filter((q) => q.note_rev !== undefined).map((q) => [name, q]));
  const known = ([name, q]) => longNotes[name]?.[q.id]?.rev === q.note_rev;
  if (!cut.every(known)) longNotes = await api("/api/notes").catch(() => null) || longNotes;
  for (const [name, q] of cut.filter(known)) {
    q.note = longNotes[name][q.id].note;
    delete q.note_rev;
  }
}

// New badges the player wasn't shown yet (game.badge_news): mostly from the day change, which nobody
// watches. One toast each, with its seal (the hero holds up the best one, party.js), then the server forgets
// them: the Android app sends no notification for what the page already showed (and the other way round). A
// hidden page shows nothing: it would use the news up unseen, and it loads again anyway when it comes back
// (visibilitychange).
let badgeNewsShown = 0;
function showBadgeNews() {
  const news = S.badge_news;
  if (!news || document.hidden || news.steps <= badgeNewsShown) return;   // the "seen" may still be on its way
  badgeNewsShown = news.steps;
  const best = news.new.reduce((a, b) => (b.tier > a.tier ? b : a), news.new[0]);   // the newest of equals
  const busy = heroBusy();   // he dances for a new level
  [...news.new].reverse().forEach((b) => {   // oldest first, so the newest ends up at the bottom
    const held = b === best && !busy, el = toast(t("battle.achievement", { badge: b.key, step: b.step }), "", held ? "" : seal(b.key, b.tier, 2));
    if (held) heroHolds(el, b);
  });
  if (news.count > news.new.length) toast(t("badges.more", { n: news.count - news.new.length }));
  api("/api/badges/seen", { steps: news.steps }).catch((e) => toast(e.message, "error"));
}

// ------------------------------------------------------------------ Helpers
// Text → safe HTML. Icon markers from t() become pictures (see ICON_MARK in i18n.js).
function esc(text) {
  return String(text ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]))
    // An icon and the word after it stay on one line (a &nbsp; alone doesn't stop the break after a picture)
    .replace(ICON_MARK_WORD, (all, name, rest) => `<span class="icon-word">${icon(name)}${rest}</span>`);
}
// picture: an <img> from sprites.js (never text from outside: it goes in as HTML), e.g. a badge's seal.
function toast(text, kind = "", picture = "") {
  const el = document.createElement("div");
  el.className = "toast " + kind + (picture ? " with-picture" : "");
  el.innerHTML = esc(text);   // escaped like everywhere: only the icons become pictures
  if (picture) el.insertAdjacentHTML("afterbegin", picture);
  $("#toasts").append(el);
  setTimeout(() => el.remove(), 3500);
  return el;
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
  // The edge is a darker tone of the fill. A scheme's color may be written in another way than #rrggbb: then its border's.
  const edge = (c) => /^#[0-9a-f]{6}$/i.test(c) ? edgeTone(c) : color("--border"), empty = color("--panel-light");
  const on = { R: edge(fill), r: fill, w: "#ffffff" }, off = { R: edge(empty), r: empty, w: empty };
  const shape = kind === "hp" ? "heart" : "gem";
  const row = Array.from({ length: 10 }, (_, i) => sprite(shape, 2, "", i < full ? on : off)).join("");
  return `<div class="icons ${kind}" role="img" aria-label="${esc(text)}" title="${esc(text)}">${row}</div>`;
}
// role="img" with a name: the stars are pictures only, a screen reader says "easy" / "medium" / "hard"
// (without the ★ that tPlain keeps, or it reads "medium black star black star")
const stars = (w) => `<span class="stars" role="img" aria-label="${esc(tPlain("weight." + w).replace(/★/g, "").trim())}">${icon("star").repeat(w)}</span>`;

// Labels (game/labels.py): the player's own colored tags. The color is a number 1-8, each color scheme
// says what it looks like (--label1 … --label8 in style.css and themes.css), so every scheme keeps them readable.
const labelOf = (id) => (S.labels || []).find((l) => l.id === id);
const questLabels = (q) => (q.labels || []).map(labelOf).filter(Boolean);
const labelTag = (l, extra = "") => `<span class="label${extra}" style="--l: var(--label${l.color})">${esc(l.name)}</span>`;
const labelTags = (q) => questLabels(q).map((l) => labelTag(l)).join("");
// Compact rows show only a small square per label; the name is its tooltip, and what a screen reader says.
const labelDots = (q) => {
  const dots = questLabels(q).map((l) =>
    `<i class="label-dot" style="--l: var(--label${l.color})" role="img" aria-label="${esc(l.name)}" title="${esc(l.name)}"></i>`);
  return dots.length ? `<span class="label-dots">${dots.join("")}</span>` : "";
};
const petName = (p) => p.name || t("pet." + p.species);
// Its picture (creatures.js) at its age: baby, grown (without an ending) or old. face: "", "_low" or "_joy".
const petPicture = (p, face = "") => p.species + ({ baby: "_baby", old: "_old" }[p.age] || "") + face;
// How the pet looks, for sprite(...petLook(p, size)): lonely with closed eyes, overjoyed, sad without color, or as always.
const petLook = (p, size) => p.mood === "lonely" ? [petPicture(p, "_low"), size] : p.mood === "overjoyed" ? [petPicture(p, "_joy"), size]
  : [petPicture(p), size, p.sad ? "sad-image dim" : ""];
// Finds a quest, item or account by its id. Number() because ids from data-id arrive as text.
const byId = (list, id) => list.find((x) => x.id === Number(id));

// Opens a dialog that asks something and waits for the answer: the pressed button's value, "" for Esc or "Cancel".
// The answer is taken at the tap. The browser's "close" event can come late on a slow page, when the same dialog
// already asks the next question: reading returnValue only then would mix up the two answers.
function dialogAnswer(box) {
  box.settle?.("");   // the question before was closed, but its event is still on the way
  box.returnValue = "";   // Esc keeps the last answer otherwise
  box.showModal();
  const stop = new AbortController(), signal = stop.signal;
  return new Promise((resolve) => {
    box.settle = (answer) => { stop.abort(); box.settle = null; resolve(answer); };
    box.addEventListener("submit", (e) => {
      e.preventDefault();
      box.close(e.submitter?.value ?? "");
      box.settle(box.returnValue);
    }, { signal });
    box.addEventListener("close", () => { if (!box.open) box.settle(box.returnValue); }, { signal });
  });
}

// The question before a quest leaves the list, with a word on whether it still counts today (q.counts, worked out on the
// server: does tonight's battle need it?). "next" = today is closed, so what is missing attacks in the next battle.
const withCounts = (key, q) => t(key) + (q?.counts ? " " + t(q.counts === "next" ? "confirm.counts_next"
  : q.kind === "project" ? "confirm.counts_project" : "confirm.counts") : "");
const countsLabel = (entry) => t(entry.counts === "next" ? "archive.counts_next" : "archive.counts");   // on an entry of archive or trash bin
const removeQuestion = (what, q) => withCounts(`confirm.${what}${q?.kind === "project" ? "_project" : ""}`, q);   // what = "archive" or "delete"

// Our own popup instead of confirm()/prompt(), so it looks like the rest of the app.
// level: "info" (a plain question), "warn" (think twice), "danger" (cannot be undone).
// Returns a Promise: true/false, or, when `value` is given, the typed text (null = cancelled).
// Use it with await: if (await ask(t("confirm.delete"))) { … }
// maxLength: as long as the server allows for that field (it checks again anyway).
// secret: the field shows dots (a password), and the answer is not trimmed (spaces may belong to it).
function ask(text, { level = "warn", value = null, maxLength = 30, extra = null, secret = false, title = null, ok = null } = {}) {
  const box = $("#ask");
  const input = $("#ask-input");
  // extra = { label, onClick }: a third button that does something and leaves the question open.
  // onclick (not addEventListener), so the next ask() replaces it instead of adding a second one.
  const more = $("#ask-extra");
  more.hidden = !extra;
  more.textContent = extra?.label ?? "";
  more.onclick = extra?.onClick ?? null;
  box.className = level;
  $("#ask-title").innerHTML = esc(title ?? t("ask." + level));
  $("#ask-text").innerHTML = esc(text);
  $("#ask-ok").textContent = ok ?? t(level === "danger" ? "ask.ok_danger" : "ok");
  $("#ask-ok").className = "btn" + (level === "danger" ? " red" : "");
  input.hidden = value === null;
  input.type = secret ? "password" : "text";
  input.value = value ?? "";
  input.maxLength = maxLength;
  const answer = dialogAnswer(box);
  // Danger: the cursor starts on "Cancel", so a quick Enter never does the irreversible thing.
  (value !== null ? input : level === "danger" ? $("#ask-cancel") : $("#ask-ok")).focus();
  if (value) input.select();   // a value to copy (e.g. a token) is selected right away
  // With an input: the typed text, "" if OK with an empty field, null if cancelled.
  return answer.then((a) => {
    const ok = a === "ok";
    return value === null ? ok : ok ? (secret ? input.value : input.value.trim()) : null;
  });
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
  root.setProperty("--header-h", $("#offline-bar").offsetHeight + $("#header").offsetHeight + "px");   // the bar sits above it
  root.setProperty("--tabs-h", $("#tabs").offsetHeight + "px");
});
barSizes.observe($("#header"));
barSizes.observe($("#offline-bar"));
barSizes.observe($("#tabs"));

// ------------------------------------------------------------------ The phone's keyboard
// It slides in and makes the page shorter step by step (interactive-widget in index.html). The browser scrolls the
// focused field into view only once, at the start, so a field far down ends up covered: again when it has settled.
const TEXT_FIELD = 'input:not([type="checkbox"], [type="radio"], [type="range"], [type="color"], [type="file"]), textarea, [contenteditable]';
let lastHeight = innerHeight, keyboardTimer = 0;
addEventListener("resize", () => {
  clearTimeout(keyboardTimer);
  keyboardTimer = setTimeout(() => {
    const shorter = innerHeight < lastHeight, field = document.activeElement;
    lastHeight = innerHeight;
    keyboardBars();   // first: without the bars there is more room to scroll into
    if (shorter && field?.matches(TEXT_FIELD)) field.scrollIntoView({ block: "nearest" });
  }, 100);
});
// While someone types in a field of the page itself (a popup covers the bars or keeps clear of them), the bars at
// the bottom go away on a phone (html.typing in pages.css). The focus alone doesn't tell: the keyboard can be
// closed with the focus still in the field, and then the bars have to be back. So the height counts too: a
// keyboard takes far more of it than the browser's address bar.
const KEYBOARD_MIN = 120;
let fullSize = [innerWidth, innerHeight];   // the page without a keyboard, for this width
function keyboardBars() {
  if (innerWidth !== fullSize[0] || innerHeight > fullSize[1]) fullSize = [innerWidth, innerHeight];
  const field = document.activeElement;   // can be null for a moment
  // `!!`: toggle() with undefined would switch the class over instead of off
  document.documentElement.classList.toggle("typing",
    fullSize[1] - innerHeight >= KEYBOARD_MIN && !!field?.matches(TEXT_FIELD) && !!field.closest("main"));
}
// A moment later: bars that come back under the finger would swallow the tap that left the field
for (const type of ["focusin", "focusout"]) document.addEventListener(type, () => setTimeout(keyboardBars, 300));

// Shows where a search led to: the line blinks (`blink`, a class with an animation). In calm mode nothing blinks,
// there a still gold edge stays until the next tap or key.
function markFound(el, blink) {
  if (!isCalm()) {
    el.classList.add(blink);
    // Take the class off once it has blinked: a hidden page restarts its animations when it is shown again.
    el.addEventListener("animationend", () => el.classList.remove(blink), { once: true });
    return;
  }
  el.classList.add("found-still");
  const off = () => {
    el.classList.remove("found-still");
    for (const type of ["pointerdown", "keydown"]) document.removeEventListener(type, off, true);
  };
  for (const type of ["pointerdown", "keydown"]) document.addEventListener(type, off, true);
}

// ------------------------------------------------------------------ Unsaved changes
// Fields you type into and then save with a button. Leaving their page (or closing the quest form)
// asks first: cancel, discard or save all. A redraw (after any action, or when the app comes back
// to the front) keeps what was typed. Settings that save on change (dropdowns, switches) and one-time
// actions (password, HA token, new account, import, pause day) are not drafts.
// page: where the fields live; null = a popup that closes with any tab tap (close: how, when its changes are thrown away).
// save: an arrow, because the save functions are in files loaded after this one.
const DRAFTS = [
  { page: "settings", el: () => $("#legal-form"), name: () => t("settings.legal"), save: () => saveLegal() },
  { page: "settings", el: () => $("#custom-css"), name: () => t("settings.custom_css"), save: () => saveOwnCss() },
  { page: "shop", el: () => $("#reward-form"), name: () => t("shop.rewards"), save: () => saveReward() },
  { page: null, el: () => (dialog.open ? questForm : null), name: () => $("#quest-form-title").textContent, save: () => saveQuest(), close: () => dialog.close() },
  { page: null, el: () => ($("#reward-dialog").open ? $("#reward-edit") : null), name: () => $("#reward-edit").title.value, save: () => saveRewardEdit(), close: () => $("#reward-dialog").close() },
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
      else d.close();   // a popup starts fresh next time anyway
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
function askUnsaved(names) {
  $("#unsaved-text").textContent = t("unsaved.text", { list: names.join(", ") });
  return dialogAnswer($("#unsaved"));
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
// They change nothing in the game, but live in the account (PREFS in prefs.py on the server),
// so phone and desktop look the same. This browser keeps a copy in localStorage: the text size
// is right from the first moment, before the account has answered.
const PREFS_STORAGE = "kw-prefs";   // key in localStorage
// The open tab, in sessionStorage: it survives a reload (pull to refresh in the app) but not a new tab
// or a fresh start of the app, so those still open on the start page.
const TAB_STORAGE = "kw-tab";
const PAGES = ["quests", "hero", "shop", "chronicle", "stats", "settings"];
const DONE_MODES = ["normal", "end", "fold"];
// What each quest list can be ordered and filtered by (⇅ and ⏷ above it). Same as LISTS in prefs.py.
const LIST_SORTS = {
  daily: ["weight", "created", "title", "urgency", "streak", "progress", "time"],   // time: only dailies have one
  todo: ["weight", "created", "title", "urgency", "progress"],
  habit: ["weight", "created", "title", "streak"],
  project: ["weight", "created", "title", "urgency", "progress"],
  task: ["weight", "created", "title", "progress"],
  smart: ["weight"],   // the smart view has its own order (smart-view.js), only its filter is saved here
};
const LIST_ONLY = {
  daily: ["checklist", "note"], todo: ["checklist", "note", "overdue"], habit: ["note"],
  project: ["note", "overdue"], task: ["checklist", "note"],
  smart: ["checklist", "note", "overdue"],
};
const SORT_DOWN = ["weight", "streak", "progress"];   // most first; the others start with the smallest (oldest, A, soonest)
const DATE_LOOKS = ["auto", "dmy", "mdy", "iso"];   // the same lists as PREFS in prefs.py "date" and "clock"
const CLOCKS = ["24", "12"];
// FONT_SIZES, THEMES and applyLook() come from theme.js, which runs earlier in <head>.
const prefs = loadPrefs();
let startPageShown = false;   // the start page opens once per visit, not after every action
// deno-lint-ignore prefer-const -- changed in another file (lint sees one file at a time)
let doneOpen = false;         // the folded done quests stay open while you work in the list

function loadPrefs() {
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem(PREFS_STORAGE)) || {}; } catch { /* blocked or broken: defaults */ }
  return { start: "quests", font: "normal", calm: false, vibrate: true, sound: false, rail: false, done: "fold", confirm_delete: true, trash_days: 30, weight: 2, milestones: 1, sort: "weight", order: ["daily", "todo", "project", "habit"], smart: false, compact: false, theme: "glut", bars: "standard", css: true, date: "auto", clock: "24", cal_projects: true, cal_todos: true, cal_pauses: false, cal_names: true, remind_battle: true, remind_result: true, remind_badge: true, remind_evening: true, remind_hour: 21, remind_daily: true, remind_due: true, remind_week_goal: true, remind_hp: true, remind_lonely: true, remind_overdue: true, remind_encounter: true, remind_goal: true, remind_morning: false, remind_morning_hour: 8, remind_review: false, remind_sticky: false, remind_promote: false, bag: "all", tour: [], ...saved };
}

function cachePrefs() {
  try {
    localStorage.setItem(PREFS_STORAGE, JSON.stringify(prefs));
    localStorage.setItem(CSS_STORAGE, ownCss.text);   // CSS_STORAGE, ownCss and applyOwnCss(): theme.js
  } catch { /* see loadPrefs */ }
}

// After every load(): the account's settings win. An account that never saved any gets the ones
// this browser remembered from before they lived in the account (once, then the account has them).
// Not the tour: which pages were explained belongs to a person, and the browser may remember the last
// one who was logged in here. Left out, the server starts a new account with every tour open.
function takePrefs(saved, css) {
  if (saved) Object.assign(prefs, saved);
  else {
    prefs.tour = [];
    const { tour: _tour, ...mine } = prefs;
    api("/api/settings", { prefs: mine }).catch(() => {});
  }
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
  if (key === "bag") drawHero();
  settingsStates();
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
  document.querySelectorAll("[data-icon]").forEach((i) => (i.innerHTML = icon(i.dataset.icon, Number(i.dataset.size) || 2)));   // fixed small icons in index.html
}

function openTab(page, withTour = true) {
  // "help" is a page but no start page (not in PAGES, which the settings offer as start pages).
  const tab = document.querySelector(`#tabs button[data-page="${PAGES.includes(page) || page === "help" ? page : "quests"}"]`);
  document.querySelectorAll("#tabs button").forEach((b) => b.classList.toggle("active", b === tab));
  document.querySelectorAll(".page").forEach((p) => (p.hidden = p.id !== "page-" + tab.dataset.page));
  // A tab tap while a phone popup is open: the popup closes, back on that page it stays closed.
  document.querySelectorAll("dialog.sheet[open]").forEach((d) => d.close());
  const menu = $("#more-menu");   // a tap inside the ☰ menu doesn't close it by itself
  if (menu.matches(":popover-open")) menu.hidePopover();
  endPicking();
  window.scrollTo(0, 0);
  try { sessionStorage.setItem(TAB_STORAGE, tab.dataset.page); } catch { /* blocked: the start page after a reload */ }
  if (tab.dataset.page === "stats") loadStats(true);
  if (tab.dataset.page === "help") loadHelp();
  if (tab.dataset.page === "chronicle") loadArchive();
  if (tab.dataset.page === "settings") loadSessions();
  if (withTour) maybeTour(tab.dataset.page);   // the first visit of a page explains it (tour.js)
}

// ------------------------------------------------------------------ Drawing
function draw() {
  if (!S) return;   // logged out (a refused action showed the login): nothing to draw, and the login stays
  // Unsaved drafts (see DRAFTS) survive the redraw: remember them, put them into the new fields below.
  const kept = DRAFTS.map((d) => d.el()).map((el) => ({ el, values: isDirty(el) ? fieldValues(el) : null }));
  // A chosen file can't be put into a new file field (its value can't be set), and the phone's file
  // picker hides the page, whose return redraws it. So the import form with a file in it is kept as it is.
  const importForm = $("#import-form");
  const keptImport = importForm?.file.files.length ? importForm : null;
  $("#login").hidden = true;
  $("#app").hidden = false;
  drawTabIcons();
  drawHeader();
  drawAccountEntry();
  drawServerBanner();
  drawEncounterBanner();
  drawMoodBanner();
  drawQuests();
  drawHero();
  drawShop();
  drawChronicle();
  drawSettings();
  if (!$("#page-help").hidden) drawHelp();   // a new language: the open help in it (opening it loads and draws it)
  if (keptImport) $("#import-form").replaceWith(keptImport);   // an element keeps its file when moved
  DRAFTS.forEach((d, i) => {
    const el = d.el();
    if (!el || el === kept[i].el) return;   // not on the page, or not drawn again (the quest form)
    markSaved(el);   // the new fields show what the server has
    if (kept[i].values) setFields(el, kept[i].values);   // … and get the typed text back on top
  });
  if (!startPageShown) {
    startPageShown = true;
    let open = prefs.start;
    try { open = sessionStorage.getItem(TAB_STORAGE) || open; } catch { /* blocked: start page */ }
    openTab(open);   // openTab falls back to the quests for a tab that doesn't exist (any more)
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
    <div class="avatar">${sprite("hero", 2)}</div>
    <div class="stats">${hud}<span>LV ${p.level}</span><span class="gold">${icon("coin")}<span class="sr">${t("hud.gold")}</span> ${p.gold}</span>${streakBadge(p)}${badges()}</div>
    ${meter(p.hp, p.hp_max, "hp", `HP ${p.hp}/${p.hp_max}`)}
    ${meter(p.xp, p.xp_needed, "xp", `XP ${p.xp}/${p.xp_needed}`)}`;
}

// Small signs at the end of the stats row: ADMIN (red) and TEST (gold), side by side if both apply.
function badges() {
  const list = [S.account.role === "admin" && "admin", S.account.test_account && "test"].filter(Boolean);
  const phase = phaseTag();   // a running Schonzeit/Schwungzeit comes first (mood.js)
  if (!list.length && !phase) return "";
  return `<div class="badges">${phase}${list.map((b) => `<span class="badge ${b}">${t("badge." + b)}</span>`).join("")}</div>`;
}

// The flame: the streak, plus how far today is (done/needed), a tick once it counts, a card if a joker is ready.
function streakBadge(p) {
  const st = S.streak_today;
  const today = st.needed ? (st.met ? icon("tick") : `${st.done}/${st.needed}`) : "";
  const extra = [today, st.joker ? icon("joker") : ""].filter(Boolean).join(" ");
  return `<span class="streak ${st.met ? "met" : ""}" title="${t("streak.hint", { needed: st.needed, percent: st.percent })}">${icon("fire")}<span class="sr">${t("hud.streak")}</span> ${p.streak}${extra ? ` <small>${extra}</small>` : ""}</span>`;
}
